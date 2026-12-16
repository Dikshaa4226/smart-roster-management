from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from db import get_db, log_activity
from models.validators import validate_leave_payload, is_valid_date
from services.validator import validate_roster
from utils.serializers import serialize_doc, to_object_id

availability_bp = Blueprint("availability", __name__)


def _sync_leave_with_rosters(db, leave_doc):
    """
    When a leave is Approved (or changed), sync affected dates in any generated
    monthly rosters and re-run validation to immediately detect coverage gaps.
    """
    emp_id = str(leave_doc["employee_id"])
    start = leave_doc["start_date"]
    end = leave_doc["end_date"]
    status = leave_doc["status"]
    leave_type = leave_doc.get("leave_type", "Leave")

    affected_rosters = set()
    entries = list(
        db.roster_entries.find(
            {"employee_id": emp_id, "date": {"$gte": start, "$lte": end}}
        )
    )
    for entry in entries:
        affected_rosters.add(entry["roster_id"])
        if status == "Approved":
            new_st = "Comp-Off" if leave_type == "Comp-Off" else "Leave"
            db.roster_entries.update_one(
                {"_id": entry["_id"]},
                {
                    "$set": {
                        "status": new_st,
                        "assignments": [],
                        "notes": f"Approved {leave_type}: {leave_doc.get('reason', '')}",
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                },
            )

    impacts = []
    for rid in affected_rosters:
        r_oid = to_object_id(rid)
        if r_oid:
            db.rosters.update_one({"_id": r_oid}, {"$set": {"is_stale": True}})
            val = validate_roster(db, rid)
            impacts.append(val)
    return impacts


@availability_bp.route("/api/leaves", methods=["GET"])
def list_leaves():
    db = get_db()
    status = request.args.get("status", "").strip()
    emp_id = request.args.get("employee_id", "").strip()
    leave_type = request.args.get("leave_type", "").strip()

    query = {}
    if status:
        query["status"] = status
    if emp_id:
        query["employee_id"] = emp_id
    if leave_type:
        query["leave_type"] = leave_type

    leaves = list(db.leaves.find(query).sort("start_date", -1))
    emps_map = {str(e["_id"]): e for e in db.employees.find({})}
    brands_map = {str(b["_id"]): b["name"] for b in db.brands.find({})}

    results = []
    for lv in leaves:
        doc = serialize_doc(lv)
        emp = emps_map.get(str(lv.get("employee_id", "")))
        doc["employee_name"] = emp["full_name"] if emp else "Unknown"
        doc["emp_code"] = emp["employee_id"] if emp else ""
        doc["brand_names"] = (
            [brands_map.get(str(b), "") for b in emp.get("assigned_brands", []) if str(b) in brands_map]
            if emp
            else []
        )
        results.append(doc)
    return jsonify(results)


@availability_bp.route("/api/leaves", methods=["POST"])
def create_leave():
    db = get_db()
    data = request.get_json(silent=True) or {}
    errors = validate_leave_payload(data)
    if errors:
        return jsonify({"error": " ".join(errors)}), 400

    emp_oid = to_object_id(data["employee_id"])
    emp = db.employees.find_one({"_id": emp_oid}) if emp_oid else None
    if not emp:
        return jsonify({"error": "Employee not found"}), 404

    now_iso = datetime.now(timezone.utc).isoformat()
    doc = {
        "employee_id": str(emp["_id"]),
        "leave_type": data.get("leave_type", "Planned Leave"),
        "start_date": data["start_date"],
        "end_date": data["end_date"],
        "reason": data.get("reason", ""),
        "status": data.get("status", "Pending"),
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    res = db.leaves.insert_one(doc)
    doc["_id"] = res.inserted_id

    impacts = []
    if doc["status"] == "Approved":
        impacts = _sync_leave_with_rosters(db, doc)

    log_activity(
        db,
        "CREATE_LEAVE",
        "leave",
        res.inserted_id,
        f"{doc['leave_type']} ({doc['status']}) for {emp['full_name']} from {doc['start_date']} to {doc['end_date']}",
    )
    result = serialize_doc(doc)
    result["roster_impacts"] = impacts
    return jsonify(result), 201


@availability_bp.route("/api/leaves/<leave_id>", methods=["PUT"])
def update_leave(leave_id):
    db = get_db()
    oid = to_object_id(leave_id)
    existing = db.leaves.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Leave request not found"}), 404

    data = request.get_json(silent=True) or {}
    merged = {**existing, **data}
    merged["employee_id"] = str(merged["employee_id"])
    errors = validate_leave_payload(merged)
    if errors:
        return jsonify({"error": " ".join(errors)}), 400

    updates = {"updated_at": datetime.now(timezone.utc).isoformat()}
    for field in ("leave_type", "start_date", "end_date", "reason", "status"):
        if field in data:
            updates[field] = data[field]

    db.leaves.update_one({"_id": oid}, {"$set": updates})
    updated = db.leaves.find_one({"_id": oid})

    impacts = _sync_leave_with_rosters(db, updated)
    emp = db.employees.find_one({"_id": to_object_id(updated["employee_id"])})
    emp_name = emp["full_name"] if emp else updated["employee_id"]
    log_activity(
        db,
        f"LEAVE_{updated['status'].upper()}",
        "leave",
        leave_id,
        f"{updated['status']} {updated['leave_type']} for {emp_name} ({updated['start_date']} to {updated['end_date']})",
    )
    res_doc = serialize_doc(updated)
    res_doc["roster_impacts"] = impacts
    return jsonify(res_doc)


@availability_bp.route("/api/leaves/<leave_id>", methods=["DELETE"])
def delete_leave(leave_id):
    db = get_db()
    oid = to_object_id(leave_id)
    existing = db.leaves.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Leave request not found"}), 404

    db.leaves.delete_one({"_id": oid})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "DELETE_LEAVE", "leave", leave_id, f"Deleted leave request {leave_id}")
    return jsonify({"message": "Leave deleted"})


@availability_bp.route("/api/holidays", methods=["GET"])
def list_holidays():
    db = get_db()
    holidays = list(db.holidays.find({}).sort("date", 1))
    return jsonify([serialize_doc(h) for h in holidays])


@availability_bp.route("/api/holidays", methods=["POST"])
def create_holiday():
    db = get_db()
    data = request.get_json(silent=True) or {}
    dt = data.get("date", "")
    name = (data.get("name") or "").strip()
    if not is_valid_date(dt) or not name:
        return jsonify({"error": "Valid date (YYYY-MM-DD) and name are required."}), 400
    if db.holidays.find_one({"date": dt}):
        return jsonify({"error": f"Holiday already exists for {dt}."}), 409

    doc = {
        "date": dt,
        "name": name,
        "type": data.get("type", "Public Holiday"),
        "description": data.get("description", ""),
    }
    res = db.holidays.insert_one(doc)
    doc["_id"] = res.inserted_id
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "CREATE_HOLIDAY", "holiday", res.inserted_id, f"Added public holiday {name} on {dt}")
    return jsonify(serialize_doc(doc)), 201


@availability_bp.route("/api/holidays/<holiday_id>", methods=["DELETE"])
def delete_holiday(holiday_id):
    db = get_db()
    oid = to_object_id(holiday_id)
    existing = db.holidays.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Holiday not found"}), 404
    db.holidays.delete_one({"_id": oid})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "DELETE_HOLIDAY", "holiday", holiday_id, f"Removed holiday {existing['name']} ({existing['date']})")
    return jsonify({"message": "Holiday deleted"})


@availability_bp.route("/api/availability/employee/<emp_id>", methods=["PUT"])
def update_employee_availability(emp_id):
    """Update employee availability status, weekly off preferences, shift preference, or unavailable dates."""
    db = get_db()
    oid = to_object_id(emp_id)
    emp = db.employees.find_one({"_id": oid}) if oid else None
    if not emp:
        return jsonify({"error": "Employee not found"}), 404

    data = request.get_json(silent=True) or {}
    updates = {"updated_at": datetime.now(timezone.utc).isoformat()}
    for field in ("availability_status", "weekly_off_preferences", "shift_preference", "unavailable_dates", "notes"):
        if field in data:
            updates[field] = data[field]

    db.employees.update_one({"_id": oid}, {"$set": updates})
    updated = db.employees.find_one({"_id": oid})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "UPDATE_AVAILABILITY", "employee", emp_id, f"Updated availability/preferences for {updated['full_name']}")
    return jsonify(serialize_doc(updated))

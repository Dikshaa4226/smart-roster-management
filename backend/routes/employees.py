from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from db import get_db, log_activity
from models.validators import validate_employee_payload
from utils.serializers import serialize_doc, to_object_id

employees_bp = Blueprint("employees", __name__)


def _enrich_employee(emp, pods_map, emp_map, brands_map, procs_map):
    doc = serialize_doc(emp)
    pod_id = str(emp.get("pod_id", ""))
    pod = pods_map.get(pod_id)
    doc["pod_name"] = pod["name"] if pod else "Unassigned"
    lead_id = str(pod.get("lead_employee_id", "")) if pod else ""
    lead_emp = emp_map.get(lead_id)
    doc["pod_lead_name"] = lead_emp["full_name"] if lead_emp else ("Self (Pod Lead)" if emp.get("is_pod_lead") else "Unassigned")
    doc["brand_names"] = [brands_map[str(b)]["name"] for b in emp.get("assigned_brands", []) if str(b) in brands_map]
    doc["process_details"] = [
        {"id": str(p), "code": procs_map[str(p)]["code"], "name": procs_map[str(p)]["name"]}
        for p in emp.get("assigned_processes", [])
        if str(p) in procs_map
    ]
    return doc


@employees_bp.route("/api/employees", methods=["GET"])
def list_employees():
    db = get_db()
    search = request.args.get("search", "").strip().lower()
    pod_id = request.args.get("pod_id", "").strip()
    brand_id = request.args.get("brand_id", "").strip()
    process_id = request.args.get("process_id", "").strip()
    status = request.args.get("availability_status", "").strip()

    all_emps = list(db.employees.find({}).sort("employee_id", 1))
    emp_map = {str(e["_id"]): e for e in all_emps}
    pods_map = {str(p["_id"]): p for p in db.pods.find({})}
    brands_map = {str(b["_id"]): b for b in db.brands.find({})}
    procs_map = {str(p["_id"]): p for p in db.processes.find({})}

    results = []
    for emp in all_emps:
        if pod_id and str(emp.get("pod_id", "")) != pod_id:
            continue
        if brand_id and brand_id not in [str(b) for b in emp.get("assigned_brands", [])]:
            continue
        if process_id and process_id not in [str(p) for p in emp.get("assigned_processes", [])]:
            continue
        if status and emp.get("availability_status") != status:
            continue
        if search:
            haystack = f"{emp.get('employee_id','')} {emp.get('full_name','')} {emp.get('email','')}".lower()
            if search not in haystack:
                continue
        results.append(_enrich_employee(emp, pods_map, emp_map, brands_map, procs_map))

    return jsonify(results)


@employees_bp.route("/api/employees/<emp_id>", methods=["GET"])
def get_employee(emp_id):
    db = get_db()
    oid = to_object_id(emp_id)
    emp = db.employees.find_one({"_id": oid}) if oid else None
    if not emp:
        return jsonify({"error": "Employee not found"}), 404

    all_emps = list(db.employees.find({}))
    emp_map = {str(e["_id"]): e for e in all_emps}
    pods_map = {str(p["_id"]): p for p in db.pods.find({})}
    brands_map = {str(b["_id"]): b for b in db.brands.find({})}
    procs_map = {str(p["_id"]): p for p in db.processes.find({})}

    doc = _enrich_employee(emp, pods_map, emp_map, brands_map, procs_map)
    doc["leaves"] = [
        serialize_doc(lv)
        for lv in db.leaves.find({"employee_id": str(emp["_id"])}).sort("start_date", -1)
    ]

    latest_roster = db.rosters.find_one({}, sort=[("year", -1), ("month", -1)])
    if latest_roster:
        entries = list(
            db.roster_entries.find(
                {"roster_id": str(latest_roster["_id"]), "employee_id": str(emp["_id"])}
            ).sort("date", 1)
        )
        doc["recent_schedule"] = [serialize_doc(e) for e in entries]
    else:
        doc["recent_schedule"] = []

    return jsonify(doc)


@employees_bp.route("/api/employees", methods=["POST"])
def create_employee():
    db = get_db()
    data = request.get_json(silent=True) or {}
    errors = validate_employee_payload(data, partial=False)
    if errors:
        return jsonify({"error": " ".join(errors), "errors": errors}), 400

    if db.employees.find_one({"employee_id": data["employee_id"].strip()}):
        return jsonify({"error": f"Employee ID {data['employee_id']} already exists."}), 409

    now_iso = datetime.now(timezone.utc).isoformat()
    doc = {
        "employee_id": data["employee_id"].strip(),
        "full_name": data["full_name"].strip(),
        "email": data["email"].strip(),
        "contact_number": data.get("contact_number", "").strip(),
        "pod_id": data.get("pod_id", ""),
        "is_pod_lead": bool(data.get("is_pod_lead", False)),
        "is_backup_pool": bool(data.get("is_backup_pool", False)),
        "assigned_brands": [str(b) for b in data.get("assigned_brands", [])],
        "assigned_processes": [str(p) for p in data.get("assigned_processes", [])],
        "weekly_off_preferences": data.get("weekly_off_preferences", [6]),
        "availability_status": data.get("availability_status", "Available"),
        "joining_date": data.get("joining_date", datetime.now(timezone.utc).strftime("%Y-%m-%d")),
        "shift_preference": data.get("shift_preference", "General"),
        "max_concurrent_brands": int(data.get("max_concurrent_brands", 3)),
        "unavailable_dates": data.get("unavailable_dates", []),
        "notes": data.get("notes", ""),
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    res = db.employees.insert_one(doc)
    doc["_id"] = res.inserted_id

    if doc["is_pod_lead"] and doc["pod_id"]:
        pod_oid = to_object_id(doc["pod_id"])
        if pod_oid:
            db.pods.update_one({"_id": pod_oid}, {"$set": {"lead_employee_id": str(res.inserted_id)}})

    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "CREATE_EMPLOYEE", "employee", res.inserted_id, f"Added employee {doc['full_name']} ({doc['employee_id']})")
    return jsonify(serialize_doc(doc)), 201


@employees_bp.route("/api/employees/<emp_id>", methods=["PUT"])
def update_employee(emp_id):
    db = get_db()
    oid = to_object_id(emp_id)
    existing = db.employees.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Employee not found"}), 404

    data = request.get_json(silent=True) or {}
    errors = validate_employee_payload(data, partial=True)
    if errors:
        return jsonify({"error": " ".join(errors), "errors": errors}), 400

    allowed = (
        "employee_id",
        "full_name",
        "email",
        "contact_number",
        "pod_id",
        "is_pod_lead",
        "is_backup_pool",
        "assigned_brands",
        "assigned_processes",
        "weekly_off_preferences",
        "availability_status",
        "joining_date",
        "shift_preference",
        "max_concurrent_brands",
        "unavailable_dates",
        "notes",
    )
    updates = {k: data[k] for k in allowed if k in data}
    if "assigned_brands" in updates:
        updates["assigned_brands"] = [str(b) for b in updates["assigned_brands"]]
    if "assigned_processes" in updates:
        updates["assigned_processes"] = [str(p) for p in updates["assigned_processes"]]
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()

    db.employees.update_one({"_id": oid}, {"$set": updates})
    updated = db.employees.find_one({"_id": oid})

    if updated.get("is_pod_lead") and updated.get("pod_id"):
        pod_oid = to_object_id(updated["pod_id"])
        if pod_oid:
            db.pods.update_one({"_id": pod_oid}, {"$set": {"lead_employee_id": str(oid)}})

    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "UPDATE_EMPLOYEE", "employee", emp_id, f"Updated employee {updated['full_name']} ({updated['employee_id']})")
    return jsonify(serialize_doc(updated))


@employees_bp.route("/api/employees/<emp_id>", methods=["DELETE"])
def delete_employee(emp_id):
    db = get_db()
    oid = to_object_id(emp_id)
    existing = db.employees.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Employee not found"}), 404

    db.employees.delete_one({"_id": oid})
    db.leaves.delete_many({"employee_id": str(oid)})
    db.roster_entries.delete_many({"employee_id": str(oid)})
    db.pods.update_many({"lead_employee_id": str(oid)}, {"$set": {"lead_employee_id": None}})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "DELETE_EMPLOYEE", "employee", emp_id, f"Deleted employee {existing['full_name']} ({existing['employee_id']})")
    return jsonify({"message": "Employee deleted"})

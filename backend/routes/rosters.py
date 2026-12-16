from datetime import datetime, timezone
from flask import Blueprint, request, jsonify, Response
from db import get_db, log_activity
from services.scheduler import (
    generate_monthly_roster,
    PublishedRosterConflictError,
    count_preserved_entries,
)
from services.validator import validate_roster
from services.suggestions import find_backup_candidates
from services.bulk_resolver import bulk_resolve_eligible_conflicts
from services.weekly_off_fixer import get_weekly_off_options, apply_weekly_off_fix
from services.exporter import export_roster_csv, export_roster_excel
from utils.serializers import serialize_doc, serialize_list, to_object_id

rosters_bp = Blueprint("rosters", __name__)


@rosters_bp.route("/api/rosters", methods=["GET"])
def list_rosters():
    db = get_db()
    rosters = list(db.rosters.find({}).sort([("year", -1), ("month", -1)]))
    return jsonify(serialize_list(rosters))


@rosters_bp.route("/api/rosters/generate", methods=["POST"])
def generate_roster():
    db = get_db()
    data = request.get_json(silent=True) or {}
    try:
        month = int(data.get("month"))
        year = int(data.get("year"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid integer month and year are required."}), 400

    auto_backups = bool(data.get("auto_assign_backups", False))
    confirm_overwrite = bool(data.get("confirm_overwrite", False))
    preserve_manual_edits = bool(data.get("preserve_manual_edits", True))
    try:
        result = generate_monthly_roster(
            db,
            month,
            year,
            auto_assign_backups=auto_backups,
            confirm_overwrite=confirm_overwrite,
            preserve_manual_edits=preserve_manual_edits,
        )
        return jsonify(result), 201
    except PublishedRosterConflictError as exc:
        return jsonify(
            {
                "error": str(exc),
                "requires_confirmation": True,
                "roster_status": "Published",
                "preserved_edits_count": exc.preserved_edits_count,
            }
        ), 409
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@rosters_bp.route("/api/rosters/<int:month>/<int:year>", methods=["GET"])
def get_roster_by_month(month, year):
    db = get_db()
    roster = db.rosters.find_one({"month": month, "year": year})
    if not roster:
        return jsonify({"error": f"No roster generated for {year}-{month:02d} yet."}), 404

    roster_id = str(roster["_id"])
    entries = serialize_list(list(db.roster_entries.find({"roster_id": roster_id}).sort("date", 1)))
    conflicts = serialize_list(
        list(db.conflicts.find({"roster_id": roster_id}).sort([("severity", 1), ("date", 1)]))
    )
    employees = serialize_list(list(db.employees.find({}).sort("employee_id", 1)))
    brands = serialize_list(list(db.brands.find({"is_active": {"$ne": False}}).sort("name", 1)))
    processes = serialize_list(list(db.processes.find({}).sort("code", 1)))
    pods = serialize_list(list(db.pods.find({}).sort("name", 1)))
    holidays = serialize_list(list(db.holidays.find({}).sort("date", 1)))
    rules = serialize_list(list(db.operating_rules.find({})))

    roster_doc = serialize_doc(roster)
    roster_doc["preserved_edits_count"] = count_preserved_entries(db, roster_id)

    return jsonify(
        {
            "roster": roster_doc,
            "entries": entries,
            "conflicts": conflicts,
            "employees": employees,
            "brands": brands,
            "processes": processes,
            "pods": pods,
            "holidays": holidays,
            "rules": rules,
        }
    )


@rosters_bp.route("/api/rosters/<roster_id>/validate", methods=["POST"])
def trigger_validation(roster_id):
    db = get_db()
    try:
        result = validate_roster(db, roster_id)
        log_activity(
            db,
            "VALIDATE_ROSTER",
            "roster",
            roster_id,
            f"Validated roster: {result['mandatory_conflicts']} mandatory conflicts, {result['preference_warnings']} warnings",
        )
        conflicts = serialize_list(list(db.conflicts.find({"roster_id": roster_id}).sort("date", 1)))
        result["conflicts"] = conflicts
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@rosters_bp.route("/api/rosters/<roster_id>/status", methods=["POST"])
def update_roster_status(roster_id):
    db = get_db()
    oid = to_object_id(roster_id)
    roster = db.rosters.find_one({"_id": oid}) if oid else None
    if not roster:
        return jsonify({"error": "Roster not found"}), 404

    data = request.get_json(silent=True) or {}
    target_status = data.get("status")
    if target_status not in ("Draft", "Validated", "Published"):
        return jsonify({"error": "status must be Draft, Validated, or Published"}), 400

    # Re-validate before allowing Validated or Published
    if target_status in ("Validated", "Published"):
        val = validate_roster(db, roster_id)
        if val["mandatory_conflicts"] > 0:
            return jsonify(
                {
                    "error": f"Cannot mark roster as {target_status}: {val['mandatory_conflicts']} unresolved mandatory conflict(s) remain.",
                    "mandatory_conflicts": val["mandatory_conflicts"],
                    "validation": val,
                }
            ), 400

    updates = {"status": target_status}
    if target_status == "Published":
        updates["published_at"] = datetime.now(timezone.utc).isoformat()
    db.rosters.update_one({"_id": oid}, {"$set": updates})
    log_activity(db, f"ROSTER_{target_status.upper()}", "roster", roster_id, f"Roster {roster['year']}-{roster['month']:02d} marked as {target_status}")
    return jsonify(serialize_doc(db.rosters.find_one({"_id": oid})))


@rosters_bp.route("/api/rosters/<roster_id>/entry", methods=["PUT"])
def edit_roster_entry(roster_id):
    """Manual roster edit: update status, assignments, or notes for an employee+date, then revalidate."""
    db = get_db()
    oid = to_object_id(roster_id)
    roster = db.rosters.find_one({"_id": oid}) if oid else None
    if not roster:
        return jsonify({"error": "Roster not found"}), 404

    data = request.get_json(silent=True) or {}
    emp_id = data.get("employee_id")
    date_str = data.get("date")
    if not emp_id or not date_str:
        return jsonify({"error": "employee_id and date are required."}), 400

    entry = db.roster_entries.find_one({"roster_id": roster_id, "employee_id": emp_id, "date": date_str})
    if not entry:
        return jsonify({"error": "Roster entry not found for employee and date."}), 404

    new_status = data.get("status", entry.get("status"))
    new_assignments = data.get("assignments", entry.get("assignments", []))
    if new_status != "Working" and "assignments" not in data:
        new_assignments = []

    db.roster_entries.update_one(
        {"_id": entry["_id"]},
        {
            "$set": {
                "status": new_status,
                "assignments": new_assignments,
                "notes": data.get("notes", entry.get("notes", "")),
                "manually_edited": True,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    )

    emp = db.employees.find_one({"_id": to_object_id(emp_id)})
    emp_name = emp["full_name"] if emp else emp_id
    log_activity(db, "MANUAL_EDIT_ROSTER", "roster_entry", entry["_id"], f"Edited {emp_name} on {date_str} -> {new_status}")

    validation = validate_roster(db, roster_id)
    updated_entry = db.roster_entries.find_one({"_id": entry["_id"]})
    conflicts = serialize_list(list(db.conflicts.find({"roster_id": roster_id}).sort("date", 1)))
    return jsonify(
        {
            "entry": serialize_doc(updated_entry),
            "validation": validation,
            "conflicts": conflicts,
        }
    )


@rosters_bp.route("/api/rosters/<roster_id>/backups", methods=["GET"])
def get_backup_suggestions(roster_id):
    db = get_db()
    date_str = request.args.get("date", "")
    brand_id = request.args.get("brand_id", "")
    process_id = request.args.get("process_id", "")
    if not date_str or not brand_id or not process_id:
        return jsonify({"error": "date, brand_id, and process_id are required."}), 400
    candidates = find_backup_candidates(db, roster_id, date_str, brand_id, process_id, limit=8)
    return jsonify(candidates)


@rosters_bp.route("/api/rosters/<roster_id>/reassign", methods=["POST"])
def reassign_backup(roster_id):
    """Assign a backup employee to cover a brand+process on a specific date, then revalidate."""
    db = get_db()
    oid = to_object_id(roster_id)
    roster = db.rosters.find_one({"_id": oid}) if oid else None
    if not roster:
        return jsonify({"error": "Roster not found"}), 404

    data = request.get_json(silent=True) or {}
    emp_id = data.get("employee_id")
    date_str = data.get("date")
    brand_id = data.get("brand_id")
    process_ids = data.get("process_ids") or ([data["process_id"]] if data.get("process_id") else [])

    if not emp_id or not date_str or not brand_id or not process_ids:
        return jsonify({"error": "employee_id, date, brand_id, and process_id(s) are required."}), 400

    entry = db.roster_entries.find_one({"roster_id": roster_id, "employee_id": emp_id, "date": date_str})
    if not entry:
        return jsonify({"error": "Roster entry not found for selected backup employee."}), 404

    existing_assigns = entry.get("assignments", [])
    existing_pairs = {(str(a.get("brand_id")), str(a.get("process_id"))) for a in existing_assigns}
    for pid in process_ids:
        if (str(brand_id), str(pid)) not in existing_pairs:
            existing_assigns.append(
                {
                    "brand_id": str(brand_id),
                    "process_id": str(pid),
                    "shift": data.get("shift", "General"),
                    "is_backup": True,
                }
            )

    brand = db.brands.find_one({"_id": to_object_id(brand_id)})
    emp = db.employees.find_one({"_id": to_object_id(emp_id)})
    b_name = brand["name"] if brand else brand_id
    e_name = emp["full_name"] if emp else emp_id

    db.roster_entries.update_one(
        {"_id": entry["_id"]},
        {
            "$set": {
                "status": "Working",
                "assignments": existing_assigns,
                "manually_edited": True,
                "notes": f"Backup coverage assigned for {b_name}",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    )

    log_activity(db, "REASSIGN_BACKUP", "roster_entry", entry["_id"], f"Reassigned {e_name} as backup for {b_name} on {date_str}")
    validation = validate_roster(db, roster_id)
    conflicts = serialize_list(list(db.conflicts.find({"roster_id": roster_id}).sort("date", 1)))
    return jsonify({"validation": validation, "conflicts": conflicts})


@rosters_bp.route("/api/rosters/<roster_id>/bulk-resolve", methods=["POST"])
def bulk_resolve_conflicts(roster_id):
    """Scan unresolved mandatory conflicts and auto-assign strictly eligible backups."""
    db = get_db()
    try:
        result = bulk_resolve_eligible_conflicts(db, roster_id)
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@rosters_bp.route("/api/rosters/<roster_id>/weekly-off-options", methods=["GET"])
def weekly_off_options(roster_id):
    """Return candidate weekly-off days and coverage impact for an employee's rule violation."""
    db = get_db()
    employee_id = request.args.get("employee_id", "")
    date_str = request.args.get("date", "")
    if not employee_id or not date_str:
        return jsonify({"error": "employee_id and date are required."}), 400
    try:
        result = get_weekly_off_options(db, roster_id, employee_id, date_str)
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@rosters_bp.route("/api/rosters/<roster_id>/fix-weekly-off", methods=["POST"])
def fix_weekly_off(roster_id):
    """Assign a manual weekly off on the selected date, optionally assign replacement backups, and revalidate."""
    db = get_db()
    data = request.get_json(silent=True) or {}
    employee_id = data.get("employee_id")
    target_date = data.get("target_date")
    backup_assignments = data.get("backup_assignments", [])
    if not employee_id or not target_date:
        return jsonify({"error": "employee_id and target_date are required."}), 400
    try:
        result = apply_weekly_off_fix(db, roster_id, employee_id, target_date, backup_assignments)
        return jsonify(result)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@rosters_bp.route("/api/rosters/<roster_id>/export", methods=["GET"])
def export_roster(roster_id):
    db = get_db()
    fmt = request.args.get("format", "csv").lower()
    try:
        if fmt == "xlsx":
            content, filename = export_roster_excel(db, roster_id)
            return Response(
                content,
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": f"attachment; filename={filename}"},
            )
        content, filename = export_roster_csv(db, roster_id)
        return Response(
            content,
            mimetype="text/csv",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 404


@rosters_bp.route("/api/rosters/demo-urbancart-leave", methods=["POST"])
def demo_urbancart_leave():
    """
    Real DB-backed demonstration for Section 12:
    Marks UrbanCart's dedicated employee on Approved Leave on a working day,
    updates the roster entry, runs conflict detection, and returns affected processes,
    coverage gaps, and suggested backups.
    """
    db = get_db()
    data = request.get_json(silent=True) or {}
    month = int(data.get("month", 12))
    year = int(data.get("year", 2026))
    target_date = data.get("date", f"{year}-{month:02d}-16")

    roster = db.rosters.find_one({"month": month, "year": year})
    if not roster:
        generate_monthly_roster(db, month, year, auto_assign_backups=False)
        roster = db.rosters.find_one({"month": month, "year": year})
    roster_id = str(roster["_id"])

    urbancart = db.brands.find_one({"name": "UrbanCart"})
    if not urbancart:
        return jsonify({"error": "UrbanCart brand not found"}), 404
    uc_id = str(urbancart["_id"])

    emp = db.employees.find_one({"assigned_brands": uc_id})
    if not emp:
        return jsonify({"error": "Dedicated UrbanCart employee not found"}), 404
    emp_id = str(emp["_id"])

    now_iso = datetime.now(timezone.utc).isoformat()
    # Upsert an Approved Leave on target_date for UrbanCart's dedicated employee
    db.leaves.update_one(
        {"employee_id": emp_id, "start_date": target_date, "end_date": target_date},
        {
            "$set": {
                "employee_id": emp_id,
                "leave_type": "Emergency Leave",
                "start_date": target_date,
                "end_date": target_date,
                "reason": "Demo scenario: UrbanCart dedicated resource unavailable",
                "status": "Approved",
                "updated_at": now_iso,
            },
            "$setOnInsert": {"created_at": now_iso},
        },
        upsert=True,
    )

    db.roster_entries.update_one(
        {"roster_id": roster_id, "employee_id": emp_id, "date": target_date},
        {
            "$set": {
                "status": "Leave",
                "assignments": [],
                "notes": "Approved Emergency Leave (Post-generation change)",
                "updated_at": now_iso,
            }
        },
    )

    log_activity(
        db,
        "DEMO_UNAVAILABILITY",
        "leave",
        emp_id,
        f"Marked {emp['full_name']} (UrbanCart dedicated resource) unavailable on {target_date}",
    )

    validation = validate_roster(db, roster_id)
    uc_conflicts = serialize_list(
        list(
            db.conflicts.find(
                {"roster_id": roster_id, "brand_id": uc_id, "date": target_date}
            )
        )
    )

    return jsonify(
        {
            "message": f"UrbanCart dedicated employee {emp['full_name']} marked on Approved Leave on {target_date}.",
            "date": target_date,
            "employee": serialize_doc(emp),
            "affected_conflicts": uc_conflicts,
            "validation": validation,
        }
    )

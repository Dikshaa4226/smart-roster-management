from datetime import date, datetime, timezone
from db import log_activity
from services.rules_helper import get_effective_rule, is_operating_day
from services.suggestions import find_strict_eligible_backups
from services.validator import validate_roster
from utils.serializers import serialize_doc, serialize_list, to_object_id


def get_weekly_off_options(db, roster_id, employee_id, conflict_date_str):
    """
    Analyze an employee's consecutive working streak around conflict_date_str,
    evaluate each candidate Working day in that streak as a Weekly Off replacement,
    check brand/process coverage impact, and suggest eligible replacement backups.
    """
    roster_oid = to_object_id(roster_id)
    roster = db.rosters.find_one({"_id": roster_oid}) if roster_oid else None
    if not roster:
        raise ValueError("Roster not found")

    emp_oid = to_object_id(employee_id)
    emp = db.employees.find_one({"_id": emp_oid}) if emp_oid else None
    if not emp:
        raise ValueError("Employee not found")

    emp_entries = list(
        db.roster_entries.find({"roster_id": str(roster_id), "employee_id": str(employee_id)}).sort("date", 1)
    )
    if not emp_entries:
        raise ValueError("No roster entries found for employee")

    idx_map = {e["date"]: idx for idx, e in enumerate(emp_entries)}
    if conflict_date_str not in idx_map:
        raise ValueError("Conflict date not found in employee roster")

    c_idx = idx_map[conflict_date_str]

    # Walk backwards & forwards across consecutive Working days to capture the full streak
    start_idx = c_idx
    while start_idx > 0 and emp_entries[start_idx - 1].get("status") == "Working":
        start_idx -= 1
    end_idx = c_idx
    while end_idx + 1 < len(emp_entries) and emp_entries[end_idx + 1].get("status") == "Working":
        end_idx += 1

    streak_entries = emp_entries[start_idx : end_idx + 1]
    streak_dates = [e["date"] for e in streak_entries]

    brands_map = {str(b["_id"]): b for b in db.brands.find({})}
    processes_map = {str(p["_id"]): p for p in db.processes.find({})}
    rules_map = {str(r["brand_id"]): r for r in db.operating_rules.find({})}
    holiday_dates = {h["date"] for h in db.holidays.find({})}
    preferred_offs = set(emp.get("weekly_off_preferences", [6]))

    options = []
    for pos, entry in enumerate(streak_entries):
        dt_str = entry["date"]
        d_obj = date.fromisoformat(dt_str)

        # Simulate setting this entry to Weekly Off and compute max remaining streak
        max_run = 0
        cur_run = 0
        run_at_conflict = 0
        for j, s_entry in enumerate(streak_entries):
            if j == pos:
                cur_run = 0
            else:
                cur_run += 1
                max_run = max(max_run, cur_run)
            if s_entry["date"] == conflict_date_str:
                run_at_conflict = cur_run

        fixes_conflict_date = run_at_conflict <= 6
        fixes_entire_streak = max_run <= 6

        # Count other staff covering each assigned (brand, process) on dt_str
        day_entries = list(
            db.roster_entries.find({"roster_id": str(roster_id), "date": dt_str, "status": "Working"})
        )
        other_staff_counts = {}
        for de in day_entries:
            if str(de["employee_id"]) == str(employee_id):
                continue
            for a in de.get("assignments", []):
                key = (str(a.get("brand_id")), str(a.get("process_id")))
                other_staff_counts[key] = other_staff_counts.get(key, 0) + 1

        coverage_impacts = []
        seen_bp = set()
        for a in entry.get("assignments", []):
            b_id = str(a.get("brand_id", ""))
            p_id = str(a.get("process_id", ""))
            if not b_id or not p_id or (b_id, p_id) in seen_bp:
                continue
            seen_bp.add((b_id, p_id))
            b_obj = brands_map.get(b_id)
            p_obj = processes_map.get(p_id)
            if not b_obj or not p_obj:
                continue
            eff = get_effective_rule(b_obj, p_id, rules_map)
            is_op, _ = is_operating_day(eff, d_obj, holiday_dates)
            if not is_op:
                continue

            min_cov = int(eff.get("min_coverage", 1))
            other_count = other_staff_counts.get((b_id, p_id), 0)
            needs_backup = other_count < min_cov
            backups = []
            diag = ""
            if needs_backup:
                raw_backups, diag = find_strict_eligible_backups(
                    db, roster_id, dt_str, b_id, p_id, limit=5
                )
                backups = [b for b in raw_backups if b["employee_id"] != str(employee_id)]

            coverage_impacts.append(
                {
                    "brand_id": b_id,
                    "brand_name": b_obj["name"],
                    "process_id": p_id,
                    "process_code": p_obj["code"],
                    "process_name": p_obj["name"],
                    "min_coverage": min_cov,
                    "after_off_staff": other_count,
                    "needs_backup": needs_backup,
                    "available_backups": backups,
                    "diagnostic": diag,
                }
            )

        gaps_count = sum(1 for imp in coverage_impacts if imp["needs_backup"])
        resolvable_gaps = sum(
            1 for imp in coverage_impacts if imp["needs_backup"] and len(imp["available_backups"]) > 0
        )
        unfillable_gaps = gaps_count - resolvable_gaps

        if fixes_entire_streak and gaps_count == 0:
            rec = "Best choice: Clears full streak with zero coverage gaps."
        elif fixes_entire_streak and unfillable_gaps == 0:
            rec = f"Good choice: Clears full streak; {gaps_count} process slot(s) can be covered by eligible backups."
        elif fixes_conflict_date and unfillable_gaps == 0:
            rec = f"Clears conflict on {conflict_date_str} (remaining max streak: {max_run} days)."
        elif not fixes_conflict_date:
            rec = f"Does not resolve {conflict_date_str} (>6 consecutive days would remain)."
        else:
            rec = f"Creates {unfillable_gaps} gap(s) with no strict eligible backup."

        options.append(
            {
                "date": dt_str,
                "day_name": d_obj.strftime("%A"),
                "is_preferred_off": d_obj.weekday() in preferred_offs,
                "fixes_conflict_date": fixes_conflict_date,
                "fixes_entire_streak": fixes_entire_streak,
                "max_remaining_streak": max_run,
                "gaps_count": gaps_count,
                "unfillable_gaps": unfillable_gaps,
                "coverage_impacts": coverage_impacts,
                "recommendation": rec,
            }
        )

    # Sort best choices first: fixes entire streak -> fixes conflict date -> zero unfillable gaps -> fewest gaps -> preferred off
    options.sort(
        key=lambda o: (
            not o["fixes_entire_streak"],
            not o["fixes_conflict_date"],
            o["unfillable_gaps"],
            o["gaps_count"],
            not o["is_preferred_off"],
            o["date"],
        )
    )

    return {
        "employee": serialize_doc(emp),
        "conflict_date": conflict_date_str,
        "streak_length": len(streak_dates),
        "streak_dates": streak_dates,
        "options": options,
    }


def apply_weekly_off_fix(db, roster_id, employee_id, target_date_str, backup_assignments=None):
    """
    Set target_date_str to Weekly Off for employee_id, optionally assign selected
    replacement backups for any impacted (brand_id, process_id) slots, and revalidate.
    """
    roster_oid = to_object_id(roster_id)
    roster = db.rosters.find_one({"_id": roster_oid}) if roster_oid else None
    if not roster:
        raise ValueError("Roster not found")

    entry = db.roster_entries.find_one(
        {"roster_id": str(roster_id), "employee_id": str(employee_id), "date": target_date_str}
    )
    if not entry:
        raise ValueError("Roster entry not found for employee on selected date")

    emp = db.employees.find_one({"_id": to_object_id(employee_id)})
    emp_name = emp["full_name"] if emp else employee_id
    now_iso = datetime.now(timezone.utc).isoformat()

    db.roster_entries.update_one(
        {"_id": entry["_id"]},
        {
            "$set": {
                "status": "Weekly Off",
                "assignments": [],
                "manually_edited": True,
                "notes": "Manual weekly-off correction",
                "updated_at": now_iso,
            }
        },
    )

    assigned_backups = []
    for item in backup_assignments or []:
        b_emp_id = str(item.get("backup_employee_id") or "")
        b_id = str(item.get("brand_id") or "")
        p_id = str(item.get("process_id") or "")
        if not b_emp_id or not b_id or not p_id or b_emp_id == str(employee_id):
            continue

        b_entry = db.roster_entries.find_one(
            {"roster_id": str(roster_id), "employee_id": b_emp_id, "date": target_date_str}
        )
        if not b_entry or b_entry.get("status") != "Working":
            continue

        existing = list(b_entry.get("assignments", []))
        if not any(str(a.get("brand_id")) == b_id and str(a.get("process_id")) == p_id for a in existing):
            existing.append(
                {
                    "brand_id": b_id,
                    "process_id": p_id,
                    "shift": existing[0].get("shift", "General") if existing else "General",
                    "is_backup": True,
                }
            )
            db.roster_entries.update_one(
                {"_id": b_entry["_id"]},
                {
                    "$set": {
                        "assignments": existing,
                        "manually_edited": True,
                        "notes": f"Replacement backup for {emp_name} weekly-off adjustment",
                        "updated_at": now_iso,
                    }
                },
            )
            b_emp = db.employees.find_one({"_id": to_object_id(b_emp_id)})
            assigned_backups.append(b_emp["full_name"] if b_emp else b_emp_id)

    log_activity(
        db,
        "FIX_WEEKLY_OFF",
        "roster_entry",
        entry["_id"],
        (
            f"Assigned Weekly Off to {emp_name} on {target_date_str}"
            + (f" with replacement backup(s): {', '.join(set(assigned_backups))}" if assigned_backups else "")
        ),
    )

    validation = validate_roster(db, roster_id)
    conflicts = serialize_list(
        list(db.conflicts.find({"roster_id": str(roster_id)}).sort([("severity", 1), ("date", 1)]))
    )
    return {
        "validation": validation,
        "conflicts": conflicts,
        "assigned_backups": list(set(assigned_backups)),
    }

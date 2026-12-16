from calendar import monthrange
from datetime import date, datetime, timezone
from services.rules_helper import get_effective_rule, is_operating_day
from services.suggestions import find_backup_candidates
from utils.serializers import to_object_id


def validate_roster(db, roster_id):
    """
    Validate an entire monthly roster against current employees, brands,
    processes, operating rules, holidays, and leaves.
    Replaces conflicts for roster_id and updates roster summary & status.
    """
    roster_oid = to_object_id(roster_id)
    roster = db.rosters.find_one({"_id": roster_oid}) if roster_oid else None
    if not roster:
        raise ValueError("Roster not found")

    month = int(roster["month"])
    year = int(roster["year"])
    num_days = monthrange(year, month)[1]
    all_dates = [date(year, month, d) for d in range(1, num_days + 1)]
    date_strs = [d.isoformat() for d in all_dates]

    employees = list(db.employees.find({}))
    employees_map = {str(e["_id"]): e for e in employees}
    brands = list(db.brands.find({"is_active": {"$ne": False}}))
    brands_map = {str(b["_id"]): b for b in brands}
    processes_map = {str(p["_id"]): p for p in db.processes.find({})}
    pods_map = {str(p["_id"]): p for p in db.pods.find({})}
    rules_map = {str(r["brand_id"]): r for r in db.operating_rules.find({})}
    holidays_map = {h["date"]: h for h in db.holidays.find({})}
    holiday_dates = set(holidays_map.keys())

    approved_leaves_by_emp = {}
    pending_leaves_by_emp = {}
    for lv in db.leaves.find({}):
        emp_id = str(lv["employee_id"])
        if lv.get("status") == "Approved":
            approved_leaves_by_emp.setdefault(emp_id, []).append(lv)
        elif lv.get("status") == "Pending":
            pending_leaves_by_emp.setdefault(emp_id, []).append(lv)

    entries = list(db.roster_entries.find({"roster_id": str(roster_id)}))
    entries_by_emp_date = {}
    duplicate_emp_date = set()
    for entry in entries:
        key = (str(entry["employee_id"]), entry["date"])
        if key in entries_by_emp_date:
            duplicate_emp_date.add(key)
        entries_by_emp_date[key] = entry

    preloaded_ctx = {
        "employees": employees,
        "brands_map": brands_map,
        "pods_map": pods_map,
        "entries_by_emp_date": entries_by_emp_date,
        "approved_leaves_by_emp": approved_leaves_by_emp,
        "rules_map": rules_map,
        "holiday_dates": holiday_dates,
    }

    conflicts = []

    def add_conflict(
        date_str,
        severity,
        conflict_type,
        description,
        suggested_resolution,
        employee=None,
        brand=None,
        process=None,
        backups=None,
    ):
        conflicts.append(
            {
                "roster_id": str(roster_id),
                "month": month,
                "year": year,
                "date": date_str,
                "severity": severity,  # "mandatory" | "warning"
                "conflict_type": conflict_type,
                "employee_id": str(employee["_id"]) if employee else None,
                "employee_name": employee.get("full_name") if employee else "Unassigned",
                "brand_id": str(brand["_id"]) if brand else None,
                "brand_name": brand.get("name") if brand else None,
                "process_id": str(process["_id"]) if process else None,
                "process_name": process.get("name") if process else None,
                "description": description,
                "suggested_resolution": suggested_resolution,
                "suggested_backups": backups or [],
                "resolved": False,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    # Track duplicate entries
    for emp_id, dt_str in duplicate_emp_date:
        emp = employees_map.get(emp_id)
        add_conflict(
            dt_str,
            "mandatory",
            "OVERLAPPING_RESPONSIBILITIES",
            f"Duplicate roster entries found for {emp.get('full_name') if emp else emp_id} on {dt_str}.",
            "Remove duplicate roster entry or regenerate roster.",
            employee=emp,
        )

    # 1. Per-employee entry validation (leaves, comp-offs, weekly offs, holidays, overlaps, preferences)
    for emp in employees:
        emp_id = str(emp["_id"])
        consecutive_work = 0
        preferred_offs = set(emp.get("weekly_off_preferences", [6]))

        for d_obj in all_dates:
            dt_str = d_obj.isoformat()
            entry = entries_by_emp_date.get((emp_id, dt_str))
            if not entry:
                consecutive_work = 0
                continue

            status = entry.get("status", "Unassigned")
            assignments = entry.get("assignments", [])

            if status == "Working":
                consecutive_work += 1
            else:
                consecutive_work = 0

            # Consecutive working days > 6 without weekly off
            if consecutive_work > 6:
                add_conflict(
                    dt_str,
                    "mandatory",
                    "RULE_VIOLATION",
                    f"{emp['full_name']} is scheduled for {consecutive_work} consecutive working days without a weekly off.",
                    "Assign a Weekly Off day within the 7-day cycle and arrange backup coverage if needed.",
                    employee=emp,
                )

            # Check approved leave / comp-off vs Working
            for lv in approved_leaves_by_emp.get(emp_id, []):
                if lv["start_date"] <= dt_str <= lv["end_date"]:
                    if status == "Working":
                        is_comp = lv.get("leave_type") == "Comp-Off"
                        add_conflict(
                            dt_str,
                            "mandatory",
                            "ASSIGNED_ON_COMP_OFF" if is_comp else "ASSIGNED_ON_APPROVED_LEAVE",
                            f"{emp['full_name']} is scheduled Working on {dt_str} during an approved {lv.get('leave_type', 'Leave')}.",
                            "Update employee status to Leave/Comp-Off and reassign brand processes to a backup employee.",
                            employee=emp,
                        )

            # Check pending leave warning
            for lv in pending_leaves_by_emp.get(emp_id, []):
                if lv["start_date"] <= dt_str <= lv["end_date"] and status == "Working":
                    add_conflict(
                        dt_str,
                        "warning",
                        "PREFERENCE_MISMATCH",
                        f"{emp['full_name']} has a pending {lv.get('leave_type', 'Leave')} request on {dt_str}.",
                        "Review pending leave request and plan backup coverage if approved.",
                        employee=emp,
                    )

            # Availability conflict (Inactive or explicit unavailable_dates)
            if status == "Working" and (
                emp.get("availability_status") == "Inactive"
                or dt_str in emp.get("unavailable_dates", [])
            ):
                add_conflict(
                    dt_str,
                    "mandatory",
                    "AVAILABILITY_CONFLICT",
                    f"{emp['full_name']} is marked unavailable ({emp.get('availability_status')}) on {dt_str} but scheduled Working.",
                    "Mark employee unavailable on this date and assign a backup.",
                    employee=emp,
                )

            # Assigned on Weekly Off
            if status == "Weekly Off" and len(assignments) > 0:
                add_conflict(
                    dt_str,
                    "mandatory",
                    "ASSIGNED_ON_WEEKLY_OFF",
                    f"{emp['full_name']} is marked Weekly Off on {dt_str} but still has {len(assignments)} active process assignment(s).",
                    "Clear process assignments on Weekly Off or swap the employee's off day.",
                    employee=emp,
                )

            # Working on preferred weekly off (Preference Warning)
            if status == "Working" and d_obj.weekday() in preferred_offs:
                add_conflict(
                    dt_str,
                    "warning",
                    "PREFERENCE_MISMATCH",
                    f"{emp['full_name']} is working on their preferred weekly off day ({d_obj.strftime('%A')}, {dt_str}).",
                    "Optional: Swap weekly off if another employee can maintain coverage.",
                    employee=emp,
                )

            # Overlapping responsibilities & rule checks for active Working assignments
            if status == "Working" and assignments:
                seen_pairs = set()
                distinct_brands = set()
                shifts_by_brand = {}
                for a in assignments:
                    b_id = str(a.get("brand_id", ""))
                    p_id = str(a.get("process_id", ""))
                    shift = a.get("shift", "General")
                    if not b_id or not p_id:
                        continue
                    pair = (b_id, p_id, shift)
                    if pair in seen_pairs:
                        b_obj = brands_map.get(b_id)
                        p_obj = processes_map.get(p_id)
                        add_conflict(
                            dt_str,
                            "mandatory",
                            "OVERLAPPING_RESPONSIBILITIES",
                            f"{emp['full_name']} has duplicate shift assignment for {b_obj.get('name') if b_obj else b_id} - {p_obj.get('name') if p_obj else p_id}.",
                            "Remove duplicate assignment entry.",
                            employee=emp,
                            brand=b_obj,
                            process=p_obj,
                        )
                    seen_pairs.add(pair)
                    distinct_brands.add(b_id)
                    shifts_by_brand.setdefault(shift, set()).add(b_id)

                    # Check brand+process operating rules & holiday observance
                    b_obj = brands_map.get(b_id)
                    p_obj = processes_map.get(p_id)
                    if b_obj:
                        eff = get_effective_rule(b_obj, p_id, rules_map)
                        is_op, is_hol = is_operating_day(eff, d_obj, holiday_dates)
                        if not is_op:
                            if is_hol and eff.get("observe_public_holidays", True):
                                hol_name = holidays_map.get(dt_str, {}).get("name", "Public Holiday")
                                add_conflict(
                                    dt_str,
                                    "mandatory",
                                    "ASSIGNED_ON_PUBLIC_HOLIDAY",
                                    f"{emp['full_name']} is assigned to {b_obj['name']} ({p_obj['code'] if p_obj else p_id}) on {hol_name} ({dt_str}), which observes public holidays.",
                                    "Remove assignment on public holiday or update brand working rule if holiday ops are required.",
                                    employee=emp,
                                    brand=b_obj,
                                    process=p_obj,
                                )
                            else:
                                add_conflict(
                                    dt_str,
                                    "mandatory",
                                    "RULE_VIOLATION",
                                    f"{emp['full_name']} is assigned to {b_obj['name']} ({p_obj['code'] if p_obj else p_id}) on non-operating day {d_obj.strftime('%A')} ({dt_str}).",
                                    "Remove assignment on non-operating day or update brand operating rule.",
                                    employee=emp,
                                    brand=b_obj,
                                    process=p_obj,
                                )

                max_brands = int(emp.get("max_concurrent_brands", 3))
                if len(distinct_brands) > max_brands:
                    add_conflict(
                        dt_str,
                        "mandatory",
                        "OVERLAPPING_RESPONSIBILITIES",
                        f"{emp['full_name']} is assigned to {len(distinct_brands)} simultaneous brands on {dt_str} (max allowed: {max_brands}).",
                        "Reassign one or more brands to a backup specialist.",
                        employee=emp,
                    )

                if len(shifts_by_brand) > 1:
                    add_conflict(
                        dt_str,
                        "mandatory",
                        "OVERLAPPING_RESPONSIBILITIES",
                        f"{emp['full_name']} has conflicting multiple shifts ({', '.join(shifts_by_brand.keys())}) on {dt_str}.",
                        "Consolidate assignments into a single shift.",
                        employee=emp,
                    )

    # 2. Brand + Process daily coverage verification
    total_required_slots = 0
    covered_slots = 0

    # Build map of who is working each (date, brand_id, process_id)
    staff_map = {}
    for (emp_id, dt_str), entry in entries_by_emp_date.items():
        if entry.get("status") != "Working":
            continue
        emp = employees_map.get(emp_id)
        if not emp or emp.get("availability_status") == "Inactive":
            continue
        # If employee has approved leave on dt_str, do not count them as valid coverage!
        on_approved_leave = any(
            lv["start_date"] <= dt_str <= lv["end_date"]
            for lv in approved_leaves_by_emp.get(emp_id, [])
        )
        if on_approved_leave:
            continue
        for a in entry.get("assignments", []):
            key = (dt_str, str(a.get("brand_id")), str(a.get("process_id")))
            staff_map.setdefault(key, set()).add(emp_id)

    for d_obj in all_dates:
        dt_str = d_obj.isoformat()
        for brand in brands:
            b_id = str(brand["_id"])
            for bp in brand.get("processes", []):
                p_id = str(bp.get("process_id"))
                p_obj = processes_map.get(p_id)
                if not p_obj:
                    continue
                eff = get_effective_rule(brand, p_id, rules_map)
                is_op, _ = is_operating_day(eff, d_obj, holiday_dates)
                if not is_op:
                    continue

                min_cov = int(eff.get("min_coverage", 1))
                total_required_slots += min_cov
                assigned_emps = staff_map.get((dt_str, b_id, p_id), set())
                actual_cov = len(assigned_emps)
                covered_slots += min(actual_cov, min_cov)

                if actual_cov < min_cov:
                    # Check if gap was caused by an assigned employee going on leave / unavailable
                    dedicated_on_leave = []
                    for emp in employees:
                        emp_id = str(emp["_id"])
                        if b_id in [str(x) for x in emp.get("assigned_brands", [])] and p_id in [
                            str(x) for x in emp.get("assigned_processes", [])
                        ]:
                            entry = entries_by_emp_date.get((emp_id, dt_str))
                            if entry and entry.get("status") in ("Leave", "Comp-Off"):
                                dedicated_on_leave.append(emp["full_name"])
                            elif any(
                                lv["start_date"] <= dt_str <= lv["end_date"]
                                for lv in approved_leaves_by_emp.get(emp_id, [])
                            ):
                                dedicated_on_leave.append(emp["full_name"])

                    backups = find_backup_candidates(
                        db,
                        roster_id,
                        dt_str,
                        b_id,
                        p_id,
                        limit=5,
                        preloaded=preloaded_ctx,
                    )
                    top_names = ", ".join(b["employee_name"] for b in backups[:3])
                    suggestion_text = (
                        f"Reassign available backup: {top_names}."
                        if top_names
                        else "No idle backup in same criteria; consider cross-pod reassignment or weekly-off swap."
                    )

                    if actual_cov == 0:
                        if dedicated_on_leave:
                            ctype = "COVERAGE_GAP_POST_LEAVE"
                            desc = (
                                f"Coverage gap on {brand['name']} - {p_obj['name']} ({p_obj['code']}) on {dt_str}: "
                                f"assigned employee(s) {', '.join(dedicated_on_leave)} unavailable (Leave/Comp-Off). Required: {min_cov}, Scheduled: 0."
                            )
                        else:
                            ctype = "NO_AVAILABLE_EMPLOYEE"
                            desc = (
                                f"No employee scheduled for {brand['name']} - {p_obj['name']} ({p_obj['code']}) on {dt_str}. Required: {min_cov}, Scheduled: 0."
                            )
                    else:
                        ctype = "INSUFFICIENT_COVERAGE"
                        desc = (
                            f"Insufficient coverage for {brand['name']} - {p_obj['name']} ({p_obj['code']}) on {dt_str}. Required: {min_cov}, Scheduled: {actual_cov}."
                        )

                    add_conflict(
                        dt_str,
                        "mandatory",
                        ctype,
                        desc,
                        suggestion_text,
                        brand=brand,
                        process=p_obj,
                        backups=backups,
                    )

    # Persist conflicts
    db.conflicts.delete_many({"roster_id": str(roster_id)})
    if conflicts:
        db.conflicts.insert_many(conflicts)

    mandatory_count = sum(1 for c in conflicts if c["severity"] == "mandatory")
    warning_count = sum(1 for c in conflicts if c["severity"] == "warning")
    coverage_pct = (
        round((covered_slots / total_required_slots) * 100, 1)
        if total_required_slots > 0
        else 100.0
    )

    # Count entry statuses
    working_count = sum(1 for e in entries if e.get("status") == "Working")
    off_count = sum(1 for e in entries if e.get("status") == "Weekly Off")
    leave_count = sum(1 for e in entries if e.get("status") in ("Leave", "Comp-Off"))
    holiday_count = sum(1 for e in entries if e.get("status") == "Holiday")

    new_status = roster.get("status", "Draft")
    if mandatory_count > 0 and new_status in ("Validated", "Published"):
        new_status = "Draft"

    summary = {
        "total_days": num_days,
        "total_entries": len(entries),
        "working_count": working_count,
        "weekly_off_count": off_count,
        "leave_count": leave_count,
        "holiday_count": holiday_count,
        "required_slots": total_required_slots,
        "covered_slots": covered_slots,
        "coverage_percentage": coverage_pct,
        "mandatory_conflicts": mandatory_count,
        "preference_warnings": warning_count,
    }

    db.rosters.update_one(
        {"_id": roster_oid},
        {
            "$set": {
                "status": new_status,
                "summary": summary,
                "is_stale": False,
                "validated_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    )

    return {
        "roster_id": str(roster_id),
        "status": new_status,
        "summary": summary,
        "conflicts_count": len(conflicts),
        "mandatory_conflicts": mandatory_count,
        "preference_warnings": warning_count,
    }

from services.rules_helper import get_effective_rule, is_operating_day
from datetime import date as date_cls


def find_backup_candidates(
    db,
    roster_id,
    date_str,
    brand_id,
    process_id,
    limit=5,
    preloaded=None,
):
    """
    Find and rank available backup employees for a (brand, process, date) gap.
    Prioritizes employees who are NOT on leave/comp-off/inactive, have the matching
    process skill, belong to the same pod, and have available capacity.
    """
    if preloaded:
        employees = preloaded["employees"]
        brands_map = preloaded["brands_map"]
        pods_map = preloaded["pods_map"]
        entries_by_emp_date = preloaded["entries_by_emp_date"]
        approved_leaves_by_emp = preloaded["approved_leaves_by_emp"]
        rules_map = preloaded["rules_map"]
        holiday_dates = preloaded["holiday_dates"]
    else:
        employees = list(db.employees.find({}))
        brands_map = {str(b["_id"]): b for b in db.brands.find({})}
        pods_map = {str(p["_id"]): p for p in db.pods.find({})}
        entries = list(
            db.roster_entries.find({"roster_id": str(roster_id), "date": date_str})
        )
        entries_by_emp_date = {(str(e["employee_id"]), e["date"]): e for e in entries}
        approved_leaves_by_emp = {}
        for lv in db.leaves.find({"status": "Approved"}):
            approved_leaves_by_emp.setdefault(str(lv["employee_id"]), []).append(lv)
        rules_map = {str(r["brand_id"]): r for r in db.operating_rules.find({})}
        holiday_dates = {h["date"] for h in db.holidays.find({})}

    brand = brands_map.get(str(brand_id))
    target_pod_id = str(brand.get("pod_id")) if brand else None
    target_date = date_cls.fromisoformat(date_str)

    # Count current staffing per (brand_id, process_id) on date_str so we know who has surplus
    bp_staff_count = {}
    for (eid, dt), entry in entries_by_emp_date.items():
        if dt == date_str and entry.get("status") == "Working":
            for a in entry.get("assignments", []):
                key = (str(a.get("brand_id")), str(a.get("process_id")))
                bp_staff_count[key] = bp_staff_count.get(key, 0) + 1

    candidates = []
    for emp in employees:
        emp_id = str(emp["_id"])
        if emp.get("availability_status") == "Inactive":
            continue
        if date_str in emp.get("unavailable_dates", []):
            continue

        # Check approved leaves / comp-offs
        on_leave = False
        for lv in approved_leaves_by_emp.get(emp_id, []):
            if lv["start_date"] <= date_str <= lv["end_date"]:
                on_leave = True
                break
        if on_leave:
            continue

        entry = entries_by_emp_date.get((emp_id, date_str))
        entry_status = entry.get("status") if entry else "Unassigned"
        if entry_status in ("Leave", "Comp-Off"):
            continue

        current_assignments = entry.get("assignments", []) if entry else []
        already_assigned_same = any(
            str(a.get("brand_id")) == str(brand_id)
            and str(a.get("process_id")) == str(process_id)
            for a in current_assignments
        )
        if already_assigned_same:
            continue

        current_brands = {str(a.get("brand_id")) for a in current_assignments if a.get("brand_id")}
        max_brands = int(emp.get("max_concurrent_brands", 3))
        if len(current_brands) >= max_brands and str(brand_id) not in current_brands:
            continue

        score = 0
        reasons = []

        # Process match
        emp_processes = [str(p) for p in emp.get("assigned_processes", [])]
        if str(process_id) in emp_processes:
            score += 40
            reasons.append("Process certified")

        # Pod match
        emp_pod_id = str(emp.get("pod_id", ""))
        pod_name = pods_map.get(emp_pod_id, {}).get("name", "Unassigned")
        if target_pod_id and emp_pod_id == target_pod_id:
            score += 30
            reasons.append(f"Same pod ({pod_name})")

        # Backup pool / pod lead / low current load
        if emp.get("is_backup_pool"):
            score += 20
            reasons.append("Backup pool specialist")
        elif emp.get("is_pod_lead"):
            score += 15
            reasons.append("Pod Lead")

        # Check availability vs Weekly Off
        if entry_status == "Working":
            if len(current_brands) == 0:
                score += 20
                reasons.append("Free capacity on shift")
            elif len(current_brands) == 1:
                score += 8
                reasons.append("Light load (1 brand)")
            else:
                score -= 5
                reasons.append(f"Handling {len(current_brands)} brands")
        elif entry_status == "Holiday":
            score += 12
            reasons.append("Brand off on holiday (available if opted in)")
        elif entry_status == "Weekly Off":
            score -= 25
            reasons.append("On Weekly Off (requires swap)")
        else:
            score += 15
            reasons.append("Available")

        # Check if their primary brand has surplus coverage
        if current_brands:
            has_surplus = True
            for b_id in current_brands:
                b_obj = brands_map.get(b_id)
                if not b_obj:
                    continue
                for a in current_assignments:
                    if str(a.get("brand_id")) == b_id:
                        p_id = str(a.get("process_id"))
                        eff = get_effective_rule(b_obj, p_id, rules_map)
                        is_op, _ = is_operating_day(eff, target_date, holiday_dates)
                        if is_op and bp_staff_count.get((b_id, p_id), 0) <= eff["min_coverage"]:
                            has_surplus = False
            if has_surplus:
                score += 10
                reasons.append("Primary brand has surplus coverage")

        if score <= 0 and str(process_id) not in emp_processes:
            continue

        candidates.append(
            {
                "employee_id": emp_id,
                "emp_code": emp.get("employee_id"),
                "employee_name": emp.get("full_name"),
                "pod_name": pod_name,
                "current_status": entry_status,
                "current_brand_count": len(current_brands),
                "score": score,
                "reason": " • ".join(reasons) if reasons else "Available employee",
            }
        )

    candidates.sort(key=lambda x: (-x["score"], x["current_brand_count"], x["employee_name"]))
    return candidates[:limit]


def find_strict_eligible_backups(
    db,
    roster_id,
    date_str,
    brand_id,
    process_id,
    limit=5,
):
    """
    Strictly filter backup candidates for automated bulk resolution.
    Enforces:
      - Employee availability (not Inactive, On Leave, unavailable_dates, or approved Leave/Comp-Off)
      - Entry status must be 'Working' (never override Weekly Off or Holiday)
      - Required process certification
      - Workload capacity (< max_concurrent_brands) and no overlapping/conflicting shifts
      - Pod & brand restrictions (Pod Leads/brand specialists stay within pod; non-pool staff need surplus on primary brand)
    Returns (eligible_candidates, diagnostic_reason).
    """
    employees = list(db.employees.find({}))
    brands_map = {str(b["_id"]): b for b in db.brands.find({})}
    pods_map = {str(p["_id"]): p for p in db.pods.find({})}
    entries = list(db.roster_entries.find({"roster_id": str(roster_id), "date": date_str}))
    entries_by_emp_date = {(str(e["employee_id"]), e["date"]): e for e in entries}

    approved_leaves_by_emp = {}
    for lv in db.leaves.find({"status": "Approved"}):
        approved_leaves_by_emp.setdefault(str(lv["employee_id"]), []).append(lv)

    rules_map = {str(r["brand_id"]): r for r in db.operating_rules.find({})}
    holiday_dates = {h["date"] for h in db.holidays.find({})}

    brand = brands_map.get(str(brand_id))
    target_pod_id = str(brand.get("pod_id")) if brand else None
    target_date = date_cls.fromisoformat(date_str)

    bp_staff_count = {}
    for (_, dt), entry in entries_by_emp_date.items():
        if dt == date_str and entry.get("status") == "Working":
            for a in entry.get("assignments", []):
                key = (str(a.get("brand_id")), str(a.get("process_id")))
                bp_staff_count[key] = bp_staff_count.get(key, 0) + 1

    # Track why certified candidates were disqualified for clear reporting
    stats = {
        "certified": 0,
        "unavailable_or_leave": 0,
        "weekly_off_or_holiday": 0,
        "at_capacity": 0,
        "pod_or_brand_restricted": 0,
    }

    eligible = []
    for emp in employees:
        emp_id = str(emp["_id"])
        emp_processes = [str(p) for p in emp.get("assigned_processes", [])]
        if str(process_id) not in emp_processes:
            continue
        stats["certified"] += 1

        # 1. Availability & leave check
        if emp.get("availability_status") in ("Inactive", "On Leave"):
            stats["unavailable_or_leave"] += 1
            continue
        if date_str in emp.get("unavailable_dates", []):
            stats["unavailable_or_leave"] += 1
            continue
        on_leave = any(
            lv["start_date"] <= date_str <= lv["end_date"]
            for lv in approved_leaves_by_emp.get(emp_id, [])
        )
        if on_leave:
            stats["unavailable_or_leave"] += 1
            continue

        # 2. Must be Working on that date (never violate Weekly Off, Leave, Comp-Off, or Holiday)
        entry = entries_by_emp_date.get((emp_id, date_str))
        entry_status = entry.get("status") if entry else "Unassigned"
        if entry_status in ("Leave", "Comp-Off"):
            stats["unavailable_or_leave"] += 1
            continue
        if entry_status != "Working":
            stats["weekly_off_or_holiday"] += 1
            continue

        current_assignments = entry.get("assignments", [])
        if any(
            str(a.get("brand_id")) == str(brand_id) and str(a.get("process_id")) == str(process_id)
            for a in current_assignments
        ):
            continue

        # 3. Workload capacity & no overlapping shift check
        current_brands = {str(a.get("brand_id")) for a in current_assignments if a.get("brand_id")}
        max_brands = int(emp.get("max_concurrent_brands", 3))
        if str(brand_id) not in current_brands and len(current_brands) >= max_brands:
            stats["at_capacity"] += 1
            continue

        # Check shift compatibility (no multi-shift overlap)
        existing_shifts = {a.get("shift", "General") for a in current_assignments if a.get("shift")}
        emp_shift = emp.get("shift_preference", "General") or "General"
        if len(existing_shifts) > 1 or (existing_shifts and emp_shift not in existing_shifts and len(current_assignments) > 0):
            # Reuse existing shift on that day to avoid conflicting shift labels
            emp_shift = next(iter(existing_shifts))

        # 4. Pod & brand restrictions:
        # - Pod Leads and dedicated brand specialists stay within their own pod.
        # - Cross-Pod Backup Pool specialists can cover cross-pod (preferring same pod).
        # - Dedicated brand specialists cannot be pulled off an active brand without surplus coverage.
        emp_pod_id = str(emp.get("pod_id", ""))
        is_pool = bool(emp.get("is_backup_pool"))
        is_lead = bool(emp.get("is_pod_lead"))
        same_pod = bool(target_pod_id and emp_pod_id == target_pod_id)

        if not is_pool and not same_pod:
            stats["pod_or_brand_restricted"] += 1
            continue

        if not is_pool and not is_lead and current_brands:
            has_surplus = True
            for b_id in current_brands:
                b_obj = brands_map.get(b_id)
                if not b_obj:
                    continue
                for a in current_assignments:
                    if str(a.get("brand_id")) == b_id:
                        p_id = str(a.get("process_id"))
                        eff = get_effective_rule(b_obj, p_id, rules_map)
                        is_op, _ = is_operating_day(eff, target_date, holiday_dates)
                        if is_op and bp_staff_count.get((b_id, p_id), 0) <= eff["min_coverage"]:
                            has_surplus = False
                            break
            if not has_surplus:
                stats["pod_or_brand_restricted"] += 1
                continue

        # Score eligible candidate
        score = 40  # certified
        reasons = ["Process certified"]
        pod_name = pods_map.get(emp_pod_id, {}).get("name", "Unassigned")
        if same_pod:
            score += 30
            reasons.append(f"Same pod ({pod_name})")
        if is_pool:
            score += 20
            reasons.append("Backup pool specialist")
        elif is_lead:
            score += 15
            reasons.append("Pod Lead")
        if len(current_brands) == 0:
            score += 20
            reasons.append("Free capacity on shift")
        elif len(current_brands) == 1:
            score += 8
            reasons.append("Light load (1 brand)")
        else:
            score -= 5
            reasons.append(f"Handling {len(current_brands)} brands")

        eligible.append(
            {
                "employee_id": emp_id,
                "emp_code": emp.get("employee_id"),
                "employee_name": emp.get("full_name"),
                "pod_name": pod_name,
                "current_status": entry_status,
                "current_brand_count": len(current_brands),
                "shift": emp_shift,
                "score": score,
                "reason": " • ".join(reasons),
            }
        )

    eligible.sort(key=lambda x: (-x["score"], x["current_brand_count"], x["employee_name"]))

    if eligible:
        return eligible[:limit], ""

    parts = []
    if stats["certified"] == 0:
        parts.append("no employees hold the required process certification")
    else:
        if stats["weekly_off_or_holiday"]:
            parts.append(f"{stats['weekly_off_or_holiday']} on Weekly Off/Holiday")
        if stats["unavailable_or_leave"]:
            parts.append(f"{stats['unavailable_or_leave']} on Leave/Unavailable")
        if stats["at_capacity"]:
            parts.append(f"{stats['at_capacity']} at max brand capacity")
        if stats["pod_or_brand_restricted"]:
            parts.append(f"{stats['pod_or_brand_restricted']} restricted by pod/primary brand coverage")
    diag = (
        f"No eligible backup available on {date_str}: " + ", ".join(parts) + "."
        if parts
        else f"No eligible backup employee available on {date_str}."
    )
    return [], diag

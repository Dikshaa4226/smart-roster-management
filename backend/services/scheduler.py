from calendar import monthrange
from datetime import date, datetime, timezone
from services.rules_helper import get_effective_rule, is_operating_day
from services.suggestions import find_backup_candidates
from services.validator import validate_roster
from db import log_activity


class PublishedRosterConflictError(Exception):
    """Raised when attempting to regenerate a Published roster without confirmation."""

    def __init__(self, message, preserved_edits_count=0):
        super().__init__(message)
        self.preserved_edits_count = preserved_edits_count


def count_preserved_entries(db, roster_id):
    return db.roster_entries.count_documents(
        {
            "roster_id": str(roster_id),
            "$or": [
                {"manually_edited": True},
                {"assignments.is_backup": True},
            ],
        }
    )


def _get_emp_brand_process_pairs(emp, brands_map):
    """Return list of (brand_id, process_id) pairs this employee covers."""
    pairs = []
    seen = set()
    explicit = emp.get("assignments", [])
    if explicit:
        for item in explicit:
            b_id = str(item.get("brand_id", ""))
            p_id = str(item.get("process_id", ""))
            if b_id in brands_map and (b_id, p_id) not in seen:
                brand_proc_ids = {str(bp.get("process_id")) for bp in brands_map[b_id].get("processes", [])}
                if p_id in brand_proc_ids:
                    pairs.append((b_id, p_id))
                    seen.add((b_id, p_id))

    # Also derive from assigned_brands x assigned_processes intersected with brand.processes
    emp_procs = {str(p) for p in emp.get("assigned_processes", [])}
    for b_id_raw in emp.get("assigned_brands", []):
        b_id = str(b_id_raw)
        b_obj = brands_map.get(b_id)
        if not b_obj:
            continue
        for bp in b_obj.get("processes", []):
            p_id = str(bp.get("process_id"))
            if p_id in emp_procs and (b_id, p_id) not in seen:
                pairs.append((b_id, p_id))
                seen.add((b_id, p_id))
    return pairs


def generate_monthly_roster(
    db,
    month: int,
    year: int,
    auto_assign_backups: bool = False,
    confirm_overwrite: bool = False,
    preserve_manual_edits: bool = True,
):
    """
    Deterministic rule-based monthly roster generator.
    Respects employee availability, approved leaves, comp-offs, public holidays,
    brand/process operating calendars, minimum coverage, and weekly off preferences.
    Requires explicit confirm_overwrite=True when regenerating a Published roster,
    and preserves manually resolved assignments and weekly-off corrections by default.
    """
    if month < 1 or month > 12:
        raise ValueError("month must be between 1 and 12")
    if year < 2020 or year > 2100:
        raise ValueError("year must be between 2020 and 2100")

    num_days = monthrange(year, month)[1]
    all_dates = [date(year, month, d) for d in range(1, num_days + 1)]

    employees = list(db.employees.find({}))
    brands = list(db.brands.find({"is_active": {"$ne": False}}))
    brands_map = {str(b["_id"]): b for b in brands}
    rules_map = {str(r["brand_id"]): r for r in db.operating_rules.find({})}
    holiday_dates = {h["date"] for h in db.holidays.find({})}

    approved_leaves_by_emp = {}
    for lv in db.leaves.find({"status": "Approved"}):
        approved_leaves_by_emp.setdefault(str(lv["employee_id"]), []).append(lv)

    # Precompute employee -> (brand, process) pairs
    emp_pairs_map = {
        str(e["_id"]): _get_emp_brand_process_pairs(e, brands_map) for e in employees
    }

    # Count how many active employees are assigned to each (brand_id, process_id)
    bp_total_assigned = {}
    for emp in employees:
        if emp.get("availability_status") == "Inactive":
            continue
        for b_id, p_id in emp_pairs_map[str(emp["_id"])]:
            bp_total_assigned[(b_id, p_id)] = bp_total_assigned.get((b_id, p_id), 0) + 1

    # Check existing roster & guard Published rosters against silent overwrite
    now_iso = datetime.now(timezone.utc).isoformat()
    existing_roster = db.rosters.find_one({"month": month, "year": year})

    preserved_manual_entries = {}  # (emp_id, dt_str) -> entry (manually_edited == True)
    preserved_backup_assigns = {}  # (emp_id, dt_str) -> list of is_backup assignments

    if existing_roster:
        roster_id = str(existing_roster["_id"])
        preserved_count_total = count_preserved_entries(db, roster_id)
        if existing_roster.get("status") == "Published" and not confirm_overwrite:
            raise PublishedRosterConflictError(
                f"A published roster already exists for {year}-{month:02d}. "
                "Confirm overwrite to regenerate.",
                preserved_edits_count=preserved_count_total,
            )

        if preserve_manual_edits:
            for prev in db.roster_entries.find({"roster_id": roster_id}):
                key = (str(prev["employee_id"]), prev["date"])
                if prev.get("manually_edited"):
                    preserved_manual_entries[key] = prev
                else:
                    backups = [a for a in prev.get("assignments", []) if a.get("is_backup")]
                    if backups:
                        preserved_backup_assigns[key] = backups

        db.rosters.update_one(
            {"_id": existing_roster["_id"]},
            {
                "$set": {
                    "status": "Draft",
                    "generated_at": now_iso,
                    "published_at": None,
                    "is_stale": False,
                }
            },
        )
        db.roster_entries.delete_many({"roster_id": roster_id})
    else:
        res = db.rosters.insert_one(
            {
                "month": month,
                "year": year,
                "status": "Draft",
                "generated_at": now_iso,
                "validated_at": None,
                "published_at": None,
                "is_stale": False,
                "summary": {},
            }
        )
        roster_id = str(res.inserted_id)

    # Track per-(emp_id, date_str) fixed unavailability (Leave / Comp-Off / Inactive)
    fixed_status = {}  # (emp_id, date_str) -> status
    for emp in employees:
        emp_id = str(emp["_id"])
        is_inactive = emp.get("availability_status") == "Inactive"
        unavail_dates = set(emp.get("unavailable_dates", []))
        for d_obj in all_dates:
            dt_str = d_obj.isoformat()
            if is_inactive or dt_str in unavail_dates:
                fixed_status[(emp_id, dt_str)] = "Unassigned"
                continue
            for lv in approved_leaves_by_emp.get(emp_id, []):
                if lv["start_date"] <= dt_str <= lv["end_date"]:
                    fixed_status[(emp_id, dt_str)] = (
                        "Comp-Off" if lv.get("leave_type") == "Comp-Off" else "Leave"
                    )
                    break

    # Group dates by ISO week for weekly off allocation
    weeks = []
    current_week = []
    last_iso_week = None
    for d_obj in all_dates:
        iso_wk = d_obj.isocalendar()[:2]
        if last_iso_week is not None and iso_wk != last_iso_week:
            weeks.append(current_week)
            current_week = []
        current_week.append(d_obj)
        last_iso_week = iso_wk
    if current_week:
        weeks.append(current_week)

    # Track chosen weekly offs per date for multi-resource coverage balancing
    chosen_offs = set()  # (emp_id, date_str)
    off_count_by_date_bp = {}  # (date_str, brand_id, process_id) -> int

    # Sort employees so single-resource/constrained employees get evaluated fairly,
    # and multi-resource employees stagger smoothly
    for week_dates in weeks:
        for emp in employees:
            emp_id = str(emp["_id"])
            if emp.get("availability_status") == "Inactive":
                continue

            # Check if employee already has a preserved manual Weekly Off in this week
            has_preserved_off = any(
                (emp_id, d.isoformat()) in preserved_manual_entries
                and preserved_manual_entries[(emp_id, d.isoformat())].get("status") == "Weekly Off"
                for d in week_dates
            )
            if has_preserved_off:
                for d in week_dates:
                    dt_str = d.isoformat()
                    if (emp_id, dt_str) in preserved_manual_entries and preserved_manual_entries[(emp_id, dt_str)].get("status") == "Weekly Off":
                        chosen_offs.add((emp_id, dt_str))
                        for b_id, p_id in pairs:
                            off_count_by_date_bp[(dt_str, b_id, p_id)] = (
                                off_count_by_date_bp.get((dt_str, b_id, p_id), 0) + 1
                            )
                continue

            # Skip partial edge week (<4 days) if no preferred off falls in it and
            # employee wouldn't exceed 6 consecutive days; otherwise assign 1 off/week
            prefs = emp.get("weekly_off_preferences") or [6]
            pref_set = set(prefs)

            # Check if week already has a Leave/Comp-Off or full Holiday?
            # Still prefer granting an explicit Weekly Off if length >= 4 or preferred day is in week
            has_pref_in_week = any(d.weekday() in pref_set for d in week_dates)
            if len(week_dates) < 4 and not has_pref_in_week:
                continue

            pairs = emp_pairs_map[emp_id]
            best_day = None
            best_score = -10**9

            for d_obj in week_dates:
                dt_str = d_obj.isoformat()
                if (emp_id, dt_str) in fixed_status:
                    continue
                # Never overwrite a preserved manual Working entry or preserved backup shift with Weekly Off
                if (emp_id, dt_str) in preserved_manual_entries or (emp_id, dt_str) in preserved_backup_assigns:
                    continue

                score = 0
                if d_obj.weekday() in pref_set:
                    score += 50  # Strong preference bonus

                # Evaluate coverage impact of taking off on d_obj
                coverage_breach_count = 0
                operating_count = 0
                for b_id, p_id in pairs:
                    b_obj = brands_map.get(b_id)
                    if not b_obj:
                        continue
                    eff = get_effective_rule(b_obj, p_id, rules_map)
                    is_op, _ = is_operating_day(eff, d_obj, holiday_dates)
                    if is_op:
                        operating_count += 1
                        total_avail = bp_total_assigned.get((b_id, p_id), 0)
                        already_off = off_count_by_date_bp.get((dt_str, b_id, p_id), 0)
                        remaining = total_avail - already_off - 1
                        if remaining < eff["min_coverage"]:
                            coverage_breach_count += 1

                # Prefer days where brand doesn't operate (e.g. Sunday on Mon-Sat) or has surplus
                score -= coverage_breach_count * 100
                score -= operating_count * 2

                # Penalize if already many people off that day
                if score > best_score:
                    best_score = score
                    best_day = d_obj

            if best_day is not None:
                dt_str = best_day.isoformat()
                chosen_offs.add((emp_id, dt_str))
                for b_id, p_id in pairs:
                    off_count_by_date_bp[(dt_str, b_id, p_id)] = (
                        off_count_by_date_bp.get((dt_str, b_id, p_id), 0) + 1
                    )

    # Build roster entries for all employees and dates
    entries_to_insert = []
    for emp in employees:
        emp_id = str(emp["_id"])
        pod_id = str(emp.get("pod_id", ""))
        shift_pref = emp.get("shift_preference", "General")
        pairs = emp_pairs_map[emp_id]

        for d_obj in all_dates:
            dt_str = d_obj.isoformat()
            weekday = d_obj.weekday()
            is_hol = dt_str in holiday_dates
            manually_edited_flag = False

            if (emp_id, dt_str) in fixed_status:
                status = fixed_status[(emp_id, dt_str)]
                assignments = []
                notes = f"Approved {status}" if status in ("Leave", "Comp-Off") else "Unavailable"
            elif (emp_id, dt_str) in preserved_manual_entries:
                prev = preserved_manual_entries[(emp_id, dt_str)]
                status = prev.get("status", "Working")
                assignments = [
                    a for a in prev.get("assignments", [])
                    if str(a.get("brand_id")) in brands_map
                ] if status == "Working" else []
                notes = prev.get("notes", "")
                manually_edited_flag = True
            elif (emp_id, dt_str) in chosen_offs:
                status = "Weekly Off"
                assignments = []
                notes = "Scheduled Weekly Off"
            else:
                # Determine active assignments for today
                active_assignments = []
                for b_id, p_id in pairs:
                    b_obj = brands_map.get(b_id)
                    if not b_obj:
                        continue
                    eff = get_effective_rule(b_obj, p_id, rules_map)
                    is_op, _ = is_operating_day(eff, d_obj, holiday_dates)
                    if is_op:
                        active_assignments.append(
                            {
                                "brand_id": b_id,
                                "process_id": p_id,
                                "shift": shift_pref,
                                "is_backup": False,
                            }
                        )

                # Merge preserved backup assignments if present
                preserved_backups = preserved_backup_assigns.get((emp_id, dt_str), [])
                existing_bp = {(str(a["brand_id"]), str(a["process_id"])) for a in active_assignments}
                for ba in preserved_backups:
                    b_id = str(ba.get("brand_id", ""))
                    p_id = str(ba.get("process_id", ""))
                    if b_id in brands_map and (b_id, p_id) not in existing_bp:
                        active_assignments.append(ba)
                        existing_bp.add((b_id, p_id))

                if pairs or preserved_backups:
                    if active_assignments:
                        status = "Working"
                        assignments = active_assignments
                        notes = "Preserved backup coverage" if preserved_backups else ("Holiday operations" if is_hol else "")
                    elif is_hol:
                        status = "Holiday"
                        assignments = []
                        notes = "Public Holiday (Brand closed)"
                    else:
                        status = "Weekly Off"
                        assignments = []
                        notes = "Brand non-operating day"
                else:
                    # Pod Lead or Backup Pool Specialist
                    if is_hol:
                        status = "Holiday"
                        assignments = []
                        notes = "Public Holiday"
                    else:
                        status = "Working"
                        assignments = []
                        notes = "Pod Lead / Backup Pool capacity"

            entries_to_insert.append(
                {
                    "roster_id": roster_id,
                    "month": month,
                    "year": year,
                    "date": dt_str,
                    "day_of_week": weekday,
                    "employee_id": emp_id,
                    "pod_id": pod_id,
                    "status": status,
                    "assignments": assignments,
                    "notes": notes,
                    "manually_edited": manually_edited_flag,
                    "updated_at": now_iso,
                }
            )

    if entries_to_insert:
        db.roster_entries.insert_many(entries_to_insert)

    # Optional automatic backup fill for Weekly Off gaps on 365-day single-resource brands
    if auto_assign_backups:
        _auto_fill_coverage_gaps(db, roster_id, all_dates, brands, rules_map, holiday_dates)

    preserved_total = len(preserved_manual_entries) + len(preserved_backup_assigns)
    validation_result = validate_roster(db, roster_id)
    validation_result["preserved_edits_count"] = preserved_total
    log_activity(
        db,
        "GENERATE_ROSTER",
        "roster",
        roster_id,
        (
            f"Generated monthly roster for {year}-{month:02d} "
            f"(Coverage: {validation_result['summary']['coverage_percentage']}%, "
            f"Mandatory Conflicts: {validation_result['mandatory_conflicts']}"
            + (f", Preserved edits: {preserved_total}" if preserved_total else "")
            + ")"
        ),
    )
    return validation_result


def _auto_fill_coverage_gaps(db, roster_id, all_dates, brands, rules_map, holiday_dates):
    """Optionally assign available pod/pool backups where coverage < min_coverage."""
    for d_obj in all_dates:
        dt_str = d_obj.isoformat()
        day_entries = list(db.roster_entries.find({"roster_id": roster_id, "date": dt_str}))
        staff_counts = {}
        for entry in day_entries:
            if entry.get("status") == "Working":
                for a in entry.get("assignments", []):
                    key = (str(a.get("brand_id")), str(a.get("process_id")))
                    staff_counts[key] = staff_counts.get(key, 0) + 1

        for brand in brands:
            b_id = str(brand["_id"])
            for bp in brand.get("processes", []):
                p_id = str(bp.get("process_id"))
                eff = get_effective_rule(brand, p_id, rules_map)
                is_op, _ = is_operating_day(eff, d_obj, holiday_dates)
                if not is_op:
                    continue
                needed = eff["min_coverage"] - staff_counts.get((b_id, p_id), 0)
                if needed <= 0:
                    continue
                candidates = find_backup_candidates(db, roster_id, dt_str, b_id, p_id, limit=needed)
                for cand in candidates:
                    # Only auto-assign employees who are Working with free capacity
                    if cand["current_status"] != "Working":
                        continue
                    db.roster_entries.update_one(
                        {"roster_id": roster_id, "employee_id": cand["employee_id"], "date": dt_str},
                        {
                            "$push": {
                                "assignments": {
                                    "brand_id": b_id,
                                    "process_id": p_id,
                                    "shift": "General",
                                    "is_backup": True,
                                }
                            },
                            "$set": {"notes": f"Auto-backup assigned for {brand['name']}"},
                        },
                    )
                    staff_counts[(b_id, p_id)] = staff_counts.get((b_id, p_id), 0) + 1

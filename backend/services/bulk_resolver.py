from datetime import date, datetime, timezone
from db import log_activity
from services.rules_helper import get_effective_rule, is_operating_day
from services.suggestions import find_strict_eligible_backups
from services.validator import validate_roster
from utils.serializers import serialize_list, to_object_id

ELIGIBLE_CONFLICT_TYPES = {
    "NO_AVAILABLE_EMPLOYEE",
    "INSUFFICIENT_COVERAGE",
    "COVERAGE_GAP_POST_LEAVE",
}


def bulk_resolve_eligible_conflicts(db, roster_id):
    """
    Scan all unresolved mandatory conflicts for a roster, assign strictly eligible
    backups for uncovered-process gaps, recalculate conflicts immediately after each
    successful assignment, and leave non-resolvable or rule-violation conflicts untouched.
    Advisory preference warnings are preserved.
    """
    roster_oid = to_object_id(roster_id)
    roster = db.rosters.find_one({"_id": roster_oid}) if roster_oid else None
    if not roster:
        raise ValueError("Roster not found")

    # Ensure conflict list reflects latest DB state before scanning
    validate_roster(db, roster_id)

    initial_mandatory = list(
        db.conflicts.find(
            {"roster_id": str(roster_id), "severity": "mandatory", "resolved": {"$ne": True}}
        ).sort([("date", 1), ("brand_name", 1), ("process_name", 1)])
    )

    brands_map = {str(b["_id"]): b for b in db.brands.find({})}
    rules_map = {str(r["brand_id"]): r for r in db.operating_rules.find({})}
    holiday_dates = {h["date"] for h in db.holidays.find({})}

    total_scanned = len(initial_mandatory)
    resolved_count = 0
    skipped_count = 0
    unresolved_no_backup_count = 0
    resolved_details = []
    unresolved_details = []

    for conflict in initial_mandatory:
        ctype = conflict.get("conflict_type", "")
        dt_str = conflict.get("date", "")
        b_id = conflict.get("brand_id")
        p_id = conflict.get("process_id")
        b_name = conflict.get("brand_name")
        p_name = conflict.get("process_name")

        # Do not auto-resolve rule violations or employee-level overlaps that need manual correction
        if ctype not in ELIGIBLE_CONFLICT_TYPES or not b_id or not p_id:
            skipped_count += 1
            corrective = (
                "Use 'Fix Weekly Off' on this conflict card to pick a Weekly Off day and verify replacement coverage."
                if ctype == "RULE_VIOLATION"
                else "Edit the affected roster cell manually to resolve this rule/schedule conflict."
            )
            unresolved_details.append(
                {
                    "date": dt_str,
                    "conflict_type": ctype,
                    "brand_name": b_name,
                    "process_name": p_name,
                    "employee_name": conflict.get("employee_name"),
                    "status": "skipped",
                    "reason": (
                        f"Skipped: '{ctype.replace('_', ' ')}' requires manual correction "
                        "and cannot be resolved automatically via backup assignment."
                    ),
                    "corrective_action": corrective,
                }
            )
            continue

        brand = brands_map.get(str(b_id))
        if not brand:
            skipped_count += 1
            unresolved_details.append(
                {
                    "date": dt_str,
                    "conflict_type": ctype,
                    "brand_name": b_name,
                    "process_name": p_name,
                    "status": "skipped",
                    "reason": "Skipped: Brand record no longer exists.",
                    "corrective_action": "Revalidate or regenerate the monthly roster.",
                }
            )
            continue

        # Never assign employees to closed/non-operating days
        eff_rule = get_effective_rule(brand, p_id, rules_map)
        is_op, _ = is_operating_day(eff_rule, date.fromisoformat(dt_str), holiday_dates)
        if not is_op:
            skipped_count += 1
            unresolved_details.append(
                {
                    "date": dt_str,
                    "conflict_type": ctype,
                    "brand_name": b_name,
                    "process_name": p_name,
                    "status": "skipped",
                    "reason": "Skipped: Closed/non-operating day under brand/process working rules.",
                    "corrective_action": "Revalidate roster or review Working Rules for this brand/process.",
                }
            )
            continue

        # Check live conflict presence and how many slots are missing
        live_conflict = db.conflicts.find_one(
            {
                "roster_id": str(roster_id),
                "date": dt_str,
                "brand_id": str(b_id),
                "process_id": str(p_id),
                "severity": "mandatory",
            }
        )
        if not live_conflict:
            resolved_count += 1
            continue

        # Attempt to satisfy min_coverage (may require >1 backup if min_coverage > 1)
        min_cov = int(eff_rule.get("min_coverage", 1))
        assigned_for_slot = []
        last_diag = ""
        slot_fully_resolved = False

        for _attempt in range(min_cov):
            candidates, diag = find_strict_eligible_backups(
                db, roster_id, dt_str, b_id, p_id, limit=5
            )
            if not candidates:
                last_diag = diag
                break

            assigned_ok = False
            for cand in candidates:
                entry = db.roster_entries.find_one(
                    {
                        "roster_id": str(roster_id),
                        "employee_id": cand["employee_id"],
                        "date": dt_str,
                    }
                )
                if not entry or entry.get("status") != "Working":
                    continue

                prev_assignments = list(entry.get("assignments", []))
                prev_notes = entry.get("notes", "")
                new_assignments = prev_assignments + [
                    {
                        "brand_id": str(b_id),
                        "process_id": str(p_id),
                        "shift": cand.get("shift", "General"),
                        "is_backup": True,
                    }
                ]

                db.roster_entries.update_one(
                    {"_id": entry["_id"]},
                    {
                        "$set": {
                            "assignments": new_assignments,
                            "notes": f"Auto-backup assigned for {brand['name']}",
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                        }
                    },
                )

                # Requirement 5: Recalculate conflicts immediately after each successful assignment
                validate_roster(db, roster_id)

                # Safety guard: ensure assignment did not introduce any mandatory conflict on this employee/date
                emp_new_conflict = db.conflicts.find_one(
                    {
                        "roster_id": str(roster_id),
                        "date": dt_str,
                        "employee_id": cand["employee_id"],
                        "severity": "mandatory",
                    }
                )
                if emp_new_conflict:
                    # Roll back unsafe assignment and recalculate
                    db.roster_entries.update_one(
                        {"_id": entry["_id"]},
                        {
                            "$set": {
                                "assignments": prev_assignments,
                                "notes": prev_notes,
                                "updated_at": datetime.now(timezone.utc).isoformat(),
                            }
                        },
                    )
                    validate_roster(db, roster_id)
                    continue

                assigned_for_slot.append(
                    {
                        "date": dt_str,
                        "brand_name": b_name,
                        "process_name": p_name,
                        "employee_id": cand["employee_id"],
                        "employee_name": cand["employee_name"],
                        "emp_code": cand["emp_code"],
                        "reason": cand["reason"],
                    }
                )
                assigned_ok = True
                break

            if not assigned_ok:
                last_diag = "Candidate assignment rolled back due to scheduling constraint."
                break

            # Check if target conflict is now fully cleared
            still_exists = db.conflicts.find_one(
                {
                    "roster_id": str(roster_id),
                    "date": dt_str,
                    "brand_id": str(b_id),
                    "process_id": str(p_id),
                    "severity": "mandatory",
                }
            )
            if not still_exists:
                slot_fully_resolved = True
                break

        if slot_fully_resolved:
            resolved_count += 1
            resolved_details.extend(assigned_for_slot)
        else:
            unresolved_no_backup_count += 1
            if assigned_for_slot:
                resolved_details.extend(assigned_for_slot)
                reason_msg = (
                    f"Partially covered ({len(assigned_for_slot)} additional backup assigned), "
                    f"but still below required minimum coverage ({min_cov}). {last_diag}"
                )
            else:
                reason_msg = last_diag or f"No eligible backup employee available on {dt_str}."

            unresolved_details.append(
                {
                    "date": dt_str,
                    "conflict_type": ctype,
                    "brand_name": b_name,
                    "process_name": p_name,
                    "status": "unresolved",
                    "reason": reason_msg,
                    "corrective_action": (
                        "Use 'Assign Backup' to review manual/off-swap options, or add/certify a backup specialist in Employees."
                    ),
                }
            )

    final_validation = validate_roster(db, roster_id)
    final_conflicts = serialize_list(
        list(db.conflicts.find({"roster_id": str(roster_id)}).sort([("severity", 1), ("date", 1)]))
    )

    # Counting rule: total_scanned == resolved + skipped + still_unresolved (eligible conflicts left unresolved)
    # And remaining_mandatory_conflicts == skipped + still_unresolved == final_validation["mandatory_conflicts"]
    summary = {
        "total_scanned": total_scanned,
        "resolved": resolved_count,
        "skipped": skipped_count,
        "still_unresolved": unresolved_no_backup_count,
        "remaining_mandatory_conflicts": final_validation["mandatory_conflicts"],
        "preference_warnings": final_validation["preference_warnings"],
        "coverage_percentage": final_validation["summary"]["coverage_percentage"],
    }

    log_activity(
        db,
        "BULK_RESOLVE_CONFLICTS",
        "roster",
        roster_id,
        (
            f"Bulk resolve scanned {total_scanned} mandatory conflicts: "
            f"{resolved_count} resolved, {skipped_count} skipped, "
            f"{unresolved_no_backup_count} unresolved (Total remaining mandatory: {summary['remaining_mandatory_conflicts']}, Coverage: {summary['coverage_percentage']}%)"
        ),
    )

    return {
        "summary": summary,
        "resolved_details": resolved_details,
        "unresolved_details": unresolved_details,
        "validation": final_validation,
        "conflicts": final_conflicts,
    }

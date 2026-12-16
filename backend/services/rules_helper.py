from datetime import date


SCHEDULE_TYPE_LABELS = {
    "365_DAYS": "365-Day Operations (Incl. Sundays & Holidays)",
    "DAILY_EXCEPT_HOLIDAYS": "Daily Operations Except Public Holidays",
    "MON_SAT_EXCEPT_HOLIDAYS": "Mon-Sat (Sundays & Public Holidays Off)",
    "MON_FRI_EXCEPT_HOLIDAYS": "Mon-Fri (Weekends & Public Holidays Off)",
    "CUSTOM": "Custom Working Days",
}


def get_effective_rule(brand, process_id, rules_map):
    """Return effective operating rule dict for a (brand, process) pair."""
    brand_id = str(brand["_id"])
    rule_doc = rules_map.get(brand_id, {})

    default_sched = rule_doc.get("schedule_type", "MON_SAT_EXCEPT_HOLIDAYS")
    default_days = rule_doc.get("working_days", [0, 1, 2, 3, 4, 5])
    default_obs_hol = rule_doc.get("observe_public_holidays", default_sched != "365_DAYS")

    # Find min_coverage from brand's process config
    min_cov = 1
    for bp in brand.get("processes", []):
        if str(bp.get("process_id")) == str(process_id):
            min_cov = int(bp.get("min_coverage", 1))
            break

    # Check process-specific overrides
    for ov in rule_doc.get("process_overrides", []):
        if str(ov.get("process_id")) == str(process_id):
            sched = ov.get("schedule_type", default_sched)
            return {
                "schedule_type": sched,
                "working_days": ov.get("working_days", default_days),
                "observe_public_holidays": ov.get(
                    "observe_public_holidays", sched != "365_DAYS"
                ),
                "min_coverage": int(ov.get("min_coverage", min_cov)),
                "allow_staggered_offs": rule_doc.get("allow_staggered_offs", True),
            }

    return {
        "schedule_type": default_sched,
        "working_days": default_days,
        "observe_public_holidays": default_obs_hol,
        "min_coverage": min_cov,
        "allow_staggered_offs": rule_doc.get("allow_staggered_offs", True),
    }


def is_operating_day(effective_rule, target_date: date, holiday_dates: set):
    """Evaluate if a brand+process is required to operate on target_date."""
    sched = effective_rule.get("schedule_type", "MON_SAT_EXCEPT_HOLIDAYS")
    weekday = target_date.weekday()  # 0=Mon .. 6=Sun
    date_str = target_date.isoformat()
    is_hol = date_str in holiday_dates

    if sched == "365_DAYS":
        return True, False
    if sched == "DAILY_EXCEPT_HOLIDAYS":
        return (not is_hol), is_hol
    if sched == "MON_SAT_EXCEPT_HOLIDAYS":
        return (weekday != 6 and not is_hol), is_hol
    if sched == "MON_FRI_EXCEPT_HOLIDAYS":
        return (weekday < 5 and not is_hol), is_hol
    if sched == "CUSTOM":
        days = set(effective_rule.get("working_days", [0, 1, 2, 3, 4, 5]))
        obs_hol = effective_rule.get("observe_public_holidays", True)
        if obs_hol and is_hol:
            return False, True
        return (weekday in days), is_hol

    return (weekday != 6 and not is_hol), is_hol

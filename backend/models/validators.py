import re
from datetime import datetime

VALID_AVAILABILITY_STATUSES = {"Available", "On Leave", "Limited", "Inactive"}
VALID_SCHEDULE_TYPES = {
    "365_DAYS",
    "DAILY_EXCEPT_HOLIDAYS",
    "MON_SAT_EXCEPT_HOLIDAYS",
    "MON_FRI_EXCEPT_HOLIDAYS",
    "CUSTOM",
}
VALID_LEAVE_TYPES = {"Planned Leave", "Sick Leave", "Casual Leave", "Emergency Leave", "Comp-Off"}
VALID_LEAVE_STATUSES = {"Pending", "Approved", "Rejected"}
VALID_ENTRY_STATUSES = {"Working", "Weekly Off", "Leave", "Holiday", "Comp-Off", "Unassigned"}


def is_valid_date(date_str):
    if not isinstance(date_str, str):
        return False
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def is_valid_email(email):
    if not isinstance(email, str):
        return False
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()))


def validate_employee_payload(data, partial=False):
    errors = []
    if not partial:
        for field in ("employee_id", "full_name", "email"):
            if not data.get(field) or not str(data.get(field)).strip():
                errors.append(f"{field} is required.")

    if "email" in data and data["email"] and not is_valid_email(data["email"]):
        errors.append("Invalid email format.")

    if "availability_status" in data and data["availability_status"] not in VALID_AVAILABILITY_STATUSES:
        errors.append(f"availability_status must be one of {sorted(VALID_AVAILABILITY_STATUSES)}.")

    if "joining_date" in data and data["joining_date"] and not is_valid_date(data["joining_date"]):
        errors.append("joining_date must be in YYYY-MM-DD format.")

    if "weekly_off_preferences" in data:
        prefs = data["weekly_off_preferences"]
        if not isinstance(prefs, list) or any(not isinstance(d, int) or d < 0 or d > 6 for d in prefs):
            errors.append("weekly_off_preferences must be a list of weekday integers (0=Mon .. 6=Sun).")

    return errors


def validate_brand_payload(data, partial=False):
    errors = []
    if not partial and (not data.get("name") or not str(data.get("name")).strip()):
        errors.append("Brand name is required.")
    if "processes" in data:
        if not isinstance(data["processes"], list):
            errors.append("processes must be a list.")
        else:
            for item in data["processes"]:
                if isinstance(item, dict):
                    cov = item.get("min_coverage", 1)
                    if not isinstance(cov, int) or cov < 1:
                        errors.append("min_coverage must be an integer >= 1.")
    return errors


def validate_rule_payload(data):
    errors = []
    sched_type = data.get("schedule_type")
    if sched_type and sched_type not in VALID_SCHEDULE_TYPES:
        errors.append(f"schedule_type must be one of {sorted(VALID_SCHEDULE_TYPES)}.")
    if sched_type == "CUSTOM":
        days = data.get("working_days", [])
        if not isinstance(days, list) or not days or any(not isinstance(d, int) or d < 0 or d > 6 for d in days):
            errors.append("CUSTOM schedule requires non-empty working_days list (0..6).")
    for po in data.get("process_overrides", []):
        p_type = po.get("schedule_type")
        if p_type not in VALID_SCHEDULE_TYPES:
            errors.append(f"Process override schedule_type invalid: {p_type}")
        if "min_coverage" in po and (not isinstance(po["min_coverage"], int) or po["min_coverage"] < 1):
            errors.append("Process override min_coverage must be >= 1.")
    return errors


def validate_leave_payload(data):
    errors = []
    if not data.get("employee_id"):
        errors.append("employee_id is required.")
    start = data.get("start_date")
    end = data.get("end_date")
    if not is_valid_date(start) or not is_valid_date(end):
        errors.append("start_date and end_date must be in YYYY-MM-DD format.")
    elif start > end:
        errors.append("start_date cannot be after end_date.")
    ltype = data.get("leave_type", "Planned Leave")
    if ltype not in VALID_LEAVE_TYPES:
        errors.append(f"leave_type must be one of {sorted(VALID_LEAVE_TYPES)}.")
    status = data.get("status", "Pending")
    if status not in VALID_LEAVE_STATUSES:
        errors.append(f"status must be one of {sorted(VALID_LEAVE_STATUSES)}.")
    return errors

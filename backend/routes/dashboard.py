from datetime import date
from flask import Blueprint, request, jsonify
from db import get_db
from utils.serializers import serialize_list
from services.rules_helper import get_effective_rule, is_operating_day

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/api/dashboard", methods=["GET"])
def get_dashboard():
    db = get_db()
    target_date_str = request.args.get("date")
    if not target_date_str:
        target_date_str = date.today().isoformat()

    try:
        target_dt = date.fromisoformat(target_date_str)
    except ValueError:
        target_dt = date.today()
        target_date_str = target_dt.isoformat()

    employees = list(db.employees.find({}))
    brands = list(db.brands.find({"is_active": {"$ne": False}}))
    pods = list(db.pods.find({}))
    processes = list(db.processes.find({}))
    rules_map = {str(r["brand_id"]): r for r in db.operating_rules.find({})}
    holiday_dates = {h["date"] for h in db.holidays.find({})}

    # Find roster for target_dt month/year, or fall back to most recently generated roster
    roster = db.rosters.find_one({"month": target_dt.month, "year": target_dt.year})
    if not roster:
        roster = db.rosters.find_one({}, sort=[("year", -1), ("month", -1)])
        if roster:
            # Pick a representative date from that roster (15th or day 1)
            target_dt = date(int(roster["year"]), int(roster["month"]), min(15, 28))
            target_date_str = target_dt.isoformat()

    roster_id = str(roster["_id"]) if roster else None
    entries_today = (
        list(db.roster_entries.find({"roster_id": roster_id, "date": target_date_str}))
        if roster_id
        else []
    )

    working_today = sum(1 for e in entries_today if e.get("status") == "Working")
    on_leave_today = sum(1 for e in entries_today if e.get("status") in ("Leave", "Comp-Off"))
    on_off_today = sum(1 for e in entries_today if e.get("status") == "Weekly Off")
    on_holiday_today = sum(1 for e in entries_today if e.get("status") == "Holiday")

    pending_leaves = db.leaves.count_documents({"status": "Pending"})
    draft_rosters = db.rosters.count_documents({"status": "Draft"})
    pending_approvals = pending_leaves + draft_rosters

    summary = roster.get("summary", {}) if roster else {}
    coverage_pct = summary.get("coverage_percentage", 0.0)
    mandatory_conflicts = summary.get("mandatory_conflicts", 0)
    preference_warnings = summary.get("preference_warnings", 0)

    # Chart 1: Employee distribution across pods
    pods_map = {str(p["_id"]): p["name"] for p in pods}
    pod_counts = {str(p["_id"]): {"name": p["name"], "employees": 0, "brands": 0} for p in pods}
    for emp in employees:
        pid = str(emp.get("pod_id", ""))
        if pid in pod_counts:
            pod_counts[pid]["employees"] += 1
    for b in brands:
        pid = str(b.get("pod_id", ""))
        if pid in pod_counts:
            pod_counts[pid]["brands"] += 1
    pod_distribution = list(pod_counts.values())

    # Chart 2: Employee allocation across brands
    brand_emp_counts = {str(b["_id"]): 0 for b in brands}
    pool_count = 0
    for emp in employees:
        assigned = [str(x) for x in emp.get("assigned_brands", []) if str(x) in brand_emp_counts]
        if not assigned:
            pool_count += 1
        for bid in assigned:
            brand_emp_counts[bid] += 1

    brand_allocation = [
        {
            "name": b["name"],
            "employees": brand_emp_counts[str(b["_id"])],
            "tier": "Multi" if brand_emp_counts[str(b["_id"])] > 1 else "Single",
        }
        for b in brands
    ]
    brand_allocation.append({"name": "Backup/Leads Pool", "employees": pool_count, "tier": "Pool"})

    # Chart 3: Daily workforce availability across the active roster month
    daily_availability = []
    if roster_id:
        all_entries = list(db.roster_entries.find({"roster_id": roster_id}))
        by_date = {}
        for e in all_entries:
            dt = e["date"]
            bucket = by_date.setdefault(
                dt, {"date": dt[-2:], "full_date": dt, "working": 0, "weekly_off": 0, "leave": 0, "holiday": 0}
            )
            st = e.get("status")
            if st == "Working":
                bucket["working"] += 1
            elif st == "Weekly Off":
                bucket["weekly_off"] += 1
            elif st in ("Leave", "Comp-Off"):
                bucket["leave"] += 1
            elif st == "Holiday":
                bucket["holiday"] += 1
        daily_availability = [by_date[k] for k in sorted(by_date.keys())]

    # Chart 4: Brand-wise coverage status for the active roster month
    brand_coverage = []
    if roster_id:
        all_entries = list(db.roster_entries.find({"roster_id": roster_id, "status": "Working"}))
        # Build staff count map: (date, brand_id, process_id) -> count
        staff_map = {}
        for e in all_entries:
            dt = e["date"]
            for a in e.get("assignments", []):
                key = (dt, str(a.get("brand_id")), str(a.get("process_id")))
                staff_map[key] = staff_map.get(key, 0) + 1

        month_dates = sorted({e["date"] for e in db.roster_entries.find({"roster_id": roster_id}, {"date": 1})})
        parsed_dates = [date.fromisoformat(dt) for dt in month_dates]

        for b in brands:
            bid = str(b["_id"])
            req_slots = 0
            cov_slots = 0
            for d_obj in parsed_dates:
                dt_str = d_obj.isoformat()
                for bp in b.get("processes", []):
                    pid = str(bp.get("process_id"))
                    eff = get_effective_rule(b, pid, rules_map)
                    is_op, _ = is_operating_day(eff, d_obj, holiday_dates)
                    if is_op:
                        mc = int(eff.get("min_coverage", 1))
                        req_slots += mc
                        cov_slots += min(staff_map.get((dt_str, bid, pid), 0), mc)
            pct = round((cov_slots / req_slots) * 100, 1) if req_slots > 0 else 100.0
            brand_coverage.append(
                {
                    "name": b["name"],
                    "coverage_pct": pct,
                    "required_slots": req_slots,
                    "covered_slots": cov_slots,
                }
            )

    recent_activity = serialize_list(
        list(db.activity_logs.find({}).sort("created_at", -1).limit(12))
    )

    return jsonify(
        {
            "reference_date": target_date_str,
            "active_roster": {
                "id": roster_id,
                "month": roster["month"] if roster else None,
                "year": roster["year"] if roster else None,
                "status": roster["status"] if roster else None,
                "is_stale": roster.get("is_stale", False) if roster else False,
            },
            "kpis": {
                "total_employees": len(employees),
                "total_brands": len(brands),
                "total_pods": len(pods),
                "total_processes": len(processes),
                "employees_working_today": working_today,
                "employees_on_leave": on_leave_today,
                "employees_on_weekly_off": on_off_today,
                "employees_on_holiday": on_holiday_today,
                "pending_approvals": pending_approvals,
                "pending_leaves": pending_leaves,
                "coverage_percentage": coverage_pct,
                "scheduling_conflicts": mandatory_conflicts,
                "preference_warnings": preference_warnings,
            },
            "charts": {
                "pod_distribution": pod_distribution,
                "brand_allocation": brand_allocation,
                "daily_availability": daily_availability,
                "brand_coverage": brand_coverage,
            },
            "recent_activity": recent_activity,
        }
    )

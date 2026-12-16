from datetime import datetime, timezone
from db import get_db, ensure_indexes, log_activity
from services.scheduler import generate_monthly_roster


def seed_database(db=None, clear_existing=True, generate_initial_roster=True):
    """
    Populate MongoDB with realistic operational data:
    - 4 operational pods
    - 4 core processes (CS, ACC, RET, NDR)
    - 15 brands (12 single-resource = 80%, 3 multi-resource = 20%)
    - 32 employees across pods, brands, processes, and backup pools
    - Dynamic operating rules (365-day, daily ex holidays, Sundays off, process overrides)
    - Public holidays and sample leave / comp-off requests
    - Initial December 2026 monthly roster
    """
    database = db if db is not None else get_db()
    ensure_indexes(database)

    if clear_existing:
        for col in (
            "pods",
            "processes",
            "brands",
            "employees",
            "operating_rules",
            "holidays",
            "leaves",
            "rosters",
            "roster_entries",
            "conflicts",
            "activity_logs",
        ):
            database[col].delete_many({})

    now_iso = datetime.now(timezone.utc).isoformat()

    # 1. Processes
    process_defs = [
        {"name": "Customer Support", "code": "CS", "description": "Inbound & omnichannel customer queries, order tracking, and issue resolution", "default_min_coverage": 1, "color": "#2563EB"},
        {"name": "Abandoned Cart Conversion", "code": "ACC", "description": "Proactive outreach to recover abandoned checkouts and boost conversion", "default_min_coverage": 1, "color": "#7C3AED"},
        {"name": "Retention", "code": "RET", "description": "Repeat purchase engagement, subscription saves, and VIP loyalty", "default_min_coverage": 1, "color": "#059669"},
        {"name": "Non-Delivery Report", "code": "NDR", "description": "Failed delivery coordination with courier partners and customers", "default_min_coverage": 1, "color": "#D97706"},
    ]
    database.processes.insert_many(process_defs)
    procs = {p["code"]: str(p["_id"]) for p in database.processes.find({})}

    # 2. Pods
    pod_defs = [
        {"name": "Pod Alpha", "description": "Core D2C & Consumer Electronics Brands", "lead_employee_id": None, "created_at": now_iso, "updated_at": now_iso},
        {"name": "Pod Beta", "description": "Fashion, Beauty & Personal Care Brands", "lead_employee_id": None, "created_at": now_iso, "updated_at": now_iso},
        {"name": "Pod Gamma", "description": "Grocery, Daily Essentials & Beverage Brands", "lead_employee_id": None, "created_at": now_iso, "updated_at": now_iso},
        {"name": "Pod Delta", "description": "Home, Fitness & Lifestyle Brands", "lead_employee_id": None, "created_at": now_iso, "updated_at": now_iso},
    ]
    database.pods.insert_many(pod_defs)
    pods = {p["name"]: str(p["_id"]) for p in database.pods.find({})}

    # 3. Brands (15 total: 12 single-resource [80%], 3 multi-resource [20%])
    def bp(codes_cov):
        return [{"process_id": procs[c], "min_coverage": cov} for c, cov in codes_cov]

    brand_defs = [
        # --- 12 Single-Resource Brands (80%) ---
        {"name": "UrbanCart", "pod_id": pods["Pod Alpha"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("RET", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "GlowMart", "pod_id": pods["Pod Beta"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("RET", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "FreshBasket", "pod_id": pods["Pod Gamma"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "TrendHive", "pod_id": pods["Pod Beta"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("RET", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "DailyNeeds", "pod_id": pods["Pod Gamma"], "tier": "single_resource", "processes": bp([("CS", 1), ("RET", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "ShopSphere", "pod_id": pods["Pod Alpha"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("RET", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "HomeEssentials", "pod_id": pods["Pod Delta"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "FitZone", "pod_id": pods["Pod Delta"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("RET", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "TechPulse", "pod_id": pods["Pod Alpha"], "tier": "single_resource", "processes": bp([("CS", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "PureLeaf", "pod_id": pods["Pod Gamma"], "tier": "single_resource", "processes": bp([("CS", 1), ("ACC", 1), ("RET", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "CraftRoast", "pod_id": pods["Pod Gamma"], "tier": "single_resource", "processes": bp([("CS", 1), ("RET", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "PetCareHub", "pod_id": pods["Pod Gamma"], "tier": "single_resource", "processes": bp([("CS", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        # --- 3 Multi-Resource Brands (20%) ---
        {"name": "StyleNest", "pod_id": pods["Pod Beta"], "tier": "multi_resource", "processes": bp([("CS", 2), ("ACC", 1), ("RET", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "BeautyBox", "pod_id": pods["Pod Beta"], "tier": "multi_resource", "processes": bp([("CS", 2), ("ACC", 1), ("RET", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
        {"name": "LuxeLiving", "pod_id": pods["Pod Delta"], "tier": "multi_resource", "processes": bp([("CS", 2), ("ACC", 1), ("RET", 1), ("NDR", 1)]), "is_active": True, "created_at": now_iso, "updated_at": now_iso},
    ]
    database.brands.insert_many(brand_defs)
    brands = {b["name"]: str(b["_id"]) for b in database.brands.find({})}

    # 4. Employees (32 employees)
    def make_emp(
        emp_code,
        name,
        email,
        phone,
        pod_name,
        brand_names,
        proc_codes,
        off_prefs,
        joining_date,
        is_pod_lead=False,
        is_backup_pool=False,
        shift="General",
        availability="Available",
    ):
        b_ids = [brands[bn] for bn in brand_names]
        p_ids = [procs[pc] for pc in proc_codes]
        return {
            "employee_id": emp_code,
            "full_name": name,
            "email": email,
            "contact_number": phone,
            "pod_id": pods[pod_name],
            "is_pod_lead": is_pod_lead,
            "is_backup_pool": is_backup_pool,
            "assigned_brands": b_ids,
            "assigned_processes": p_ids,
            "weekly_off_preferences": off_prefs,
            "availability_status": availability,
            "joining_date": joining_date,
            "shift_preference": shift,
            "max_concurrent_brands": 3,
            "unavailable_dates": [],
            "notes": "",
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    employee_defs = [
        # Single-resource dedicated specialists (12 brands handled by 11 employees; EMP-011 handles 2 brands)
        make_emp("EMP-001", "Aarav Sharma", "aarav.sharma@datastraw-ops.io", "+91-98101-10001", "Pod Alpha", ["UrbanCart"], ["CS", "ACC", "RET", "NDR"], [6], "2024-03-15"),
        make_emp("EMP-002", "Priya Nair", "priya.nair@datastraw-ops.io", "+91-98101-10002", "Pod Beta", ["GlowMart"], ["CS", "ACC", "RET", "NDR"], [6], "2024-04-01"),
        make_emp("EMP-003", "Rohan Verma", "rohan.verma@datastraw-ops.io", "+91-98101-10003", "Pod Gamma", ["FreshBasket"], ["CS", "ACC", "NDR"], [2], "2024-05-10"),
        make_emp("EMP-004", "Ananya Iyer", "ananya.iyer@datastraw-ops.io", "+91-98101-10004", "Pod Beta", ["TrendHive"], ["CS", "ACC", "RET"], [6], "2024-06-20"),
        make_emp("EMP-005", "Vikram Patel", "vikram.patel@datastraw-ops.io", "+91-98101-10005", "Pod Gamma", ["DailyNeeds"], ["CS", "RET", "NDR"], [6], "2024-07-02"),
        make_emp("EMP-006", "Meera Krishnan", "meera.krishnan@datastraw-ops.io", "+91-98101-10006", "Pod Alpha", ["ShopSphere"], ["CS", "ACC", "RET", "NDR"], [6], "2024-08-12"),
        make_emp("EMP-007", "Kabir Malhotra", "kabir.malhotra@datastraw-ops.io", "+91-98101-10007", "Pod Delta", ["HomeEssentials"], ["CS", "ACC", "NDR"], [6], "2024-09-01"),
        make_emp("EMP-008", "Sneha Kulkarni", "sneha.kulkarni@datastraw-ops.io", "+91-98101-10008", "Pod Delta", ["FitZone"], ["CS", "ACC", "RET"], [6], "2024-09-18"),
        make_emp("EMP-009", "Arjun Reddy", "arjun.reddy@datastraw-ops.io", "+91-98101-10009", "Pod Alpha", ["TechPulse"], ["CS", "NDR"], [6], "2024-10-05"),
        make_emp("EMP-010", "Divya Menon", "divya.menon@datastraw-ops.io", "+91-98101-10010", "Pod Gamma", ["PureLeaf"], ["CS", "ACC", "RET"], [6], "2024-11-11"),
        make_emp("EMP-011", "Siddharth Joshi", "siddharth.joshi@datastraw-ops.io", "+91-98101-10011", "Pod Gamma", ["CraftRoast", "PetCareHub"], ["CS", "RET", "NDR"], [6], "2025-01-06"),

        # Multi-resource brand 1: StyleNest (3 employees with staggered weekly offs)
        make_emp("EMP-012", "Rhea Chakraborty", "rhea.c@datastraw-ops.io", "+91-98101-10012", "Pod Beta", ["StyleNest"], ["CS", "ACC"], [6], "2024-02-14", shift="Morning"),
        make_emp("EMP-013", "Devansh Gupta", "devansh.gupta@datastraw-ops.io", "+91-98101-10013", "Pod Beta", ["StyleNest"], ["CS", "RET", "NDR"], [2], "2024-03-22", shift="General"),
        make_emp("EMP-014", "Tanya Sengupta", "tanya.s@datastraw-ops.io", "+91-98101-10014", "Pod Beta", ["StyleNest"], ["CS", "ACC", "RET", "NDR"], [4], "2024-06-03", shift="General"),

        # Multi-resource brand 2: BeautyBox (3 employees, EMP-015 spans StyleNest & BeautyBox)
        make_emp("EMP-015", "Niharika Rao", "niharika.rao@datastraw-ops.io", "+91-98101-10015", "Pod Beta", ["BeautyBox", "StyleNest"], ["CS", "RET"], [1], "2024-04-19"),
        make_emp("EMP-016", "Aditya Bansal", "aditya.bansal@datastraw-ops.io", "+91-98101-10016", "Pod Beta", ["BeautyBox"], ["CS", "ACC", "NDR"], [3], "2024-07-15"),
        make_emp("EMP-017", "Kritika Saxena", "kritika.saxena@datastraw-ops.io", "+91-98101-10017", "Pod Beta", ["BeautyBox"], ["CS", "ACC", "RET", "NDR"], [6], "2025-01-20"),

        # Multi-resource brand 3: LuxeLiving (3 employees, EMP-019 spans BeautyBox & LuxeLiving)
        make_emp("EMP-018", "Pranav Kulkarni", "pranav.k@datastraw-ops.io", "+91-98101-10018", "Pod Delta", ["LuxeLiving"], ["CS", "ACC", "NDR"], [5], "2024-05-08"),
        make_emp("EMP-019", "Sanya Mirza", "sanya.m@datastraw-ops.io", "+91-98101-10019", "Pod Delta", ["LuxeLiving", "BeautyBox"], ["CS", "RET"], [0], "2024-08-25"),
        make_emp("EMP-020", "Harshvardhan Roy", "harsh.roy@datastraw-ops.io", "+91-98101-10020", "Pod Delta", ["LuxeLiving"], ["CS", "ACC", "RET", "NDR"], [6], "2025-02-01"),

        # 4 Pod Leads (cross-trained across all processes in their pod)
        make_emp("EMP-021", "Karan Mehta", "karan.mehta@datastraw-ops.io", "+91-98101-10021", "Pod Alpha", [], ["CS", "ACC", "RET", "NDR"], [6], "2023-06-15", is_pod_lead=True),
        make_emp("EMP-022", "Ishita Banerjee", "ishita.b@datastraw-ops.io", "+91-98101-10022", "Pod Beta", [], ["CS", "ACC", "RET", "NDR"], [6], "2023-07-01", is_pod_lead=True),
        make_emp("EMP-023", "Nikhil Deshmukh", "nikhil.d@datastraw-ops.io", "+91-98101-10023", "Pod Gamma", [], ["CS", "ACC", "RET", "NDR"], [6], "2023-08-10", is_pod_lead=True),
        make_emp("EMP-024", "Pooja Agarwal", "pooja.a@datastraw-ops.io", "+91-98101-10024", "Pod Delta", [], ["CS", "ACC", "RET", "NDR"], [6], "2023-09-05", is_pod_lead=True),

        # 8 Cross-Trained Backup Pool Specialists (2 per pod)
        make_emp("EMP-025", "Varun Khanna", "varun.khanna@datastraw-ops.io", "+91-98101-10025", "Pod Alpha", [], ["CS", "ACC", "RET", "NDR"], [2], "2025-03-01", is_backup_pool=True),
        make_emp("EMP-026", "Shruti Hegde", "shruti.hegde@datastraw-ops.io", "+91-98101-10026", "Pod Alpha", [], ["CS", "NDR"], [4], "2025-03-15", is_backup_pool=True),
        make_emp("EMP-027", "Yash Tiwari", "yash.tiwari@datastraw-ops.io", "+91-98101-10027", "Pod Beta", [], ["CS", "ACC", "RET"], [1], "2025-04-01", is_backup_pool=True),
        make_emp("EMP-028", "Nandini Bose", "nandini.bose@datastraw-ops.io", "+91-98101-10028", "Pod Beta", [], ["CS", "NDR", "RET"], [5], "2025-04-12", is_backup_pool=True),
        make_emp("EMP-029", "Manish Chauhan", "manish.c@datastraw-ops.io", "+91-98101-10029", "Pod Gamma", [], ["CS", "ACC", "NDR"], [3], "2025-05-02", is_backup_pool=True),
        make_emp("EMP-030", "Aditi Bhardwaj", "aditi.b@datastraw-ops.io", "+91-98101-10030", "Pod Gamma", [], ["CS", "RET", "NDR"], [6], "2025-05-19", is_backup_pool=True),
        make_emp("EMP-031", "Gaurav Mishra", "gaurav.m@datastraw-ops.io", "+91-98101-10031", "Pod Delta", [], ["CS", "ACC", "RET"], [2], "2025-06-01", is_backup_pool=True),
        make_emp("EMP-032", "Pallavi Sinha", "pallavi.sinha@datastraw-ops.io", "+91-98101-10032", "Pod Delta", [], ["CS", "ACC", "NDR"], [4], "2025-06-15", is_backup_pool=True),
    ]
    database.employees.insert_many(employee_defs)
    emps = {e["employee_id"]: str(e["_id"]) for e in database.employees.find({})}

    # Link Pod Leads back to Pods
    database.pods.update_one({"name": "Pod Alpha"}, {"$set": {"lead_employee_id": emps["EMP-021"]}})
    database.pods.update_one({"name": "Pod Beta"}, {"$set": {"lead_employee_id": emps["EMP-022"]}})
    database.pods.update_one({"name": "Pod Gamma"}, {"$set": {"lead_employee_id": emps["EMP-023"]}})
    database.pods.update_one({"name": "Pod Delta"}, {"$set": {"lead_employee_id": emps["EMP-024"]}})

    # 5. Operating Rules (Demonstrating all required rule variants)
    rules_defs = [
        {
            "brand_id": brands["UrbanCart"],
            "schedule_type": "MON_SAT_EXCEPT_HOLIDAYS",
            "working_days": [0, 1, 2, 3, 4, 5],
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [
                {"process_id": procs["CS"], "schedule_type": "365_DAYS", "observe_public_holidays": False, "min_coverage": 1},
                {"process_id": procs["NDR"], "schedule_type": "DAILY_EXCEPT_HOLIDAYS", "observe_public_holidays": True, "min_coverage": 1},
            ],
            "updated_at": now_iso,
        },
        {
            "brand_id": brands["FreshBasket"],
            "schedule_type": "365_DAYS",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "observe_public_holidays": False,
            "allow_staggered_offs": True,
            "process_overrides": [],
            "updated_at": now_iso,
        },
        {
            "brand_id": brands["DailyNeeds"],
            "schedule_type": "DAILY_EXCEPT_HOLIDAYS",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [],
            "updated_at": now_iso,
        },
        {
            "brand_id": brands["ShopSphere"],
            "schedule_type": "DAILY_EXCEPT_HOLIDAYS",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [],
            "updated_at": now_iso,
        },
        {
            "brand_id": brands["StyleNest"],
            "schedule_type": "DAILY_EXCEPT_HOLIDAYS",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [
                {"process_id": procs["CS"], "schedule_type": "365_DAYS", "observe_public_holidays": False, "min_coverage": 2},
                {"process_id": procs["RET"], "schedule_type": "MON_FRI_EXCEPT_HOLIDAYS", "observe_public_holidays": True, "min_coverage": 1},
            ],
            "updated_at": now_iso,
        },
        {
            "brand_id": brands["BeautyBox"],
            "schedule_type": "365_DAYS",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "observe_public_holidays": False,
            "allow_staggered_offs": True,
            "process_overrides": [
                {"process_id": procs["ACC"], "schedule_type": "MON_SAT_EXCEPT_HOLIDAYS", "observe_public_holidays": True, "min_coverage": 1},
            ],
            "updated_at": now_iso,
        },
        {
            "brand_id": brands["LuxeLiving"],
            "schedule_type": "DAILY_EXCEPT_HOLIDAYS",
            "working_days": [0, 1, 2, 3, 4, 5, 6],
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [],
            "updated_at": now_iso,
        },
    ]

    # Default Mon-Sat except holidays for remaining single-resource brands
    covered_rule_brands = {r["brand_id"] for r in rules_defs}
    for b_name, b_id in brands.items():
        if b_id not in covered_rule_brands:
            rules_defs.append(
                {
                    "brand_id": b_id,
                    "schedule_type": "MON_SAT_EXCEPT_HOLIDAYS",
                    "working_days": [0, 1, 2, 3, 4, 5],
                    "observe_public_holidays": True,
                    "allow_staggered_offs": True,
                    "process_overrides": [],
                    "updated_at": now_iso,
                }
            )
    database.operating_rules.insert_many(rules_defs)

    # 6. Public Holidays (Dec 2026 & Jan 2027)
    holiday_defs = [
        {"date": "2026-12-25", "name": "Christmas Day", "type": "Public Holiday", "description": "National Public Holiday"},
        {"date": "2027-01-01", "name": "New Year's Day", "type": "Public Holiday", "description": "National Public Holiday"},
        {"date": "2027-01-26", "name": "Republic Day", "type": "Public Holiday", "description": "National Public Holiday"},
    ]
    database.holidays.insert_many(holiday_defs)

    # 7. Sample Leave Requests & Comp-Offs (Dec 2026)
    leave_defs = [
        {
            "employee_id": emps["EMP-013"],
            "leave_type": "Planned Leave",
            "start_date": "2026-12-18",
            "end_date": "2026-12-19",
            "reason": "Family wedding travel",
            "status": "Approved",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "employee_id": emps["EMP-006"],
            "leave_type": "Casual Leave",
            "start_date": "2026-12-28",
            "end_date": "2026-12-28",
            "reason": "Personal appointment",
            "status": "Approved",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "employee_id": emps["EMP-008"],
            "leave_type": "Comp-Off",
            "start_date": "2026-12-21",
            "end_date": "2026-12-21",
            "reason": "Comp-off for weekend campaign launch",
            "status": "Approved",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "employee_id": emps["EMP-002"],
            "leave_type": "Planned Leave",
            "start_date": "2026-12-22",
            "end_date": "2026-12-23",
            "reason": "Year-end family trip",
            "status": "Pending",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "employee_id": emps["EMP-017"],
            "leave_type": "Sick Leave",
            "start_date": "2026-12-16",
            "end_date": "2026-12-16",
            "reason": "Medical checkup",
            "status": "Pending",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
        {
            "employee_id": emps["EMP-004"],
            "leave_type": "Casual Leave",
            "start_date": "2026-12-14",
            "end_date": "2026-12-14",
            "reason": "Personal errand",
            "status": "Rejected",
            "created_at": now_iso,
            "updated_at": now_iso,
        },
    ]
    database.leaves.insert_many(leave_defs)

    log_activity(
        database,
        "SEED_DATABASE",
        "system",
        None,
        "Seeded database with 4 pods, 4 processes, 15 brands (12 single-resource, 3 multi-resource), and 32 employees.",
        actor="System",
    )

    if generate_initial_roster:
        generate_monthly_roster(database, 12, 2026, auto_assign_backups=False)

    return {
        "pods": database.pods.count_documents({}),
        "processes": database.processes.count_documents({}),
        "brands": database.brands.count_documents({}),
        "employees": database.employees.count_documents({}),
        "operating_rules": database.operating_rules.count_documents({}),
        "holidays": database.holidays.count_documents({}),
        "leaves": database.leaves.count_documents({}),
    }


if __name__ == "__main__":
    summary = seed_database(clear_existing=True, generate_initial_roster=True)
    print("Database seeded successfully:", summary)

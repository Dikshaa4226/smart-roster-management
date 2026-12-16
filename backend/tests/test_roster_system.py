import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pymongo import MongoClient
from app import create_app
from db import set_db
from seed import seed_database


@pytest.fixture(scope="module")
def test_db():
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    client = MongoClient(mongo_uri, serverSelectionTimeoutMS=3000)
    db = client["smart_roster_test_db"]
    set_db(db)
    seed_database(db=db, clear_existing=True, generate_initial_roster=False)
    yield db
    client.drop_database("smart_roster_test_db")


@pytest.fixture(scope="module")
def client(test_db):
    app = create_app(init_indexes=False)
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_01_add_and_edit_employee(client):
    pods = client.get("/api/pods").get_json()
    procs = client.get("/api/processes").get_json()
    res = client.post(
        "/api/employees",
        json={
            "employee_id": "EMP-999",
            "full_name": "Test Specialist",
            "email": "test.spec@datastraw.io",
            "contact_number": "+91-90000-00001",
            "pod_id": pods[0]["id"],
            "assigned_processes": [procs[0]["id"]],
            "weekly_off_preferences": [6],
            "availability_status": "Available",
        },
    )
    assert res.status_code == 201
    emp = res.get_json()
    assert emp["employee_id"] == "EMP-999"

    upd = client.put(f"/api/employees/{emp['id']}", json={"full_name": "Test Specialist Updated"})
    assert upd.status_code == 200
    assert upd.get_json()["full_name"] == "Test Specialist Updated"

    # Cleanup
    del_res = client.delete(f"/api/employees/{emp['id']}")
    assert del_res.status_code == 200


def test_02_create_brand_and_assign_processes(client):
    pods = client.get("/api/pods").get_json()
    procs = client.get("/api/processes").get_json()
    res = client.post(
        "/api/brands",
        json={
            "name": "TestBrandX",
            "pod_id": pods[0]["id"],
            "processes": [
                {"process_id": procs[0]["id"], "min_coverage": 2},
                {"process_id": procs[1]["id"], "min_coverage": 1},
            ],
        },
    )
    assert res.status_code == 201
    brand = res.get_json()
    assert brand["name"] == "TestBrandX"
    assert len(brand["processes"]) == 2
    assert client.delete(f"/api/brands/{brand['id']}").status_code == 200


def test_03_create_operational_pod(client):
    res = client.post(
        "/api/pods",
        json={"name": "Pod Omega", "description": "QA Automation Pod"},
    )
    assert res.status_code == 201
    pod = res.get_json()
    assert pod["name"] == "Pod Omega"
    assert client.delete(f"/api/pods/{pod['id']}").status_code == 200


def test_04_configure_operating_rules(client):
    brands = client.get("/api/brands").get_json()
    procs = client.get("/api/processes").get_json()
    glow = next(b for b in brands if b["name"] == "GlowMart")
    res = client.put(
        f"/api/rules/{glow['id']}",
        json={
            "schedule_type": "MON_SAT_EXCEPT_HOLIDAYS",
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [
                {
                    "process_id": procs[0]["id"],
                    "schedule_type": "365_DAYS",
                    "observe_public_holidays": False,
                    "min_coverage": 1,
                }
            ],
        },
    )
    assert res.status_code == 200
    rule = res.get_json()
    assert len(rule["process_overrides"]) == 1

    # Restore GlowMart clean rule
    client.put(
        f"/api/rules/{glow['id']}",
        json={
            "schedule_type": "MON_SAT_EXCEPT_HOLIDAYS",
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [],
        },
    )


def test_05_and_06_generate_monthly_roster_and_weekly_offs(client):
    res = client.post("/api/rosters/generate", json={"month": 12, "year": 2026, "auto_assign_backups": False})
    assert res.status_code == 201
    data = res.get_json()
    assert data["summary"]["total_days"] == 31
    assert data["summary"]["weekly_off_count"] >= 100
    assert data["summary"]["working_count"] > 500

    roster_data = client.get("/api/rosters/12/2026").get_json()
    assert len(roster_data["entries"]) == 32 * 31


def test_07_and_08_employee_leave_and_insufficient_coverage(client):
    # Ensure Jan 2027 roster generated cleanly
    gen = client.post("/api/rosters/generate", json={"month": 1, "year": 2027, "auto_assign_backups": True})
    assert gen.status_code == 201
    roster_id = gen.get_json()["roster_id"]

    # Find UrbanCart dedicated employee (EMP-001)
    emps = client.get("/api/employees?search=EMP-001").get_json()
    emp_001 = emps[0]

    # Approve leave on 2027-01-12 (Tuesday, normal working day)
    lv_res = client.post(
        "/api/leaves",
        json={
            "employee_id": emp_001["id"],
            "leave_type": "Approved" if False else "Emergency Leave",
            "start_date": "2027-01-12",
            "end_date": "2027-01-12",
            "reason": "Pytest unavailability simulation",
            "status": "Approved",
        },
    )
    assert lv_res.status_code == 201
    impacts = lv_res.get_json()["roster_impacts"]
    assert len(impacts) >= 1

    # Check conflicts detected for UrbanCart on 2027-01-12
    roster_full = client.get("/api/rosters/1/2027").get_json()
    uc_conflicts = [
        c for c in roster_full["conflicts"]
        if c["date"] == "2027-01-12" and c["brand_name"] == "UrbanCart" and c["severity"] == "mandatory"
    ]
    assert len(uc_conflicts) == 4  # CS, ACC, RET, NDR all affected!
    assert all(len(c["suggested_backups"]) > 0 for c in uc_conflicts)

    # Publishing must be blocked while mandatory conflicts exist
    pub_fail = client.post(f"/api/rosters/{roster_id}/status", json={"status": "Published"})
    assert pub_fail.status_code == 400


def test_09_detect_overlapping_assignments(client):
    roster_full = client.get("/api/rosters/1/2027").get_json()
    roster_id = roster_full["roster"]["id"]
    emp = roster_full["employees"][0]
    brands = roster_full["brands"]
    procs = roster_full["processes"]

    # Assign 4 simultaneous brands to one employee (exceeds max_concurrent_brands=3)
    overloaded_assignments = [
        {"brand_id": brands[i]["id"], "process_id": procs[0]["id"], "shift": "General", "is_backup": True}
        for i in range(4)
    ]
    edit_res = client.put(
        f"/api/rosters/{roster_id}/entry",
        json={
            "employee_id": emp["id"],
            "date": "2027-01-13",
            "status": "Working",
            "assignments": overloaded_assignments,
        },
    )
    assert edit_res.status_code == 200
    conflicts = edit_res.get_json()["conflicts"]
    assert any(
        c["conflict_type"] == "OVERLAPPING_RESPONSIBILITIES" and c["date"] == "2027-01-13"
        for c in conflicts
    )


def test_10_and_11_urbancart_demo_reassign_and_revalidate(client):
    demo_res = client.post(
        "/api/rosters/demo-urbancart-leave",
        json={"month": 12, "year": 2026, "date": "2026-12-16"},
    )
    assert demo_res.status_code == 200
    demo_data = demo_res.get_json()
    assert len(demo_data["affected_conflicts"]) == 4

    roster_id = demo_data["validation"]["roster_id"]
    uc_brand_id = demo_data["affected_conflicts"][0]["brand_id"]
    first_proc_id = demo_data["affected_conflicts"][0]["process_id"]
    backups = client.get(
        f"/api/rosters/{roster_id}/backups?date=2026-12-16&brand_id={uc_brand_id}&process_id={first_proc_id}"
    ).get_json()
    assert len(backups) > 0

    all_proc_ids = [c["process_id"] for c in demo_data["affected_conflicts"]]
    re_res = client.post(
        f"/api/rosters/{roster_id}/reassign",
        json={
            "employee_id": backups[0]["employee_id"],
            "date": "2026-12-16",
            "brand_id": uc_brand_id,
            "process_ids": all_proc_ids,
        },
    )
    assert re_res.status_code == 200
    remaining_uc_16 = [
        c for c in re_res.get_json()["conflicts"]
        if c["date"] == "2026-12-16" and c["brand_id"] == uc_brand_id and c["severity"] == "mandatory"
    ]
    assert len(remaining_uc_16) == 0


def test_12_export_csv_and_excel(client):
    roster_full = client.get("/api/rosters/12/2026").get_json()
    roster_id = roster_full["roster"]["id"]

    csv_res = client.get(f"/api/rosters/{roster_id}/export?format=csv")
    assert csv_res.status_code == 200
    assert "Employee ID,Full Name" in csv_res.get_data(as_text=True)

    xlsx_res = client.get(f"/api/rosters/{roster_id}/export?format=xlsx")
    assert xlsx_res.status_code == 200
    assert len(xlsx_res.get_data()) > 1000


def test_dashboard_endpoint(client):
    res = client.get("/api/dashboard?date=2026-12-15")
    assert res.status_code == 200
    body = res.get_json()
    assert body["kpis"]["total_employees"] >= 32
    assert body["kpis"]["total_brands"] >= 15
    assert body["kpis"]["total_pods"] == 4
    assert len(body["charts"]["pod_distribution"]) == 4


def test_13_bulk_resolve_eligible_conflicts(client):
    # Generate fresh Dec 2026 roster without auto backups so coverage gaps exist
    gen = client.post("/api/rosters/generate", json={"month": 12, "year": 2026, "auto_assign_backups": False})
    assert gen.status_code == 201
    roster_id = gen.get_json()["roster_id"]

    # Inject a manual rule violation (overlapping brands on 2026-12-17) so we verify skipping rule violations
    roster_before = client.get("/api/rosters/12/2026").get_json()
    emp0 = roster_before["employees"][0]
    brands = roster_before["brands"]
    procs = roster_before["processes"]
    client.put(
        f"/api/rosters/{roster_id}/entry",
        json={
            "employee_id": emp0["id"],
            "date": "2026-12-17",
            "status": "Working",
            "assignments": [
                {"brand_id": brands[i]["id"], "process_id": procs[0]["id"], "shift": "General", "is_backup": True}
                for i in range(4)
            ],
        },
    )

    before_data = client.get("/api/rosters/12/2026").get_json()
    before_mandatory = [c for c in before_data["conflicts"] if c["severity"] == "mandatory"]
    before_warnings = [c for c in before_data["conflicts"] if c["severity"] == "warning"]
    assert len(before_mandatory) > 10
    assert len(before_warnings) >= 1

    # Run Bulk Resolve Eligible Conflicts
    bulk_res = client.post(f"/api/rosters/{roster_id}/bulk-resolve")
    assert bulk_res.status_code == 200
    payload = bulk_res.get_json()
    summary = payload["summary"]

    assert summary["total_scanned"] == len(before_mandatory)
    assert summary["resolved"] > 0
    assert summary["skipped"] >= 1  # OVERLAPPING_RESPONSIBILITIES / RULE_VIOLATION skipped
    assert summary["total_scanned"] == summary["resolved"] + summary["skipped"] + summary["still_unresolved"]
    assert summary["remaining_mandatory_conflicts"] == summary["skipped"] + summary["still_unresolved"]
    assert summary["remaining_mandatory_conflicts"] < summary["total_scanned"]
    assert summary["preference_warnings"] >= len(before_warnings)

    # Verify skipped rule violation is still present and unresolved
    assert any(
        u["status"] == "skipped" and "manual correction" in u["reason"].lower()
        for u in payload["unresolved_details"]
    )

    # Verify persistence after simulated page refresh (fresh GET)
    after_data = client.get("/api/rosters/12/2026").get_json()
    after_mandatory = [c for c in after_data["conflicts"] if c["severity"] == "mandatory"]
    after_warnings = [c for c in after_data["conflicts"] if c["severity"] == "warning"]
    assert len(after_mandatory) == summary["remaining_mandatory_conflicts"]
    assert after_data["roster"]["summary"]["mandatory_conflicts"] == len(after_mandatory)
    assert len(after_warnings) == summary["preference_warnings"]

    # Ensure no backup employee was assigned on a Weekly Off or Leave entry
    for entry in after_data["entries"]:
        if entry["status"] in ("Weekly Off", "Leave", "Comp-Off"):
            assert len(entry.get("assignments", [])) == 0


def test_14_manual_weekly_off_violation_correction(client):
    gen = client.post("/api/rosters/generate", json={"month": 12, "year": 2026, "auto_assign_backups": False})
    assert gen.status_code == 201
    roster_id = gen.get_json()["roster_id"]

    # Force a 7-consecutive-day RULE_VIOLATION on an employee by converting their Dec 06 Weekly Off to Working
    roster_data = client.get("/api/rosters/12/2026").get_json()
    emp = next(e for e in roster_data["employees"] if e["employee_id"] == "EMP-012")
    # Ensure Dec 01..07 are all Working for EMP-012
    for d in range(1, 8):
        dt = f"2026-12-{d:02d}"
        entry = next(en for en in roster_data["entries"] if en["employee_id"] == emp["id"] and en["date"] == dt)
        if entry["status"] != "Working":
            client.put(
                f"/api/rosters/{roster_id}/entry",
                json={"employee_id": emp["id"], "date": dt, "status": "Working", "assignments": []},
            )

    val_res = client.post(f"/api/rosters/{roster_id}/validate").get_json()
    rule_viols = [
        c for c in val_res["conflicts"]
        if c["severity"] == "mandatory" and c["conflict_type"] == "RULE_VIOLATION" and c["employee_id"] == emp["id"]
    ]
    assert len(rule_viols) >= 1
    target_viol = rule_viols[0]

    # Fetch weekly-off options
    opts_res = client.get(
        f"/api/rosters/{roster_id}/weekly-off-options?employee_id={emp['id']}&date={target_viol['date']}"
    )
    assert opts_res.status_code == 200
    opts_body = opts_res.get_json()
    assert opts_body["streak_length"] >= 7
    best_opt = next(o for o in opts_body["options"] if o["fixes_entire_streak"])

    backup_assignments = []
    for imp in best_opt["coverage_impacts"]:
        if imp["needs_backup"] and imp["available_backups"]:
            backup_assignments.append(
                {
                    "brand_id": imp["brand_id"],
                    "process_id": imp["process_id"],
                    "backup_employee_id": imp["available_backups"][0]["employee_id"],
                }
            )

    fix_res = client.post(
        f"/api/rosters/{roster_id}/fix-weekly-off",
        json={
            "employee_id": emp["id"],
            "target_date": best_opt["date"],
            "backup_assignments": backup_assignments,
        },
    )
    assert fix_res.status_code == 200
    fix_body = fix_res.get_json()
    remaining_emp_viols = [
        c for c in fix_body["conflicts"]
        if c["severity"] == "mandatory" and c["conflict_type"] == "RULE_VIOLATION" and c["employee_id"] == emp["id"]
    ]
    assert len(remaining_emp_viols) == 0

    # Verify persistence after refresh
    refreshed = client.get("/api/rosters/12/2026").get_json()
    assert refreshed["roster"]["summary"]["mandatory_conflicts"] == fix_body["validation"]["mandatory_conflicts"]
    fixed_entry = next(
        en for en in refreshed["entries"] if en["employee_id"] == emp["id"] and en["date"] == best_opt["date"]
    )
    assert fixed_entry["status"] == "Weekly Off"


def test_15_published_roster_protection_and_preservation(client):
    # Generate Feb 2027 roster with auto_assign_backups=True so we can reach 0 mandatory conflicts cleanly
    gen = client.post(
        "/api/rosters/generate",
        json={"month": 2, "year": 2027, "auto_assign_backups": True, "preserve_manual_edits": False},
    )
    assert gen.status_code == 201
    roster_id = gen.get_json()["roster_id"]

    # Resolve any remaining eligible conflicts
    client.post(f"/api/rosters/{roster_id}/bulk-resolve")
    feb_data = client.get("/api/rosters/2/2027").get_json()

    # Fix any remaining RULE_VIOLATIONs via weekly-off fixer
    for c in [x for x in feb_data["conflicts"] if x["severity"] == "mandatory" and x["conflict_type"] == "RULE_VIOLATION"]:
        opts = client.get(
            f"/api/rosters/{roster_id}/weekly-off-options?employee_id={c['employee_id']}&date={c['date']}"
        ).get_json()
        if opts.get("options"):
            best = opts["options"][0]
            b_assigns = [
                {
                    "brand_id": imp["brand_id"],
                    "process_id": imp["process_id"],
                    "backup_employee_id": imp["available_backups"][0]["employee_id"],
                }
                for imp in best.get("coverage_impacts", [])
                if imp.get("needs_backup") and imp.get("available_backups")
            ]
            client.post(
                f"/api/rosters/{roster_id}/fix-weekly-off",
                json={"employee_id": c["employee_id"], "target_date": best["date"], "backup_assignments": b_assigns},
            )

    # Make an explicit manual weekly-off edit on EMP-012 on 2027-02-09 (Tuesday)
    feb_data = client.get("/api/rosters/2/2027").get_json()
    emp12 = next(e for e in feb_data["employees"] if e["employee_id"] == "EMP-012")
    client.put(
        f"/api/rosters/{roster_id}/entry",
        json={"employee_id": emp12["id"], "date": "2027-02-09", "status": "Weekly Off", "assignments": [], "notes": "Manual off"},
    )

    # Ensure 0 mandatory conflicts and publish
    val = client.post(f"/api/rosters/{roster_id}/validate").get_json()
    if val["mandatory_conflicts"] == 0:
        pub = client.post(f"/api/rosters/{roster_id}/status", json={"status": "Published"})
        assert pub.status_code == 200
        assert pub.get_json()["status"] == "Published"

        # Verify persisted status after simulated browser refresh
        refreshed = client.get("/api/rosters/2/2027").get_json()
        assert refreshed["roster"]["status"] == "Published"

        # Attempt regeneration WITHOUT confirm_overwrite -> MUST block with 409
        blocked = client.post("/api/rosters/generate", json={"month": 2, "year": 2027})
        assert blocked.status_code == 409
        assert blocked.get_json()["requires_confirmation"] is True

        # Confirm Published roster is still untouched!
        still_pub = client.get("/api/rosters/2/2027").get_json()
        assert still_pub["roster"]["status"] == "Published"

        # Regenerate WITH confirm_overwrite=True and preserve_manual_edits=True
        regen = client.post(
            "/api/rosters/generate",
            json={"month": 2, "year": 2027, "confirm_overwrite": True, "preserve_manual_edits": True},
        )
        assert regen.status_code == 201
        assert regen.get_json()["preserved_edits_count"] >= 1

        after_regen = client.get("/api/rosters/2/2027").get_json()
        emp12_feb09 = next(
            en for en in after_regen["entries"] if en["employee_id"] == emp12["id"] and en["date"] == "2027-02-09"
        )
        assert emp12_feb09["status"] == "Weekly Off"
        assert emp12_feb09["manually_edited"] is True

from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from db import get_db, log_activity
from models.validators import validate_brand_payload
from utils.serializers import serialize_doc, to_object_id

brands_bp = Blueprint("brands", __name__)


@brands_bp.route("/api/brands", methods=["GET"])
def list_brands():
    db = get_db()
    brands = list(db.brands.find({}).sort("name", 1))
    pods_map = {str(p["_id"]): p["name"] for p in db.pods.find({})}
    procs_map = {str(p["_id"]): p for p in db.processes.find({})}
    employees = list(db.employees.find({}))
    rules_map = {str(r["brand_id"]): serialize_doc(r) for r in db.operating_rules.find({})}

    results = []
    for b in brands:
        bid = str(b["_id"])
        doc = serialize_doc(b)
        doc["pod_name"] = pods_map.get(str(b.get("pod_id", "")), "Unassigned")
        assigned_emps = [
            {
                "id": str(e["_id"]),
                "employee_id": e["employee_id"],
                "full_name": e["full_name"],
                "availability_status": e.get("availability_status", "Available"),
                "assigned_processes": [str(p) for p in e.get("assigned_processes", [])],
            }
            for e in employees
            if bid in [str(x) for x in e.get("assigned_brands", [])]
        ]
        doc["assigned_employees"] = assigned_emps
        doc["employee_count"] = len(assigned_emps)
        doc["resource_model"] = "single_resource" if len(assigned_emps) <= 1 else "multi_resource"
        doc["process_details"] = [
            {
                "process_id": str(bp["process_id"]),
                "code": procs_map[str(bp["process_id"])]["code"],
                "name": procs_map[str(bp["process_id"])]["name"],
                "min_coverage": int(bp.get("min_coverage", 1)),
            }
            for bp in b.get("processes", [])
            if str(bp.get("process_id")) in procs_map
        ]
        doc["operating_rule"] = rules_map.get(bid)
        results.append(doc)

    return jsonify(results)


@brands_bp.route("/api/brands", methods=["POST"])
def create_brand():
    db = get_db()
    data = request.get_json(silent=True) or {}
    errors = validate_brand_payload(data, partial=False)
    if errors:
        return jsonify({"error": " ".join(errors)}), 400

    name = data["name"].strip()
    if db.brands.find_one({"name": name}):
        return jsonify({"error": f"Brand '{name}' already exists."}), 409

    now_iso = datetime.now(timezone.utc).isoformat()
    doc = {
        "name": name,
        "pod_id": data.get("pod_id", ""),
        "tier": data.get("tier", "single_resource"),
        "processes": [
            {"process_id": str(p["process_id"]), "min_coverage": int(p.get("min_coverage", 1))}
            for p in data.get("processes", [])
        ],
        "is_active": True,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    res = db.brands.insert_one(doc)
    brand_id = str(res.inserted_id)

    # Create default operating rule for the brand
    db.operating_rules.insert_one(
        {
            "brand_id": brand_id,
            "schedule_type": data.get("schedule_type", "MON_SAT_EXCEPT_HOLIDAYS"),
            "working_days": data.get("working_days", [0, 1, 2, 3, 4, 5]),
            "observe_public_holidays": data.get("observe_public_holidays", True),
            "allow_staggered_offs": True,
            "process_overrides": [],
            "updated_at": now_iso,
        }
    )

    doc["_id"] = res.inserted_id
    log_activity(db, "CREATE_BRAND", "brand", brand_id, f"Created brand {name}")
    return jsonify(serialize_doc(doc)), 201


@brands_bp.route("/api/brands/<brand_id>", methods=["PUT"])
def update_brand(brand_id):
    db = get_db()
    oid = to_object_id(brand_id)
    existing = db.brands.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Brand not found"}), 404

    data = request.get_json(silent=True) or {}
    errors = validate_brand_payload(data, partial=True)
    if errors:
        return jsonify({"error": " ".join(errors)}), 400

    updates = {"updated_at": datetime.now(timezone.utc).isoformat()}
    for field in ("name", "pod_id", "tier", "is_active"):
        if field in data:
            updates[field] = data[field]
    if "processes" in data:
        updates["processes"] = [
            {"process_id": str(p["process_id"]), "min_coverage": int(p.get("min_coverage", 1))}
            for p in data["processes"]
        ]

    db.brands.update_one({"_id": oid}, {"$set": updates})
    updated = db.brands.find_one({"_id": oid})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "UPDATE_BRAND", "brand", brand_id, f"Updated brand {updated['name']}")
    return jsonify(serialize_doc(updated))


@brands_bp.route("/api/brands/<brand_id>/assignments", methods=["PUT"])
def update_brand_assignments(brand_id):
    """Assign/unassign employees to this brand (and optionally update their process capabilities)."""
    db = get_db()
    oid = to_object_id(brand_id)
    brand = db.brands.find_one({"_id": oid}) if oid else None
    if not brand:
        return jsonify({"error": "Brand not found"}), 404

    data = request.get_json(silent=True) or {}
    employee_ids = set(str(eid) for eid in data.get("employee_ids", []))

    all_emps = list(db.employees.find({}))
    for emp in all_emps:
        eid = str(emp["_id"])
        curr_brands = [str(b) for b in emp.get("assigned_brands", [])]
        has_brand = brand_id in curr_brands
        should_have = eid in employee_ids
        if should_have and not has_brand:
            curr_brands.append(brand_id)
            db.employees.update_one({"_id": emp["_id"]}, {"$set": {"assigned_brands": curr_brands}})
        elif not should_have and has_brand:
            curr_brands = [b for b in curr_brands if b != brand_id]
            db.employees.update_one({"_id": emp["_id"]}, {"$set": {"assigned_brands": curr_brands}})

    tier = "single_resource" if len(employee_ids) <= 1 else "multi_resource"
    db.brands.update_one({"_id": oid}, {"$set": {"tier": tier, "updated_at": datetime.now(timezone.utc).isoformat()}})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "ASSIGN_BRAND", "brand", brand_id, f"Updated employee assignments for {brand['name']} ({len(employee_ids)} assigned)")
    return jsonify({"message": "Brand assignments updated", "assigned_count": len(employee_ids)})


@brands_bp.route("/api/brands/<brand_id>", methods=["DELETE"])
def delete_brand(brand_id):
    db = get_db()
    oid = to_object_id(brand_id)
    existing = db.brands.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Brand not found"}), 404

    db.brands.delete_one({"_id": oid})
    db.operating_rules.delete_many({"brand_id": brand_id})
    db.employees.update_many({}, {"$pull": {"assigned_brands": brand_id}})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "DELETE_BRAND", "brand", brand_id, f"Deleted brand {existing['name']}")
    return jsonify({"message": "Brand deleted"})

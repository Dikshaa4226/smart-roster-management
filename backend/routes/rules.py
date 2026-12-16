from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from db import get_db, log_activity
from models.validators import validate_rule_payload
from utils.serializers import serialize_doc, to_object_id

rules_bp = Blueprint("rules", __name__)


@rules_bp.route("/api/rules", methods=["GET"])
def list_rules():
    db = get_db()
    brands = list(db.brands.find({}).sort("name", 1))
    procs_map = {str(p["_id"]): serialize_doc(p) for p in db.processes.find({})}
    rules_map = {str(r["brand_id"]): serialize_doc(r) for r in db.operating_rules.find({})}

    results = []
    for b in brands:
        bid = str(b["_id"])
        rule = rules_map.get(bid) or {
            "brand_id": bid,
            "schedule_type": "MON_SAT_EXCEPT_HOLIDAYS",
            "working_days": [0, 1, 2, 3, 4, 5],
            "observe_public_holidays": True,
            "allow_staggered_offs": True,
            "process_overrides": [],
        }
        brand_procs = []
        for bp in b.get("processes", []):
            pid = str(bp["process_id"])
            p_info = procs_map.get(pid)
            if p_info:
                brand_procs.append(
                    {
                        "process_id": pid,
                        "code": p_info["code"],
                        "name": p_info["name"],
                        "min_coverage": int(bp.get("min_coverage", 1)),
                    }
                )
        results.append(
            {
                "brand_id": bid,
                "brand_name": b["name"],
                "tier": b.get("tier", "single_resource"),
                "processes": brand_procs,
                "rule": rule,
            }
        )
    return jsonify(results)


@rules_bp.route("/api/rules/<brand_id>", methods=["PUT"])
def update_rule(brand_id):
    db = get_db()
    b_oid = to_object_id(brand_id)
    brand = db.brands.find_one({"_id": b_oid}) if b_oid else None
    if not brand:
        return jsonify({"error": "Brand not found"}), 404

    data = request.get_json(silent=True) or {}
    errors = validate_rule_payload(data)
    if errors:
        return jsonify({"error": " ".join(errors)}), 400

    sched_type = data.get("schedule_type", "MON_SAT_EXCEPT_HOLIDAYS")
    default_days_map = {
        "365_DAYS": [0, 1, 2, 3, 4, 5, 6],
        "DAILY_EXCEPT_HOLIDAYS": [0, 1, 2, 3, 4, 5, 6],
        "MON_SAT_EXCEPT_HOLIDAYS": [0, 1, 2, 3, 4, 5],
        "MON_FRI_EXCEPT_HOLIDAYS": [0, 1, 2, 3, 4],
    }
    working_days = data.get("working_days", default_days_map.get(sched_type, [0, 1, 2, 3, 4, 5]))
    obs_hol = data.get("observe_public_holidays", sched_type != "365_DAYS")

    now_iso = datetime.now(timezone.utc).isoformat()
    rule_doc = {
        "brand_id": brand_id,
        "schedule_type": sched_type,
        "working_days": working_days,
        "observe_public_holidays": bool(obs_hol),
        "allow_staggered_offs": bool(data.get("allow_staggered_offs", True)),
        "process_overrides": data.get("process_overrides", []),
        "updated_at": now_iso,
    }
    db.operating_rules.update_one({"brand_id": brand_id}, {"$set": rule_doc}, upsert=True)

    # Sync min_coverage updates back to brand.processes if provided
    if "process_min_coverage" in data and isinstance(data["process_min_coverage"], dict):
        new_procs = []
        for bp in brand.get("processes", []):
            pid = str(bp["process_id"])
            mc = int(data["process_min_coverage"].get(pid, bp.get("min_coverage", 1)))
            new_procs.append({"process_id": pid, "min_coverage": max(1, mc)})
        db.brands.update_one({"_id": b_oid}, {"$set": {"processes": new_procs, "updated_at": now_iso}})

    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "UPDATE_RULE", "operating_rule", brand_id, f"Updated operating rules for {brand['name']} ({sched_type})")
    updated = db.operating_rules.find_one({"brand_id": brand_id})
    return jsonify(serialize_doc(updated))

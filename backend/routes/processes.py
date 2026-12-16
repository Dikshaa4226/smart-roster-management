from flask import Blueprint, request, jsonify
from db import get_db, log_activity
from utils.serializers import serialize_doc, to_object_id

processes_bp = Blueprint("processes", __name__)


@processes_bp.route("/api/processes", methods=["GET"])
def list_processes():
    db = get_db()
    procs = list(db.processes.find({}).sort("code", 1))
    brands = list(db.brands.find({}))
    employees = list(db.employees.find({}))

    results = []
    for p in procs:
        pid = str(p["_id"])
        doc = serialize_doc(p)
        doc["brand_count"] = sum(
            1 for b in brands if any(str(bp.get("process_id")) == pid for bp in b.get("processes", []))
        )
        doc["employee_count"] = sum(
            1 for e in employees if pid in [str(x) for x in e.get("assigned_processes", [])]
        )
        results.append(doc)
    return jsonify(results)


@processes_bp.route("/api/processes", methods=["POST"])
def create_process():
    db = get_db()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    code = (data.get("code") or "").strip().upper()
    if not name or not code:
        return jsonify({"error": "name and code are required."}), 400
    if db.processes.find_one({"code": code}):
        return jsonify({"error": f"Process code '{code}' already exists."}), 409

    doc = {
        "name": name,
        "code": code,
        "description": data.get("description", ""),
        "default_min_coverage": int(data.get("default_min_coverage", 1)),
        "color": data.get("color", "#2563EB"),
    }
    res = db.processes.insert_one(doc)
    doc["_id"] = res.inserted_id
    log_activity(db, "CREATE_PROCESS", "process", res.inserted_id, f"Created process {name} ({code})")
    return jsonify(serialize_doc(doc)), 201


@processes_bp.route("/api/processes/<proc_id>", methods=["PUT"])
def update_process(proc_id):
    db = get_db()
    oid = to_object_id(proc_id)
    existing = db.processes.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Process not found"}), 404

    data = request.get_json(silent=True) or {}
    updates = {}
    for field in ("name", "code", "description", "color"):
        if field in data:
            updates[field] = data[field].strip().upper() if field == "code" else data[field]
    if "default_min_coverage" in data:
        updates["default_min_coverage"] = max(1, int(data["default_min_coverage"]))

    db.processes.update_one({"_id": oid}, {"$set": updates})
    updated = db.processes.find_one({"_id": oid})
    log_activity(db, "UPDATE_PROCESS", "process", proc_id, f"Updated process {updated['name']} ({updated['code']})")
    return jsonify(serialize_doc(updated))


@processes_bp.route("/api/processes/<proc_id>", methods=["DELETE"])
def delete_process(proc_id):
    db = get_db()
    oid = to_object_id(proc_id)
    existing = db.processes.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Process not found"}), 404

    db.processes.delete_one({"_id": oid})
    db.brands.update_many({}, {"$pull": {"processes": {"process_id": proc_id}}})
    db.employees.update_many({}, {"$pull": {"assigned_processes": proc_id}})
    log_activity(db, "DELETE_PROCESS", "process", proc_id, f"Deleted process {existing['name']}")
    return jsonify({"message": "Process deleted"})

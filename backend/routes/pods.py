from datetime import datetime, timezone
from flask import Blueprint, request, jsonify
from db import get_db, log_activity
from utils.serializers import serialize_doc, to_object_id

pods_bp = Blueprint("pods", __name__)


@pods_bp.route("/api/pods", methods=["GET"])
def list_pods():
    db = get_db()
    pods = list(db.pods.find({}).sort("name", 1))
    employees = list(db.employees.find({}).sort("employee_id", 1))
    emp_map = {str(e["_id"]): e for e in employees}
    brands = list(db.brands.find({}))
    procs_map = {str(p["_id"]): p for p in db.processes.find({})}

    results = []
    for pod in pods:
        pid = str(pod["_id"])
        doc = serialize_doc(pod)
        lead_id = str(pod.get("lead_employee_id") or "")
        lead = emp_map.get(lead_id)
        doc["lead_name"] = lead["full_name"] if lead else "Unassigned"
        doc["lead_emp_code"] = lead["employee_id"] if lead else None

        pod_emps = [
            {
                "id": str(e["_id"]),
                "employee_id": e["employee_id"],
                "full_name": e["full_name"],
                "availability_status": e.get("availability_status", "Available"),
                "is_pod_lead": e.get("is_pod_lead", False),
                "is_backup_pool": e.get("is_backup_pool", False),
                "assigned_brands": [str(b) for b in e.get("assigned_brands", [])],
            }
            for e in employees
            if str(e.get("pod_id", "")) == pid
        ]
        doc["employees"] = pod_emps
        doc["employee_count"] = len(pod_emps)

        pod_brands = [b for b in brands if str(b.get("pod_id", "")) == pid]
        doc["brands"] = [{"id": str(b["_id"]), "name": b["name"], "tier": b.get("tier", "single_resource")} for b in pod_brands]

        # Unique processes covered in this pod
        proc_ids = set()
        for b in pod_brands:
            for bp in b.get("processes", []):
                proc_ids.add(str(bp.get("process_id")))
        doc["processes"] = [
            {"id": pr_id, "code": procs_map[pr_id]["code"], "name": procs_map[pr_id]["name"]}
            for pr_id in proc_ids
            if pr_id in procs_map
        ]
        results.append(doc)

    return jsonify(results)


@pods_bp.route("/api/pods", methods=["POST"])
def create_pod():
    db = get_db()
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Pod name is required."}), 400
    if db.pods.find_one({"name": name}):
        return jsonify({"error": f"Pod '{name}' already exists."}), 409

    now_iso = datetime.now(timezone.utc).isoformat()
    doc = {
        "name": name,
        "description": data.get("description", ""),
        "lead_employee_id": data.get("lead_employee_id") or None,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    res = db.pods.insert_one(doc)
    pod_id = str(res.inserted_id)

    if doc["lead_employee_id"]:
        lead_oid = to_object_id(doc["lead_employee_id"])
        if lead_oid:
            db.employees.update_one({"_id": lead_oid}, {"$set": {"pod_id": pod_id, "is_pod_lead": True}})

    for emp_id in data.get("employee_ids", []):
        e_oid = to_object_id(emp_id)
        if e_oid:
            db.employees.update_one({"_id": e_oid}, {"$set": {"pod_id": pod_id}})

    doc["_id"] = res.inserted_id
    log_activity(db, "CREATE_POD", "pod", pod_id, f"Created operational pod {name}")
    return jsonify(serialize_doc(doc)), 201


@pods_bp.route("/api/pods/<pod_id>", methods=["PUT"])
def update_pod(pod_id):
    db = get_db()
    oid = to_object_id(pod_id)
    existing = db.pods.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Pod not found"}), 404

    data = request.get_json(silent=True) or {}
    updates = {"updated_at": datetime.now(timezone.utc).isoformat()}
    if "name" in data and data["name"].strip():
        updates["name"] = data["name"].strip()
    if "description" in data:
        updates["description"] = data["description"]

    if "lead_employee_id" in data:
        old_lead = existing.get("lead_employee_id")
        if old_lead and old_lead != data["lead_employee_id"]:
            old_oid = to_object_id(old_lead)
            if old_oid:
                db.employees.update_one({"_id": old_oid}, {"$set": {"is_pod_lead": False}})
        new_lead = data["lead_employee_id"] or None
        updates["lead_employee_id"] = new_lead
        if new_lead:
            new_oid = to_object_id(new_lead)
            if new_oid:
                db.employees.update_one({"_id": new_oid}, {"$set": {"pod_id": pod_id, "is_pod_lead": True}})

    if "employee_ids" in data:
        target_ids = {str(eid) for eid in data["employee_ids"]}
        if updates.get("lead_employee_id"):
            target_ids.add(str(updates["lead_employee_id"]))
        # Unassign employees removed from this pod
        db.employees.update_many(
            {"pod_id": pod_id, "_id": {"$nin": [to_object_id(x) for x in target_ids if to_object_id(x)]}},
            {"$set": {"pod_id": ""}},
        )
        # Assign selected employees to this pod
        for eid in target_ids:
            e_oid = to_object_id(eid)
            if e_oid:
                db.employees.update_one({"_id": e_oid}, {"$set": {"pod_id": pod_id}})

    db.pods.update_one({"_id": oid}, {"$set": updates})
    updated = db.pods.find_one({"_id": oid})
    db.rosters.update_many({}, {"$set": {"is_stale": True}})
    log_activity(db, "UPDATE_POD", "pod", pod_id, f"Updated pod {updated['name']}")
    return jsonify(serialize_doc(updated))


@pods_bp.route("/api/pods/<pod_id>", methods=["DELETE"])
def delete_pod(pod_id):
    db = get_db()
    oid = to_object_id(pod_id)
    existing = db.pods.find_one({"_id": oid}) if oid else None
    if not existing:
        return jsonify({"error": "Pod not found"}), 404

    db.pods.delete_one({"_id": oid})
    db.employees.update_many({"pod_id": pod_id}, {"$set": {"pod_id": "", "is_pod_lead": False}})
    db.brands.update_many({"pod_id": pod_id}, {"$set": {"pod_id": ""}})
    log_activity(db, "DELETE_POD", "pod", pod_id, f"Deleted pod {existing['name']}")
    return jsonify({"message": "Pod deleted"})

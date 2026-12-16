from datetime import datetime, timezone
from pymongo import MongoClient, ASCENDING, DESCENDING
from config import Config

_client = None
_db = None


def get_client():
    global _client
    if _client is None:
        _client = MongoClient(Config.MONGO_URI, serverSelectionTimeoutMS=5000)
    return _client


def get_db():
    global _db
    if _db is None:
        _db = get_client()[Config.MONGO_DB_NAME]
    return _db


def set_db(db_instance):
    """Override the database instance (used by automated tests)."""
    global _db
    _db = db_instance


def ensure_indexes(db=None):
    database = db if db is not None else get_db()
    database.employees.create_index([("employee_id", ASCENDING)], unique=True)
    database.employees.create_index([("pod_id", ASCENDING)])
    database.brands.create_index([("name", ASCENDING)], unique=True)
    database.processes.create_index([("code", ASCENDING)], unique=True)
    database.pods.create_index([("name", ASCENDING)], unique=True)
    database.operating_rules.create_index([("brand_id", ASCENDING)], unique=True)
    database.holidays.create_index([("date", ASCENDING)], unique=True)
    database.leaves.create_index([("employee_id", ASCENDING), ("start_date", ASCENDING)])
    database.rosters.create_index([("year", DESCENDING), ("month", DESCENDING)], unique=True)
    database.roster_entries.create_index(
        [("roster_id", ASCENDING), ("employee_id", ASCENDING), ("date", ASCENDING)],
        unique=True,
    )
    database.roster_entries.create_index([("roster_id", ASCENDING), ("date", ASCENDING)])
    database.conflicts.create_index([("roster_id", ASCENDING), ("date", ASCENDING)])
    database.activity_logs.create_index([("created_at", DESCENDING)])


def log_activity(db, action, entity_type, entity_id, description, actor="Operations Manager"):
    """Record an operational event in activity_logs for the dashboard feed."""
    db.activity_logs.insert_one(
        {
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id) if entity_id else None,
            "description": description,
            "actor": actor,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )

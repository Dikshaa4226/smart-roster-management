from bson import ObjectId
from bson.errors import InvalidId


def to_object_id(value):
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(str(value))
    except (InvalidId, TypeError):
        return None


def serialize_doc(doc):
    """Convert MongoDB document with _id ObjectId into JSON-friendly dict with 'id'."""
    if doc is None:
        return None
    result = {}
    for key, val in doc.items():
        if key == "_id":
            result["id"] = str(val)
        elif isinstance(val, ObjectId):
            result[key] = str(val)
        elif isinstance(val, list):
            result[key] = [
                serialize_doc(item) if isinstance(item, dict) else (str(item) if isinstance(item, ObjectId) else item)
                for item in val
            ]
        elif isinstance(val, dict):
            result[key] = serialize_doc(val)
        else:
            result[key] = val
    return result


def serialize_list(docs):
    return [serialize_doc(d) for d in docs]

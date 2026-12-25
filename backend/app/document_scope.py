from bson import ObjectId

from backend.app.schemas import HubScope


def document_scope_filter(hub: HubScope, user_id: ObjectId) -> dict:
    if hub == "university":
        return {
            "hub_scope": "university",
            "s3_key": {"$regex": "^university-data-hub/"},
        }
    return {
        "$or": [
            {"hub_scope": "personal", "owner_user_id": user_id},
            {"hub_scope": {"$exists": False}, "uploaded_by": user_id},
        ]
    }


def document_belongs_to_user(document: dict, user_id: ObjectId) -> bool:
    if document.get("hub_scope") == "university":
        return False
    owner_user_id = document.get("owner_user_id") or document.get("uploaded_by")
    return owner_user_id == user_id

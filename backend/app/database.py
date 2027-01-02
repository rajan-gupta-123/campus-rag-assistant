from functools import lru_cache

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from backend.app.config import get_settings


@lru_cache
def get_mongo_client() -> MongoClient:
    uri = get_settings().mongo_uri
    if not uri:
        raise RuntimeError("MONGODB_URI is not configured")
    return MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)


def get_database() -> Database:
    return get_mongo_client().get_database(get_settings().mongo_database)


def ensure_indexes() -> None:
    database = get_database()
    database.users.create_index([("email", ASCENDING)], unique=True)
    database.users.create_index(
        [("approval_status", ASCENDING), ("created_at", DESCENDING)]
    )
    database.documents.create_index([("uploaded_at", DESCENDING)])
    database.documents.create_index(
        [("ingestion_status", ASCENDING), ("uploaded_at", DESCENDING)]
    )
    database.documents.create_index(
        [("logical_document_id", ASCENDING), ("version", ASCENDING)],
        unique=True,
    )
    database.documents.create_index(
        [("hub_scope", ASCENDING), ("owner_user_id", ASCENDING), ("uploaded_at", DESCENDING)]
    )
    database.ingestion_jobs.create_index(
        [("document_id", ASCENDING), ("created_at", DESCENDING)]
    )
    database.ingestion_jobs.create_index(
        [("status", ASCENDING), ("created_at", ASCENDING)]
    )
    database.ingestion_jobs.create_index("active_key", unique=True, sparse=True)
    database.support_requests.create_index([("created_at", DESCENDING)])
    database.chat_feedback.create_index(
        [("hub_scope", ASCENDING), ("created_at", DESCENDING)]
    )

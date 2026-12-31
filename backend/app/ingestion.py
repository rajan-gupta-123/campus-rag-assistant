from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException, status
from pymongo.errors import DuplicateKeyError

from backend.app.database import get_database

STAGES = (
    "download",
    "document_loading",
    "preprocessing",
    "chunking",
    "embedding",
    "vector_storage",
    "finalization",
)


def job_response(job: dict) -> dict:
    return {
        "job_id": str(job["_id"]),
        "document_id": str(job["document_id"]),
        "status": job["status"],
        "current_stage": job.get("current_stage"),
        "status_message": job.get("status_message"),
        "progress": job.get("progress", 0),
        "stages": job["stages"],
        "total_chunks": job.get("total_chunks", 0),
        "error_message": job.get("error_message"),
        "created_at": job["created_at"].isoformat(),
        "completed_at": job["completed_at"].isoformat() if job.get("completed_at") else None,
    }


def enqueue_ingestion(
    document: dict,
    user_id: ObjectId,
    retry_of: ObjectId | None = None,
) -> dict:
    database = get_database()
    now = datetime.now(timezone.utc)
    job_id = ObjectId()
    job = {
        "_id": job_id,
        "document_id": document["_id"],
        "document_version": document["version"],
        "hub_scope": document.get("hub_scope", "personal"),
        "owner_user_id": document.get("owner_user_id", document.get("uploaded_by")),
        "triggered_by": user_id,
        "status": "queued",
        "current_stage": None,
        "status_message": None,
        "progress": 0,
        "stages": [
            {"name": name, "status": "pending", "duration_ms": None}
            for name in STAGES
        ],
        "total_chunks": 0,
        "error_message": None,
        "retry_of": retry_of,
        "active_key": f"{document['_id']}:{document['version']}",
        "created_at": now,
        "updated_at": now,
        "started_at": None,
        "completed_at": None,
    }
    try:
        database.ingestion_jobs.insert_one(job)
    except DuplicateKeyError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An ingestion job is already queued or running for this document",
        ) from error
    updated = database.documents.update_one(
        {"_id": document["_id"], "upload_status": "uploaded"},
        {"$set": {"ingestion_status": "queued", "updated_at": now}},
    )
    if updated.modified_count != 1:
        database.ingestion_jobs.delete_one({"_id": job_id})
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Document is no longer eligible for ingestion",
        )
    return job

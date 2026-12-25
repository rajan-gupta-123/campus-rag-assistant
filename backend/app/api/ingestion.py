from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.app.database import get_database
from backend.app.document_scope import document_scope_filter
from backend.app.dependencies import current_user
from backend.app.ingestion import enqueue_ingestion, job_response
from backend.app.schemas import HubScope, IngestionStartRequest

router = APIRouter(tags=["ingestion"])


def _require_ingestion_access(hub: HubScope, user: dict) -> None:
    if hub == "university" and user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")


def _find_scoped_job(job_id: ObjectId, hub: HubScope, user: dict):
    database = get_database()
    job = database.ingestion_jobs.find_one({"_id": job_id})
    if job is None:
        return None
    document = database.documents.find_one(
        {
            "$and": [
                {"_id": job["document_id"]},
                document_scope_filter(hub, user["_id"]),
            ]
        }
    )
    return job if document is not None else None


@router.post("/ingestion/start", status_code=status.HTTP_202_ACCEPTED)
def start_ingestion(payload: IngestionStartRequest, user=Depends(current_user)):
    _require_ingestion_access(payload.hub, user)
    try:
        document_id = ObjectId(payload.document_id)
    except InvalidId as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found") from error
    document = get_database().documents.find_one(
        {
            "$and": [
                {
                    "_id": document_id,
                    "upload_status": "uploaded",
                    "ingestion_status": {"$in": ["pending", "failed"]},
                },
                document_scope_filter(payload.hub, user["_id"]),
            ]
        }
    )
    if document is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Document is not eligible for ingestion")
    return job_response(enqueue_ingestion(document, user["_id"]))


@router.get("/ingestion/{job_id}/status")
def ingestion_status(
    job_id: str,
    hub: HubScope = Query("personal"),
    user=Depends(current_user),
):
    _require_ingestion_access(hub, user)
    try:
        object_id = ObjectId(job_id)
    except InvalidId as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingestion job not found") from error
    job = _find_scoped_job(object_id, hub, user)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingestion job not found")
    return job_response(job)


@router.get("/ingestion")
def list_ingestion_jobs(
    hub: HubScope = Query("personal"),
    user=Depends(current_user),
):
    _require_ingestion_access(hub, user)
    database = get_database()
    documents = database.documents.find(
        document_scope_filter(hub, user["_id"]),
        {"_id": 1},
    )
    document_ids = [document["_id"] for document in documents]
    jobs = database.ingestion_jobs.find(
        {"document_id": {"$in": document_ids}}
    ).sort("created_at", -1).limit(50)
    return {"jobs": [job_response(job) for job in jobs]}


@router.post("/ingestion/{job_id}/retry", status_code=status.HTTP_202_ACCEPTED)
def retry_ingestion(
    job_id: str,
    hub: HubScope = Query("personal"),
    user=Depends(current_user),
):
    _require_ingestion_access(hub, user)
    try:
        object_id = ObjectId(job_id)
    except InvalidId as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingestion job not found") from error
    previous = _find_scoped_job(object_id, hub, user)
    if previous is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingestion job not found")
    if previous["status"] != "failed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Only failed jobs can be retried")
    document = get_database().documents.find_one(
        {
            "$and": [
                {
                    "_id": previous["document_id"],
                    "upload_status": "uploaded",
                    "ingestion_status": "failed",
                },
                document_scope_filter(hub, user["_id"]),
            ]
        }
    )
    if document is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Document is not eligible for retry")
    return job_response(enqueue_ingestion(document, user["_id"], retry_of=object_id))

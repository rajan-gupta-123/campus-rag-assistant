import hashlib
import io
import logging
import unicodedata
import zipfile
from datetime import datetime, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from qdrant_client import models

from backend.app.config import get_settings
from backend.app.database import get_database
from backend.app.document_scope import document_belongs_to_user, document_scope_filter
from backend.app.dependencies import current_user
from backend.app.schemas import HubScope
from backend.app.services import get_qdrant_client, get_s3_client

logger = logging.getLogger(__name__)
router = APIRouter(tags=["documents"])


def document_response(document: dict) -> dict:
    return {
        "document_id": str(document["_id"]),
        "filename": document["filename"],
        "file_type": document["file_type"],
        "file_size_bytes": document["file_size_bytes"],
        "upload_status": document["upload_status"],
        "ingestion_status": document["ingestion_status"],
        "version": document["version"],
        "chunk_count": document.get("chunk_count", 0),
        "hub_scope": document.get("hub_scope", "personal"),
        "uploaded_at": document["uploaded_at"].isoformat(),
        "indexed_at": document["indexed_at"].isoformat() if document.get("indexed_at") else None,
    }


def safe_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A filename is required")
    base_name = unicodedata.normalize("NFC", filename.replace("\\", "/").rsplit("/", 1)[-1])
    base_name = "".join(char for char in base_name if unicodedata.category(char) != "Cc")
    if not base_name or base_name in {".", ".."} or len(base_name) > 200:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid filename")
    if not base_name.casefold().endswith((".txt", ".docx")):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Only .txt and .docx documents are supported",
        )
    return base_name


def validate_document(filename: str, content: bytes) -> None:
    if not content:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The file is empty")
    if filename.casefold().endswith(".txt"):
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Text documents must be valid UTF-8",
            ) from error
        if "\x00" in text:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Text documents cannot contain binary data",
            )
        return
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            members = archive.infolist()
            if len(members) > 2000 or sum(member.file_size for member in members) > 50 * 1024 * 1024:
                raise ValueError("DOCX expands beyond the supported size")
            if "[Content_Types].xml" not in archive.namelist():
                raise ValueError("Not a DOCX container")
            document_part = archive.getinfo("word/document.xml")
            if document_part.file_size > 50 * 1024 * 1024:
                raise ValueError("DOCX text exceeds the supported size")
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "The DOCX file is invalid or unreadable",
        ) from error


@router.post("/documents/upload", status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    hub: HubScope = Query("personal"),
    user=Depends(current_user),
):
    if hub == "university" and user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    settings = get_settings()
    filename = safe_filename(file.filename)
    content = file.file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes / (1024 * 1024)
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"File exceeds the configured {limit_mb:g} MB limit",
        )
    validate_document(filename, content)
    if not settings.s3_bucket:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Document storage is not configured",
        )

    database = get_database()
    now = datetime.now(timezone.utc)
    document_id = ObjectId()
    digest = hashlib.sha256(content).hexdigest()
    owner_user_id = user["_id"] if hub == "personal" else None
    if hub == "personal":
        s3_key = f"users/{user['_id']}/{document_id}_{filename}"
    else:
        s3_key = f"university-data-hub/{document_id}_{filename}"
    document = {
        "_id": document_id,
        "logical_document_id": document_id,
        "hub_scope": hub,
        "owner_user_id": owner_user_id,
        "filename": filename,
        "file_type": filename.rsplit(".", 1)[-1].casefold(),
        "mime_type": file.content_type or "application/octet-stream",
        "file_size_bytes": len(content),
        "file_hash": digest,
        "s3_bucket": settings.s3_bucket,
        "s3_key": s3_key,
        "uploaded_by": user["_id"],
        "upload_status": "uploading",
        "ingestion_status": "pending",
        "version": 1,
        "chunk_count": 0,
        "is_active": False,
        "active_job_id": None,
        "uploaded_at": now,
        "indexed_at": None,
        "created_at": now,
        "updated_at": now,
    }
    database.documents.insert_one(document)
    stored = False
    try:
        get_s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=s3_key,
            Body=content,
            ContentType=document["mime_type"],
            Metadata={"sha256": digest},
        )
        stored = True
        upload_update = database.documents.update_one(
            {"_id": document_id},
            {"$set": {"upload_status": "uploaded", "updated_at": datetime.now(timezone.utc)}},
        )
        if upload_update.modified_count != 1:
            raise RuntimeError("Uploaded document metadata could not be finalized")
    except Exception as error:
        try:
            database.documents.update_one(
                {"_id": document_id},
                {"$set": {"upload_status": "failed", "updated_at": datetime.now(timezone.utc)}},
            )
        except Exception as state_error:
            logger.error(
                "Could not update failed upload status for %s (%s)",
                document_id,
                type(state_error).__name__,
            )
        if stored:
            try:
                get_s3_client().delete_object(Bucket=settings.s3_bucket, Key=s3_key)
            except Exception:
                logger.error("Could not clean up failed upload for document %s", document_id)
        logger.error("Document upload failed for %s (%s)", document_id, type(error).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The document could not be stored. Please retry.",
        ) from error
    document["upload_status"] = "uploaded"
    if hub == "personal":
        from backend.app.ingestion import enqueue_ingestion

        try:
            enqueue_ingestion(document, user["_id"])
            document["ingestion_status"] = "queued"
        except Exception as error:
            logger.warning(
                "Could not auto-queue ingestion for personal document %s (%s)",
                document_id,
                type(error).__name__,
            )
    return document_response(document)


@router.get("/documents")
def list_documents(
    hub: HubScope = Query("personal"),
    user=Depends(current_user),
):
    query = {
        "$and": [
            {"deletion_status": {"$ne": "deleted"}},
            document_scope_filter(hub, user["_id"]),
        ]
    }
    documents = get_database().documents.find(query).sort("uploaded_at", -1)
    return {"documents": [document_response(document) for document in documents]}


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_202_ACCEPTED,
)
def delete_document(document_id: str, user=Depends(current_user)):
    try:
        object_id = ObjectId(document_id)
    except InvalidId as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found") from error
    database = get_database()
    document = database.documents.find_one({"_id": object_id})
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    hub_scope = document.get("hub_scope", "personal")
    if hub_scope == "personal":
        if not document_belongs_to_user(document, user["_id"]):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    elif hub_scope == "university":
        if user.get("role") != "admin":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    else:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    database.documents.update_one(
        {"_id": object_id},
        {
            "$set": {
                "is_active": False,
                "ingestion_status": "retiring",
                "deletion_status": "pending",
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )
    collection_name = get_settings().qdrant_collection
    has_index_state = document.get("active_job_id") is not None or document.get(
        "ingestion_status"
    ) in {"queued", "processing", "failed", "indexed", "retiring"}
    if has_index_state:
        try:
            qdrant = get_qdrant_client()
            if qdrant.collection_exists(collection_name):
                qdrant.delete(
                    collection_name=collection_name,
                    points_selector=models.Filter(
                        must=[
                            models.FieldCondition(
                                key="document_id",
                                match=models.MatchValue(value=str(object_id)),
                            )
                        ]
                    ),
                    wait=True,
                )
        except Exception as error:
            logger.error(
                "Vector cleanup pending for document %s (%s)",
                document_id,
                type(error).__name__,
            )
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "The document is hidden from search, but cleanup is still pending. Retry delete to finish.",
            ) from error
    try:
        get_s3_client().delete_object(Bucket=document["s3_bucket"], Key=document["s3_key"])
    except Exception as error:
        logger.error(
            "Object cleanup pending for document %s (%s)",
            document_id,
            type(error).__name__,
        )
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The document is hidden from search, but storage cleanup is still pending. Retry delete to finish.",
        ) from error
    database.documents.update_one(
        {"_id": object_id},
        {
            "$set": {
                "ingestion_status": "deleted",
                "deletion_status": "deleted",
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )
    return {"document_id": document_id, "status": "deleted"}

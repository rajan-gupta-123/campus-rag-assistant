import logging
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Event, Thread
from uuid import NAMESPACE_URL, uuid5

from bson import ObjectId
from pymongo import ReturnDocument
from qdrant_client import models

from backend.app.config import get_settings
from backend.app.database import ensure_indexes, get_database
from backend.app.ingestion import STAGES
from backend.app.services import get_qdrant_client, get_s3_client

logger = logging.getLogger(__name__)
QDRANT_UPSERT_BATCH_SIZE = 100


def _set_status_message(job_id: ObjectId, message: str | None):
    get_database().ingestion_jobs.update_one(
        {"_id": job_id, "status": "processing"},
        {
            "$set": {
                "status_message": message,
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )


def _update_stage(job_id: ObjectId, stage_name: str, stage_status: str, duration_ms: int | None):
    database = get_database()
    job = database.ingestion_jobs.find_one({"_id": job_id})
    if job is None:
        raise RuntimeError("Ingestion job no longer exists")
    stages = job["stages"]
    for stage in stages:
        if stage["name"] == stage_name:
            stage["status"] = stage_status
            stage["duration_ms"] = duration_ms
            break
    completed = sum(1 for stage in stages if stage["status"] == "completed")
    database.ingestion_jobs.update_one(
        {"_id": job_id},
        {
            "$set": {
                "current_stage": stage_name,
                "status_message": None,
                "stages": stages,
                "progress": round(completed / len(STAGES) * 100),
                "lease_until": datetime.now(timezone.utc) + timedelta(minutes=10),
                "updated_at": datetime.now(timezone.utc),
            }
        },
    )


def _ensure_collection():
    client = get_qdrant_client()
    collection_name = get_settings().qdrant_collection
    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config={
                "dense": models.VectorParams(
                    size=768,
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={
                "keywords": models.SparseVectorParams(modifier=models.Modifier.IDF)
            },
        )
    payload_schema = client.get_collection(collection_name).payload_schema or {}
    for field_name, schema in (
        ("document_id", models.PayloadSchemaType.KEYWORD),
        ("document_version", models.PayloadSchemaType.INTEGER),
        ("ingestion_job_id", models.PayloadSchemaType.KEYWORD),
    ):
        existing = payload_schema.get(field_name)
        if existing is None:
            client.create_payload_index(
                collection_name=collection_name,
                field_name=field_name,
                field_schema=schema,
            )
        elif existing.data_type != schema:
            raise RuntimeError(f"Qdrant payload index {field_name} has an incompatible type")


def _delete_job_points(job_id: ObjectId):
    get_qdrant_client().delete(
        collection_name=get_settings().qdrant_collection,
        points_selector=models.Filter(
            must=[
                models.FieldCondition(
                    key="ingestion_job_id",
                    match=models.MatchValue(value=str(job_id)),
                )
            ]
        ),
        wait=True,
    )


def _renew_lease(database, job_id: ObjectId, stop: Event):
    while not stop.wait(60):
        now = datetime.now(timezone.utc)
        try:
            result = database.ingestion_jobs.update_one(
                {"_id": job_id, "status": "processing"},
                {
                    "$set": {
                        "lease_until": now + timedelta(minutes=10),
                        "updated_at": now,
                    }
                },
            )
        except Exception as error:
            logger.error("Lease renewal failed for job %s (%s)", job_id, type(error).__name__)
            return
        if result.matched_count != 1:
            return


def process_job(job: dict) -> None:
    database = get_database()
    job_id = job["_id"]
    document = database.documents.find_one({"_id": job["document_id"]})
    if document is None:
        now = datetime.now(timezone.utc)
        database.ingestion_jobs.update_one(
            {"_id": job_id, "status": "processing"},
            {
                "$set": {
                    "status": "failed",
                    "error_message": "Ingestion failed because document metadata is missing.",
                    "completed_at": now,
                    "updated_at": now,
                },
                "$unset": {"active_key": "", "lease_until": ""},
            },
        )
        logger.error("Ingestion job %s failed because document metadata is missing", job_id)
        return

    heartbeat_stop = Event()
    heartbeat = Thread(
        target=_renew_lease,
        args=(database, job_id, heartbeat_stop),
        daemon=True,
    )
    heartbeat.start()
    active_stage = "download"
    try:
        started = time.perf_counter()
        stored_object = get_s3_client().get_object(
            Bucket=document["s3_bucket"],
            Key=document["s3_key"],
        )
        body = stored_object["Body"]
        try:
            raw_document = body.read()
        finally:
            body.close()
        _update_stage(job_id, active_stage, "completed", round((time.perf_counter() - started) * 1000))

        active_stage = "document_loading"
        started = time.perf_counter()
        from backend.rag.fetch_files import read_document

        suffix = Path(document["filename"]).suffix
        with tempfile.TemporaryDirectory() as directory:
            local_path = Path(directory) / f"document{suffix}"
            local_path.write_bytes(raw_document)
            extracted_text = read_document(local_path)
        if not extracted_text.strip():
            raise ValueError("Document contains no readable text")
        _update_stage(job_id, active_stage, "completed", round((time.perf_counter() - started) * 1000))

        active_stage = "preprocessing"
        started = time.perf_counter()
        import unicodedata

        normalized_text = unicodedata.normalize("NFC", extracted_text)
        _update_stage(job_id, active_stage, "completed", round((time.perf_counter() - started) * 1000))

        active_stage = "chunking"
        started = time.perf_counter()
        from backend.rag.embeddings import clean_and_split_paragraphs

        chunks = clean_and_split_paragraphs(normalized_text)
        if not chunks:
            raise ValueError("Document contains no indexable text")
        _update_stage(job_id, active_stage, "completed", round((time.perf_counter() - started) * 1000))

        active_stage = "embedding"
        started = time.perf_counter()
        from backend.rag.embeddings import EMBEDDING_BATCH_SIZE, embed_chunks

        total_batches = (len(chunks) + EMBEDDING_BATCH_SIZE - 1) // EMBEDDING_BATCH_SIZE
        _set_status_message(job_id, f"Embedding chunks (0/{total_batches})...")

        def on_embed_progress(batch_index: int, batches: int):
            _set_status_message(job_id, f"Embedding chunks ({batch_index}/{batches})...")

        def on_embed_retry(_attempt: int, _max_retries: int, _wait_seconds: float, status_code: int | None):
            message = (
                "High demand — waiting briefly before continuing..."
                if status_code == 429
                else "Temporary service delay — retrying..."
            )
            _set_status_message(job_id, message)

        vectors = embed_chunks(
            chunks,
            on_progress=on_embed_progress,
            on_retry=on_embed_retry,
        )
        _update_stage(job_id, active_stage, "completed", round((time.perf_counter() - started) * 1000))

        active_stage = "vector_storage"
        started = time.perf_counter()
        from backend.rag.store_embedding_to_db import to_sparse_vector

        _ensure_collection()
        points = []
        for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
            point_id = str(
                uuid5(
                    NAMESPACE_URL,
                    f"{document['_id']}:{document['version']}:{index}",
                )
            )
            points.append(
                models.PointStruct(
                    id=point_id,
                    vector={
                        "dense": vector,
                        "keywords": to_sparse_vector(chunk),
                    },
                    payload={
                        "document_id": str(document["_id"]),
                        "document_version": document["version"],
                        "hub_scope": document.get("hub_scope", "personal"),
                        "owner_user_id": (
                            str(document.get("owner_user_id") or document.get("uploaded_by"))
                            if document.get("hub_scope", "personal") == "personal"
                            else None
                        ),
                        "filename": document["filename"],
                        "file_type": document["file_type"],
                        "chunk_index": index,
                        "text": chunk,
                        "embedding_model": "gemini-embedding-001",
                        "ingestion_job_id": str(job_id),
                        "indexed_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
            )
        qdrant = get_qdrant_client()
        collection_name = get_settings().qdrant_collection
        for start in range(0, len(points), QDRANT_UPSERT_BATCH_SIZE):
            qdrant.upsert(
                collection_name=collection_name,
                points=points[start : start + QDRANT_UPSERT_BATCH_SIZE],
                wait=True,
            )
        _update_stage(job_id, active_stage, "completed", round((time.perf_counter() - started) * 1000))

        active_stage = "finalization"
        started = time.perf_counter()
        point_count = qdrant.count(
            collection_name=get_settings().qdrant_collection,
            count_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="ingestion_job_id",
                        match=models.MatchValue(value=str(job_id)),
                    )
                ]
            ),
            exact=True,
        ).count
        if point_count != len(chunks):
            raise RuntimeError("Stored point count does not match the document chunk count")

        now = datetime.now(timezone.utc)
        finalization_ms = round((time.perf_counter() - started) * 1000)
        completed_stages = [
            {**stage, "status": "completed", "duration_ms": finalization_ms}
            if stage["name"] == "finalization"
            else stage
            for stage in database.ingestion_jobs.find_one({"_id": job_id})["stages"]
        ]
        with database.client.start_session() as session:
            with session.start_transaction():
                job_update = database.ingestion_jobs.update_one(
                    {"_id": job_id, "status": "processing"},
                    {
                        "$set": {
                            "status": "completed",
                            "current_stage": "finalization",
                            "status_message": None,
                            "progress": 100,
                            "stages": completed_stages,
                            "total_chunks": len(chunks),
                            "completed_at": now,
                            "updated_at": now,
                        },
                        "$unset": {"active_key": "", "lease_until": ""},
                    },
                    session=session,
                )
                document_update = database.documents.update_one(
                    {
                        "_id": document["_id"],
                        "upload_status": "uploaded",
                        "deletion_status": {"$ne": "pending"},
                    },
                    {
                        "$set": {
                            "ingestion_status": "indexed",
                            "is_active": True,
                            "active_job_id": job_id,
                            "chunk_count": len(chunks),
                            "indexed_at": now,
                            "updated_at": now,
                        }
                    },
                    session=session,
                )
                if job_update.modified_count != 1 or document_update.modified_count != 1:
                    raise RuntimeError("Document changed before ingestion could be published")
    except Exception as error:
        try:
            _delete_job_points(job_id)
        except Exception:
            logger.error("Could not remove unpublished points for job %s", job_id)
        try:
            _update_stage(job_id, active_stage, "failed", None)
        except Exception:
            logger.error("Could not record failed stage for job %s", job_id)
        now = datetime.now(timezone.utc)
        database.ingestion_jobs.update_one(
            {"_id": job_id, "status": "processing"},
            {
                "$set": {
                    "status": "failed",
                    "current_stage": active_stage,
                    "status_message": None,
                    "error_message": f"Ingestion failed during {active_stage.replace('_', ' ')}. Verify service availability and retry.",
                    "completed_at": now,
                    "updated_at": now,
                },
                "$unset": {"active_key": "", "lease_until": ""},
            },
        )
        database.documents.update_one(
            {"_id": document["_id"], "ingestion_status": {"$ne": "retiring"}},
            {
                "$set": {
                    "ingestion_status": "failed",
                    "updated_at": now,
                }
            },
        )
        logger.error("Ingestion job %s failed during %s (%s)", job_id, active_stage, type(error).__name__)
    finally:
        heartbeat_stop.set()
        heartbeat.join(timeout=2)


def claim_next_job() -> dict | None:
    now = datetime.now(timezone.utc)
    return get_database().ingestion_jobs.find_one_and_update(
        {
            "$or": [
                {"status": "queued"},
                {"status": "processing", "lease_until": {"$lt": now}},
            ]
        },
        {
            "$set": {
                "status": "processing",
                "lease_until": now + timedelta(minutes=10),
                "started_at": now,
                "updated_at": now,
            }
        },
        sort=[("created_at", 1)],
        return_document=ReturnDocument.AFTER,
    )


def run_worker(poll_seconds: float = 2):
    ensure_indexes()
    logging.basicConfig(level=logging.INFO)
    logger.info("Ingestion worker started")
    while True:
        try:
            job = claim_next_job()
            if job is None:
                time.sleep(poll_seconds)
                continue
            process_job(job)
        except Exception as error:
            logger.error("Ingestion worker loop failed (%s)", type(error).__name__)
            time.sleep(poll_seconds)


if __name__ == "__main__":
    run_worker()

import logging
import os
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from openai import OpenAI

from backend.app.config import get_settings
from backend.app.database import get_mongo_client
from backend.app.dependencies import require_admin_health
from backend.app.services import get_qdrant_client, get_s3_client

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


def _run_probe(name: str, check) -> dict:
    started = time.perf_counter()
    try:
        check()
        return {
            "name": name,
            "status": "healthy",
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    except Exception as error:
        logger.warning("Health probe failed for %s (%s)", name, type(error).__name__)
        return {
            "name": name,
            "status": "unhealthy",
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "message": "Service check failed; verify its configuration and availability.",
        }


def _check_qdrant():
    client = get_qdrant_client()
    collection_name = get_settings().qdrant_collection
    client.get_collections()
    if not client.collection_exists(collection_name):
        return
    collection = client.get_collection(collection_name)
    vectors = collection.config.params.vectors
    dense = vectors.get("dense") if isinstance(vectors, dict) else None
    sparse = collection.config.params.sparse_vectors
    if dense is None or dense.size != 768 or not sparse or "keywords" not in sparse:
        raise RuntimeError("Qdrant collection does not match the configured hybrid schema")


@router.get("/health", dependencies=[Depends(require_admin_health)])
def health():
    settings = get_settings()
    checks = [
        _run_probe("api", lambda: None),
        _run_probe("mongodb", lambda: get_mongo_client().admin.command("ping")),
        _run_probe("qdrant", _check_qdrant),
    ]
    if settings.s3_bucket:
        checks.append(
            _run_probe(
                "s3",
                lambda: get_s3_client().head_bucket(Bucket=settings.s3_bucket),
            )
        )
    else:
        checks.append({"name": "s3", "status": "unknown", "message": "S3_BUCKET is not configured"})
    if os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"):
        def check_gemini():
            from google import genai

            client = genai.Client()
            next(iter(client.models.list()), None)

        checks.append(_run_probe("gemini", check_gemini))
    else:
        checks.append(
            {"name": "gemini", "status": "unknown", "message": "Gemini credentials are not configured"}
        )
    if os.getenv("OPENAI_API_KEY"):
        checks.append(_run_probe("openai", lambda: OpenAI(timeout=5.0).models.list()))
    else:
        checks.append(
            {"name": "openai", "status": "unknown", "message": "OpenAI credentials are not configured"}
        )
    overall = "healthy" if all(item["status"] == "healthy" for item in checks) else "degraded"
    return {
        "status": overall,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "services": checks,
    }

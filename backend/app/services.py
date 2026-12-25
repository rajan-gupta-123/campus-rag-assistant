from functools import lru_cache

import boto3
from qdrant_client import QdrantClient

from backend.app.config import get_settings


@lru_cache
def get_s3_client():
    region = get_settings().aws_region or None
    return boto3.client("s3", region_name=region)


@lru_cache
def get_qdrant_client() -> QdrantClient:
    settings = get_settings()
    if not settings.qdrant_url:
        raise RuntimeError("QDRANT_API or QDRANT_URL is not configured")
    if not settings.qdrant_api_key:
        raise RuntimeError("QDRANT_API_KEY is not configured")
    return QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key,
        cloud_inference=True,
        timeout=30.0,
    )

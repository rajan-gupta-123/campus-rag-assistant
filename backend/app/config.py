import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


@dataclass(frozen=True)
class Settings:
    mongo_uri: str
    mongo_database: str
    qdrant_url: str
    qdrant_api_key: str
    qdrant_collection: str
    s3_bucket: str
    aws_region: str
    jwt_secret: str
    jwt_expiry_minutes: int
    cookie_secure: bool
    cors_origins: tuple[str, ...]
    max_upload_bytes: int


@lru_cache
def get_settings() -> Settings:
    origins = os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    max_upload_bytes = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    if max_upload_bytes <= 0:
        raise RuntimeError("MAX_UPLOAD_BYTES must be positive")
    return Settings(
        mongo_uri=os.getenv("MONGODB_URI", os.getenv("MONGO_URI", "")),
        mongo_database=os.getenv("MONGODB_DATABASE", "rag_knowledge_portal"),
        qdrant_url=os.getenv("QDRANT_API", os.getenv("QDRANT_URL", "")),
        qdrant_api_key=os.getenv("QDRANT_API_KEY", ""),
        qdrant_collection=os.getenv("QDRANT_COLLECTION", "company_knowledge_base"),
        s3_bucket=os.getenv("S3_BUCKET", os.getenv("AWS_S3_BUCKET", "")),
        aws_region=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "")),
        jwt_secret=os.getenv("JWT_SECRET", ""),
        jwt_expiry_minutes=int(os.getenv("JWT_EXPIRY_MINUTES", "480")),
        cookie_secure=os.getenv("COOKIE_SECURE", "false").casefold() == "true",
        cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
        max_upload_bytes=min(max_upload_bytes, 10 * 1024 * 1024),
    )

import logging
from contextlib import asynccontextmanager

from bson import ObjectId
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api import api_router
from backend.app.config import get_settings
from backend.app.database import get_mongo_client

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    if get_mongo_client.cache_info().currsize:
        get_mongo_client().close()
        get_mongo_client.cache_clear()


app = FastAPI(title="RAG Knowledge Portal API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(get_settings().cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def validate_browser_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if (
        origin
        and request.url.path.startswith("/api/v1/")
        and request.method in {"POST", "DELETE", "PUT", "PATCH"}
        and origin not in get_settings().cors_origins
    ):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "error": {
                    "code": "forbidden",
                    "message": "Requests from this origin are not allowed.",
                    "request_id": str(ObjectId()),
                }
            },
        )
    return await call_next(request)


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, error: HTTPException):
    request_id = request.headers.get("x-request-id") or ObjectId()
    code = {
        status.HTTP_401_UNAUTHORIZED: "unauthorized",
        status.HTTP_403_FORBIDDEN: "forbidden",
        status.HTTP_404_NOT_FOUND: "not_found",
        status.HTTP_409_CONFLICT: "conflict",
        status.HTTP_413_CONTENT_TOO_LARGE: "file_too_large",
        status.HTTP_422_UNPROCESSABLE_CONTENT: "invalid_request",
        status.HTTP_503_SERVICE_UNAVAILABLE: "service_unavailable",
    }.get(error.status_code, "request_failed")
    return JSONResponse(
        status_code=error.status_code,
        content={
            "error": {
                "code": code,
                "message": error.detail,
                "request_id": str(request_id),
            }
        },
        headers=error.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, error: RequestValidationError):
    invalid_email = any(
        item.get("loc", ())[-1:] == ("email",)
        for item in error.errors()
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "error": {
                "code": "invalid_request",
                "message": "Enter a valid email address." if invalid_email else "Request validation failed.",
                "request_id": str(request.headers.get("x-request-id") or ObjectId()),
            }
        },
    )


@app.exception_handler(Exception)
async def internal_error_handler(request: Request, error: Exception):
    logger.error("Unhandled request failure (%s)", type(error).__name__)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "error": {
                "code": "internal_error",
                "message": "The request could not be completed.",
                "request_id": str(request.headers.get("x-request-id") or ObjectId()),
            }
        },
    )


app.include_router(api_router)

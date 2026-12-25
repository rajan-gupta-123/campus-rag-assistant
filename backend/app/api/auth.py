import logging
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from backend.app.config import get_settings
from backend.app.database import get_database
from backend.app.schemas import LoginRequest
from backend.app.security import (
    COOKIE_NAME,
    create_access_token,
    get_session_profile,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])


def _user_response(user: dict) -> dict[str, str]:
    return {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
    }


def _normalized_email(email: str) -> str:
    return email.strip().casefold()


@router.post("/auth/login")
def login(payload: LoginRequest):
    database = get_database()
    user = database.users.find_one(
        {"email": _normalized_email(payload.email), "is_active": True}
    )
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")
    try:
        access_token = create_access_token(
            str(user["_id"]),
            user["role"],
            user["name"],
            user["email"],
        )
    except RuntimeError as error:
        logger.error("Authentication is not configured (%s)", type(error).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The authentication service is not configured.",
        ) from error
    now = datetime.now(timezone.utc)
    database.users.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now}})
    response = JSONResponse({"user": _user_response(user)})
    settings = get_settings()
    response.set_cookie(
        COOKIE_NAME,
        access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.jwt_expiry_minutes * 60,
        path="/",
    )
    return response


@router.get("/auth/me")
def who_am_i(profile=Depends(get_session_profile)):
    try:
        user = get_database().users.find_one(
            {"_id": ObjectId(profile["id"]), "is_active": True},
            {"password_hash": 0},
        )
    except (PyMongoError, RuntimeError) as error:
        logger.warning("Profile refresh failed (%s)", type(error).__name__)
        return {"user": profile}
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is unavailable")
    return {"user": _user_response(user)}


@router.post("/auth/logout")
def logout():
    response = JSONResponse({"success": True})
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="lax")
    return response

import logging
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pymongo.errors import DuplicateKeyError, PyMongoError

from backend.app.config import get_settings
from backend.app.database import get_database
from backend.app.email_utils import normalize_email
from backend.app.schemas import LoginRequest, SignupRequest
from backend.app.security import (
    COOKIE_NAME,
    create_access_token,
    get_session_profile,
    hash_password,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])


def _user_response(user: dict) -> dict[str, str]:
    response = {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
    }
    if user.get("account_type") in {"student", "teacher"}:
        response["account_type"] = user["account_type"]
    return response


@router.post("/auth/signup", status_code=status.HTTP_202_ACCEPTED)
def signup(payload: SignupRequest):
    name = payload.name.strip()
    email = normalize_email(payload.email)
    student_id = (payload.student_id or "").strip()
    teacher_id = (payload.teacher_id or "").strip()
    if not name or not email:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Name and email are required.")
    if payload.account_type == "student" and (not student_id or teacher_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Provide only a student ID.")
    if payload.account_type == "teacher" and (not teacher_id or student_id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Provide only a teacher ID.")

    database = get_database()
    if database.users.find_one({"email": email}, {"_id": 1}):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account already exists for this email.")

    now = datetime.now(timezone.utc)
    user = {
        "name": name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "role": "employee",
        "account_type": payload.account_type,
        **(
            {"student_id": student_id}
            if payload.account_type == "student"
            else {"teacher_id": teacher_id}
        ),
        "approval_status": "pending",
        "is_active": False,
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
    }
    try:
        inserted = database.users.insert_one(user)
    except DuplicateKeyError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account already exists for this email.") from error
    return {
        "request_id": str(inserted.inserted_id),
        "message": "Your account request has been submitted for administrator approval.",
    }


@router.post("/auth/login")
def login(payload: LoginRequest):
    database = get_database()
    user = database.users.find_one(
        {"email": normalize_email(payload.email), "is_active": True}
    )
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email or password is incorrect")
    if payload.role == "admin" and user["role"] != "admin":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "You are not authorised admin kindly check with the support team",
        )
    if payload.role is not None and user["role"] != payload.role:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account does not match the selected role.")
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

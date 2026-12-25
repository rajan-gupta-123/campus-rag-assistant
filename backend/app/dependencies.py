import logging

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from pymongo.errors import PyMongoError

from backend.app.database import get_database
from backend.app.security import get_session_role, get_session_user_id

logger = logging.getLogger(__name__)


def current_user(
    user_id: str = Depends(get_session_user_id),
):
    try:
        object_id = ObjectId(user_id)
    except InvalidId as error:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session") from error
    try:
        user = get_database().users.find_one(
            {"_id": object_id, "is_active": True},
            {"password_hash": 0},
        )
    except (PyMongoError, RuntimeError) as error:
        logger.warning("Account lookup failed (%s)", type(error).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The account service is unavailable. Please try again shortly.",
        ) from error
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account is unavailable")
    return user


def require_admin(user=Depends(current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")
    return user


def require_admin_health(role: str = Depends(get_session_role)):
    if role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access required")

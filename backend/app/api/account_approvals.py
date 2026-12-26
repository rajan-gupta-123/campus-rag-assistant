from datetime import datetime, timezone
from typing import Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo import DESCENDING

from backend.app.database import get_database
from backend.app.dependencies import require_admin

router = APIRouter(tags=["account approvals"])

AccountStatus = Literal["pending", "approved", "denied"]
ACCOUNT_TYPES = ("student", "teacher")


def _approval_response(user: dict) -> dict:
    created_at = user.get("created_at")
    return {
        "request_id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "account_type": user["account_type"],
        "student_id": user.get("student_id"),
        "teacher_id": user.get("teacher_id"),
        "status": user["approval_status"],
        "created_at": created_at.isoformat() if created_at else None,
    }


def _request_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except InvalidId as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account request not found.") from error


def _pending_request(request_id: ObjectId):
    user = get_database().users.find_one(
        {
            "_id": request_id,
            "account_type": {"$in": ACCOUNT_TYPES},
            "approval_status": {"$in": ("pending", "approved", "denied")},
        },
        {"password_hash": 0},
    )
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account request not found.")
    if user["approval_status"] != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, "This account request has already been reviewed.")
    return user


@router.get("/account-approvals")
def list_account_approvals(
    status_filter: AccountStatus | Literal["all"] = Query("all", alias="status"),
    _admin=Depends(require_admin),
):
    query = {"account_type": {"$in": ACCOUNT_TYPES}}
    if status_filter != "all":
        query["approval_status"] = status_filter
    requests = get_database().users.find(query, {"password_hash": 0}).sort(
        "created_at", DESCENDING
    )
    return {"requests": [_approval_response(user) for user in requests]}


@router.post("/account-approvals/{request_id}/approve")
def approve_account_request(request_id: str, admin=Depends(require_admin)):
    database = get_database()
    user = _pending_request(_request_id(request_id))
    now = datetime.now(timezone.utc)
    changes = {
        "approval_status": "approved",
        "is_active": True,
        "approved_at": now,
        "approved_by": admin["_id"],
        "updated_at": now,
    }
    result = database.users.update_one(
        {"_id": user["_id"], "approval_status": "pending"},
        {"$set": changes},
    )
    if result.matched_count != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "This account request has already been reviewed.")
    user.update(changes)
    return {"request": _approval_response(user)}


@router.post("/account-approvals/{request_id}/deny")
def deny_account_request(request_id: str, admin=Depends(require_admin)):
    database = get_database()
    user = _pending_request(_request_id(request_id))
    now = datetime.now(timezone.utc)
    changes = {
        "approval_status": "denied",
        "is_active": False,
        "denied_at": now,
        "denied_by": admin["_id"],
        "updated_at": now,
    }
    result = database.users.update_one(
        {"_id": user["_id"], "approval_status": "pending"},
        {"$set": changes},
    )
    if result.matched_count != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "This account request has already been reviewed.")
    user.update(changes)
    return {"request": _approval_response(user)}

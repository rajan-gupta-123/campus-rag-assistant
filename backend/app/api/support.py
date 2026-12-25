from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.database import get_database
from backend.app.dependencies import current_user
from backend.app.schemas import SupportRequest

router = APIRouter(tags=["support"])


@router.post("/support")
def support_request(payload: SupportRequest, user=Depends(current_user)):
    topic = payload.topic.strip()
    details = payload.details.strip()
    if not topic or not details:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Topic and details are required",
        )
    request_id = ObjectId()
    get_database().support_requests.insert_one(
        {
            "_id": request_id,
            "user_id": user["_id"],
            "topic": topic,
            "details": details,
            "status": "open",
            "created_at": datetime.now(timezone.utc),
        }
    )
    return {"request_id": str(request_id), "message": "Support request submitted"}

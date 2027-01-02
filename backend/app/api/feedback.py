from collections import Counter
from datetime import datetime, timezone
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, Query, status

from backend.app.database import get_database
from backend.app.dependencies import current_user, require_admin
from backend.app.schemas import ChatFeedbackRequest

router = APIRouter(tags=["feedback"])


def _feedback_response(item: dict) -> dict:
    created_at = item.get("created_at")
    return {
        "feedback_id": str(item["_id"]),
        "user_id": str(item.get("user_id", "")),
        "user_name": item.get("user_name", ""),
        "user_email": item.get("user_email", ""),
        "user_role": item.get("user_role", ""),
        "hub_scope": item.get("hub_scope", "personal"),
        "trigger": item.get("trigger", "clear_chat"),
        "rating": item.get("rating", 0),
        "tags": item.get("tags", []),
        "comment": item.get("comment"),
        "message_count": item.get("message_count", 0),
        "include_chat": bool(item.get("include_chat", False)),
        "messages": item.get("messages", []) if item.get("include_chat") else [],
        "created_at": created_at.isoformat() if created_at else None,
    }


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(payload: ChatFeedbackRequest, user=Depends(current_user)):
    feedback_id = ObjectId()
    tags = [tag.strip()[:60] for tag in payload.tags if tag.strip()]
    comment = payload.comment.strip() if payload.comment else None
    stored_messages = (
        [
            {
                "question": item.question.strip(),
                "answer": item.answer,
                "sources": [source.model_dump() for source in item.sources],
            }
            for item in payload.messages
            if item.question.strip()
        ]
        if payload.include_chat
        else []
    )
    get_database().chat_feedback.insert_one(
        {
            "_id": feedback_id,
            "user_id": user["_id"],
            "user_name": user.get("name", ""),
            "user_email": user.get("email", ""),
            "user_role": user.get("role", ""),
            "hub_scope": payload.hub,
            "trigger": payload.trigger,
            "rating": payload.rating,
            "tags": tags,
            "comment": comment or None,
            "message_count": payload.message_count,
            "include_chat": payload.include_chat,
            "messages": stored_messages,
            "created_at": datetime.now(timezone.utc),
        }
    )
    return {"feedback_id": str(feedback_id), "message": "Feedback submitted"}


@router.get("/feedback", dependencies=[Depends(require_admin)])
def list_feedback(
    hub: Literal["all", "personal", "university"] = Query("all"),
    rating: Literal["all", "low", "mid", "high"] = Query("all"),
    limit: int = Query(200, ge=1, le=500),
):
    database = get_database()
    all_records = list(database.chat_feedback.find({}).sort("created_at", -1))

    breakdown = {str(score): 0 for score in range(1, 6)}
    tag_counter: Counter[str] = Counter()
    rating_sum = 0
    low_rating_count = 0
    for record in all_records:
        score = int(record.get("rating", 0))
        if 1 <= score <= 5:
            breakdown[str(score)] += 1
            rating_sum += score
            if score <= 2:
                low_rating_count += 1
        for tag in record.get("tags", []):
            if isinstance(tag, str) and tag.strip():
                tag_counter[tag.strip()] += 1

    total_count = len(all_records)
    average_rating = round(rating_sum / total_count, 2) if total_count else 0.0
    top_tags = [
        {"tag": tag, "count": count}
        for tag, count in tag_counter.most_common(5)
    ]

    filtered = []
    for record in all_records:
        if hub != "all" and record.get("hub_scope") != hub:
            continue
        score = int(record.get("rating", 0))
        if rating == "low" and score > 2:
            continue
        if rating == "mid" and score != 3:
            continue
        if rating == "high" and score < 4:
            continue
        filtered.append(record)
        if len(filtered) >= limit:
            break

    return {
        "summary": {
            "total_count": total_count,
            "average_rating": average_rating,
            "low_rating_count": low_rating_count,
            "rating_breakdown": breakdown,
            "top_tags": top_tags,
        },
        "feedback": [_feedback_response(item) for item in filtered],
    }

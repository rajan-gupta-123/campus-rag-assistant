from typing import Literal

from pydantic import BaseModel, EmailStr, Field

HubScope = Literal["personal", "university"]


class LoginRequest(BaseModel):
    email: EmailStr = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)
    role: Literal["admin", "employee"] | None = None


class SignupRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=1024)
    account_type: Literal["student", "teacher"]
    student_id: str | None = Field(default=None, max_length=80)
    teacher_id: str | None = Field(default=None, max_length=80)


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    account_type: Literal["student", "teacher"] | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    hub: HubScope = "personal"


class IngestionStartRequest(BaseModel):
    document_id: str = Field(min_length=24, max_length=24)
    hub: HubScope = "personal"


class SupportRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=100)
    details: str = Field(min_length=1, max_length=4000)


class FeedbackSource(BaseModel):
    document_id: str = Field(min_length=1, max_length=64)
    filename: str = Field(min_length=1, max_length=255)
    chunk_index: int = Field(ge=0)


class FeedbackMessage(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    answer: str = Field(default="", max_length=8000)
    sources: list[FeedbackSource] = Field(default_factory=list, max_length=20)


class ChatFeedbackRequest(BaseModel):
    hub: HubScope = "personal"
    trigger: Literal["clear_chat", "logout"]
    rating: int = Field(ge=1, le=5)
    tags: list[str] = Field(default_factory=list, max_length=10)
    comment: str | None = Field(default=None, max_length=1000)
    message_count: int = Field(ge=0, le=500)
    include_chat: bool = False
    messages: list[FeedbackMessage] = Field(default_factory=list, max_length=100)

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

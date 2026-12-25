from typing import Literal

from pydantic import BaseModel, Field

HubScope = Literal["personal", "university"]


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    hub: HubScope = "personal"


class IngestionStartRequest(BaseModel):
    document_id: str = Field(min_length=24, max_length=24)
    hub: HubScope = "personal"


class SupportRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=100)
    details: str = Field(min_length=1, max_length=4000)

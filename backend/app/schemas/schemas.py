from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class UserOut(BaseModel):
    id: UUID
    name: str | None = None
    email: str
    avatar_url: str | None = None


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    name: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class DocumentOut(BaseModel):
    id: UUID
    filename: str
    mime_type: str
    size_bytes: int
    status: str
    error: str | None = None
    page_count: int | None = None
    summary: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class ChatCreateIn(BaseModel):
    document_ids: list[UUID]
    title: str | None = None


class ChatOut(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    document_ids: list[UUID] = []

    class Config:
        from_attributes = True


class MessageOut(BaseModel):
    id: UUID
    role: str
    content: str
    citations_json: list | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=4000)

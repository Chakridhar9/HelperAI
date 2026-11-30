"""Pydantic schemas for doubts, replies, and server-side anonymity protection."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.doubt import Doubt, DoubtPriority, DoubtReply, DoubtStatus
from app.models.user import User


class DoubtCreateRequest(BaseModel):
    classroom_id: str = Field(..., min_length=1, description="Target classroom ID")
    subject: str | None = Field(default=None, max_length=100)
    original_transcript: str = Field(..., min_length=1, description="Student's raw transcribed words or text")
    structured_title: str = Field(..., min_length=1, max_length=300, description="Teacher-ready title")
    structured_question: str = Field(..., min_length=1, description="Structured teacher-ready question")
    topic: str | None = Field(default=None, max_length=150)
    subtopic: str | None = Field(default=None, max_length=150)
    context_notes: str | None = Field(default=None)
    original_language: str = Field(default="en", max_length=20)
    is_anonymous: bool = Field(default=False)
    priority: str = Field(default=DoubtPriority.NORMAL.value)
    idempotency_key: str | None = Field(default=None, max_length=64)


class DoubtReplyCreateRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000, description="Reply or follow-up text")


class DoubtStatusUpdateRequest(BaseModel):
    status: str | None = Field(default=None)
    priority: str | None = Field(default=None)


class DoubtReplyOut(BaseModel):
    id: str
    doubt_id: str
    author_id: str | None
    author_name: str
    author_role: str
    message: str
    created_at: datetime
    updated_at: datetime | None = None


class DoubtOut(BaseModel):
    id: str
    student_id: str | None
    student_name: str
    classroom_id: str
    classroom_name: str
    subject: str | None
    original_transcript: str
    structured_title: str
    structured_question: str
    topic: str | None
    subtopic: str | None
    context_notes: str | None
    original_language: str
    is_anonymous: bool
    priority: str
    status: str
    created_at: datetime
    updated_at: datetime
    answered_at: datetime | None = None
    resolved_at: datetime | None = None
    reply_count: int = 0
    replies: list[DoubtReplyOut] = []
    is_mine: bool = False


class DoubtListResponse(BaseModel):
    ok: bool = True
    doubts: list[DoubtOut]
    total: int


class DoubtDetailResponse(BaseModel):
    ok: bool = True
    doubt: DoubtOut


class DoubtReplyResponse(BaseModel):
    ok: bool = True
    reply: DoubtReplyOut
    updated_status: str


def serialize_reply(reply: DoubtReply, is_anonymous_doubt: bool, viewer: User) -> DoubtReplyOut:
    """Serialize a single reply with strict anonymity masking for students."""
    is_author_student = reply.author_role == "student"

    if is_anonymous_doubt and is_author_student:
        if viewer.id == reply.author_id:
            # Student viewer seeing their own reply
            author_id = reply.author_id
            author_name = reply.author.name if reply.author else "You (Anonymous)"
        else:
            # Teacher or other viewer — strictly mask identity
            author_id = None
            author_name = "Anonymous Student"
    else:
        author_id = reply.author_id
        author_name = reply.author.name if reply.author else "Classroom Member"

    return DoubtReplyOut(
        id=reply.id,
        doubt_id=reply.doubt_id,
        author_id=author_id,
        author_name=author_name,
        author_role=reply.author_role,
        message=reply.message,
        created_at=reply.created_at,
        updated_at=reply.updated_at,
    )


def serialize_doubt(doubt: Doubt, viewer: User, include_replies: bool = True) -> DoubtOut:
    """Serialize a doubt into DoubtOut, strictly enforcing server-side anonymity rules."""
    is_mine = viewer.id == doubt.student_id

    if doubt.is_anonymous:
        if is_mine:
            student_id = doubt.student_id
            student_name = f"{doubt.student.name} (Anonymous to teacher)" if doubt.student else "You"
        else:
            student_id = None
            student_name = "Anonymous Student"
    else:
        student_id = doubt.student_id
        student_name = doubt.student.name if doubt.student else "Student"

    replies_out: list[DoubtReplyOut] = []
    if include_replies and doubt.replies:
        replies_out = [
            serialize_reply(r, is_anonymous_doubt=doubt.is_anonymous, viewer=viewer)
            for r in doubt.replies
        ]

    return DoubtOut(
        id=doubt.id,
        student_id=student_id,
        student_name=student_name,
        classroom_id=doubt.classroom_id,
        classroom_name=doubt.classroom.name if doubt.classroom else "Classroom",
        subject=doubt.subject,
        original_transcript=doubt.original_transcript,
        structured_title=doubt.structured_title,
        structured_question=doubt.structured_question,
        topic=doubt.topic,
        subtopic=doubt.subtopic,
        context_notes=doubt.context_notes,
        original_language=doubt.original_language,
        is_anonymous=doubt.is_anonymous,
        priority=doubt.priority,
        status=doubt.status,
        created_at=doubt.created_at,
        updated_at=doubt.updated_at,
        answered_at=doubt.answered_at,
        resolved_at=doubt.resolved_at,
        reply_count=len(doubt.replies) if doubt.replies else 0,
        replies=replies_out,
        is_mine=is_mine,
    )

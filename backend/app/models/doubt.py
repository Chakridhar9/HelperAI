"""Doubt and DoubtReply ORM models for student-teacher classroom workflow."""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _generate_uuid() -> str:
    return str(uuid.uuid4())


class DoubtStatus(str, enum.Enum):
    SUBMITTED = "SUBMITTED"
    OPEN = "OPEN"
    ANSWERED = "ANSWERED"
    RESOLVED = "RESOLVED"


class DoubtPriority(str, enum.Enum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    URGENT = "URGENT"


class Doubt(Base):
    """A classroom doubt submitted by a student."""

    __tablename__ = "doubts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=_generate_uuid
    )
    student_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=False, index=True
    )
    classroom_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("classrooms.id"), nullable=False, index=True
    )
    subject: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    original_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    structured_title: Mapped[str] = mapped_column(String(300), nullable=False)
    structured_question: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str | None] = mapped_column(String(150), nullable=True, index=True)
    subtopic: Mapped[str | None] = mapped_column(String(150), nullable=True)
    context_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_language: Mapped[str] = mapped_column(String(20), default="en", nullable=False)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority: Mapped[str] = mapped_column(String(20), default=DoubtPriority.NORMAL.value, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default=DoubtStatus.SUBMITTED.value, nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    student = relationship("User", foreign_keys=[student_id], lazy="joined")
    classroom = relationship("Classroom", foreign_keys=[classroom_id], lazy="joined")
    replies = relationship(
        "DoubtReply",
        back_populates="doubt",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="DoubtReply.created_at.asc()",
    )

    __table_args__ = (
        Index("ix_doubts_classroom_status", "classroom_id", "status"),
        Index("ix_doubts_student_created", "student_id", "created_at"),
    )


class DoubtReply(Base):
    """A reply / follow-up message on a doubt."""

    __tablename__ = "doubt_replies"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=_generate_uuid
    )
    doubt_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("doubts.id"), nullable=False, index=True
    )
    author_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=False, index=True
    )
    author_role: Mapped[str] = mapped_column(String(20), nullable=False)  # "student" or "teacher"
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    doubt = relationship("Doubt", back_populates="replies")
    author = relationship("User", foreign_keys=[author_id], lazy="joined")

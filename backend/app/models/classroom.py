"""Classroom, Subject, and ClassroomMember models."""

import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _generate_uuid() -> str:
    return str(uuid.uuid4())


def _generate_classroom_code() -> str:
    """Generate a 6-character uppercase alphanumeric classroom join code."""
    return secrets.token_hex(3).upper()  # e.g. "A1B2C3"


class Classroom(Base):
    """A classroom created by a teacher."""

    __tablename__ = "classrooms"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=_generate_uuid
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    teacher_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(
        String(10), unique=True, nullable=False, default=_generate_classroom_code, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    teacher = relationship("User", back_populates="owned_classrooms", lazy="joined")
    subjects = relationship("Subject", back_populates="classroom", lazy="selectin", cascade="all, delete-orphan")
    members = relationship("ClassroomMember", back_populates="classroom", lazy="selectin", cascade="all, delete-orphan")


class Subject(Base):
    """A subject/topic within a classroom."""

    __tablename__ = "subjects"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=_generate_uuid
    )
    classroom_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("classrooms.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    classroom = relationship("Classroom", back_populates="subjects")


class ClassroomMember(Base):
    """Association table: student membership in a classroom."""

    __tablename__ = "classroom_members"
    __table_args__ = (
        UniqueConstraint("student_id", "classroom_id", name="uq_student_classroom"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=_generate_uuid
    )
    student_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=False, index=True
    )
    classroom_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("classrooms.id"), nullable=False, index=True
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    student = relationship("User", back_populates="classroom_memberships", lazy="joined")
    classroom = relationship("Classroom", back_populates="members")

"""SQLAlchemy model for persistent user notifications."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import relationship

from app.db.base import Base


class NotificationType:
    TEACHER_REPLY = "teacher_reply"
    NEW_DOUBT = "new_doubt"
    DOUBT_STATUS_CHANGED = "doubt_status_changed"


class Notification(Base):
    """Stores user notifications with read/unread tracking and direct doubt references."""

    __tablename__ = "notifications"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    classroom_id = Column(String(36), ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True)
    doubt_id = Column(String(36), ForeignKey("doubts.id", ondelete="CASCADE"), nullable=True, index=True)

    notification_type = Column(String(50), nullable=False, default=NotificationType.TEACHER_REPLY)
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    read_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    classroom = relationship("Classroom", foreign_keys=[classroom_id])
    doubt = relationship("Doubt", foreign_keys=[doubt_id])

    __table_args__ = (
        Index("ix_notifications_user_unread", "user_id", "is_read"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
    )

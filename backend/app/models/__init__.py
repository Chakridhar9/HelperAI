"""ORM models package — all models imported here for Alembic auto-detection."""

from app.models.system_meta import SystemMeta
from app.models.user import User
from app.models.classroom import Classroom, Subject, ClassroomMember
from app.models.doubt import Doubt, DoubtReply, DoubtStatus, DoubtPriority
from app.models.notification import Notification, NotificationType

__all__ = [
    "SystemMeta",
    "User",
    "Classroom",
    "Subject",
    "ClassroomMember",
    "Doubt",
    "DoubtReply",
    "DoubtStatus",
    "DoubtPriority",
    "Notification",
    "NotificationType",
]

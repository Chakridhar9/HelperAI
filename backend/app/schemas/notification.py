"""Pydantic schemas for Notification API."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict


class NotificationOut(BaseModel):
    id: str
    user_id: str
    classroom_id: str
    doubt_id: Optional[str] = None
    notification_type: str
    title: str
    message: str
    is_read: bool
    created_at: datetime
    read_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class NotificationListResponse(BaseModel):
    ok: bool = True
    notifications: list[NotificationOut]
    unread_count: int


class NotificationUpdateResponse(BaseModel):
    ok: bool = True
    notification: NotificationOut
    unread_count: int


class NotificationReadAllResponse(BaseModel):
    ok: bool = True
    marked_count: int
    unread_count: int = 0

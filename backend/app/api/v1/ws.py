"""Authenticated WebSocket endpoint for classroom real-time updates (Stage 3 auth + Stage 7 events)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.classroom import Classroom, ClassroomMember
from app.models.user import User

router = APIRouter(prefix="/ws", tags=["WebSocket"])


@router.websocket("/classrooms/{classroom_id}")
async def classroom_websocket(
    websocket: WebSocket,
    classroom_id: str,
    token: Annotated[str | None, Query()] = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Authenticate WS connection via JWT and authorize classroom membership server-side."""
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing token")
        return

    try:
        payload = decode_access_token(token, settings)
    except HTTPException:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
        return

    user = db.query(User).filter(User.id == payload["sub"]).first()
    classroom = db.query(Classroom).filter(Classroom.id == classroom_id).first()
    if user is None or classroom is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized")
        return

    has_access = False
    if user.role == "teacher":
        has_access = classroom.teacher_id == user.id
    else:
        has_access = (
            db.query(ClassroomMember)
            .filter(
                ClassroomMember.classroom_id == classroom.id,
                ClassroomMember.student_id == user.id,
            )
            .first()
            is not None
        )

    if not has_access:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Forbidden")
        return

    await websocket.accept()
    await websocket.send_json(
        {
            "type": "connected",
            "classroom_id": classroom.id,
            "role": user.role,
        }
    )

    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        return

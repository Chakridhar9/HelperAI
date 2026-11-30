"""Authenticated WebSocket endpoint and ConnectionManager for real-time classroom events."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.classroom import Classroom, ClassroomMember
from app.models.user import User

logger = logging.getLogger("helperai.ws")

router = APIRouter(prefix="/ws", tags=["WebSocket"])


class ConnectionManager:
    """Manages active classroom WebSocket connections with authorization tracking."""

    def __init__(self) -> None:
        # classroom_id -> list of (WebSocket, user_id, role)
        self._connections: dict[str, list[tuple[WebSocket, str, str]]] = {}

    async def connect(self, websocket: WebSocket, classroom_id: str, user_id: str, role: str) -> None:
        await websocket.accept()
        if classroom_id not in self._connections:
            self._connections[classroom_id] = []
        self._connections[classroom_id].append((websocket, user_id, role))
        logger.debug("WS connected: user=%s (role=%s) in classroom=%s", user_id, role, classroom_id)

    def disconnect(self, websocket: WebSocket, classroom_id: str) -> None:
        if classroom_id in self._connections:
            self._connections[classroom_id] = [
                conn for conn in self._connections[classroom_id] if conn[0] != websocket
            ]
            if not self._connections[classroom_id]:
                del self._connections[classroom_id]

    async def broadcast_to_classroom(
        self,
        classroom_id: str,
        message: dict,
        role_filter: str | None = None,
        exclude_user_id: str | None = None,
    ) -> None:
        """Broadcast an event to all authorized connections in a classroom."""
        if classroom_id not in self._connections:
            return
        dead = []
        for ws, uid, role in self._connections[classroom_id]:
            if role_filter and role != role_filter:
                continue
            if exclude_user_id and uid == exclude_user_id:
                continue
            try:
                await ws.send_json(message)
            except Exception:
                dead.append((ws, uid, role))
        for item in dead:
            if classroom_id in self._connections and item in self._connections[classroom_id]:
                self._connections[classroom_id].remove(item)

    async def send_to_user(self, classroom_id: str, user_id: str, message: dict) -> None:
        """Send an event directly to a specific user's active sockets in a classroom."""
        if classroom_id not in self._connections:
            return
        for ws, uid, _ in self._connections[classroom_id]:
            if uid == user_id:
                try:
                    await ws.send_json(message)
                except Exception:
                    pass


ws_manager = ConnectionManager()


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

    await ws_manager.connect(websocket, classroom_id=classroom.id, user_id=user.id, role=user.role)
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
        ws_manager.disconnect(websocket, classroom_id=classroom.id)

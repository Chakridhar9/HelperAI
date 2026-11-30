"""API endpoints for Doubt submission, retrieval, replies, and lifecycle management."""

from datetime import datetime, timezone, timedelta
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.v1.ws import ws_manager
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.classroom import Classroom, ClassroomMember
from app.models.doubt import Doubt, DoubtPriority, DoubtReply, DoubtStatus
from app.models.notification import Notification, NotificationType
from app.models.user import User
from app.schemas.doubt import (
    DoubtCreateRequest,
    DoubtDetailResponse,
    DoubtListResponse,
    DoubtOut,
    DoubtReplyCreateRequest,
    DoubtReplyResponse,
    DoubtStatusUpdateRequest,
    serialize_doubt,
    serialize_reply,
)

logger = logging.getLogger("helperai.doubts")

router = APIRouter(prefix="/doubts", tags=["Doubts Workflow"])


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post(
    "",
    response_model=DoubtDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new classroom doubt",
)
async def create_doubt(
    body: DoubtCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DoubtDetailResponse:
    """Submit a verified, teacher-ready doubt to a classroom.

    Enforces classroom membership, duplicate prevention, and server-side anonymity.
    """
    classroom = db.query(Classroom).filter(Classroom.id == body.classroom_id).first()
    if not classroom:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Classroom not found.",
        )

    # Membership check: Student must be enrolled, or Teacher must own the classroom
    if current_user.role == "teacher":
        if classroom.teacher_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot submit a doubt to a classroom you do not teach.",
            )
    else:
        membership = (
            db.query(ClassroomMember)
            .filter(
                ClassroomMember.classroom_id == classroom.id,
                ClassroomMember.student_id == current_user.id,
            )
            .first()
        )
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You must be a member of this classroom to submit a doubt.",
            )

    # Duplicate prevention: check recent identical submission within 60s
    recent_window = datetime.now(timezone.utc) - timedelta(seconds=60)
    duplicate = (
        db.query(Doubt)
        .filter(
            Doubt.student_id == current_user.id,
            Doubt.classroom_id == classroom.id,
            Doubt.structured_title == body.structured_title.strip(),
            Doubt.created_at >= recent_window,
        )
        .first()
    )
    if duplicate:
        logger.warning("Duplicate doubt submission detected from user=%s", current_user.id)
        return DoubtDetailResponse(ok=True, doubt=serialize_doubt(duplicate, current_user))

    # Normalize fields
    clean_title = body.structured_title.strip()
    clean_question = body.structured_question.strip()
    clean_transcript = body.original_transcript.strip()

    if not clean_title or not clean_question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Title and structured question cannot be empty.",
        )

    priority_val = body.priority.upper() if body.priority else DoubtPriority.NORMAL.value
    if priority_val not in DoubtPriority._value2member_map_:
        priority_val = DoubtPriority.NORMAL.value

    doubt = Doubt(
        student_id=current_user.id,
        classroom_id=classroom.id,
        subject=body.subject.strip() if body.subject else None,
        original_transcript=clean_transcript,
        structured_title=clean_title,
        structured_question=clean_question,
        topic=body.topic.strip() if body.topic else None,
        subtopic=body.subtopic.strip() if body.subtopic else None,
        context_notes=body.context_notes.strip() if body.context_notes else None,
        original_language=body.original_language or "en",
        is_anonymous=body.is_anonymous,
        priority=priority_val,
        status=DoubtStatus.SUBMITTED.value,
    )

    db.add(doubt)
    db.commit()
    db.refresh(doubt)

    # If submitted by student, create persistent notification for the classroom teacher
    if current_user.role == "student" and classroom.teacher_id:
        student_display = "Anonymous Student" if doubt.is_anonymous else current_user.name
        teacher_notif = Notification(
            user_id=classroom.teacher_id,
            classroom_id=classroom.id,
            doubt_id=doubt.id,
            notification_type=NotificationType.NEW_DOUBT,
            title=f"New Doubt: {doubt.structured_title[:60]}",
            message=f"{student_display} submitted a new doubt in {classroom.name}.",
            created_at=datetime.now(timezone.utc),
        )
        db.add(teacher_notif)
        db.commit()

    logger.info("Created doubt %s in classroom %s (anon=%s)", doubt.id, classroom.id, doubt.is_anonymous)

    # Broadcast real-time event to classroom
    await ws_manager.broadcast_to_classroom(
        classroom_id=classroom.id,
        message={
            "type": "new_doubt",
            "doubt_id": doubt.id,
            "title": doubt.structured_title,
            "subject": doubt.subject,
            "status": doubt.status,
            "priority": doubt.priority,
            "is_anonymous": doubt.is_anonymous,
            "classroom_id": classroom.id,
        },
    )

    return DoubtDetailResponse(ok=True, doubt=serialize_doubt(doubt, current_user))


@router.get(
    "",
    response_model=DoubtListResponse,
    summary="List classroom doubts with role-based access & anonymity",
)
def list_doubts(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    classroom_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    subject: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    search: str | None = Query(default=None),
    mine_only: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> DoubtListResponse:
    """Retrieve filtered doubts.

    - Students: See their own doubts across classrooms (or in a specific classroom).
    - Teachers: See doubts in classrooms they own/teach, with strict anonymity masking.
    """
    query = db.query(Doubt)

    if current_user.role == "teacher":
        # Teacher view: only classrooms owned by this teacher
        owned_classrooms = (
            db.query(Classroom.id).filter(Classroom.teacher_id == current_user.id).all()
        )
        owned_ids = [c[0] for c in owned_classrooms]
        if not owned_ids:
            return DoubtListResponse(ok=True, doubts=[], total=0)

        if classroom_id:
            if classroom_id not in owned_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You are not authorized to view doubts for this classroom.",
                )
            query = query.filter(Doubt.classroom_id == classroom_id)
        else:
            query = query.filter(Doubt.classroom_id.in_(owned_ids))

    else:
        # Student view: always restricted to their own doubts by default
        query = query.filter(Doubt.student_id == current_user.id)
        if classroom_id:
            query = query.filter(Doubt.classroom_id == classroom_id)

    # Filters
    if status:
        query = query.filter(Doubt.status == status.upper())
    if subject and subject != "All Subjects":
        query = query.filter(Doubt.subject == subject)
    if priority:
        query = query.filter(Doubt.priority == priority.upper())
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Doubt.structured_title.ilike(term),
                Doubt.structured_question.ilike(term),
                Doubt.topic.ilike(term),
            )
        )

    total = query.count()
    doubts = (
        query.order_by(Doubt.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    serialized = [serialize_doubt(d, current_user, include_replies=True) for d in doubts]
    return DoubtListResponse(ok=True, doubts=serialized, total=total)


@router.get(
    "/{doubt_id}",
    response_model=DoubtDetailResponse,
    summary="Get single doubt detail and full reply thread",
)
def get_doubt(
    doubt_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DoubtDetailResponse:
    """Retrieve full doubt thread.

    Enforces ownership (student) or teaching authorization (teacher).
    Strictly protects student anonymity when viewing.
    """
    doubt = db.query(Doubt).filter(Doubt.id == doubt_id).first()
    if not doubt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doubt not found.",
        )

    # Authorization
    if current_user.role == "student":
        if doubt.student_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view another student's private doubt.",
            )
    else:  # teacher
        if doubt.classroom.teacher_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to view doubts for this classroom.",
            )

    return DoubtDetailResponse(ok=True, doubt=serialize_doubt(doubt, current_user, include_replies=True))


@router.post(
    "/{doubt_id}/replies",
    response_model=DoubtReplyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Post a reply or follow-up to a doubt thread",
)
async def post_reply(
    doubt_id: str,
    body: DoubtReplyCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DoubtReplyResponse:
    """Add a response or follow-up question.

    - Teacher reply: sets status -> ANSWERED and records answered_at.
    - Student reply: sets status -> OPEN (reopens for teacher).
    """
    doubt = db.query(Doubt).filter(Doubt.id == doubt_id).first()
    if not doubt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doubt not found.",
        )

    # Authorization
    if current_user.role == "student":
        if doubt.student_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only reply to your own doubts.",
            )
    else:
        if doubt.classroom.teacher_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to reply to doubts in this classroom.",
            )

    msg = body.message.strip()
    if not msg:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Reply message cannot be empty.",
        )

    now = datetime.now(timezone.utc)
    reply = DoubtReply(
        doubt_id=doubt.id,
        author_id=current_user.id,
        author_role=current_user.role,
        message=msg,
        created_at=now,
    )

    # State transition & Notification creation
    notif_to_create = None
    if current_user.role == "teacher":
        doubt.status = DoubtStatus.ANSWERED.value
        doubt.answered_at = now
        doubt.resolved_at = None
        doubt.updated_at = now
        # Create persistent notification for the student
        notif_to_create = Notification(
            user_id=doubt.student_id,
            classroom_id=doubt.classroom_id,
            doubt_id=doubt.id,
            notification_type=NotificationType.TEACHER_REPLY,
            title="Teacher Replied to Your Doubt",
            message=f"{current_user.name} answered your doubt: '{doubt.structured_title[:50]}...'",
            created_at=now,
        )
    else:
        # Student follow-up transitions to OPEN
        doubt.status = DoubtStatus.OPEN.value
        doubt.resolved_at = None
        doubt.updated_at = now
        # Notify the teacher of student follow-up
        if doubt.classroom and doubt.classroom.teacher_id:
            student_display = "Anonymous Student" if doubt.is_anonymous else current_user.name
            notif_to_create = Notification(
                user_id=doubt.classroom.teacher_id,
                classroom_id=doubt.classroom_id,
                doubt_id=doubt.id,
                notification_type=NotificationType.DOUBT_STATUS_CHANGED,
                title="Student Follow-up on Doubt",
                message=f"{student_display} posted a follow-up on '{doubt.structured_title[:50]}...'",
                created_at=now,
            )

    db.add(reply)
    if notif_to_create:
        db.add(notif_to_create)
    db.commit()
    db.refresh(reply)
    db.refresh(doubt)

    # Broadcast event
    await ws_manager.broadcast_to_classroom(
        classroom_id=doubt.classroom_id,
        message={
            "type": "new_reply",
            "doubt_id": doubt.id,
            "reply_id": reply.id,
            "author_role": current_user.role,
            "author_id": current_user.id,
            "updated_status": doubt.status,
            "student_id": doubt.student_id,
            "classroom_id": doubt.classroom_id,
        },
    )

    return DoubtReplyResponse(
        ok=True,
        reply=serialize_reply(reply, is_anonymous_doubt=doubt.is_anonymous, viewer=current_user),
        updated_status=doubt.status,
    )


@router.patch(
    "/{doubt_id}/status",
    response_model=DoubtDetailResponse,
    summary="Update doubt status (resolve/reopen) or priority",
)
async def update_doubt_status(
    doubt_id: str,
    body: DoubtStatusUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> DoubtDetailResponse:
    """Transition doubt lifecycle or update priority."""
    doubt = db.query(Doubt).filter(Doubt.id == doubt_id).first()
    if not doubt:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Doubt not found.",
        )

    # Authorization
    is_owner = doubt.student_id == current_user.id
    is_teacher = doubt.classroom.teacher_id == current_user.id

    if not is_owner and not is_teacher:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to update this doubt.",
        )

    now = datetime.now(timezone.utc)

    status_notif = None
    if body.status:
        target_status = body.status.upper()
        if target_status not in DoubtStatus._value2member_map_:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid status: {body.status}",
            )

        # Student rules: can resolve or reopen
        if current_user.role == "student" and target_status not in (DoubtStatus.RESOLVED.value, DoubtStatus.OPEN.value):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students can only resolve or reopen doubts.",
            )

        student_display = "Anonymous Student" if doubt.is_anonymous else current_user.name
        if target_status == DoubtStatus.RESOLVED.value:
            doubt.resolved_at = now
            if current_user.role == "student" and doubt.classroom and doubt.classroom.teacher_id:
                status_notif = Notification(
                    user_id=doubt.classroom.teacher_id,
                    classroom_id=doubt.classroom_id,
                    doubt_id=doubt.id,
                    notification_type=NotificationType.DOUBT_STATUS_CHANGED,
                    title="Doubt Resolved",
                    message=f"{student_display} marked '{doubt.structured_title[:50]}...' as resolved.",
                    created_at=now,
                )
            elif current_user.role == "teacher":
                status_notif = Notification(
                    user_id=doubt.student_id,
                    classroom_id=doubt.classroom_id,
                    doubt_id=doubt.id,
                    notification_type=NotificationType.DOUBT_STATUS_CHANGED,
                    title="Doubt Resolved by Teacher",
                    message=f"Your teacher marked '{doubt.structured_title[:50]}...' as resolved.",
                    created_at=now,
                )
        elif target_status == DoubtStatus.OPEN.value:
            doubt.resolved_at = None
            if current_user.role == "student" and doubt.classroom and doubt.classroom.teacher_id:
                status_notif = Notification(
                    user_id=doubt.classroom.teacher_id,
                    classroom_id=doubt.classroom_id,
                    doubt_id=doubt.id,
                    notification_type=NotificationType.DOUBT_STATUS_CHANGED,
                    title="Doubt Reopened",
                    message=f"{student_display} reopened '{doubt.structured_title[:50]}...'.",
                    created_at=now,
                )

        doubt.status = target_status
        doubt.updated_at = now

    if body.priority and is_teacher:
        target_priority = body.priority.upper()
        if target_priority in DoubtPriority._value2member_map_:
            doubt.priority = target_priority
            doubt.updated_at = now

    if status_notif:
        db.add(status_notif)
    db.commit()
    db.refresh(doubt)

    # Broadcast event
    await ws_manager.broadcast_to_classroom(
        classroom_id=doubt.classroom_id,
        message={
            "type": "doubt_status_changed",
            "doubt_id": doubt.id,
            "status": doubt.status,
            "priority": doubt.priority,
            "classroom_id": doubt.classroom_id,
            "student_id": doubt.student_id,
        },
    )

    return DoubtDetailResponse(ok=True, doubt=serialize_doubt(doubt, current_user, include_replies=True))

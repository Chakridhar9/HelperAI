"""Classroom, subject, and membership endpoints with strict server-side RBAC."""

import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_student, require_teacher
from app.db.session import get_db
from app.models.classroom import Classroom, ClassroomMember, Subject
from app.models.user import User
from app.schemas.classroom import (
    ClassroomListResponse,
    ClassroomResponse,
    CreateClassroomRequest,
    CreateSubjectRequest,
    JoinClassroomRequest,
    JoinClassroomResponse,
    SubjectResponse,
)

router = APIRouter(prefix="/classrooms", tags=["Classrooms"])


def _classroom_to_response(classroom: Classroom) -> ClassroomResponse:
    return ClassroomResponse(
        id=classroom.id,
        name=classroom.name,
        description=classroom.description,
        teacher_id=classroom.teacher_id,
        teacher_name=classroom.teacher.name if classroom.teacher else "Teacher",
        code=classroom.code,
        created_at=classroom.created_at,
        subjects=[SubjectResponse.model_validate(s) for s in classroom.subjects],
        member_count=len(classroom.members),
    )


def _user_has_classroom_access(db: Session, user: User, classroom: Classroom) -> bool:
    """Verify server-side whether a user owns or is enrolled in a classroom."""
    if user.role == "teacher":
        return classroom.teacher_id == user.id
    membership = (
        db.query(ClassroomMember)
        .filter(
            ClassroomMember.classroom_id == classroom.id,
            ClassroomMember.student_id == user.id,
        )
        .first()
    )
    return membership is not None


@router.post("", response_model=ClassroomResponse, status_code=status.HTTP_201_CREATED)
def create_classroom(
    body: CreateClassroomRequest,
    teacher: Annotated[User, Depends(require_teacher)],
    db: Annotated[Session, Depends(get_db)],
) -> ClassroomResponse:
    """Create a new classroom (teacher only) with a unique join code."""
    name = body.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Classroom name cannot be blank.",
        )

    code = secrets.token_hex(3).upper()
    while db.query(Classroom).filter(Classroom.code == code).first() is not None:
        code = secrets.token_hex(3).upper()

    classroom = Classroom(
        id=str(uuid.uuid4()),
        name=name,
        description=body.description.strip(),
        teacher_id=teacher.id,
        code=code,
    )
    db.add(classroom)
    db.commit()
    db.refresh(classroom)
    return _classroom_to_response(classroom)


@router.get("", response_model=ClassroomListResponse)
def list_classrooms(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ClassroomListResponse:
    """List classrooms owned by the teacher or joined by the student."""
    if user.role == "teacher":
        classrooms = (
            db.query(Classroom)
            .filter(Classroom.teacher_id == user.id)
            .order_by(Classroom.created_at.desc())
            .all()
        )
    else:
        classrooms = (
            db.query(Classroom)
            .join(ClassroomMember, ClassroomMember.classroom_id == Classroom.id)
            .filter(ClassroomMember.student_id == user.id)
            .order_by(Classroom.created_at.desc())
            .all()
        )
    return ClassroomListResponse(
        classrooms=[_classroom_to_response(c) for c in classrooms]
    )


@router.post("/join", response_model=JoinClassroomResponse)
def join_classroom(
    body: JoinClassroomRequest,
    student: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
) -> JoinClassroomResponse:
    """Join a classroom using its join code (student only)."""
    normalized_code = body.code.strip().upper()
    classroom = db.query(Classroom).filter(Classroom.code == normalized_code).first()
    if classroom is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Classroom code not found.",
        )

    existing = (
        db.query(ClassroomMember)
        .filter(
            ClassroomMember.classroom_id == classroom.id,
            ClassroomMember.student_id == student.id,
        )
        .first()
    )
    if existing is not None:
        return JoinClassroomResponse(
            ok=True,
            message="You are already a member of this classroom.",
            classroom=_classroom_to_response(classroom),
        )

    membership = ClassroomMember(
        id=str(uuid.uuid4()),
        student_id=student.id,
        classroom_id=classroom.id,
    )
    db.add(membership)
    db.commit()
    db.refresh(classroom)
    return JoinClassroomResponse(
        ok=True,
        message=f"Joined classroom '{classroom.name}'.",
        classroom=_classroom_to_response(classroom),
    )


@router.get("/{classroom_id}", response_model=ClassroomResponse)
def get_classroom(
    classroom_id: str,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> ClassroomResponse:
    """Get classroom details if the user owns or is enrolled in it."""
    classroom = db.query(Classroom).filter(Classroom.id == classroom_id).first()
    if classroom is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Classroom not found.",
        )
    if not _user_has_classroom_access(db, user, classroom):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this classroom.",
        )
    return _classroom_to_response(classroom)


@router.post(
    "/{classroom_id}/subjects",
    response_model=SubjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_subject(
    classroom_id: str,
    body: CreateSubjectRequest,
    teacher: Annotated[User, Depends(require_teacher)],
    db: Annotated[Session, Depends(get_db)],
) -> SubjectResponse:
    """Add a subject to a classroom owned by the current teacher."""
    classroom = db.query(Classroom).filter(Classroom.id == classroom_id).first()
    if classroom is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Classroom not found.",
        )
    if classroom.teacher_id != teacher.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the classroom owner can add subjects.",
        )

    name = body.name.strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Subject name cannot be blank.",
        )

    subject = Subject(
        id=str(uuid.uuid4()),
        classroom_id=classroom.id,
        name=name,
    )
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return SubjectResponse.model_validate(subject)

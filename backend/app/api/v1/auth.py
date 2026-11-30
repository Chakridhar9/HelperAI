"""Authentication endpoints — register, login, verify email, me, demo logins."""

import logging
import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.classroom import Classroom, ClassroomMember, Subject
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    VerifyEmailResponse,
)

logger = logging.getLogger("helperai.auth")

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _user_to_response(user: User) -> UserResponse:
    return UserResponse.model_validate(user)


def _user_to_token_response(user: User, settings: Settings) -> TokenResponse:
    token = create_access_token(user.id, user.role, settings)
    return TokenResponse(
        access_token=token,
        user=_user_to_response(user),
    )


# ---------------------------------------------------------------------------
# Register
# ---------------------------------------------------------------------------

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    """Register a new student or teacher account."""
    existing = db.query(User).filter(User.email == body.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    verification_token = secrets.token_urlsafe(32)
    user = User(
        id=str(uuid.uuid4()),
        name=body.name,
        email=body.email,
        hashed_password=hash_password(body.password),
        role=body.role,
        is_verified=False,
        is_demo=False,
        preferred_language=body.preferred_language,
        verification_token=verification_token,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Email verification handling
    smtp_configured = bool(settings.smtp_host.strip())
    if smtp_configured:
        # TODO (Stage 10): Send real verification email via SMTP
        logger.info("SMTP configured — verification email would be sent to %s", user.email)
    elif settings.allow_dev_verification_links:
        logger.info(
            "DEV ONLY — Email verification link: /api/v1/auth/verify-email/%s",
            verification_token,
        )
    else:
        # Production without SMTP: user is told to verify but no link is logged
        logger.warning(
            "No SMTP configured in production — user %s cannot receive verification email.",
            user.email,
        )

    return _user_to_token_response(user, settings)


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

@router.post("/login", response_model=TokenResponse)
def login(
    body: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    """Authenticate with email and password."""
    user = db.query(User).filter(User.email == body.email).first()
    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    return _user_to_token_response(user, settings)


# ---------------------------------------------------------------------------
# Email verification
# ---------------------------------------------------------------------------

@router.post("/verify-email/{token}", response_model=VerifyEmailResponse)
def verify_email(
    token: str,
    db: Annotated[Session, Depends(get_db)],
) -> VerifyEmailResponse:
    """Verify a user's email address using their verification token."""
    user = db.query(User).filter(User.verification_token == token).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid or expired verification token.",
        )
    user.is_verified = True
    user.verification_token = None
    db.commit()
    return VerifyEmailResponse(ok=True, message="Email verified successfully.")


# ---------------------------------------------------------------------------
# Current user
# ---------------------------------------------------------------------------

@router.get("/me", response_model=UserResponse)
def get_me(
    user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """Get the currently authenticated user's profile."""
    return _user_to_response(user)


# ---------------------------------------------------------------------------
# Demo logins & Demo Classroom Setup
# ---------------------------------------------------------------------------

_DEMO_STUDENT_EMAIL = "demo-student@helperai.local"
_DEMO_TEACHER_EMAIL = "demo-teacher@helperai.local"
_DEMO_CLASSROOM_NAME = "CS201 — Data Structures & Algorithms"
_DEMO_CLASSROOM_CODE = "DSA2026"
_DEMO_SUBJECTS = ["Recursion", "Trees & Graphs", "Dynamic Programming"]


def _ensure_demo_classroom_and_memberships(db: Session) -> None:
    """Ensure Demo Teacher, Demo Student, demo classroom and membership exist idempotently."""
    # Ensure Demo Teacher user
    teacher = db.query(User).filter(User.email == _DEMO_TEACHER_EMAIL).first()
    if teacher is None:
        teacher = User(
            id=str(uuid.uuid4()),
            name="Demo Teacher",
            email=_DEMO_TEACHER_EMAIL,
            hashed_password=hash_password(secrets.token_urlsafe(16)),
            role="teacher",
            is_verified=True,
            is_demo=True,
            preferred_language="en",
        )
        db.add(teacher)
        db.commit()
        db.refresh(teacher)

    # Ensure Demo Student user
    student = db.query(User).filter(User.email == _DEMO_STUDENT_EMAIL).first()
    if student is None:
        student = User(
            id=str(uuid.uuid4()),
            name="Demo Student",
            email=_DEMO_STUDENT_EMAIL,
            hashed_password=hash_password(secrets.token_urlsafe(16)),
            role="student",
            is_verified=True,
            is_demo=True,
            preferred_language="en",
        )
        db.add(student)
        db.commit()
        db.refresh(student)

    # Ensure Demo Classroom owned by Demo Teacher
    classroom = (
        db.query(Classroom)
        .filter(Classroom.name == _DEMO_CLASSROOM_NAME, Classroom.teacher_id == teacher.id)
        .first()
    )
    if classroom is None:
        # Check if code is already used, if so generate a fresh one or fallback
        code = _DEMO_CLASSROOM_CODE
        if db.query(Classroom).filter(Classroom.code == code).first() is not None:
            code = secrets.token_hex(3).upper()

        classroom = Classroom(
            id=str(uuid.uuid4()),
            name=_DEMO_CLASSROOM_NAME,
            description="Official demo classroom for HelperAI voice & doubt workflows.",
            teacher_id=teacher.id,
            code=code,
        )
        db.add(classroom)
        db.commit()
        db.refresh(classroom)

    # Ensure default subjects exist for demo classroom
    existing_subject_names = {s.name for s in classroom.subjects}
    for subj_name in _DEMO_SUBJECTS:
        if subj_name not in existing_subject_names:
            db.add(
                Subject(
                    id=str(uuid.uuid4()),
                    classroom_id=classroom.id,
                    name=subj_name,
                )
            )

    # Ensure Demo Student is enrolled in demo classroom
    membership = (
        db.query(ClassroomMember)
        .filter(
            ClassroomMember.classroom_id == classroom.id,
            ClassroomMember.student_id == student.id,
        )
        .first()
    )
    if membership is None:
        db.add(
            ClassroomMember(
                id=str(uuid.uuid4()),
                student_id=student.id,
                classroom_id=classroom.id,
            )
        )

    db.commit()


def _get_or_create_demo_user(
    db: Session,
    settings: Settings,
    email: str,
    name: str,
    role: str,
) -> TokenResponse:
    """Return an existing demo account or create one. Demo accounts are pre-verified."""
    if not settings.demo_mode_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo mode is disabled.",
        )

    _ensure_demo_classroom_and_memberships(db)

    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(
            id=str(uuid.uuid4()),
            name=name,
            email=email,
            hashed_password=hash_password(secrets.token_urlsafe(16)),
            role=role,
            is_verified=True,
            is_demo=True,
            preferred_language="en",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        logger.info("Created demo %s account: %s", role, email)

    return _user_to_token_response(user, settings)


@router.post("/demo/student", response_model=TokenResponse)
def demo_student_login(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    """Log in as the demo student account."""
    return _get_or_create_demo_user(
        db, settings, _DEMO_STUDENT_EMAIL, "Demo Student", "student"
    )


@router.post("/demo/teacher", response_model=TokenResponse)
def demo_teacher_login(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    """Log in as the demo teacher account."""
    return _get_or_create_demo_user(
        db, settings, _DEMO_TEACHER_EMAIL, "Demo Teacher", "teacher"
    )

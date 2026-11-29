"""Classroom, Subject, and Membership schemas."""

from datetime import datetime

from pydantic import BaseModel, Field


class CreateClassroomRequest(BaseModel):
    """Teacher creates a new classroom."""
    name: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=1000)


class JoinClassroomRequest(BaseModel):
    """Student joins a classroom by code."""
    code: str = Field(..., min_length=4, max_length=10)


class CreateSubjectRequest(BaseModel):
    """Add a subject to a classroom."""
    name: str = Field(..., min_length=1, max_length=200)


class SubjectResponse(BaseModel):
    id: str
    name: str
    classroom_id: str
    created_at: datetime
    model_config = {"from_attributes": True}


class ClassroomMemberResponse(BaseModel):
    id: str
    student_id: str
    student_name: str
    joined_at: datetime


class ClassroomResponse(BaseModel):
    """Classroom representation."""
    id: str
    name: str
    description: str
    teacher_id: str
    teacher_name: str
    code: str
    created_at: datetime
    subjects: list[SubjectResponse] = []
    member_count: int = 0

    model_config = {"from_attributes": True}


class ClassroomListResponse(BaseModel):
    """List of classrooms for the current user."""
    classrooms: list[ClassroomResponse]


class JoinClassroomResponse(BaseModel):
    ok: bool
    message: str
    classroom: ClassroomResponse | None = None

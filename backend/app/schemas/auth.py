"""Auth request/response schemas with strict validation."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    """Student or teacher registration."""
    name: str = Field(..., min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["student", "teacher"] = "student"
    preferred_language: str = Field(default="en", max_length=20)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Name cannot be blank.")
        return v.strip()


class LoginRequest(BaseModel):
    """Email + password login."""
    email: EmailStr
    password: str = Field(..., min_length=1)


class TokenResponse(BaseModel):
    """JWT access token response."""
    access_token: str
    token_type: str = "bearer"
    user: "UserResponse"


class UserResponse(BaseModel):
    """Public user representation (never exposes hashed password)."""
    id: str
    name: str
    email: str
    role: str
    is_verified: bool
    is_demo: bool
    preferred_language: str
    created_at: datetime

    model_config = {"from_attributes": True}


class VerifyEmailResponse(BaseModel):
    """Email verification result."""
    ok: bool
    message: str


class DemoLoginRequest(BaseModel):
    """Optional body for demo login (can be empty)."""
    pass


# Resolve forward reference
TokenResponse.model_rebuild()

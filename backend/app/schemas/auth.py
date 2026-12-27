import re
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

UserPersona = Literal[
    "student",
    "working_professional",
    "freelancer",
    "entrepreneur",
    "self_employed",
    "other",
]


def normalize_persona_input(value: object) -> object:
    """Keep clients using the previous two persona values compatible."""
    if value == "professional":
        return "working_professional"
    if value == "general":
        return "other"
    return value


def normalize_persona(value: object) -> UserPersona:
    """Map legacy or missing profile values to the current safe persona set."""
    if value == "student":
        return "student"
    if value in ("professional", "working_professional"):
        return "working_professional"
    if value == "freelancer":
        return "freelancer"
    if value == "entrepreneur":
        return "entrepreneur"
    if value == "self_employed":
        return "self_employed"
    return "other"


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)
    persona: UserPersona = "other"

    @field_validator("persona", mode="before")
    @classmethod
    def normalize_legacy_persona(cls, value: object) -> object:
        return normalize_persona_input(value)

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters long.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not re.search(r"[A-Z]", value):
            raise ValueError("Password must contain at least one uppercase letter.")
        if not re.search(r"[a-z]", value):
            raise ValueError("Password must contain at least one lowercase letter.")
        if not re.search(r"\d", value):
            raise ValueError("Password must contain at least one digit.")
        if not re.search(r"[^A-Za-z0-9]", value):
            raise ValueError("Password must contain at least one special character.")
        return value

    @model_validator(mode="after")
    def passwords_match(self) -> "RegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: EmailStr
    persona: UserPersona = "other"
    timezone: str = "UTC"
    is_active: bool = True
    created_at: str
    updated_at: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse

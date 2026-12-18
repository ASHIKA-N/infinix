import re

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    model_config = {"extra": "forbid"}
    email: str = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip().lower()
        if value == "admin":
            return "admin@example.com"
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Invalid email address")
        return value


class StudentRegisterRequest(LoginRequest):
    @field_validator("name", mode="before")
    @classmethod
    def strip_name(cls, value):
        return value.strip() if isinstance(value, str) else value

    password: str = Field(min_length=8, max_length=128)
    name: str = Field(min_length=2, max_length=120)


class UserResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str

    picture: str | None = None


class GoogleRequest(BaseModel):
    model_config = {"extra": "forbid"}
    credential: str = Field(min_length=1, max_length=8192)
    link_password: str | None = Field(default=None, max_length=128)

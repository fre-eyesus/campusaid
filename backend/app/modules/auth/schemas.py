from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.modules.users.schemas import (
    Email,
    FullName,
    Password,
    StrictInput,
    StudentID,
    UserOut,
    check_new_password,
)


class RegisterRequest(StrictInput):
    """Student self-registration. There is deliberately no `role` field (PRD FR-001)."""

    full_name: FullName
    email: Email
    student_id: StudentID
    password: Password
    password_confirm: Password

    @model_validator(mode="after")
    def _passwords(self) -> Self:
        if self.password != self.password_confirm:
            raise ValueError("Passwords don't match.")
        check_new_password(self.password, self.email)
        return self


class LoginRequest(StrictInput):
    email: Email
    password: Password


class ForgotPasswordRequest(StrictInput):
    email: Email


class ResetPasswordRequest(StrictInput):
    token: str = Field(min_length=20, max_length=200)
    new_password: Password
    new_password_confirm: Password

    @model_validator(mode="after")
    def _passwords(self) -> Self:
        if self.new_password != self.new_password_confirm:
            raise ValueError("Passwords don't match.")
        check_new_password(self.new_password, None)
        return self


class SessionResponse(BaseModel):
    user: UserOut


class MessageResponse(BaseModel):
    message: str

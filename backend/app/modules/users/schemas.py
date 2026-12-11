import re
import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.security import PASSWORD_MAX_LENGTH, password_policy_errors
from app.modules.users.models import UserRole

STUDENT_ID_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9/\-]{2,31}$")


def _clean_name(value: str) -> str:
    value = " ".join(value.split())
    if len(value) < 2:
        raise ValueError("Enter your full name.")
    return value


def _clean_student_id(value: str) -> str:
    value = value.strip().upper()
    if not STUDENT_ID_PATTERN.match(value):
        raise ValueError("Student ID must be 3-32 characters: letters, numbers, '/' or '-'.")
    return value


def _lower_email(value: str) -> str:
    return value.strip().lower()


FullName = Annotated[str, Field(min_length=2, max_length=120), AfterValidator(_clean_name)]
StudentID = Annotated[str, Field(max_length=32), AfterValidator(_clean_student_id)]
Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(_lower_email)]
Password = Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]


class StrictInput(BaseModel):
    """Input schemas reject unknown fields, so e.g. `role` can't be smuggled into a request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


def check_new_password(password: str, email: str | None) -> None:
    errors = password_policy_errors(password, email=email)
    if errors:
        raise ValueError(" ".join(errors))


class DepartmentRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str
    student_id: str | None
    role: UserRole
    department: DepartmentRef | None
    is_active: bool
    can_manage_documents: bool
    last_login_at: datetime | None
    created_at: datetime


class ProfileUpdate(StrictInput):
    full_name: FullName | None = None
    # Students choose their department (used to route their requests). Staff
    # departments are assigned by an administrator.
    department_id: uuid.UUID | None = None


class PasswordChange(StrictInput):
    current_password: Password
    new_password: Password


# ---- Admin ----


class AdminUserCreate(StrictInput):
    full_name: FullName
    email: Email
    password: Password
    role: UserRole = UserRole.STAFF
    department_id: uuid.UUID | None = None
    can_manage_documents: bool = False

    @model_validator(mode="after")
    def _validate(self) -> Self:
        if self.role is UserRole.STUDENT:
            raise ValueError("Students register themselves; create staff or admin accounts here.")
        if self.role is UserRole.STAFF and self.department_id is None:
            raise ValueError("Staff accounts need a department.")
        check_new_password(self.password, self.email)
        return self


class AdminUserUpdate(StrictInput):
    full_name: FullName | None = None
    role: UserRole | None = None
    department_id: uuid.UUID | None = None
    can_manage_documents: bool | None = None


class UserStatusUpdate(StrictInput):
    is_active: bool


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    created_at: datetime


class DepartmentCreate(StrictInput):
    name: Annotated[str, Field(min_length=2, max_length=120), AfterValidator(_clean_name)]
    description: Annotated[str | None, Field(max_length=1000)] = None


class DepartmentUpdate(StrictInput):
    name: Annotated[str | None, Field(min_length=2, max_length=120)] = None
    description: Annotated[str | None, Field(max_length=1000)] = None

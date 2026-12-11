"""Own-profile endpoints (/users/me) and the department list."""

from fastapi import APIRouter, Response, status

from app.api.deps import DB, AppSettings, ClientIP, CurrentUser
from app.core.cookies import set_session_cookies
from app.modules.auth.service import start_session
from app.modules.users import service
from app.modules.users.models import Department, User
from app.modules.users.schemas import DepartmentOut, PasswordChange, ProfileUpdate, UserOut

router = APIRouter(tags=["users"])


@router.get("/users/me", response_model=UserOut)
def get_profile(user: CurrentUser) -> User:
    return user


@router.patch("/users/me", response_model=UserOut)
def update_profile(body: ProfileUpdate, user: CurrentUser, db: DB, ip: ClientIP) -> User:
    return service.update_profile(db, user, body, ip=ip)


@router.post("/users/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChange, user: CurrentUser, db: DB, settings: AppSettings, ip: ClientIP
) -> Response:
    """Change the password, sign out other sessions, and keep this one signed in."""
    service.change_password(db, user, body, ip=ip)
    issued = start_session(db, user, settings)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    set_session_cookies(
        response,
        settings=settings,
        access_token=issued.access_token,
        refresh_token=issued.refresh_token,
        csrf_token=issued.csrf_token,
    )
    return response


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(_: CurrentUser, db: DB) -> list[Department]:
    return service.list_departments(db)

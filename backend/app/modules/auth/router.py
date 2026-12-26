from fastapi import APIRouter, BackgroundTasks, Request, Response, status
from fastapi.responses import JSONResponse

from app.api.deps import DB, AppSettings, ClientIP, CurrentUser, Limiter, Mailer
from app.core.cookies import (
    ACCESS_COOKIE,
    REFRESH_COOKIE,
    clear_session_cookies,
    set_session_cookies,
)
from app.core.email import send_safely
from app.core.errors import UnauthorizedError, error_body
from app.core.security import InvalidTokenError, decode_access_token
from app.modules.auth import service
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    SessionResponse,
)
from app.modules.users.models import User
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _start(
    response: Response, issued: service.IssuedSession, settings: AppSettings
) -> SessionResponse:
    set_session_cookies(
        response,
        settings=settings,
        access_token=issued.access_token,
        refresh_token=issued.refresh_token,
        csrf_token=issued.csrf_token,
    )
    return SessionResponse(user=UserOut.model_validate(issued.user))


@router.post("/register", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    response: Response,
    db: DB,
    settings: AppSettings,
    limiter: Limiter,
    ip: ClientIP,
) -> SessionResponse:
    """Register a student account and sign it in."""
    limiter.hit(f"register:ip:{ip}", limit=settings.rate_limit_register_per_minute)
    user = service.register_student(db, body, ip=ip)
    return _start(response, service.start_session(db, user, settings), settings)


@router.post("/login", response_model=SessionResponse)
def login(
    body: LoginRequest,
    response: Response,
    db: DB,
    settings: AppSettings,
    limiter: Limiter,
    ip: ClientIP,
) -> SessionResponse:
    limit = settings.rate_limit_login_per_minute
    limiter.hit(f"login:ip:{ip}", limit=limit * 3)
    limiter.hit(f"login:email:{body.email}", limit=limit)
    user = service.authenticate(db, email=body.email, password=body.password, ip=ip)
    return _start(response, service.start_session(db, user, settings), settings)


@router.post("/refresh", response_model=SessionResponse)
def refresh(
    request: Request, response: Response, db: DB, settings: AppSettings, ip: ClientIP
) -> SessionResponse | Response:
    """Exchange the refresh cookie for a new session (the refresh token rotates)."""
    try:
        issued = service.rotate_session(db, request.cookies.get(REFRESH_COOKIE), settings, ip=ip)
    except UnauthorizedError as exc:
        # Answered here instead of raised, because an error response wouldn't carry the
        # cookie changes. A leftover access cookie makes the frontend think the user is still
        # signed in, and sends a deactivated user back and forth between two pages.
        failed = JSONResponse(error_body(exc.code, exc.message), status_code=exc.status_code)
        clear_session_cookies(failed, settings=settings)
        return failed
    return _start(response, issued, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DB, settings: AppSettings, ip: ClientIP) -> Response:
    user_id = None
    access = request.cookies.get(ACCESS_COOKIE)
    if access:
        try:
            user_id = decode_access_token(access, secret=settings.secret_key).user_id
        except InvalidTokenError:
            user_id = None
    service.end_session(db, request.cookies.get(REFRESH_COOKIE), user_id=user_id, ip=ip)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    clear_session_cookies(response, settings=settings)
    return response


@router.post(
    "/forgot-password", response_model=MessageResponse, status_code=status.HTTP_202_ACCEPTED
)
def forgot_password(
    body: ForgotPasswordRequest,
    tasks: BackgroundTasks,
    db: DB,
    settings: AppSettings,
    limiter: Limiter,
    mailer: Mailer,
    ip: ClientIP,
) -> MessageResponse:
    limit = settings.rate_limit_password_reset_per_minute
    limiter.hit(f"forgot:ip:{ip}", limit=limit * 2)
    limiter.hit(f"forgot:email:{body.email}", limit=limit)
    email = service.request_password_reset(db, email=body.email, settings=settings, ip=ip)
    if email is not None:
        # Sent after the response: a slow mail server would otherwise reveal which addresses
        # have an account.
        tasks.add_task(send_safely, mailer, email)
    return MessageResponse(
        message="If an account exists for that email, we've sent a link to reset the password."
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    body: ResetPasswordRequest, db: DB, settings: AppSettings, limiter: Limiter, ip: ClientIP
) -> MessageResponse:
    limiter.hit(f"reset:ip:{ip}", limit=settings.rate_limit_password_reset_per_minute * 2)
    service.reset_password(db, raw_token=body.token, new_password=body.new_password, ip=ip)
    return MessageResponse(message="Your password has been reset. You can now sign in.")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user

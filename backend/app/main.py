"""FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.csrf import CSRFMiddleware
from app.core.email import build_email_sender
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import RateLimiter
from app.modules.rag.service import Assistant
from app.storage.backends import build_storage


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    docs_enabled = settings.docs_enabled
    app = FastAPI(
        title=f"{settings.app_name} API",
        version=__version__,
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs_enabled else None,
    )

    app.state.rate_limiter = RateLimiter(enabled=settings.rate_limit_enabled)
    app.state.email_sender = build_email_sender(settings)
    app.state.storage = build_storage(settings)
    app.state.assistant = Assistant(settings)

    # Middleware added later wraps earlier ones: RequestContext → CORS → CSRF → routes.
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID", "Idempotency-Key"],
        expose_headers=["X-Request-ID"],
    )
    # Added last so it is outermost: every response, including CORS and errors, gets headers.
    app.add_middleware(RequestContextMiddleware, hsts=settings.is_production)

    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()

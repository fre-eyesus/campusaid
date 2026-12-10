"""Health check: verifies the API process, database connectivity, and required extensions."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(tags=["health"])
logger = logging.getLogger("campusaid.health")

REQUIRED_EXTENSIONS = ("vector", "citext")


class HealthChecks(BaseModel):
    database: Literal["ok", "error"]
    extensions: dict[str, bool]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    checks: HealthChecks


@router.get("/health", response_model=HealthResponse)
def health(response: Response, db: Session = Depends(get_db)) -> HealthResponse:
    from app import __version__

    extensions = dict.fromkeys(REQUIRED_EXTENSIONS, False)
    database: Literal["ok", "error"] = "ok"
    try:
        db.execute(text("SELECT 1"))
        rows = db.execute(
            text("SELECT extname FROM pg_extension WHERE extname = ANY(:names)"),
            {"names": list(REQUIRED_EXTENSIONS)},
        ).scalars()
        for name in rows:
            extensions[name] = True
    except SQLAlchemyError:
        logger.exception("Health check database failure")
        database = "error"

    healthy = database == "ok" and all(extensions.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        version=__version__,
        checks=HealthChecks(database=database, extensions=extensions),
    )

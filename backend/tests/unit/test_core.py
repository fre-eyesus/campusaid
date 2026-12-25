import json
import logging
from pathlib import Path

import pytest
from dotenv import dotenv_values
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.errors import NotFoundError, register_exception_handlers
from app.core.logging import REDACTED, JsonFormatter, redact
from app.core.middleware import RequestContextMiddleware


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    class Body(BaseModel):
        email: str
        password: str

    @app.get("/missing")
    def missing() -> None:
        raise NotFoundError("Inquiry not found.")

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("database password=hunter2 leaked")

    @app.post("/validate")
    def validate(body: Body) -> dict[str, str]:
        return {"ok": "yes"}

    return app


def test_app_error_uses_envelope() -> None:
    response = TestClient(_app()).get("/missing")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "NOT_FOUND", "message": "Inquiry not found."}}


def test_unhandled_error_hides_internals() -> None:
    response = TestClient(_app(), raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in response.text


def test_validation_error_does_not_echo_input() -> None:
    response = TestClient(_app()).post("/validate", json={"password": "S3cret-value!"})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert {"field": "email", "message": "Field required"} in body["error"]["details"]["fields"]
    assert "S3cret-value!" not in response.text


def test_unknown_route_uses_envelope() -> None:
    response = TestClient(_app()).get("/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_request_id_is_propagated_when_valid_and_replaced_when_not() -> None:
    client = TestClient(_app())
    assert (
        client.get("/missing", headers={"X-Request-ID": "abc12345"}).headers["X-Request-ID"]
        == "abc12345"
    )
    replaced = client.get("/missing", headers={"X-Request-ID": "<script>"}).headers["X-Request-ID"]
    assert replaced != "<script>" and len(replaced) == 32


def test_redact_masks_nested_sensitive_keys() -> None:
    data = {"user": {"email": "a@b.c", "password": "x"}, "items": [{"token": "t"}]}
    assert redact(data) == {
        "user": {"email": "a@b.c", "password": REDACTED},
        "items": [{"token": REDACTED}],
    }


def test_json_formatter_redacts_extras() -> None:
    record = logging.makeLogRecord({"msg": "login", "levelname": "INFO", "password": "pw"})
    payload = json.loads(JsonFormatter().format(record))
    assert payload["msg"] == "login"
    assert payload["password"] == REDACTED


def test_cors_origins_accepts_comma_separated_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test")
    settings = Settings(secret_key="x" * 32, database_url="postgresql+psycopg://u:p@h/db")
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_cors_origins_accepts_json_list_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["http://a.test"]')
    settings = Settings(secret_key="x" * 32, database_url="postgresql+psycopg://u:p@h/db")
    assert settings.cors_origins == ["http://a.test"]


def test_env_example_is_a_valid_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment values are always text, so load the documented file the way Docker does."""
    example = Path(__file__).resolve().parents[3] / ".env.example"
    values = dotenv_values(example)
    for name, value in values.items():
        monkeypatch.setenv(name, value or "")
    settings = Settings(_env_file=None)
    assert settings.embedding_dim == 1536
    assert settings.smtp_host is None
    assert settings.effective_embedding_provider == "openai"
    assert values["CHUNK_SIZE_TOKENS"] == str(settings.chunk_size_tokens)

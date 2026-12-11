import uuid
from datetime import timedelta

import jwt
import pytest

from app.core.rate_limit import RateLimitedError, RateLimiter
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    password_policy_errors,
    verify_password,
)

SECRET = "unit-test-secret-key-0123456789-abcdef"


def test_password_hash_is_argon2id_and_verifies() -> None:
    hashed = hash_password("Correct-Horse-9")
    assert hashed.startswith("$argon2id$")
    assert verify_password("Correct-Horse-9", hashed)
    assert not verify_password("wrong-Horse-9", hashed)


def test_verify_password_without_hash_is_false() -> None:
    assert not verify_password("anything", None)


@pytest.mark.parametrize(
    ("password", "fragment"),
    [
        ("Short1!", "at least 10"),
        ("alllowercaseletters", "three of"),
        ("ALLUPPER12345", None),  # upper + digit only = 2 classes
    ],
)
def test_password_policy_rejects_weak_passwords(password: str, fragment: str | None) -> None:
    errors = password_policy_errors(password)
    assert errors
    if fragment:
        assert any(fragment in e for e in errors)


def test_password_policy_accepts_strong_password() -> None:
    assert password_policy_errors("Campus-Aid-2026!") == []


def test_password_policy_rejects_email_in_password() -> None:
    errors = password_policy_errors("Hanna.Bekele-2026", email="hanna.bekele@example.edu")
    assert any("email" in e for e in errors)


def test_access_token_round_trip() -> None:
    user_id = uuid.uuid4()
    token, _ = create_access_token(
        user_id=user_id, role="student", secret=SECRET, ttl=timedelta(minutes=5)
    )
    claims = decode_access_token(token, secret=SECRET)
    assert claims.user_id == user_id
    assert claims.role == "student"


def test_expired_access_token_is_rejected() -> None:
    token, _ = create_access_token(
        user_id=uuid.uuid4(), role="student", secret=SECRET, ttl=timedelta(seconds=-1)
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, secret=SECRET)


def test_token_signed_with_other_secret_is_rejected() -> None:
    token, _ = create_access_token(
        user_id=uuid.uuid4(),
        role="admin",
        secret="another-secret-key-0123456789-abcdef",
        ttl=timedelta(minutes=5),
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(token, secret=SECRET)


def test_unsigned_token_is_rejected() -> None:
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "access", "iat": 0, "exp": 9999999999},
        key="",
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(forged, secret=SECRET)


def test_non_access_token_type_is_rejected() -> None:
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "type": "refresh", "iat": 0, "exp": 9999999999},
        SECRET,
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(forged, secret=SECRET)


def test_hash_token_is_stable_sha256() -> None:
    assert hash_token("abc") == hash_token("abc")
    assert len(hash_token("abc")) == 64


def test_rate_limiter_blocks_after_limit_and_is_per_key() -> None:
    limiter = RateLimiter()
    for _ in range(3):
        limiter.hit("a", limit=3)
    with pytest.raises(RateLimitedError) as exc:
        limiter.hit("a", limit=3)
    assert exc.value.details and exc.value.details["retry_after_seconds"] >= 1
    limiter.hit("b", limit=3)  # other keys are unaffected


def test_rate_limiter_window_expires() -> None:
    limiter = RateLimiter()
    limiter.hit("a", limit=1, window_seconds=0.01)
    import time

    time.sleep(0.02)
    limiter.hit("a", limit=1, window_seconds=0.01)


def test_disabled_rate_limiter_never_blocks() -> None:
    limiter = RateLimiter(enabled=False)
    for _ in range(10):
        limiter.hit("a", limit=1)

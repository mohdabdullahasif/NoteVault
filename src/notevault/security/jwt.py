"""JWT access token and opaque refresh token utilities."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt


def create_access_token(
    user_id: int,
    username: str,
    secret_key: str,
    minutes: int = 15,
) -> tuple[str, str, datetime]:
    """Create a signed JWT containing sub, uid, exp, iat, and unique jti."""
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=minutes)
    jti = uuid.uuid4().hex
    payload: dict[str, Any] = {
        "sub": username,
        "uid": user_id,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret_key, algorithm="HS256")
    return token, jti, exp


def decode_access_token(token: str, secret_key: str) -> dict[str, Any]:
    """Decode and verify a JWT access token."""
    return dict(jwt.decode(token, secret_key, algorithms=["HS256"]))


def generate_refresh_token() -> str:
    """Generate a cryptographically random opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Return SHA-256 hex digest of *raw_token* for DB storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

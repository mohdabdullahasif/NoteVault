"""FastAPI dependency injection helpers."""
from __future__ import annotations

from datetime import UTC, datetime

import jwt
from fastapi import Depends, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from notevault.config import Settings, get_settings
from notevault.database import get_db
from notevault.errors import AppError
from notevault.models.user import User
from notevault.repositories.tokens import TokenRepository
from notevault.repositories.users import UserRepository
from notevault.security.jwt import decode_access_token
from notevault.security.rate_limit import RateLimiter

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

_rate_limiter: RateLimiter | None = None


def get_rate_limiter(settings: Settings = Depends(get_settings)) -> RateLimiter:
    """Return singleton RateLimiter configured from Settings."""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter(settings.redis_url)
    return _rate_limiter


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> User:
    """Validate Bearer JWT, check blacklist and logout-all timestamp, enforce per-user rate limit."""
    auth_err = AppError(
        code="invalid_token",
        message="Invalid or expired token",
        status_code=status.HTTP_401_UNAUTHORIZED,
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token, settings.secret_key)
    except jwt.PyJWTError as exc:
        raise auth_err from exc

    username = payload.get("sub")
    jti = str(payload.get("jti", ""))
    iat = int(payload.get("iat", 0))
    if not username or not jti:
        raise auth_err

    tokens = TokenRepository(db)
    if tokens.is_jti_revoked(jti):
        raise auth_err

    user = UserRepository(db).get_by_username(str(username))
    if user is None or not user.is_active:
        raise auth_err

    if user.tokens_valid_after is not None:
        valid_after = user.tokens_valid_after
        if valid_after.tzinfo is None:
            valid_after = valid_after.replace(tzinfo=UTC)
        # JWT iat is in whole seconds; truncate valid_after to seconds to avoid
        # a sub-second race where a token issued in the same second as logout-all is rejected.
        valid_after_sec = valid_after.replace(microsecond=0)
        if datetime.fromtimestamp(iat, tz=UTC) < valid_after_sec:
            raise auth_err

    limiter.check(f"user:{user.id}", settings.global_rate_limit, settings.rate_window_seconds)
    request.state.user_id = user.id
    return user

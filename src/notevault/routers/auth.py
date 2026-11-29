"""Authentication routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from notevault.config import Settings, get_settings
from notevault.database import get_db
from notevault.dependencies import get_current_user, get_rate_limiter, oauth2_scheme
from notevault.models.user import User
from notevault.schemas.auth import (
    ChangePasswordRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPairResponse,
    UserOut,
)
from notevault.security.rate_limit import RateLimiter
from notevault.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    data: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> UserOut:
    limiter.check(
        f"register:{_client_ip(request)}",
        settings.register_rate_limit,
        settings.rate_window_seconds,
    )
    user = AuthService(db, settings).register(data.username, data.password)
    return UserOut(
        id=user.id,
        username=user.username,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.post("/login", response_model=TokenPairResponse)
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> TokenPairResponse:
    ip = _client_ip(request)
    limiter.check(f"login:ip:{ip}", settings.login_rate_limit, settings.rate_window_seconds)
    limiter.check(
        f"login:user:{form.username}", settings.login_rate_limit, settings.rate_window_seconds
    )
    ua = request.headers.get("user-agent", "")
    return AuthService(db, settings).login(form.username, form.password, ip=ip, user_agent=ua)


@router.post("/refresh", response_model=TokenPairResponse)
def refresh(
    data: RefreshRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_rate_limiter),
) -> TokenPairResponse:
    ip = _client_ip(request)
    limiter.check(f"refresh:{ip}", settings.refresh_rate_limit, settings.rate_window_seconds)
    ua = request.headers.get("user-agent", "")
    return AuthService(db, settings).refresh(data.refresh_token, ip=ip, user_agent=ua)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    data: LogoutRequest | None = None,
    token: str = Depends(oauth2_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    AuthService(db, settings).logout(
        user, token, data.refresh_token if data is not None else None
    )


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(
    token: str = Depends(oauth2_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    AuthService(db, settings).logout_all(user, token)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    data: ChangePasswordRequest,
    token: str = Depends(oauth2_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    AuthService(db, settings).change_password(
        user, data.current_password, data.new_password, token
    )


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        is_active=user.is_active,
        created_at=user.created_at,
    )

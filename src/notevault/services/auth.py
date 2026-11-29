"""Authentication service with token rotation, reuse detection, and blacklist."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy.orm import Session

from notevault.config import Settings
from notevault.errors import AppError
from notevault.models.user import User
from notevault.repositories.tokens import TokenRepository
from notevault.repositories.users import UserRepository
from notevault.schemas.auth import TokenPairResponse
from notevault.security.jwt import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
)
from notevault.security.passwords import (
    hash_password,
    validate_password_strength,
    verify_password,
)


class AuthService:
    """Business logic for registration, login, refresh rotation, and revocation."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.users = UserRepository(db)
        self.tokens = TokenRepository(db)

    def register(self, username: str, password: str) -> User:
        weak_reason = validate_password_strength(password)
        if weak_reason is not None:
            raise AppError("weak_password", weak_reason, status.HTTP_422_UNPROCESSABLE_ENTITY)

        if self.users.get_by_username(username) is not None:
            raise AppError("username_taken", "Username already taken", status.HTTP_409_CONFLICT)

        user = self.users.create(username=username, password_hash=hash_password(password))
        self.tokens.log_audit("register", user_id=user.id)
        return user

    def login(
        self, username: str, password: str, ip: str = "", user_agent: str = ""
    ) -> TokenPairResponse:
        user = self.users.get_by_username(username)
        now = datetime.now(UTC)

        if user is not None and user.locked_until is not None:
            locked_until = user.locked_until
            if locked_until.tzinfo is None:
                locked_until = locked_until.replace(tzinfo=UTC)
            if locked_until > now:
                self.tokens.log_audit("login_locked", user_id=user.id, ip=ip)
                raise AppError(
                    "invalid_credentials",
                    "Invalid username or password",
                    status.HTTP_401_UNAUTHORIZED,
                )

        # Constant-ish time check even when user does not exist
        valid = verify_password(password, user.password_hash) if user is not None else False
        if not valid or user is None or not user.is_active:
            if user is not None:
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= self.settings.lockout_threshold:
                    backoff_sec = 30 * (
                        2 ** min(user.failed_login_attempts - self.settings.lockout_threshold, 4)
                    )
                    user.locked_until = now + timedelta(seconds=backoff_sec)
            self.tokens.log_audit("login_failed", user_id=user.id if user else None, ip=ip)
            raise AppError(
                "invalid_credentials",
                "Invalid username or password",
                status.HTTP_401_UNAUTHORIZED,
            )

        user.failed_login_attempts = 0
        user.locked_until = None
        family_id = uuid.uuid4().hex
        pair = self._issue_pair(user, family_id=family_id, ip=ip, user_agent=user_agent)
        self.tokens.log_audit("login_success", user_id=user.id, ip=ip)
        return pair

    def refresh(
        self, raw_refresh_token: str, ip: str = "", user_agent: str = ""
    ) -> TokenPairResponse:
        tok_hash = hash_refresh_token(raw_refresh_token)
        stored = self.tokens.get_refresh_by_hash(tok_hash)
        now = datetime.now(UTC)

        if stored is None:
            raise AppError(
                "invalid_refresh_token",
                "Invalid refresh token",
                status.HTTP_401_UNAUTHORIZED,
            )

        # Reuse detection: already-used token revokes entire family
        if stored.used_at is not None:
            self.tokens.revoke_family(stored.family_id)
            self.tokens.log_audit(
                "refresh_reuse_detected", user_id=stored.user_id, ip=ip, details=stored.family_id
            )
            self.db.commit()  # must commit BEFORE raising so rollback doesn't undo revocation
            raise AppError(
                "refresh_token_reused",
                "Refresh token reuse detected; session family revoked",
                status.HTTP_401_UNAUTHORIZED,
            )

        expires_at = stored.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if stored.revoked_at is not None or expires_at <= now:
            raise AppError(
                "refresh_token_revoked",
                "Refresh token expired or revoked",
                status.HTTP_401_UNAUTHORIZED,
            )

        user = self.users.get_by_id(stored.user_id)
        if user is None or not user.is_active:
            raise AppError("inactive_user", "User inactive", status.HTTP_401_UNAUTHORIZED)

        stored.used_at = now
        pair = self._issue_pair(user, family_id=stored.family_id, ip=ip, user_agent=user_agent)
        self.tokens.log_audit("refresh_rotated", user_id=user.id, ip=ip)
        return pair

    def logout(
        self, user: User, access_token: str, raw_refresh_token: str | None = None
    ) -> None:
        self._blacklist_access_token(user.id, access_token)
        if raw_refresh_token:
            stored = self.tokens.get_refresh_by_hash(hash_refresh_token(raw_refresh_token))
            if stored is not None and stored.user_id == user.id:
                stored.revoked_at = datetime.now(UTC)
        self.tokens.log_audit("logout", user_id=user.id)

    def logout_all(self, user: User, access_token: str) -> None:
        self._blacklist_access_token(user.id, access_token)
        self.tokens.revoke_all_user_tokens(user.id)
        user.tokens_valid_after = datetime.now(UTC)
        self.tokens.log_audit("logout_all", user_id=user.id)

    def change_password(
        self, user: User, current_password: str, new_password: str, access_token: str
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise AppError(
                "invalid_password",
                "Current password is incorrect",
                status.HTTP_401_UNAUTHORIZED,
            )
        weak_reason = validate_password_strength(new_password)
        if weak_reason is not None:
            raise AppError("weak_password", weak_reason, status.HTTP_422_UNPROCESSABLE_ENTITY)

        user.password_hash = hash_password(new_password)
        self.logout_all(user, access_token)
        self.tokens.log_audit("change_password", user_id=user.id)

    def _blacklist_access_token(self, user_id: int, access_token: str) -> None:
        import jwt

        try:
            payload = decode_access_token(access_token, self.settings.secret_key)
        except jwt.PyJWTError:
            return
        jti = str(payload.get("jti", ""))
        exp_ts = int(payload.get("exp", 0))
        if jti:
            self.tokens.blacklist_jti(
                jti, user_id=user_id, expires_at=datetime.fromtimestamp(exp_ts, tz=UTC)
            )

    def _issue_pair(
        self, user: User, family_id: str, ip: str = "", user_agent: str = ""
    ) -> TokenPairResponse:
        access, _, _ = create_access_token(
            user_id=user.id,
            username=user.username,
            secret_key=self.settings.secret_key,
            minutes=self.settings.access_token_minutes,
        )
        raw_refresh = generate_refresh_token()
        refresh_exp = datetime.now(UTC) + timedelta(days=self.settings.refresh_token_days)
        self.tokens.create_refresh_token(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            family_id=family_id,
            expires_at=refresh_exp,
            ip=ip,
            user_agent=user_agent,
        )
        return TokenPairResponse(
            access_token=access,
            refresh_token=raw_refresh,
            expires_in=self.settings.access_token_minutes * 60,
        )

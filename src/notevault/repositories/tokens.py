"""Refresh token, revoked token, and audit log repository."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from notevault.models.token import AuditLog, RefreshToken, RevokedToken


class TokenRepository:
    """Data access for refresh tokens, JWT blacklist, and auth audit logs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_refresh_token(
        self,
        user_id: int,
        token_hash: str,
        family_id: str,
        expires_at: datetime,
        ip: str = "",
        user_agent: str = "",
    ) -> RefreshToken:
        rt = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            family_id=family_id,
            expires_at=expires_at,
            ip=ip,
            user_agent=user_agent,
        )
        self.db.add(rt)
        self.db.flush()
        return rt

    def get_refresh_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )

    def revoke_family(self, family_id: str) -> None:
        now = datetime.now(UTC)
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(synchronize_session="fetch")
        )
        self.db.flush()
        self.db.expire_all()  # flush stale identity-map entries so next query re-reads from DB

    def revoke_all_user_tokens(self, user_id: int) -> None:
        now = datetime.now(UTC)
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        self.db.flush()

    def blacklist_jti(self, jti: str, user_id: int, expires_at: datetime) -> None:
        if self.db.get(RevokedToken, jti) is None:
            self.db.add(RevokedToken(jti=jti, user_id=user_id, expires_at=expires_at))
            self.db.flush()

    def is_jti_revoked(self, jti: str) -> bool:
        return self.db.get(RevokedToken, jti) is not None

    def cleanup_expired(self) -> int:
        now = datetime.now(UTC)
        res1 = self.db.execute(delete(RevokedToken).where(RevokedToken.expires_at < now))
        res2 = self.db.execute(delete(RefreshToken).where(RefreshToken.expires_at < now))
        self.db.flush()
        return int(getattr(res1, "rowcount", 0) or 0) + int(getattr(res2, "rowcount", 0) or 0)

    def log_audit(self, event: str, user_id: int | None = None, ip: str = "", details: str = "") -> None:
        self.db.add(AuditLog(user_id=user_id, event=event, ip=ip, details=details))
        self.db.flush()

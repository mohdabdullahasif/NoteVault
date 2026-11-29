"""Liveness, readiness, and Prometheus-style metrics routes."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from notevault.config import Settings, get_settings
from notevault.database import get_db

router = APIRouter(tags=["health"])

_METRICS: dict[str, float] = {
    "requests_total": 0.0,
    "errors_4xx_5xx_total": 0.0,
    "latency_seconds_sum": 0.0,
}


def record_request_metric(status_code: int, latency_sec: float) -> None:
    _METRICS["requests_total"] += 1.0
    _METRICS["latency_seconds_sum"] += latency_sec
    if status_code >= 400:
        _METRICS["errors_4xx_5xx_total"] += 1.0


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    from sqlalchemy.exc import SQLAlchemyError

    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except SQLAlchemyError:
        db_ok = False

    redis_status = "not_configured"
    if settings.redis_url:
        try:
            import redis

            r = redis.Redis.from_url(settings.redis_url)
            r.ping()
            redis_status = "ok"
        except (ImportError, OSError):
            redis_status = "unreachable"

    if not db_ok or redis_status == "unreachable":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"db": "ok" if db_ok else "unreachable", "redis": redis_status}


@router.get("/metrics")
def metrics() -> Response:
    lines = [
        "# TYPE notevault_requests_total counter",
        f"notevault_requests_total {_METRICS['requests_total']:.0f}",
        "# TYPE notevault_errors_total counter",
        f"notevault_errors_total {_METRICS['errors_4xx_5xx_total']:.0f}",
        "# TYPE notevault_latency_seconds_sum counter",
        f"notevault_latency_seconds_sum {_METRICS['latency_seconds_sum']:.6f}",
    ]
    return Response(content="\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")

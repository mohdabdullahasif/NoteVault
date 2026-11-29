"""FastAPI application entry point for NoteVault."""
from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from notevault.config import Settings, get_settings
from notevault.errors import register_exception_handlers
from notevault.routers import auth, health, notes, tags
from notevault.routers.health import record_request_metric

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.add_log_level,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    cache_logger_on_first_use=True,
)
logger = structlog.get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the NoteVault FastAPI application."""
    cfg = settings or get_settings()
    app = FastAPI(
        title="NoteVault API",
        version="0.1.0",
        description="Production-grade notes REST API with JWT rotation, tags, rate limiting, and semantic search.",
    )
    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _security_and_logging_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > cfg.max_body_bytes:
            return JSONResponse(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                content={"error": {"code": "payload_too_large", "message": "Request body too large"}},
            )

        req_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        t0 = time.monotonic()
        response = await call_next(request)
        latency = round(time.monotonic() - t0, 4)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"

        record_request_metric(response.status_code, latency)
        logger.info(
            "http_request",
            request_id=req_id,
            user_id=getattr(request.state, "user_id", None),
            method=request.method,
            route=request.url.path,
            status=response.status_code,
            latency_sec=latency,
        )
        return response

    @app.get("/")
    def root() -> dict[str, object]:
        return {
            "name": "NoteVault API",
            "docs": "/docs",
            "health": "/health",
            "api_prefix": "/api/v1",
        }

    app.include_router(health.router)
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(notes.router, prefix="/api/v1")
    app.include_router(tags.router, prefix="/api/v1")
    return app


app = create_app()

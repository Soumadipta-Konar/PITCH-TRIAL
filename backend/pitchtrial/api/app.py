"""FastAPI application factory with security headers, CORS, and session routes."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from pitchtrial.api.sessions import SessionService, build_session_router
from pitchtrial.config import Settings, get_settings
from pitchtrial.llm.router import ProviderRouter
from pitchtrial.logging import configure_logging


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach baseline defensive HTTP security headers to all responses."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=(self)"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        return response


def create_app(
    settings: Settings | None = None,
    *,
    router: ProviderRouter | None = None,
    enable_qdrant: bool = True,
) -> FastAPI:
    """Construct and configure the FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(level=cfg.pitchtrial_log_level, extra_secrets=cfg.secret_values())

    app = FastAPI(
        title="PitchTrial API",
        version="0.1.0",
        description="Adversarial, stateful, multi-agent startup pitch simulation API.",
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.pitchtrial_cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Authorization",
            "X-Correlation-ID",
            "X-Session-Token",
            "Last-Event-ID",
        ],
    )

    session_service = SessionService(cfg, router=router, enable_qdrant=enable_qdrant)
    app.state.session_service = session_service
    app.include_router(build_session_router(session_service))

    @app.api_route("/", methods=["GET", "HEAD"])
    def root() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "pitchtrial-backend",
            "health": "/health",
            "simulation": True,
        }

    @app.api_route("/health", methods=["GET", "HEAD"])
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "pitchtrial-backend",
            "offline_mode": cfg.pitchtrial_offline_mode,
            "simulation": True,
        }

    @app.api_route("/ready", methods=["GET", "HEAD"])
    def ready() -> dict[str, object]:
        db_dir: Path = cfg.pitchtrial_sqlite_path.parent
        db_dir.mkdir(parents=True, exist_ok=True)
        return {
            "status": "ready",
            "sqlite_dir_exists": db_dir.exists(),
            "offline_mode": cfg.pitchtrial_offline_mode,
        }

    return app


app = create_app()

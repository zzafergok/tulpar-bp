from asgi_correlation_id import CorrelationIdMiddleware
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api.health import router as health_router
from app.api.v1 import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors.handlers import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    IdempotencyMiddleware,
    RequestLoggingMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.rate_limit import setup_rate_limit
from app.lifespan import lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create configured FastAPI ASGI application with middlewares, handlers, and routers."""
    resolved = settings or get_settings()
    configure_logging(resolved)

    docs_enabled = resolved.docs_enabled and resolved.env != "production"
    app = FastAPI(
        title="TULPAR-BP API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    app.state.settings = resolved

    # Starlette executes last-added middleware outermost.
    app.add_middleware(IdempotencyMiddleware)
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["X-Request-Id", "Idempotency-Replayed"],
    )
    app.add_middleware(CorrelationIdMiddleware, header_name="X-Request-Id")

    register_exception_handlers(app)
    setup_rate_limit(app, resolved)

    app.include_router(health_router)
    app.include_router(api_v1_router, prefix="/api/v1")
    return app

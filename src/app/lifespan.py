from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.cache.redis import create_redis_client
from app.core.config import Settings, get_settings
from app.core.db.engine import create_engine
from app.core.http.client import build_http_client
from app.core.security.jwt import TokenManager
from app.core.security.password import PasswordHasher
from app.core.storage.s3 import S3Storage
from app.core.tasks.broker import broker
from app.core.telemetry import setup_telemetry

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize and gracefully dispose DB engine, Redis, HTTP client, and Taskiq broker."""
    settings: Settings = getattr(app.state, "settings", None) or get_settings()
    engine = create_engine(settings.database)
    session_factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    redis = create_redis_client(settings)
    http_client = build_http_client()

    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.redis = redis
    app.state.http = http_client
    app.state.token_manager = TokenManager(settings.jwt)
    app.state.password_hasher = PasswordHasher()
    app.state.storage = S3Storage(settings.s3)

    tracer_provider = setup_telemetry(app, settings, engine=engine)

    if not broker.is_worker_process:
        try:
            await broker.startup()
        except Exception as exc:
            logger.warning("taskiq_broker_startup_skipped", error=str(exc))

    logger.info("startup_complete", env=settings.env)
    try:
        yield
    finally:
        if not broker.is_worker_process:
            try:
                await broker.shutdown()
            except Exception as exc:
                logger.warning("taskiq_broker_shutdown_error", error=str(exc))
        await http_client.aclose()
        await redis.aclose()
        await engine.dispose()
        if tracer_provider is not None:
            tracer_provider.shutdown()
        logger.info("shutdown_complete")

from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from app.core.config import Settings
from app.core.errors import AppError
from app.core.errors.handlers import build_error_response


def create_limiter(settings: Settings) -> Limiter:
    """Create SlowAPI limiter configured with Redis storage or memory in tests."""
    storage_uri = "memory://" if settings.env == "test" else str(settings.redis_url)
    return Limiter(
        key_func=get_remote_address,
        default_limits=["120/minute"],
        storage_uri=storage_uri,
        headers_enabled=True,
    )


def setup_rate_limit(app: FastAPI, settings: Settings) -> Limiter:
    """Register SlowAPI limiter state, middleware, and ErrorEnvelope 429 handler."""
    limiter = create_limiter(settings)
    app.state.limiter = limiter
    app.add_middleware(SlowAPIMiddleware)

    @app.exception_handler(RateLimitExceeded)
    async def handle_rate_limit(_request: Request, _exc: Exception) -> JSONResponse:
        return build_error_response(
            429,
            "RATE_LIMITED",
            "Too many requests, please try again later",
        )

    return limiter


async def enforce_strict_rate_limit(
    request: Request,
    *,
    bucket: str = "auth",
    limit: int = 30,
    window_seconds: int = 60,
) -> None:
    """Apply tighter Redis sliding/fixed window limit on sensitive endpoints."""
    redis = cast(Redis | None, getattr(request.app.state, "redis", None))
    if redis is None:
        return
    ip = get_remote_address(request)
    key = f"rl:{bucket}:{ip}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, window_seconds)
        if count > limit:
            raise AppError(
                "Too many authentication attempts, please retry later",
                code="RATE_LIMITED",
                status_code=429,
            )
    except AppError:
        raise
    except Exception:
        return

import asyncio
from typing import cast

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

router = APIRouter(tags=["health"])


@router.get("/health/live", status_code=status.HTTP_200_OK)
async def liveness() -> dict[str, str]:
    """Return immediate process liveness without external I/O."""
    return {"status": "ok"}


@router.get("/health/ready")
async def readiness(request: Request) -> JSONResponse:
    """Verify live PostgreSQL (SELECT 1) and Redis (PING) connectivity with short timeouts."""
    checks: dict[str, str] = {"postgres": "ok", "redis": "ok"}
    healthy = True

    engine = cast(AsyncEngine | None, getattr(request.app.state, "engine", None))
    if engine is not None:
        try:
            async with asyncio.timeout(2.0), engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception:
            checks["postgres"] = "unhealthy"
            healthy = False

    redis = cast(Redis | None, getattr(request.app.state, "redis", None))
    if redis is not None:
        try:
            async with asyncio.timeout(2.0):
                await redis.ping()
        except Exception:
            checks["redis"] = "unhealthy"
            healthy = False

    return JSONResponse(
        status_code=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "ready" if healthy else "degraded", "checks": checks},
    )

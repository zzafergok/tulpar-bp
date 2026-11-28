from redis.asyncio import Redis

from app.core.config import Settings


def create_redis_client(settings: Settings) -> Redis:
    """Construct async Redis client with response decoding and connection timeouts."""
    return Redis.from_url(
        str(settings.redis_url),
        decode_responses=True,
        socket_connect_timeout=3.0,
        socket_timeout=3.0,
    )

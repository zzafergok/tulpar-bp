import os
from collections.abc import AsyncIterator, Iterator

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import PostgresDsn, RedisDsn, SecretStr
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.cache.redis import create_redis_client
from app.core.config import DatabaseSettings, JWTSettings, Settings
from app.core.db.engine import create_engine
from app.core.db.session import get_session
from app.core.http.client import build_http_client
from app.core.security.jwt import TokenManager
from app.core.security.password import PasswordHasher
from app.main import create_app


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def db_url() -> Iterator[str]:
    env_url = os.environ.get("DATABASE__URL")
    if env_url:
        yield env_url
        return

    try:
        from testcontainers.postgres import PostgresContainer

        with PostgresContainer("postgres:16-alpine") as pg:
            sync_url = pg.get_connection_url()
            yield sync_url.replace("postgresql+psycopg2://", "postgresql+asyncpg://").replace(
                "postgresql://", "postgresql+asyncpg://"
            )
    except Exception as exc:
        pytest.skip(f"PostgreSQL unavailable (DATABASE__URL unset and Docker unavailable): {exc}")


@pytest.fixture(scope="session")
def redis_url() -> Iterator[str]:
    env_url = os.environ.get("REDIS_URL")
    if env_url:
        yield env_url
        return

    try:
        from testcontainers.redis import RedisContainer

        with RedisContainer("redis:7-alpine") as rc:
            host = rc.get_container_host_ip()
            port = rc.get_exposed_port(6379)
            yield f"redis://{host}:{port}/0"
    except Exception:
        yield "redis://127.0.0.1:6379/0"


@pytest.fixture(scope="session")
def test_settings(db_url: str, redis_url: str) -> Settings:
    os.environ["DATABASE__URL"] = db_url
    os.environ["REDIS_URL"] = redis_url
    os.environ["JWT__ACCESS_SECRET"] = "test-access-secret-minimum-32-characters!!"
    os.environ["JWT__REFRESH_SECRET"] = "test-refresh-secret-minimum-32-characters!"
    return Settings(
        env="test",
        debug=True,
        docs_enabled=True,
        log_level="WARNING",
        cors_origins=["*"],
        metrics_enabled=True,
        metrics_public=True,
        database=DatabaseSettings(url=PostgresDsn(db_url)),
        redis_url=RedisDsn(redis_url),
        jwt=JWTSettings(
            access_secret=SecretStr("test-access-secret-minimum-32-characters!!"),
            refresh_secret=SecretStr("test-refresh-secret-minimum-32-characters!"),
            access_ttl_seconds=900,
            refresh_ttl_seconds=86_400,
        ),
    )


@pytest.fixture(scope="session")
def migrated_db(test_settings: Settings) -> None:
    _ = test_settings
    alembic_cfg = AlembicConfig("alembic.ini")
    command.upgrade(alembic_cfg, "head")


@pytest.fixture(scope="session")
async def engine(test_settings: Settings, migrated_db: None) -> AsyncIterator[AsyncEngine]:
    _ = migrated_db
    eng = create_engine(test_settings.database)
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest.fixture
async def db_session(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Wrap each test in an outer DB transaction rolled back via savepoint isolation."""
    async with engine.connect() as conn:
        trans = await conn.begin()
        session = AsyncSession(
            bind=conn,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()


@pytest.fixture
async def redis_client(test_settings: Settings) -> AsyncIterator[Redis]:
    client = create_redis_client(test_settings)
    try:
        yield client
    finally:
        await client.aclose()


@pytest.fixture
def test_app(
    test_settings: Settings,
    engine: AsyncEngine,
    redis_client: Redis,
) -> FastAPI:
    app = create_app(test_settings)
    app.state.settings = test_settings
    app.state.engine = engine
    app.state.redis = redis_client
    app.state.http = build_http_client()
    app.state.token_manager = TokenManager(test_settings.jwt)
    app.state.password_hasher = PasswordHasher()
    return app


@pytest.fixture
async def client(
    test_app: FastAPI,
    db_session: AsyncSession,
) -> AsyncIterator[AsyncClient]:
    async def _override_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    test_app.dependency_overrides[get_session] = _override_session
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as c:
        yield c
    test_app.dependency_overrides.clear()

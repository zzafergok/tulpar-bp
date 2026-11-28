import asyncio
import json
import uuid
from pathlib import Path

import typer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.cache.redis import create_redis_client
from app.core.config import get_settings
from app.core.db.engine import create_engine
from app.core.security.password import PasswordHasher
from app.core.security.rbac import Role
from app.main import create_app
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

app = typer.Typer(help="Tulpar Python backend management CLI.")


async def _seed_async() -> None:
    settings = get_settings()
    engine = create_engine(settings.database)
    hasher = PasswordHasher()
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)

    seeds = [
        ("admin@tulpar.dev", "Tulpar Admin", "Password123!", Role.ADMIN),
        ("user@tulpar.dev", "Tulpar User", "Password123!", Role.USER),
    ]
    try:
        async with factory() as session:
            repo = UserRepository(session)
            for email, display_name, raw_pw, role in seeds:
                existing = await repo.get_by_email(email)
                if existing is not None:
                    print(f"seed skipped (exists): {email}")
                    continue
                user = User(
                    id=uuid.uuid7(),
                    email=email,
                    password_hash=await hasher.hash(raw_pw),
                    display_name=display_name,
                    role=str(role),
                    email_verified=True,
                )
                await repo.add(user)
                print(f"seed created: {email} ({role})")
            await session.commit()
    finally:
        await engine.dispose()


async def _create_admin_async(email: str, password: str, display_name: str) -> None:
    settings = get_settings()
    engine = create_engine(settings.database)
    hasher = PasswordHasher()
    factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            repo = UserRepository(session)
            user = User(
                id=uuid.uuid7(),
                email=email.lower(),
                password_hash=await hasher.hash(password),
                display_name=display_name,
                role=str(Role.ADMIN),
                email_verified=True,
            )
            await repo.add(user)
            await session.commit()
            print(f"created admin: {user.email} ({user.id})")
    finally:
        await engine.dispose()


async def _healthcheck_async() -> None:
    settings = get_settings()
    engine = create_engine(settings.database)
    redis = create_redis_client(settings)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await redis.ping()
        print("healthcheck passed: postgres and redis reachable")
    finally:
        await redis.aclose()
        await engine.dispose()


@app.command()
def seed() -> None:
    """Seed idempotent local admin and demo user accounts."""
    asyncio.run(_seed_async())


@app.command("create-admin")
def create_admin(
    email: str = typer.Option(..., "--email", help="Admin email address"),
    password: str = typer.Option(..., "--password", min=8, help="Admin password"),
    name: str = typer.Option("Tulpar Admin", "--name", help="Display name"),
) -> None:
    """Provision an administrator user."""
    if len(password) < 8:
        raise typer.BadParameter("Password must be at least 8 characters")
    asyncio.run(_create_admin_async(email, password, name))


@app.command("openapi-export")
def openapi_export(
    output: Path = typer.Option(Path("docs/api/openapi.json"), "--output", help="Output JSON path"),
) -> None:
    """Export FastAPI OpenAPI schema to docs/api/openapi.json without booting servers."""
    settings = get_settings()
    fastapi_app = create_app(settings)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(fastapi_app.openapi(), indent=2), encoding="utf-8")
    print(f"exported OpenAPI schema to {output}")


@app.command()
def healthcheck() -> None:
    """Verify PostgreSQL and Redis connectivity for container HEALTHCHECK."""
    asyncio.run(_healthcheck_async())


if __name__ == "__main__":
    app()

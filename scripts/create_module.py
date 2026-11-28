"""Scaffold a new feature module, Alembic migration link, router, and tests."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}$")


def to_pascal(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_") if part)


def main() -> int:
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print("Usage: python scripts/create_module.py <module_name>", file=sys.stderr)
        return 1

    name = sys.argv[1].strip()
    if name.startswith("name="):
        name = name.removeprefix("name=")
    if not NAME_RE.match(name):
        print(f"Invalid module name {name!r}: expected ^[a-z][a-z0-9_]{{1,30}}$", file=sys.stderr)
        return 1

    singular = name[:-1] if name.endswith("s") and len(name) > 2 else name
    entity = to_pascal(singular)
    mod_dir = Path("src/app/modules") / name
    if mod_dir.exists():
        print(f"Module directory already exists: {mod_dir}", file=sys.stderr)
        return 1
    mod_dir.mkdir(parents=True, exist_ok=True)

    files: dict[str, str] = {
        "__init__.py": f'"""{entity} feature module."""\n',
        "models.py": _render_models(name, entity),
        "exceptions.py": _render_exceptions(entity, singular),
        "schemas.py": _render_schemas(entity),
        "repository.py": _render_repository(name, entity),
        "service.py": _render_service(name, entity),
        "dependencies.py": _render_dependencies(name, entity),
        "events.py": f'{name.upper()}_CREATED_EVENT = "{name}.created"\n',
        "tasks.py": _render_tasks(name, entity),
        "router.py": _render_router(name, entity),
        "public.py": _render_public(name, entity),
    }
    for rel, content in files.items():
        (mod_dir / rel).write_text(content, encoding="utf-8")

    unit_test = Path("tests/unit") / f"test_{name}_service.py"
    unit_test.write_text(_render_unit_test(name, entity), encoding="utf-8")

    _register_in_v1(name)
    _register_in_alembic_env(name, entity)
    _register_in_pyproject(name)
    _create_migration_or_fallback(name)

    ruff_bin = shutil.which("ruff")
    if ruff_bin:
        subprocess.run([ruff_bin, "format", str(mod_dir), str(unit_test)], check=False)  # noqa: S603
    print(f"Scaffolded module '{name}' cleanly under {mod_dir}")
    return 0


def _register_in_v1(name: str) -> None:
    path = Path("src/app/api/v1.py")
    text = path.read_text(encoding="utf-8")
    imp = f"from app.modules.{name}.router import router as {name}_router"
    inc = f"api_v1_router.include_router({name}_router)"
    if imp not in text:
        text = text.replace(
            "api_v1_router = APIRouter()",
            f"{imp}\n\napi_v1_router = APIRouter()",
        )
    if inc not in text:
        text = text.rstrip() + f"\n{inc}\n"
    path.write_text(text, encoding="utf-8")


def _register_in_alembic_env(name: str, entity: str) -> None:
    path = Path("migrations/env.py")
    text = path.read_text(encoding="utf-8")
    imp = f"from app.modules.{name}.models import {entity}  # noqa: F401"
    if imp not in text:
        marker = "config = context.config"
        text = text.replace(marker, f"{imp}\n\n{marker}")
        path.write_text(text, encoding="utf-8")


def _register_in_pyproject(name: str) -> None:
    path = Path("pyproject.toml")
    text = path.read_text(encoding="utf-8")
    mod_entry = f'  "app.modules.{name}",'
    if mod_entry not in text:
        text = text.replace(
            '  "app.modules.audit",\n]',
            f'  "app.modules.audit",\n{mod_entry}\n]',
        )
    src_entries = f'  "app.modules.{name}.service",\n  "app.modules.{name}.repository",'
    if f'"app.modules.{name}.service"' not in text:
        text = text.replace(
            '  "app.modules.audit.repository",\n]',
            f'  "app.modules.audit.repository",\n{src_entries}\n]',
        )
    path.write_text(text, encoding="utf-8")


def _create_migration_or_fallback(name: str) -> None:
    alembic_bin = shutil.which("alembic") or str(Path(sys.executable).parent / "alembic")
    try:
        res = subprocess.run(  # noqa: S603
            [alembic_bin, "revision", "--autogenerate", "-m", f"create {name}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            print(res.stdout.strip())
            return
    except OSError as exc:
        print(f"Skipping automatic migration generation ({exc}); run `just db-revision`.")
        return
    print("Note: run `just db-revision` when DB is reachable to generate Alembic migration.")


def _render_models(name: str, entity: str) -> str:
    return f'''from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base
from app.core.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPkMixin


class {entity}(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Domain {entity} model."""

    __tablename__ = "{name}"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
'''


def _render_exceptions(entity: str, singular: str) -> str:
    upper = singular.upper()
    return f'''from app.core.errors import NotFoundError


class {entity}NotFound(NotFoundError):
    """Raised when {singular} is missing or soft-deleted."""

    code = "{upper}_NOT_FOUND"
    message = "{entity} not found"
'''


def _render_schemas(entity: str) -> str:
    return f'''import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class {entity}Create(BaseModel):
    """Input schema for creating a {entity}."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)


class {entity}Read(BaseModel):
    """Public response DTO for {entity}."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime
'''


def _render_repository(name: str, entity: str) -> str:
    return f'''import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.{name}.models import {entity}


class {entity}Repository:
    """Async SQLAlchemy repository for {entity} records."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_id(self, item_id: uuid.UUID) -> {entity} | None:
        stmt = select({entity}).where({entity}.id == item_id, {entity}.deleted_at.is_(None))
        return await self._s.scalar(stmt)

    async def list(self, limit: int = 20) -> Sequence[{entity}]:
        stmt = (
            select({entity})
            .where({entity}.deleted_at.is_(None))
            .order_by({entity}.id.asc())
            .limit(min(max(limit, 1), 100))
        )
        return (await self._s.scalars(stmt)).all()

    async def add(self, item: {entity}) -> {entity}:
        self._s.add(item)
        await self._s.flush()
        return item
'''


def _render_service(name: str, entity: str) -> str:
    return f'''import uuid
from collections.abc import Sequence

from app.core.db.uow import UnitOfWork
from app.modules.{name}.exceptions import {entity}NotFound
from app.modules.{name}.models import {entity}
from app.modules.{name}.repository import {entity}Repository
from app.modules.{name}.schemas import {entity}Create


class {entity}Service:
    """Framework-agnostic business service for {entity}."""

    def __init__(self, repo: {entity}Repository, uow: UnitOfWork) -> None:
        self._repo = repo
        self._uow = uow

    async def get(self, item_id: uuid.UUID) -> {entity}:
        item = await self._repo.get_by_id(item_id)
        if item is None:
            raise {entity}NotFound(details={{"id": str(item_id)}})
        return item

    async def list(self, limit: int = 20) -> Sequence[{entity}]:
        return await self._repo.list(limit=limit)

    async def create(self, data: {entity}Create) -> {entity}:
        item = {entity}(id=uuid.uuid7(), name=data.name)
        await self._repo.add(item)
        await self._uow.commit()
        return item
'''


def _render_dependencies(name: str, entity: str) -> str:
    return f'''from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.session import get_session
from app.core.db.uow import UnitOfWork
from app.modules.{name}.repository import {entity}Repository
from app.modules.{name}.service import {entity}Service


def get_{name}_service(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> {entity}Service:
    """Provide {entity}Service bound to request AsyncSession and UnitOfWork."""
    return {entity}Service({entity}Repository(session), UnitOfWork(session))


{entity}ServiceDep = Annotated[{entity}Service, Depends(get_{name}_service)]
'''


def _render_tasks(name: str, entity: str) -> str:
    return f'''from app.core.tasks.broker import broker


@broker.task
async def sync_{name}_task(item_id: str) -> str:
    """Example background task for {entity}."""
    return item_id
'''


def _render_router(name: str, entity: str) -> str:
    return f'''import uuid

from fastapi import APIRouter, status

from app.core.http import Envelope
from app.core.security.deps import CurrentClaims
from app.modules.{name}.dependencies import {entity}ServiceDep
from app.modules.{name}.schemas import {entity}Create, {entity}Read

router = APIRouter(prefix="/{name}", tags=["{name}"])


@router.get("", response_model=Envelope[list[{entity}Read]])
async def list_{name}(
    _claims: CurrentClaims,
    service: {entity}ServiceDep,
) -> Envelope[list[{entity}Read]]:
    """List {name} records."""
    items = await service.list()
    return Envelope(data=[{entity}Read.model_validate(item) for item in items])


@router.post("", response_model=Envelope[{entity}Read], status_code=status.HTTP_201_CREATED)
async def create_{name}(
    body: {entity}Create,
    _claims: CurrentClaims,
    service: {entity}ServiceDep,
) -> Envelope[{entity}Read]:
    """Create a new {entity}."""
    item = await service.create(body)
    return Envelope(data={entity}Read.model_validate(item))


@router.get("/{{item_id}}", response_model=Envelope[{entity}Read])
async def get_{name}(
    item_id: uuid.UUID,
    _claims: CurrentClaims,
    service: {entity}ServiceDep,
) -> Envelope[{entity}Read]:
    """Fetch a single {entity} by ID."""
    item = await service.get(item_id)
    return Envelope(data={entity}Read.model_validate(item))
'''


def _render_public(name: str, entity: str) -> str:
    return f'''from app.modules.{name}.exceptions import {entity}NotFound
from app.modules.{name}.models import {entity}
from app.modules.{name}.schemas import {entity}Create, {entity}Read

__all__ = [
    "{entity}",
    "{entity}Create",
    "{entity}NotFound",
    "{entity}Read",
]
'''


def _render_unit_test(name: str, entity: str) -> str:
    return f"""import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from app.modules.{name}.exceptions import {entity}NotFound
from app.modules.{name}.models import {entity}
from app.modules.{name}.schemas import {entity}Create
from app.modules.{name}.service import {entity}Service


class _FakeRepo:
    def __init__(self) -> None:
        self.items: dict[uuid.UUID, {entity}] = {{}}

    async def get_by_id(self, item_id: uuid.UUID) -> {entity} | None:
        return self.items.get(item_id)

    async def list(self, limit: int = 20) -> Sequence[{entity}]:
        return list(self.items.values())[:limit]

    async def add(self, item: {entity}) -> {entity}:
        now = datetime.now(UTC)
        item.created_at = now
        item.updated_at = now
        self.items[item.id] = item
        return item


class _FakeUoW:
    def __init__(self) -> None:
        self.committed = False

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass


@pytest.mark.anyio
async def test_{name}_service_create_and_get() -> None:
    repo = _FakeRepo()
    uow = _FakeUoW()
    svc = {entity}Service(repo, uow)  # type: ignore[arg-type]

    created = await svc.create({entity}Create(name="Demo {entity}"))
    assert uow.committed is True
    fetched = await svc.get(created.id)
    assert fetched.name == "Demo {entity}"

    with pytest.raises({entity}NotFound):
        await svc.get(uuid.uuid7())
"""


if __name__ == "__main__":
    raise SystemExit(main())

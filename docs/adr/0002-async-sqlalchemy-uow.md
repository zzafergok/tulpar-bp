# ADR 0002: Async SQLAlchemy 2.0, Explicit UnitOfWork, and No Lazy Loading

## Status
Accepted

## Context
Two recurring failure modes plague async FastAPI + SQLAlchemy services:
1. Implicit `commit()` in FastAPI `yield` dependency teardown can execute after responses are flushed or mask partial error handling across FastAPI releases.
2. Default lazy-loaded relationships trigger `MissingGreenlet` runtime errors and hidden N+1 queries inside asyncio tasks.

## Decision
- Repositories perform `flush()` only and raise domain exceptions from `IntegrityError` using deterministic PostgreSQL constraint names.
- Services explicitly commit through `UnitOfWork.commit()`.
- All ORM relationships must configure `lazy="raise"`, requiring explicit `selectinload`/`joinedload`.
- Database schema uses Python 3.14 `uuid.uuid7` primary keys and Alembic async `env.py` with `compare_type=True`.

## Consequences
- Predictable transaction boundaries and zero surprise greenlet/session lifecycle bugs.

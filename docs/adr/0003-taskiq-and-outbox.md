# ADR 0003: Taskiq + Redis + Transactional Outbox (vs Celery)

## Status
Accepted

## Context
Celery targets synchronous worker loops by default and requires thread/gevent bridging to call async SQLAlchemy or async HTTP/SMTP code. However, Redis-backed brokers cannot participate in PostgreSQL ACID transactions.

## Decision
We adopt `Taskiq` (`taskiq-redis` + `taskiq-fastapi`) for async-native worker & cron scheduling, paired with a relational `outbox_events` table. Domain services flush domain writes and outbox events in the same `UnitOfWork`, and `relay_outbox_task` dispatches pending events to Taskiq idempotently.

## Consequences
- First-class `async def` tasks share core async database/mail/storage infrastructure cleanly.
- Switching later to Celery requires implementing synchronous task wrappers only; the outbox contract stays unchanged.

# Deploy Runbook

## Zero-Downtime Rollout Order
1. Apply backward-compatible Alembic migrations prior to rolling application pods:
   ```bash
   uv run alembic upgrade head
   ```
   Migrations never run automatically on application startup.
2. Verify container DB + Redis connectivity:
   ```bash
   uv run python -m app.cli healthcheck
   ```
3. Start API and Taskiq processes:
   - API: `uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --workers ${WORKERS:-2} --proxy-headers --forwarded-allow-ips='*'`
   - Worker: `taskiq worker app.worker:broker`
   - Scheduler: `taskiq scheduler app.worker:scheduler`

## Connection Pool & Timeout Sizing
- Ensure `workers * (DATABASE__POOL_SIZE + DATABASE__MAX_OVERFLOW) < Postgres max_connections`.
- For high replica counts, place PgBouncer in transaction pooling mode in front of PostgreSQL and disable asyncpg prepared statement caching if required (`statement_cache_size=0`).
- Request timeouts are layered explicitly: ingress/reverse proxy timeout (e.g. nginx/ALB `60s`), `DATABASE__STATEMENT_TIMEOUT_MS` (`15000`), and `httpx` per-phase timeouts (`3s` connect, `10s` read/write).

# Incident Response Runbook

## 1. Unhandled 500 Errors
- Correlate the client's `requestId` (`X-Request-Id` header and JSON `ErrorEnvelope.requestId`) in structured `structlog` logs (`event="unhandled_error"`).
- Check Sentry exception trace and Jaeger (`http://localhost:16686`) OpenTelemetry spans if configured.

## 2. Database Contention / `statement_timeout`
- Inspect long-running queries hitting `DATABASE__STATEMENT_TIMEOUT_MS` in `pg_stat_activity`.
- Verify worker pool math doesn't exceed PostgreSQL `max_connections`.

## 3. Refresh Token Reuse (`REFRESH_TOKEN_REUSED`)
- Reuse immediately revokes every row sharing `family_id` in `sessions` and appends an `auth.refresh_token_reused` entry into `audit_logs`.
- Inspect `audit_logs` for compromised accounts and verify session invalidation.

## 4. Outbox Backlog
- Check unprocessed rows in `outbox_events WHERE processed_at IS NULL`.
- Confirm `taskiq worker` and `taskiq scheduler` processes are running and Redis is healthy via `/health/ready`.

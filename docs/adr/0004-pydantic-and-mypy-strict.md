# ADR 0004: Pydantic v2 + `mypy --strict` + `ruff`

## Status
Accepted

## Context
Dynamic typing shifts contract bugs and nullability errors to runtime unless checked statically.

## Decision
- Enforce `mypy --strict` across `src/` and `tests/` with the `pydantic.mypy` plugin enabled (`disallow_any_explicit = true` inside `app.modules.*`).
- Input schemas enforce `ConfigDict(extra="forbid", str_strip_whitespace=True)` and use `SecretStr` for credentials.
- SQLAlchemy 2.0 `Mapped[...]` annotations provide native static typing without third-party ORM plugins.

## Consequences
- Type mismatches, leaked `Any` types, and unvalidated extra payload keys fail before execution.

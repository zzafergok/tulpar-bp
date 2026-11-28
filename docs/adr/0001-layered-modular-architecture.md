# ADR 0001: Layered Feature-Modular Architecture (`import-linter`)

## Status
Accepted

## Context
Python offers no compile-time visibility boundaries (`internal/`, Rust crate privacy). Without mechanical checks, domain services frequently import FastAPI HTTP types, infrastructure (`core/`) leaks domain models, or modules import sibling internals directly.

## Decision
We organize code into `app.main -> app.api -> app.modules -> app.core`, enforced in CI by `import-linter` contracts in [pyproject.toml](../../pyproject.toml):
1. `layers`: `app.core` never imports `app.modules` or `app.api`; `app.modules` never imports `app.api`.
2. `independence`: Modules (`users`, `auth`, `audit`) collaborate exclusively via `public.py`.
3. `forbidden`: `service.py` and `repository.py` are strictly forbidden from importing `fastapi` or `starlette`.

## Consequences
- Business logic remains pure Python, trivially unit-testable without HTTP transports.
- Layer violations fail CI immediately.

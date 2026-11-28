set dotenv-load := true

default:
    @just --list

dev:
    uv run uvicorn app.main:create_app --factory --reload --host 0.0.0.0 --port 8000 --proxy-headers

worker:
    uv run taskiq worker app.worker:broker --workers 1

scheduler:
    uv run taskiq scheduler app.worker:scheduler

fmt:
    uv run ruff format src tests scripts migrations
    uv run ruff check --fix src tests scripts migrations

lint:
    uv run ruff check src tests scripts migrations
    uv run ruff format --check src tests scripts migrations

typecheck:
    uv run mypy --strict src tests

arch:
    uv run lint-imports

test:
    uv run pytest

cov:
    uv run pytest --cov=app.modules --cov-report=term-missing --cov-fail-under=85

up:
    docker compose up -d

down:
    docker compose down

db-migrate:
    uv run alembic upgrade head

db-revision m="":
    uv run alembic revision --autogenerate -m "{{m}}"

db-downgrade:
    uv run alembic downgrade -1

db-check:
    uv run alembic check

seed:
    uv run python -m app.cli seed

openapi:
    uv run python -m app.cli openapi-export

audit:
    uv run pip-audit
    uv run deptry src

ci:
    just lint
    just typecheck
    just arch
    just cov
    just db-check
    just audit

docker-build:
    docker build -f docker/Dockerfile -t tulpar-bp:latest .

module name="":
    uv run python scripts/create_module.py "{{name}}"

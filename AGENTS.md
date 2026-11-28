# AGENTS.md

`tulpar-bp` (Python 3.14 + FastAPI backend şablonu) üzerinde çalışan yapay zeka ajanları ve geliştiriciler için mimari ve kalite kuralları.

---

## 1. Mimari ve Katman Sınırları (`import-linter`)

Bağımlılık yönü kesin olarak yukarıdan aşağıya akar: **`app.main -> app.api -> app.modules -> app.core`**. Bu sınırlar [pyproject.toml](pyproject.toml) içinde `import-linter` ile zorlanır:

- **`src/app/core/`:** Teknik altyapı katmanıdır (config, DB engine/session/UoW, logging, telemetry, security, Redis, Taskiq broker/outbox, pure ASGI middleware'ler, mail, S3). **`app.modules` veya `app.api` paketlerini ASLA import etmez** (`layers` contract).
- **`src/app/modules/<feature>/`:** Dikey domain modülleri (`auth`, `users`, `audit`). Her modül yalnızca ihtiyaç duyduğu dosyaları içerir (`models.py`, `schemas.py`, `exceptions.py`, `repository.py`, `service.py`, `dependencies.py`, `router.py`, `tasks.py`, `events.py`, `public.py`).
  - Modüller birbirinin iç dosyalarını import edemez; modüller arası erişim **yalnızca `<modül>/public.py`** üzerinden yapılır (`independence` contract).
  - `service.py` ve `repository.py` framework bağımsızdır; **`fastapi` ve `starlette` import etmeleri yasaktır** (`forbidden` contract).
- **`src/app/api/`:** HTTP kompozisyon katmanı (`v1.py`, `health.py`, `deps.py`).
- **`src/app/lifespan.py` & `main.py`:** `create_app()` factory'si engine, `session_factory`, Redis, `httpx.AsyncClient` ve Taskiq broker'ı `app.state` üzerinde yönetir (global mutable state tutulmaz).

---

## 2. Değişmez Kurallar

1. **Event Loop Bloklanmaz:** `pwdlib` Argon2id gibi CPU-yoğun işlemler `anyio.to_thread.run_sync` ile worker thread'de çalışır. Senkron `requests` kütüphanesi `ruff` (`TID251`) ile yasaklıdır; paylaşılan `httpx.AsyncClient` kullanılır.
2. **Async SQLAlchemy Disiplini:**
   - SQL sorguları **yalnızca `repository.py`** içindedir; servisler `select()` yazmaz.
   - Repository katmanı yalnızca `flush()` çağırır, asla `commit()` yapmaz; commit işlemi servis katmanında açıkça `UnitOfWork.commit()` ile yapılır (dependency teardown içinde gizli commit konmaz).
   - İlişkilerde `lazy="raise"` zorunludur; gereken ilişkiler `selectinload`/`joinedload` ile yüklenir (`MissingGreenlet` önlenir).
   - Update sonrası sunucu hesaplı sütunlar (`updated_at` vb.) için `TimestampMixin` üzerinde `eager_defaults=True` ve gerektiğinde `UnitOfWork.refresh()` kullanılır.
3. **Pydantic v2 & Katı Tipleme (`mypy --strict`):**
   - Input şemalarında `ConfigDict(extra="forbid", str_strip_whitespace=True)` ve hassas alanlarda `SecretStr` zorunludur.
   - Endpoint'ler ORM modelini doğrudan döndürmez; `response_model=Envelope[...]` ve `Schema.model_validate(obj)` kullanır.
   - `app.modules.*` altında `disallow_any_explicit = true` aktiftir; `Any` sızıntısı yasaktır.
4. **Migration Kuralları:** Alembic migration'ları uygulama açılışında çalışmaz; ayrı adım olarak `just db-migrate` ile uygulanır ve CI'da `alembic check` ile şema farkı kontrol edilir.
5. **Pure ASGI Middleware:** `BaseHTTPMiddleware` kullanılmaz; middleware'ler doğrudan `__call__(scope, receive, send)` şeklinde pure ASGI olarak yazılır.

---

## 3. Yeni Modül Ekleme

Elle dosya kopyalamak yerine scaffold script'ini kullanın:

```bash
just module name=orders
```

Bu komut `src/app/modules/orders/` altını, birim testini (`tests/unit/test_orders_service.py`), [src/app/api/v1.py](src/app/api/v1.py) router kaydını, [migrations/env.py](migrations/env.py) metadata importunu, [pyproject.toml](pyproject.toml) `import-linter` kurallarını ve DB bağlıysa Alembic migration dosyasını üretir.

---

## 4. Zorunlu Doğrulama Akışı

```bash
just fmt        # ruff format & ruff check --fix
just lint       # ruff check + ruff format --check
just typecheck  # mypy --strict src tests
just arch       # lint-imports (katman, izolasyon ve framework kuralları)
just test       # tüm pytest testleri
just cov        # pytest --cov=app.modules --cov-fail-under=85
just db-migrate # alembic upgrade head
just db-check   # alembic check
just audit      # pip-audit && deptry src
```

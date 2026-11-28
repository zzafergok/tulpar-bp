# TULPAR-BP (Backend + Python)

**TULPAR-BP**, **FastAPI + async SQLAlchemy 2.0 + Pydantic v2 + Alembic + Redis + Taskiq** üzerine kurulu, üretime hazır modern Python 3.14 backend şablonudur. Python dinamik tipli olduğu için derleyici kontrollerinin yerini mekanik kalite kapıları alır: tip güvenliği için **`mypy --strict`**, katman sınırları için **`import-linter`**, runtime sözleşme doğrulaması için **Pydantic v2** ve stil/güvenlik için **`ruff`**.

---

## İçindekiler

- [TULPAR-BP (Backend + Python)](#tulpar-bp-backend--python)
  - [İçindekiler](#i̇çindekiler)
  - [Önkoşullar ve Hızlı Başlangıç](#önkoşullar-ve-hızlı-başlangıç)
    - [Gereksinimler](#gereksinimler)
    - [Kurulum](#kurulum)
  - [Mimari ve Katman Kuralları](#mimari-ve-katman-kuralları)
  - [İstek Yaşam Döngüsü (Request Lifecycle)](#i̇stek-yaşam-döngüsü-request-lifecycle)
  - [Klasör Yapısı](#klasör-yapısı)
  - [Yeni Özellik Ekleme (`create_module.py`)](#yeni-özellik-ekleme-create_modulepy)
  - [Konfigürasyon ve Ortam Değişkenleri](#konfigürasyon-ve-ortam-değişkenleri)
  - [Hata Yönetimi, Async Disiplin ve Migration Akışı](#hata-yönetimi-async-disiplin-ve-migration-akışı)
  - [Arka Plan İşleri ve Transactional Outbox](#arka-plan-i̇şleri-ve-transactional-outbox)
  - [Test Stratejisi ve Komutlar (`justfile`)](#test-stratejisi-ve-komutlar-justfile)
  - [Gözlemlenebilirlik, Deploy ve Havuz Hesabı](#gözlemlenebilirlik-deploy-ve-havuz-hesabı)
  - [📄 Lisans](#-lisans)

---

## Önkoşullar ve Hızlı Başlangıç

### Gereksinimler

- **Python 3.14** ([.python-version](.python-version))
- **[uv](https://docs.astral.sh/uv/)** (`>= 0.8`) ve **[just](https://github.com/casey/just)**
- **Docker** (veya yerel PostgreSQL 16 + Redis 7)

### Kurulum

```bash
cp .env.example .env
uv sync
just up            # PostgreSQL, Redis, Mailpit, MinIO (+bucket), Jaeger, OTel Collector
just db-migrate    # Alembic migration'larını uygular
just seed          # admin@tulpar.dev ve user@tulpar.dev oluşturur (Password123!)
just dev           # FastAPI sunucusunu (:8000) başlatır
just worker        # Taskiq arka plan worker'ını başlatır
```

Canlı servis adresleri:

- Swagger UI (production dışı ortamlarda): `http://127.0.0.1:8000/docs`
- Health uçları: `/health/live`, `/health/ready`
- Prometheus metrikleri: `/metrics` (`METRICS_PUBLIC=false` iken production'da dışarı kapanır)
- Mailpit UI: `http://127.0.0.1:8025` | MinIO Console: `http://127.0.0.1:9001` | Jaeger UI: `http://127.0.0.1:16686`

---

## Mimari ve Katman Kuralları

Katman yönü [pyproject.toml](pyproject.toml) içinde `import-linter` ile zorlanır:

```text
app.main -> app.api -> app.modules -> app.core
```

- **`app.core`:** Altyapı adaptörleri (config, DB, logging, telemetry, security, Redis, Taskiq, pure ASGI middleware, mail, S3). `app.modules` ve `app.api` paketlerini asla import edemez.
- **`app.modules.<feature>`:** Bağımsız iş modülleri (`auth`, `users`, `audit`). Modüller arası erişim yalnızca `<modül>/public.py` üzerinden yapılır.
- **`service.py` ve `repository.py`:** `fastapi` veya `starlette` import edemez.

---

## İstek Yaşam Döngüsü (Request Lifecycle)

Starlette middleware yığınında en son eklenen middleware en dışta çalıştığı için çalışma sırası şöyledir:

`SlowAPIMiddleware` (Rate Limit) → `CorrelationIdMiddleware` → `CORSMiddleware` → `GZipMiddleware` → `SecurityHeadersMiddleware` → `RequestLoggingMiddleware` (Pure ASGI) → `IdempotencyMiddleware` (Redis) → FastAPI Route (`Depends(...)`) → `Service` → `Repository.flush()` → `UnitOfWork.commit()` → `Envelope[Schema]`.

---

## Klasör Yapısı

```text
tulpar-bp/
├── .github/workflows/       # ci.yml, release.yml, audit.yml
├── docker/                  # uv multi-stage Python 3.14-slim Dockerfile & Dockerfile.dev
├── docs/
│   ├── adr/                 # 0001..0004 mimari karar kayıtları
│   └── runbooks/            # deploy.md, incident.md
├── migrations/              # Async Alembic env.py ve migration sürümleri
├── scripts/create_module.py # `just module name=...` modül üreticisi
├── src/app/
│   ├── api/                 # v1 router birleşimi, health uçları, deps.py
│   ├── core/                # Çekirdek altyapı paketleri
│   ├── modules/             # auth, users, audit
│   ├── cli.py               # Typer CLI (seed, create-admin, openapi-export, healthcheck)
│   ├── lifespan.py          # Açılış/kapanış (SIGTERM ile kaynak temizliği)
│   ├── main.py              # create_app() factory
│   └── worker.py            # Taskiq worker & scheduler giriş noktası
└── tests/                   # unit/, integration/, e2e/, factories/, conftest.py
```

---

## Yeni Özellik Ekleme (`create_module.py`)

```bash
just module name=products
just db-migrate
just cov
```

Generator yeni modülü `src/app/modules/products/` altında kurar, [v1.py](src/app/api/v1.py) router'ına ve [migrations/env.py](migrations/env.py) metadata importuna ekler, [pyproject.toml](pyproject.toml) `import-linter` kurallarını günceller ve birim testini oluşturur.

---

## Konfigürasyon ve Ortam Değişkenleri

İç içe ayarlar [config.py](src/app/core/config.py) içinde `env_nested_delimiter="__"` ile parse edilir; eksik veya hatalı ayarda uygulama açılmadan `ValidationError` verir:

| Değişken                                                | Açıklama                                                | Varsayılan                     |
| :------------------------------------------------------ | :------------------------------------------------------ | :----------------------------- |
| `ENV` / `DEBUG` / `LOG_LEVEL`                           | Çalışma ortamı, debug bayrağı ve log seviyesi           | `local` / `false` / `INFO`     |
| `DOCS_ENABLED`                                          | Production dışında `/docs` ve `/openapi.json` erişimi   | `true`                         |
| `WORKERS` / `CORS_ORIGINS` / `FORWARDED_ALLOW_IPS`      | Uvicorn worker sayısı, CORS ve proxy IP güveni          | `1` / `[]` / `*`               |
| `METRICS_ENABLED` / `METRICS_PUBLIC`                    | Prometheus `/metrics` uç noktası ve public erişim       | `true` / `false`               |
| `DATABASE__URL`                                         | Async PostgreSQL adresi (`postgresql+asyncpg://...`)    | zorunlu                        |
| `DATABASE__POOL_SIZE` / `MAX_OVERFLOW` / `POOL_TIMEOUT` | Async SQLAlchemy bağlantı havuzu ayarları               | `10` / `5` / `10`              |
| `DATABASE__STATEMENT_TIMEOUT_MS`                        | Bağlantı başı sorgu zaman aşımı (ms)                    | `15000`                        |
| `REDIS_URL`                                             | Önbellek, Taskiq, SlowAPI ve Idempotency için Redis URL | zorunlu                        |
| `JWT__ACCESS_SECRET` / `JWT__REFRESH_SECRET`            | En az 32 karakter `SecretStr` imzalama anahtarları      | zorunlu                        |
| `JWT__ACCESS_TTL_SECONDS` / `REFRESH_TTL_SECONDS`       | Access ve refresh token geçerlilik süreleri             | `900` / `2592000`              |
| `SMTP__ENABLED` / `SMTP__HOST` / `SMTP__PORT`           | SMTP aktif değilse yerelde `ConsoleMailer` çalışır      | `false` / `127.0.0.1` / `1025` |
| `S3__ENDPOINT_URL` / `S3__BUCKET` / `S3__REGION`        | `aioboto3` S3/MinIO presigned URL ayarları              | MinIO lokal ayarları           |
| `OTEL__SERVICE_NAME` / `OTEL__ENDPOINT` / `SENTRY_DSN`  | OpenTelemetry OTLP ve Sentry entegrasyonu               | `tulpar-bp` / boş              |

---

## Hata Yönetimi, Async Disiplin ve Migration Akışı

- **Standart JSON Zarfı:** Başarılı yanıtlar `{ "success": true, "data": ..., "meta": ... }`, hatalar `{ "success": false, "error": { "code", "message", "details" }, "requestId": ... }` formatında döner.
- **Event Loop Koruması:** Argon2id işlemleri `anyio.to_thread.run_sync` ile thread'e alınır; `requests` kullanımı `ruff` (`TID251`) ile yasaklıdır.
- **Lazy Loading Yasağı:** İlişkiler `lazy="raise"` taşır; gerekirse `selectinload`/`joinedload` kullanılır.
- **Migration Akışı:**
  ```bash
  just db-revision m="add widget"
  just db-migrate
  just db-check
  ```

---

## Arka Plan İşleri ve Transactional Outbox

Domain servisleri yan etki üretecek olayları aynı `UnitOfWork` transaction'ı içinde `outbox_events` tablosuna yazar ([outbox.py](src/app/core/tasks/outbox.py)). `relay_outbox_task` bekleyen kayıtları idempotent olarak Redis tabanlı Taskiq worker kuyruğuna aktarır; periyodik temizlik ve relay işleri `taskiq scheduler` üzerinden yürütülür.

---

## Test Stratejisi ve Komutlar (`justfile`)

- **Birim (`tests/unit/`):** Sahte repository'ler + `hypothesis` property-based testler (cursor & token) + `polyfactory`.
- **Entegrasyon & E2E (`tests/integration/`, `tests/e2e/`):** Gerçek PostgreSQL + `ASGITransport` üzerinde her test dış transaction + `create_savepoint` ile izole edilir ([conftest.py](tests/conftest.py)).

```bash
just fmt         # ruff format & ruff check --fix
just lint        # ruff check + format kontrolü
just typecheck   # mypy --strict src tests
just arch        # lint-imports katman doğrulaması
just test        # tüm pytest testleri
just cov         # >= %85 app.modules kapsama zorunluluğu
just db-check    # alembic check şema tutarlılığı
just openapi     # docs/api/openapi.json dışa aktarır
just audit       # pip-audit & deptry src
just ci          # tüm CI kapısını yerelde çalıştırır
```

---

## Gözlemlenebilirlik, Deploy ve Havuz Hesabı

- **İzleme & Loglama:** OpenTelemetry (`FastAPI`, `SQLAlchemy`, `Redis`, `httpx`), Prometheus `/metrics`, Sentry SDK ve `request_id`/`user_id` bağlamlı `structlog` (token ve şifre alanları otomatik maskelenir).
- **Pool Hesabı & Timeout Katmanları:** `WORKERS * (DATABASE__POOL_SIZE + DATABASE__MAX_OVERFLOW)` toplamı PostgreSQL `max_connections` altında kalmalıdır; yüksek eşzamanlılıkta önüne PgBouncer konulmalıdır. Uvicorn `--proxy-headers` ile çalışır; zaman aşımları reverse proxy, DB (`statement_timeout`) ve `httpx` katmanlarında ayrı ayarlanır.
- **ADR Kayıtları:** [0001](docs/adr/0001-layered-modular-architecture.md) | [0002](docs/adr/0002-async-sqlalchemy-uow.md) | [0003](docs/adr/0003-taskiq-and-outbox.md) | [0004](docs/adr/0004-pydantic-and-mypy-strict.md) | **Runbooks:** [Deploy](docs/runbooks/deploy.md) | [Incident](docs/runbooks/incident.md)

---

## 🚀 CLI Kullanımı ve Sürümleme (Roadmap)

Bu şablon doğrudan klonlanabileceği gibi **`create-tulpar` CLI** üzerinden tekli proje veya full-stack kombinasyon (Backend + Web + Mobil) olarak da başlatılabilir:

```bash
npx create-tulpar my-app --template tulpar-bp
```

- **Mevcut Durum:** CLI şu aşamada doğrudan `main` dalının en güncel halini çeker.
- **Planlanan Geliştirme (Tag Bazlı Sürümleme):** İleriki geliştirme aşamasında tüm `tulpar-*` repolarında Git tag/release bazlı sürümleme (`v1.0.0` vb.) devreye alınacak; CLI üzerinden belirli bir sürüm etiketine sabitleme desteği eklenecektir.

---

## 📄 Lisans

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır.

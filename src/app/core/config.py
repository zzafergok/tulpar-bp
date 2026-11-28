from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, PostgresDsn, RedisDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseModel):
    """PostgreSQL async engine and pooling settings."""

    url: PostgresDsn
    pool_size: int = Field(default=10, ge=1, le=100)
    max_overflow: int = Field(default=5, ge=0, le=100)
    pool_timeout: int = Field(default=10, ge=1, le=60)
    statement_timeout_ms: int = Field(default=15_000, ge=500)
    echo: bool = False


class JWTSettings(BaseModel):
    """JWT signing keys, TTLs, and issuer."""

    access_secret: SecretStr = Field(min_length=32)
    refresh_secret: SecretStr = Field(min_length=32)
    access_ttl_seconds: int = Field(default=900, ge=60)
    refresh_ttl_seconds: int = Field(default=60 * 60 * 24 * 30, ge=300)
    issuer: str = "tulpar-bp"


class SMTPSettings(BaseModel):
    """SMTP email relay configuration."""

    host: str = "127.0.0.1"
    port: int = Field(default=1025, ge=1, le=65535)
    from_email: str = "no-reply@tulpar.dev"
    enabled: bool = False


class S3Settings(BaseModel):
    """S3-compatible object storage configuration."""

    endpoint_url: str = "http://127.0.0.1:9000"
    region: str = "us-east-1"
    bucket: str = "tulpar-bp"
    access_key: SecretStr = SecretStr("minioadmin")
    secret_key: SecretStr = SecretStr("minioadmin")


class OTELSettings(BaseModel):
    """OpenTelemetry collector settings."""

    service_name: str = "tulpar-bp"
    endpoint: str | None = None


class Settings(BaseSettings):
    """Validated application settings parsed from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
    )

    env: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    docs_enabled: bool = True
    log_level: str = "INFO"
    workers: int = Field(default=1, ge=1, le=64)
    cors_origins: list[str] = ["*"]
    forwarded_allow_ips: str = "*"
    metrics_enabled: bool = True
    metrics_public: bool = False
    sentry_dsn: SecretStr | None = None

    database: DatabaseSettings
    redis_url: RedisDsn
    jwt: JWTSettings
    smtp: SMTPSettings = SMTPSettings()
    s3: S3Settings = S3Settings()
    otel: OTELSettings = OTELSettings()


@lru_cache
def get_settings() -> Settings:
    """Return cached validated Settings instance."""
    return Settings()

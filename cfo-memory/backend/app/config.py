from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw else default


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name)
    if not raw:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    """Runtime settings (spec §24). Values are read from the environment at construction."""

    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./cfo_memory.db"))
    hindsight_base_url: str = field(
        default_factory=lambda: _env("HINDSIGHT_BASE_URL", "http://localhost:8888")
    )
    hindsight_api_key: str = field(default_factory=lambda: _env("HINDSIGHT_API_KEY", ""))
    hindsight_enabled: bool = field(default_factory=lambda: _env_bool("HINDSIGHT_ENABLED", False))
    hindsight_read_timeout_s: float = field(
        default_factory=lambda: _env_float("HINDSIGHT_READ_TIMEOUT_S", 2.0)
    )
    hindsight_reflect_timeout_s: float = field(
        default_factory=lambda: _env_float("HINDSIGHT_REFLECT_TIMEOUT_S", 600.0)
    )
    workers_enabled: bool = field(default_factory=lambda: _env_bool("WORKERS_ENABLED", False))
    outbox_interval_s: float = field(default_factory=lambda: _env_float("OUTBOX_INTERVAL_S", 5.0))
    blob_dir: str = field(default_factory=lambda: _env("BLOB_DIR", "./data/blobs"))
    demo_mode: bool = field(default_factory=lambda: _env_bool("DEMO_MODE", False))
    cors_origins: list[str] = field(
        default_factory=lambda: _env_list("CORS_ORIGINS", ["http://localhost:3000"])
    )
    # Legacy attributes used by app/api/service.py and the old /health shape.
    demo_mock_connectors: bool = field(
        default_factory=lambda: _env_bool("DEMO_MOCK_CONNECTORS", True)
    )
    default_currency: str = field(default_factory=lambda: _env("DEFAULT_CURRENCY", "INR"))


settings = Settings()

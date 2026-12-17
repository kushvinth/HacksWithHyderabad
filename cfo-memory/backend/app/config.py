from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://cfo:cfo_dev_password@localhost:5432/cfo_memory",
    )
    hindsight_base_url: str = os.getenv("HINDSIGHT_BASE_URL", "http://localhost:8888")
    hindsight_api_key: str = os.getenv("HINDSIGHT_API_KEY", "")
    demo_mock_connectors: bool = (
        os.getenv("DEMO_MOCK_CONNECTORS", "true").lower() == "true"
    )
    default_currency: str = os.getenv("DEFAULT_CURRENCY", "INR")


settings = Settings()

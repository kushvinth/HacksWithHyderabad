"""Engine/session factories and the FastAPI session dependency."""

from __future__ import annotations

import json
import os
import warnings
from collections.abc import Iterator
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import Request
from sqlalchemy import create_engine, exc as sa_exc, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base

# SQLite stores Numeric via float; MoneyType re-quantises on read, so the warning is noise.
warnings.filterwarnings("ignore", category=sa_exc.SAWarning, message=r".*Decimal objects natively.*")


def json_default(obj: Any) -> Any:
    """JSON encoder fallback: Decimal -> 2dp-preserving str, date/datetime -> ISO, sets -> lists."""
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, (date, datetime)):
        return obj.isoformat()
    if isinstance(obj, (set, frozenset, tuple)):
        return list(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, default=json_default)


def make_engine(url: str) -> Engine:
    """Create an engine. 'sqlite://' (in-memory) uses StaticPool so all sessions share one DB."""
    kwargs: dict[str, Any] = {"json_serializer": _json_dumps, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in {"sqlite://", "sqlite:///:memory:"}:
            kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=True)


# Unbound default factory; create_app() binds it for the module-level app.
SessionLocal: sessionmaker[Session] = sessionmaker(expire_on_commit=False, autoflush=True)


def init_db(engine: Engine) -> None:
    """Prepare the schema (idempotent).

    With DB_AUTO_MIGRATE=true (the Docker/Postgres deployment) the schema is owned by Alembic and
    this runs ``alembic upgrade head``. Otherwise (tests, local SQLite) it falls back to
    create_all, adds nullable columns that newer models gained to existing tables, and installs the
    §20 database triggers that make decision_expectations / decision_outcomes append-only.
    """
    if _auto_migrate_enabled() and not _is_in_memory(engine):
        run_migrations(engine)
        return
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)
    install_immutability_triggers(engine)


BACKEND_ROOT = Path(__file__).resolve().parents[2]


def _auto_migrate_enabled() -> bool:
    return os.getenv("DB_AUTO_MIGRATE", "false").strip().lower() in {"1", "true", "yes", "on"}


def _is_in_memory(engine: Engine) -> bool:
    return engine.dialect.name == "sqlite" and engine.url.database in (None, "", ":memory:")


def run_migrations(engine: Engine, revision: str = "head") -> None:
    """Run ``alembic upgrade <revision>`` against ``engine`` using backend/alembic.ini.

    Used when DB_AUTO_MIGRATE=true. Alembic's version table makes this a no-op once the database
    is at head, so it is safe after the container entrypoint has already migrated.
    """
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.attributes["skip_logging_config"] = True
    with engine.begin() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, revision)


def _add_missing_columns(engine: Engine) -> None:
    """Additive-only schema sync: ALTER TABLE ... ADD COLUMN for nullable columns missing in the DB."""
    from sqlalchemy import inspect as sa_inspect

    insp = sa_inspect(engine)
    existing_tables = set(insp.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or not col.nullable:
                    continue
                coltype = col.type.compile(dialect=engine.dialect)
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {coltype}'))


IMMUTABLE_TABLES = ("decision_expectations", "decision_outcomes")


def install_immutability_triggers(engine: Engine) -> None:
    """§20: reject UPDATE on decision_expectations and decision_outcomes at the database level.

    DELETE stays possible (DPDP erasure and the demo reset remove whole orgs); the ORM listeners in
    app.services.decisions also block ORM deletes of single expectations.
    """
    dialect = engine.dialect.name
    with engine.begin() as conn:
        for table in IMMUTABLE_TABLES:
            if dialect == "sqlite":
                conn.execute(text(
                    f"CREATE TRIGGER IF NOT EXISTS {table}_no_update BEFORE UPDATE ON {table} "
                    f"BEGIN SELECT RAISE(ABORT, '{table} are immutable once written'); END;"
                ))
            elif dialect == "postgresql":
                conn.execute(text(
                    f"CREATE OR REPLACE FUNCTION {table}_no_update() RETURNS trigger AS $$ "
                    f"BEGIN RAISE EXCEPTION '{table} are immutable once written'; END; $$ LANGUAGE plpgsql;"
                ))
                conn.execute(text(f"DROP TRIGGER IF EXISTS {table}_no_update ON {table};"))
                conn.execute(text(
                    f"CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table} "
                    f"FOR EACH ROW EXECUTE FUNCTION {table}_no_update();"
                ))


def get_session(request: Request) -> Iterator[Session]:
    """FastAPI dependency: one session per request; commit on success, rollback on error."""
    factory = getattr(request.app.state, "session_factory", None) or SessionLocal
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

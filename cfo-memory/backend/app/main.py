"""FastAPI application factory (spec §4-§5, §19, §24)."""

from __future__ import annotations

import os
import importlib
import inspect
import logging
import pkgutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import ModuleType
from typing import Any, Optional

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.errors import register_error_handlers
from app.api.legacy import router as legacy_router
from app.api.middleware import SecurityMiddleware
from app.config import Settings, _under_test, settings as default_settings
from app.db.session import SessionLocal, init_db, make_engine, make_session_factory
from app.memory.fake import FakeMemory
from app.memory.port import MemoryPort
from app.observability import Metrics, configure_logging
from app.services.common import outbox_pending

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"
ROUTERS_PACKAGE = "app.api.routers"
WORKERS_PACKAGE = "app.workers"


def _iter_package_modules(package_name: str) -> list[tuple[str, Optional[ModuleType], Optional[BaseException]]]:
    """Import every direct submodule of a package; returns (name, module|None, error|None)."""
    package = importlib.import_module(package_name)
    found: list[tuple[str, Optional[ModuleType], Optional[BaseException]]] = []
    for info in sorted(pkgutil.iter_modules(package.__path__), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        full = f"{package_name}.{info.name}"
        try:
            found.append((full, importlib.import_module(full), None))
        except Exception as exc:  # a broken lane module must not take the whole API down
            logger.exception("failed to import %s", full)
            found.append((full, None, exc))
    return found


def include_discovered_routers(app: FastAPI, package_name: str = ROUTERS_PACKAGE, prefix: str = API_PREFIX) -> list[str]:
    """Include `router` (APIRouter) from every module of package_name under prefix. Returns module names."""
    included: list[str] = []
    errors: dict[str, str] = getattr(app.state, "router_errors", {})
    for name, module, error in _iter_package_modules(package_name):
        if error is not None:
            errors[name] = f"{type(error).__name__}: {error}"
            continue
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            app.include_router(router, prefix=prefix)
            included.append(name)
    app.state.router_errors = errors
    app.state.routers_included = getattr(app.state, "routers_included", []) + included
    return included


def _worker_modules(package_name: str = WORKERS_PACKAGE) -> list[ModuleType]:
    return [m for _, m, err in _iter_package_modules(package_name) if m is not None and hasattr(m, "start")]


async def _call_maybe_async(fn: Any, *args: Any) -> None:
    result = fn(*args)
    if inspect.isawaitable(result):
        await result


def build_memory(cfg: Settings) -> MemoryPort:
    """HindsightHttpMemory when enabled and available, else FakeMemory."""
    if cfg.hindsight_enabled:
        try:
            adapter = importlib.import_module("app.memory.adapter")
            cls = getattr(adapter, "HindsightHttpMemory")
            if hasattr(cls, "from_settings"):
                return cls.from_settings(cfg)
            return cls(
                base_url=cfg.hindsight_base_url,
                api_key=cfg.hindsight_api_key,
                read_timeout=cfg.hindsight_read_timeout_s,
                reflect_timeout=cfg.hindsight_reflect_timeout_s,
            )
        except Exception:
            logger.exception("Hindsight adapter unavailable; falling back to FakeMemory")
    return FakeMemory()


def check_production_settings(cfg: Settings) -> None:
    """ENVIRONMENT=prod: refuse DEMO_MODE; warn when Hindsight memory is off."""
    if not getattr(cfg, "is_prod", False):
        return
    if cfg.demo_mode:
        raise RuntimeError("Refusing to start: DEMO_MODE=true is not allowed when ENVIRONMENT=prod")
    if not cfg.hindsight_enabled:
        logger.warning("ENVIRONMENT=prod with HINDSIGHT_ENABLED=false: decision memory runs on FakeMemory")


def create_app(settings: Optional[Settings] = None, memory: Optional[MemoryPort] = None) -> FastAPI:
    """Build the API. Engine, session factory and memory are set on app.state immediately."""
    cfg = settings or default_settings
    check_production_settings(cfg)
    if not _under_test():
        configure_logging(getattr(cfg, "log_format", "text"))
    engine = make_engine(cfg.database_url)
    session_factory = make_session_factory(engine)
    if settings is None:
        SessionLocal.configure(bind=engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        init_db(engine)
        started: list[ModuleType] = []
        if cfg.workers_enabled:
            for module in _worker_modules():
                try:
                    await _call_maybe_async(module.start, app)
                    started.append(module)
                except Exception:
                    logger.exception("worker %s failed to start", module.__name__)
        try:
            yield
        finally:
            for module in reversed(started):
                stop = getattr(module, "stop", None)
                if stop is not None:
                    try:
                        await _call_maybe_async(stop, app)
                    except Exception:
                        logger.exception("worker %s failed to stop", module.__name__)

    app = FastAPI(title="CFO-Memory API", version="0.2.0", lifespan=lifespan)
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.memory = memory if memory is not None else build_memory(cfg)
    app.state.router_errors = {}
    app.state.routers_included = []

    local_origins = [] if cfg.is_prod else ["http://localhost:3000", "http://127.0.0.1:3000"]
    origins = list(dict.fromkeys([*cfg.cors_origins, *local_origins]))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    metrics = Metrics()
    app.state.metrics = metrics
    app.add_middleware(SecurityMiddleware, settings=cfg, metrics=metrics)  # outermost
    register_error_handlers(app)

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics(request: Request) -> PlainTextResponse:
        pending: Optional[float] = None
        try:
            with request.app.state.session_factory() as session:
                pending = float(outbox_pending(session))
        except Exception:
            pending = None
        body = request.app.state.metrics.render(
            {"outbox_pending": ("Unconfirmed memory outbox rows.", pending)}
        )
        return PlainTextResponse(body, media_type="text/plain; version=0.0.4; charset=utf-8")

    @app.get("/health")
    def health(request: Request) -> dict[str, Any]:
        db_state = "ok"
        pending: Optional[int] = None
        try:
            with request.app.state.session_factory() as session:
                session.execute(text("SELECT 1"))
                try:
                    pending = outbox_pending(session)
                except Exception:
                    pending = None  # tables not created yet
        except Exception:
            db_state = "down"
        try:
            mem_state = "ok" if request.app.state.memory.health() else "degraded"
        except Exception:
            mem_state = "degraded"
        body: dict[str, Any] = {
            "status": "ok" if db_state == "ok" else "degraded",
            "db": db_state,
            "memory": mem_state,
            "outbox_pending": pending,
            "service": "cfo-memory-backend",
            "demo_mock_connectors": cfg.demo_mock_connectors,
            "default_currency": cfg.default_currency,
        }
        if request.app.state.router_errors:
            body["router_errors"] = dict(request.app.state.router_errors)
        return body

    app.include_router(legacy_router)
    include_discovered_routers(app)
    _mount_ui(app)
    return app


def _mount_ui(app: FastAPI) -> None:
    """Serve the MANI app (cfo-memory/ui) at /app when it is present (UI_DIR overrides)."""
    from pathlib import Path

    from fastapi.staticfiles import StaticFiles

    ui_dir = Path(os.getenv("UI_DIR", Path(__file__).resolve().parents[2] / "ui"))
    if (ui_dir / "index.html").is_file():
        app.mount("/app", StaticFiles(directory=ui_dir, html=True), name="ui")


app = create_app()

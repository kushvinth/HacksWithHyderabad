"""Background worker for queued deep reviews (only started when settings.workers_enabled)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import FastAPI

from app.services.deep_review import run_pending

log = logging.getLogger(__name__)
INTERVAL_S = 5.0


async def _loop(app: FastAPI) -> None:
    settings = app.state.settings
    timeout = float(getattr(settings, "hindsight_reflect_timeout_s", 600))
    while True:
        try:
            await asyncio.to_thread(run_pending, app.state.session_factory, app.state.memory, 2, timeout)
        except Exception:  # keep the worker alive; the review row records its own failure
            log.exception("deep review worker iteration failed")
        await asyncio.sleep(INTERVAL_S)


def start(app: FastAPI) -> None:
    app.state.deep_review_task = asyncio.get_event_loop().create_task(_loop(app))


async def stop(app: FastAPI) -> None:
    task: Any = getattr(app.state, "deep_review_task", None)
    if task is not None:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass

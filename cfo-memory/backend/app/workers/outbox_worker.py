"""Background loop that drains the memory outbox every settings.outbox_interval_s (§11.5)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.memory.outbox import process_once

logger = logging.getLogger(__name__)
_TASK_ATTR = "outbox_worker_task"


async def _loop(app: Any) -> None:
    interval = float(getattr(app.state.settings, "outbox_interval_s", 5) or 5)
    while True:
        try:
            await asyncio.to_thread(process_once, app.state.session_factory, app.state.memory)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("outbox tick failed")
        await asyncio.sleep(interval)


async def start(app: Any) -> None:
    if getattr(app.state, _TASK_ATTR, None) is None:
        setattr(app.state, _TASK_ATTR, asyncio.create_task(_loop(app), name="memory-outbox"))


async def stop(app: Any) -> None:
    task = getattr(app.state, _TASK_ATTR, None)
    if task is None:
        return
    task.cancel()
    try:
        await task
    except (asyncio.CancelledError, Exception):
        pass
    setattr(app.state, _TASK_ATTR, None)

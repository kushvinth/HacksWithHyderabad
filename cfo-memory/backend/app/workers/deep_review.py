"""Background worker for queued deep reviews (only started when settings.workers_enabled).

Reflect can run for minutes on CPU (600 s timeout, two calls for Level 3). It runs on a daemon thread,
not the loop's default executor, because asyncio.run() joins the default executor on exit: a Ctrl-C or
restart would otherwise hang until the in-flight reflect returned. On stop the in-flight review is put
back on the queue and the thread is abandoned (its late result, if any, is still written normally).
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Callable

from fastapi import FastAPI

from app.services.deep_review import pending_ids, release_review, run_review_by_id

log = logging.getLogger(__name__)
INTERVAL_S = 5.0
BATCH = 2


def _settle(fut: "asyncio.Future[Any]", ok: bool, value: Any) -> None:
    if fut.done():
        return
    if ok:
        fut.set_result(value)
    else:
        fut.set_exception(value)


async def run_in_daemon_thread(fn: Callable[..., Any], *args: Any) -> Any:
    """Like asyncio.to_thread, but on a daemon thread the event loop and interpreter never wait for."""
    loop = asyncio.get_running_loop()
    fut: asyncio.Future[Any] = loop.create_future()

    def target() -> None:
        try:
            result: Any = fn(*args)
            ok = True
        except BaseException as exc:  # noqa: BLE001 - re-raised on the loop side
            result, ok = exc, False
        try:
            loop.call_soon_threadsafe(_settle, fut, ok, result)
        except RuntimeError:  # loop already closed (shutdown): nobody is waiting
            pass

    threading.Thread(target=target, name="deep-review-reflect", daemon=True).start()
    return await fut


async def _loop(app: FastAPI) -> None:
    settings = app.state.settings
    timeout = float(getattr(settings, "hindsight_reflect_timeout_s", 600))
    sf = app.state.session_factory
    while True:
        try:
            ids = await run_in_daemon_thread(pending_ids, sf, BATCH)
            for rid in ids:
                app.state.deep_review_inflight = rid
                try:
                    await run_in_daemon_thread(run_review_by_id, sf, app.state.memory, rid, timeout)
                finally:
                    app.state.deep_review_inflight = None
        except asyncio.CancelledError:
            raise
        except Exception:  # keep the worker alive; the review row records its own failure
            log.exception("deep review worker iteration failed")
        await asyncio.sleep(INTERVAL_S)


def start(app: FastAPI) -> None:
    app.state.deep_review_inflight = None
    app.state.deep_review_task = asyncio.get_event_loop().create_task(_loop(app))


async def stop(app: FastAPI) -> None:
    task: Any = getattr(app.state, "deep_review_task", None)
    inflight = getattr(app.state, "deep_review_inflight", None)
    if task is not None:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
    if inflight is not None:
        try:
            release_review(app.state.session_factory, inflight)
        except Exception:
            log.exception("could not re-queue deep review %s on stop", inflight)
    app.state.deep_review_inflight = None

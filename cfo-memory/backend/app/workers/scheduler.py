"""Background scheduler (§10.5): runs due review jobs for every active org on an interval.

Jobs are leased (status 'leased' + lease_until) inside ``outcomes.run_due_reviews`` so two workers
never run the same review; an expired lease is picked up again. Started by app.main only when
settings.workers_enabled is true.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import select

from app.db.models import Org
from app.services.outcomes import run_due_reviews

log = logging.getLogger(__name__)

DEFAULT_INTERVAL_S = 30.0


def run_once(session_factory: Any, memory: Any = None) -> list[dict[str, Any]]:
    """One sweep over all active orgs; each org commits separately."""
    results: list[dict[str, Any]] = []
    with session_factory() as session:
        org_ids = list(session.scalars(select(Org.id).where(Org.status == "active")))
    for org_id in org_ids:
        with session_factory() as session:
            try:
                org = session.get(Org, org_id)
                if org is None:
                    continue
                done = run_due_reviews(session, org, memory)
                session.commit()
                results.extend(done)
            except Exception:  # keep the loop alive; the job row records the error
                session.rollback()
                log.exception("scheduler sweep failed for org %s", org_id)
                continue
            for name, sweep in _alert_sweeps():
                try:
                    raised = sweep(session, org) or []
                    session.commit()
                    results.extend({"kind": "alert", "sweep": name, "alert": a} for a in raised)
                except Exception:  # an alert sweep must not stop reviews or other orgs
                    session.rollback()
                    log.exception("%s sweep failed for org %s", name, org_id)
    return results


def _alert_sweeps() -> list[tuple[str, Any]]:
    """Idempotent proactive sweeps (§14.2): breach/drift/14-day dues, then §8.2/§8.4 statutory alerts."""
    sweeps: list[tuple[str, Any]] = []
    try:
        from app.services.alerts import run_sweeps

        sweeps.append(("alerts", run_sweeps))
    except ImportError:  # pragma: no cover
        pass
    try:
        from app.services.statutory import sweep_statutory

        sweeps.append(("statutory", sweep_statutory))
    except ImportError:  # pragma: no cover
        pass
    return sweeps


async def _loop(app: Any, interval: float) -> None:
    while True:
        try:
            await asyncio.to_thread(run_once, app.state.session_factory, getattr(app.state, "memory", None))
        except Exception:
            log.exception("scheduler loop error")
        await asyncio.sleep(interval)


async def start(app: Any) -> None:
    settings = getattr(app.state, "settings", None)
    interval = float(getattr(settings, "scheduler_interval_s", DEFAULT_INTERVAL_S) or DEFAULT_INTERVAL_S)
    app.state.scheduler_task = asyncio.create_task(_loop(app, interval))


async def stop(app: Any) -> None:
    task = getattr(app.state, "scheduler_task", None)
    if task is not None:
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
        app.state.scheduler_task = None

"""Connector catalogue and fixture connections (§16.3).

All 56 providers are `mode: fixture` in this build: connecting runs a deterministic fixture sync
(connecting -> syncing -> synced) that reports counts and posts a feed item labelled as a fixture.
Connections are stored on `org.profile['connections']` (no dedicated table in §6).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.api.errors import AppError
from app.db.models import Org
from app.services.common import add_feed, audit

CATALOGUE_PATH = Path(__file__).resolve().parents[1] / "data" / "connectors.json"
SYNC_STATES = ("connecting", "syncing", "synced")


@lru_cache(maxsize=1)
def catalogue() -> dict[str, Any]:
    """The connector catalogue (categories + providers)."""
    with CATALOGUE_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


def provider(provider_id: str) -> dict[str, Any]:
    for p in catalogue()["providers"]:
        if p["id"] == provider_id:
            return p
    raise AppError("not_found", f"Unknown connector {provider_id!r}", status=404)


def list_catalogue(category: str | None = None) -> dict[str, Any]:
    data = catalogue()
    providers = [p for p in data["providers"] if category is None or p["category"] == category]
    return {"categories": data["categories"], "items": providers, "next_cursor": None, "total": len(providers)}


def _connections(org: Org) -> dict[str, Any]:
    return dict((org.profile or {}).get("connections") or {})


def _save(org: Org, connections: dict[str, Any]) -> None:
    profile = dict(org.profile or {})
    profile["connections"] = connections
    org.profile = profile  # reassign so the JSON column is marked dirty


def list_connections(org: Org) -> list[dict[str, Any]]:
    conns = _connections(org)
    out = []
    for p in catalogue()["providers"]:
        c = conns.get(p["id"])
        out.append({
            "provider": p["id"], "name": p["name"], "category": p["category"], "mode": p["mode"],
            "status": c["status"] if c else "not_connected",
            "connected_at": c.get("connected_at") if c else None,
            "last_sync_at": c.get("last_sync_at") if c else None,
            "counts": c.get("counts", {}) if c else {},
        })
    return out


def get_connection(org: Org, provider_id: str) -> dict[str, Any]:
    p = provider(provider_id)
    return next(c for c in list_connections(org) if c["provider"] == p["id"])


def connect(session: Session, org: Org, actor_id: str, provider_id: str) -> dict[str, Any]:
    """Run the fixture sync for a provider. Idempotent: reconnecting re-syncs with the same counts."""
    p = provider(provider_id)
    now = datetime.now(timezone.utc).isoformat()
    conns = _connections(org)
    counts = dict(p.get("fixture_counts") or {})
    conns[p["id"]] = {
        "status": "synced", "mode": p["mode"], "connected_at": conns.get(p["id"], {}).get("connected_at") or now,
        "last_sync_at": now, "counts": counts, "history": list(SYNC_STATES),
    }
    _save(org, conns)
    session.flush()
    summary = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in counts.items()) or "no records"
    add_feed(session, org.id, "connectors", f"{p['name']} synced (fixture)",
             f"Fixture sync from {p['name']}: {summary}. No live data was read.", "connection", p["id"])
    audit(session, org.id, actor_id, "connection.connect", "connection", p["id"],
          f"Connected {p['name']} (fixture)", {"counts": counts, "mode": p["mode"]})
    return {**get_connection(org, p["id"]), "states": list(SYNC_STATES), "fixture": True}


def disconnect(session: Session, org: Org, actor_id: str, provider_id: str) -> dict[str, Any]:
    p = provider(provider_id)
    conns = _connections(org)
    if p["id"] not in conns or conns[p["id"]].get("status") == "disconnected":
        raise AppError("not_connected", f"{p['name']} is not connected", status=409)
    conns[p["id"]] = {**conns[p["id"]], "status": "disconnected",
                      "disconnected_at": datetime.now(timezone.utc).isoformat()}
    _save(org, conns)
    session.flush()
    audit(session, org.id, actor_id, "connection.disconnect", "connection", p["id"], f"Disconnected {p['name']}")
    return get_connection(org, p["id"])

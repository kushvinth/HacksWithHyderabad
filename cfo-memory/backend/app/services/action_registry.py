"""Registry of side effects that run when an approval (`actions` row) is approved (§12.3).

The generic decide endpoint (collections lane) looks up ``ACTION_HANDLERS[action.kind]`` after it
moves an action to ``approved`` and calls it in the same transaction:

    handler(session, org, action, member, memory) -> dict | None

Handlers must be idempotent (check ``action.status`` / their own records) and must never move money
or send anything externally. Feature services register their kinds with ``register(kind)``.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from app.db.models import Action, Member, Org

ActionHandler = Callable[[Session, Org, Action, Optional[Member], Any], Optional[dict]]

ACTION_HANDLERS: dict[str, ActionHandler] = {}

# Service modules that register handlers on import (commit_decision, belief_correction, dpdp_erasure).
HANDLER_MODULES: tuple[str, ...] = (
    "app.services.decisions",
    "app.services.memory_service",
    "app.services.privacy",
)


def register(kind: str) -> Callable[[ActionHandler], ActionHandler]:
    """Decorator: register a handler for an action kind (last registration wins)."""

    def _wrap(fn: ActionHandler) -> ActionHandler:
        ACTION_HANDLERS[kind] = fn
        return fn

    return _wrap


def load_handlers() -> dict[str, ActionHandler]:
    """Import the service modules that register handlers, then return the registry."""
    import importlib

    for module in HANDLER_MODULES:
        try:
            importlib.import_module(module)
        except Exception:  # pragma: no cover - a broken lane must not break approvals for others
            continue
    return ACTION_HANDLERS


def dispatch(session: Session, org: Org, action: Action, member: Optional[Member], memory: Any) -> Optional[dict]:
    """Run the registered handler for action.kind (None when no handler is registered)."""
    handler = load_handlers().get(action.kind)
    if handler is None:
        return None
    return handler(session, org, action, member, memory)


__all__ = ["ACTION_HANDLERS", "ActionHandler", "register", "load_handlers", "dispatch"]

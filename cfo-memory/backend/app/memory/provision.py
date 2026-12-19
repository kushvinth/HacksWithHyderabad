"""Per-org bank provisioning (§11.1): ensure banks, dry-run import the template, then import."""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.memory.port import MemoryPort, MemoryUnavailable, knowledge_bank_id, memory_bank_id

TEMPLATE_PATH = Path(__file__).with_name("bank_template.json")


@lru_cache(maxsize=1)
def _raw_template() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def load_template() -> dict[str, Any]:
    """The bank template with the '{org_id}' placeholder still in place."""
    return json.loads(_raw_template())


def render_template(org_id: str) -> dict[str, Any]:
    """Template for one org: knowledge_banks -> ['kb:{org_id}']."""
    manifest = copy.deepcopy(load_template())
    bank = manifest.setdefault("bank", {})
    bank["knowledge_banks"] = [knowledge_bank_id(org_id)]
    return manifest


def provision_org(org: Any, memory: MemoryPort) -> dict[str, Any]:
    """Idempotently provision msme:{org} + kb:{org}; set org bank ids. Raises MemoryUnavailable.

    With the HTTP adapter the template is imported after a successful dry run; FakeMemory only
    creates the banks (it has no template support) and the result says so.
    """
    mb, kb = memory.ensure_banks(org.id, org.name)
    org.memory_bank_id = mb
    org.knowledge_bank_id = kb
    manifest = render_template(org.id)
    importer = getattr(memory, "import_template", None)
    if importer is None:
        return {"memory_bank_id": mb, "knowledge_bank_id": kb, "template": "skipped", "dry_run": None, "import": None}
    dry = importer(mb, manifest, dry_run=True)
    if not isinstance(dry, dict) or dry.get("dry_run") is False:
        raise MemoryUnavailable("bank template dry run did not validate")
    result = importer(mb, manifest, dry_run=False)
    return {"memory_bank_id": mb, "knowledge_bank_id": kb, "template": "imported", "dry_run": dry, "import": result}


__all__ = ["TEMPLATE_PATH", "load_template", "render_template", "provision_org", "memory_bank_id", "knowledge_bank_id"]

"""Bank template validation against the Hindsight 1.3.3 template schema field list (§11.2)."""

from __future__ import annotations

import json
import os
import unittest

import helpers  # noqa: F401  (sys.path)

from app.memory.fake import FakeMemory
from app.memory.provision import TEMPLATE_PATH, load_template, provision_org, render_template

# Field lists copied from GET /v1/bank-template-schema on Hindsight 1.3.3 (19 Dec).
TOP_KEYS = {"version", "bank", "mental_models", "directives"}
BANK_KEYS = {
    "reflect_mission", "retain_mission", "retain_extraction_mode", "retain_chunking", "retain_custom_instructions",
    "retain_chunk_size", "retain_structured_chunk_size", "enable_observations", "observations_mission",
    "enable_text_search", "enable_temporal_retrieval", "enable_graph_retrieval", "enable_reranking",
    "reflect_use_decision_model", "mental_model_refresh_use_decision_model", "mental_model_delta_use_decision_model",
    "disposition_skepticism", "disposition_literalism", "disposition_empathy", "entity_labels",
    "entities_allow_free_form", "retain_default_strategy", "retain_strategies", "retain_chunk_batch_size",
    "retain_max_attachments_per_chunk", "mcp_enabled_tools", "mcp_server_instructions", "knowledge_banks",
    "reflect_kb_search_media_types", "reflect_kb_search_apply_tags", "consolidation_llm_batch_size",
    "consolidation_source_facts_max_tokens", "consolidation_source_facts_max_tokens_per_observation",
    "max_observations_per_scope", "observation_scope_limits", "default_observation_scopes",
    "consolidation_strategies", "reflect_source_facts_max_tokens", "page_default_trigger",
    "knowledge_page_default_trigger", "reflect_default_options", "mental_model_min_refresh_interval_seconds",
    "llm_gemini_safety_settings", "recall_budget_function", "recall_budget_fixed_low", "recall_budget_fixed_mid",
    "recall_budget_fixed_high", "recall_budget_adaptive_low", "recall_budget_adaptive_mid",
    "recall_budget_adaptive_high", "recall_budget_min", "recall_budget_max", "audit_log_enabled",
    "session_document", "session_thoughts", "session_drop_saved_turns", "session_index_tool_output",
    "store_document_text", "default_timezone", "enable_auto_consolidation", "consolidation_use_decision_model",
    "consolidation_max_memories_per_round", "consolidation_llm_parallelism", "recall_include_chunks",
    "recall_prefer_observations", "recall_decision_model_prune", "recall_decision_model_dedup",
    "recall_max_tokens", "recall_chunks_max_tokens", "memory_defense",
}
DIRECTIVE_KEYS = {"name", "content", "priority", "is_active", "tags"}
MENTAL_MODEL_KEYS = {"id", "name", "source_query", "tags", "max_tokens", "trigger"}
TRIGGER_KEYS = {
    "budget", "mode", "refresh_after_consolidation", "refresh_cron", "full_refresh_cron",
    "min_refresh_interval_seconds", "fact_types", "exclude_mental_models", "exclude_mental_model_ids",
    "tags_match", "tag_groups", "include_chunks", "recall_max_tokens", "recall_chunks_max_tokens",
    "reflect_search_observations_max_tokens", "reflect_search_observations_include_entities",
    "response_schema", "keep_trace",
}
LABEL_GROUP_KEYS = {"key", "description", "type", "optional", "tag", "values", "fields"}
LABEL_VALUE_KEYS = {"value", "description"}
STRATEGY_KEYS = {
    "scopes", "observations_mission", "max_observations_per_scope", "consolidation_source_facts_max_tokens",
    "consolidation_source_facts_max_tokens_per_observation",
}
SCOPE_KEYS = {"tags", "tags_match"}


def _all_keys(obj: object) -> set[str]:
    found: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            found.add(k)
            found |= _all_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            found |= _all_keys(v)
    return found


class TemplateSchemaTest(unittest.TestCase):
    def setUp(self) -> None:
        self.t = load_template()

    def test_no_unknown_keys(self) -> None:
        t = self.t
        self.assertLessEqual(set(t), TOP_KEYS)
        self.assertLessEqual(set(t["bank"]), BANK_KEYS, set(t["bank"]) - BANK_KEYS)
        for d in t["directives"]:
            self.assertLessEqual(set(d), DIRECTIVE_KEYS)
        for mm in t["mental_models"]:
            self.assertLessEqual(set(mm), MENTAL_MODEL_KEYS)
            self.assertLessEqual(set(mm["trigger"]), TRIGGER_KEYS)
        for g in t["bank"]["entity_labels"]:
            self.assertLessEqual(set(g), LABEL_GROUP_KEYS)
            for v in g["values"]:
                self.assertLessEqual(set(v), LABEL_VALUE_KEYS)
        for s in t["bank"]["consolidation_strategies"]:
            self.assertLessEqual(set(s), STRATEGY_KEYS)
            for sc in s["scopes"]:
                self.assertLessEqual(set(sc), SCOPE_KEYS)

    def test_corrected_pdf_keys(self) -> None:
        keys = _all_keys(self.t)
        self.assertNotIn("timezone", keys)
        self.assertNotIn("min_refresh_interval_seconds", keys)
        bank = self.t["bank"]
        self.assertEqual(bank["default_timezone"], "Asia/Kolkata")
        self.assertEqual(bank["mental_model_min_refresh_interval_seconds"], 86400)
        self.assertEqual(bank["knowledge_banks"], ["kb:{org_id}"])

    def test_content_matches_spec(self) -> None:
        bank = self.t["bank"]
        for k in ("retain_mission", "observations_mission", "reflect_mission"):
            self.assertTrue(bank[k])
        self.assertEqual((bank["disposition_skepticism"], bank["disposition_literalism"], bank["disposition_empathy"]), (4, 5, 3))
        self.assertTrue(bank["enable_observations"] and bank["enable_graph_retrieval"] and bank["mental_model_delta_use_decision_model"])
        (label,) = bank["entity_labels"]
        self.assertEqual(label["key"], "record_kind")
        self.assertTrue(label["tag"])
        self.assertEqual(
            {v["value"] for v in label["values"]},
            {"decision_thesis", "outcome_postmortem", "counterparty_behavior", "statutory_risk", "founder_constraint"},
        )
        scopes = sorted(s["scopes"][0]["tags"][0] for s in bank["consolidation_strategies"])
        self.assertEqual(scopes, ["role:ca", "role:founder"])
        self.assertEqual(bank["memory_defense"]["rules"][0]["action"], "redact")
        self.assertEqual(
            {m["id"] for m in self.t["mental_models"]},
            {"mm-counterparty-reliability", "mm-decision-track-record", "mm-liquidity-guardrails"},
        )
        for m in self.t["mental_models"]:
            self.assertEqual(m["trigger"]["mode"], "delta")
            self.assertEqual(m["trigger"]["tags_match"], "any")
        self.assertEqual(sorted(d["priority"] for d in self.t["directives"]), [80, 85, 90, 95, 100])

    def test_render_replaces_placeholder(self) -> None:
        r = render_template("org_abc")
        self.assertEqual(r["bank"]["knowledge_banks"], ["kb:org_abc"])
        self.assertNotIn("{org_id}", json.dumps(r))
        self.assertIn("{org_id}", TEMPLATE_PATH.read_text())

    def test_provision_with_fake_and_importer(self) -> None:
        class Org:  # minimal stand-in
            id = "org_p1"
            name = "Apex"
            memory_bank_id = None
            knowledge_bank_id = None

        fake = FakeMemory()
        org = Org()
        out = provision_org(org, fake)
        self.assertEqual((org.memory_bank_id, org.knowledge_bank_id), ("msme:org_p1", "kb:org_p1"))
        self.assertEqual(out["template"], "skipped")

        calls: list[tuple[str, bool]] = []

        class Importing(FakeMemory):
            def import_template(self, bank_id, manifest, dry_run=False):  # noqa: ANN001
                calls.append((bank_id, dry_run))
                assert manifest["bank"]["knowledge_banks"] == ["kb:org_p1"]
                return {"dry_run": dry_run, "config_applied": True}

        out = provision_org(Org(), Importing())
        self.assertEqual(calls, [("msme:org_p1", True), ("msme:org_p1", False)])
        self.assertEqual(out["template"], "imported")


@unittest.skipUnless(os.environ.get("RUN_HINDSIGHT_TESTS") == "1", "set RUN_HINDSIGHT_TESTS=1 to hit a live Hindsight")
class LiveHindsightTemplateTest(unittest.TestCase):
    def test_dry_run_import_on_throwaway_bank(self) -> None:
        from app.memory.adapter import HindsightHttpMemory

        base = os.environ.get("HINDSIGHT_BASE_URL", "http://localhost:8888")
        mem = HindsightHttpMemory(base_url=base, read_timeout=5, write_timeout=60)
        bank = "msme:lane_test_throwaway"
        try:
            res = mem.import_template(bank, render_template("lane_test_throwaway"), dry_run=True)
            self.assertTrue(res.get("dry_run"))
            self.assertTrue(res.get("config_applied"))
            self.assertEqual(len(res.get("directives_created", []) + res.get("directives_updated", [])), 5)
        finally:
            mem.delete_bank(bank)
            mem.close()


if __name__ == "__main__":
    unittest.main()

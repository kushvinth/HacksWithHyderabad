"""HindsightHttpMemory request shapes via httpx.MockTransport (§11)."""

from __future__ import annotations

import json
import unittest

import httpx

import helpers  # noqa: F401

from app.memory.adapter import CircuitBreaker, HindsightHttpMemory
from app.memory.port import MemoryUnavailable, RetainItem


class Recorder:
    def __init__(self, responses: dict[tuple[str, str], tuple[int, object]] | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self.responses = responses or {}
        self.default: tuple[int, object] = (200, {})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = (request.method, request.url.raw_path.decode().split("?")[0])
        status, body = self.responses.get(key, self.default)
        return httpx.Response(status, json=body)

    def body(self, i: int = -1) -> dict:
        return json.loads(self.requests[i].content or b"{}")

    def path(self, i: int = -1) -> str:
        return self.requests[i].url.raw_path.decode()


def make(rec: Recorder, **kw) -> HindsightHttpMemory:  # noqa: ANN003
    return HindsightHttpMemory(base_url="http://hs.test", api_key="k", transport=httpx.MockTransport(rec), **kw)


class AdapterShapeTest(unittest.TestCase):
    def test_retain_payload_and_encoding(self) -> None:
        rec = Recorder({("POST", "/v1/default/banks/msme%3Aorg_1/memories"): (200, {"operation_id": "op-9", "success": True})})
        mem = make(rec)
        item = RetainItem(
            content="Metro Auto pays 70 days late", document_id="cp-metro-auto-2027-02",
            timestamp="2027-02-05T12:00:00", context="agent", tags=("role:founder", "record_kind:counterparty_behavior"),
            metadata={"profile_version": 3, "x": None}, update_mode="append",
        )
        res = mem.retain("msme:org_1", [item])
        self.assertEqual(res.operation_id, "op-9")
        self.assertEqual(rec.requests[-1].method, "POST")
        self.assertEqual(rec.path(), "/v1/default/banks/msme%3Aorg_1/memories")
        body = rec.body()
        self.assertTrue(body["async"])
        (it,) = body["items"]
        self.assertEqual(it["update_mode"], "append")
        self.assertEqual(it["metadata"], {"profile_version": "3", "x": ""})
        self.assertEqual(it["tags"], ["role:founder", "record_kind:counterparty_behavior"])
        for k in ("content", "timestamp", "context", "document_id"):
            self.assertIn(k, it)
        self.assertEqual(rec.requests[-1].headers["authorization"], "Bearer k")

    def test_recall_body_and_parse(self) -> None:
        rec = Recorder({("POST", "/v1/default/banks/msme%3Ao/memories/recall"): (200, {"results": [
            {"id": "m1", "text": "pays late", "type": "observation", "tags": ["cp:metro"], "occurred_start": "2026-06-19",
             "document_id": "cp-metro-2026-06", "metadata": {"a": "b"}}]})})
        hits = make(rec).recall("msme:o", "metro", tags=["cp:metro", "role:ca"], tags_match="all_strict", types=["observation"])
        self.assertEqual(rec.body(), {"query": "metro", "max_tokens": 2048, "types": ["observation"],
                                      "tags": ["cp:metro", "role:ca"], "tags_match": "all_strict"})
        self.assertEqual(hits[0].id, "m1")
        self.assertEqual(hits[0].type, "observation")
        self.assertEqual(hits[0].tags, ("cp:metro",))

    def test_reflect_body(self) -> None:
        rec = Recorder({("POST", "/v1/default/banks/msme%3Ao/reflect"): (200, {
            "text": "answer", "based_on": {"memories": [{"id": "m1"}], "mental_models": [{"id": "mm-x", "is_stale": True}]},
            "structured_output": {"failure_modes": []}})})
        r = make(rec).reflect("msme:o", "assume this failed", response_schema={"type": "object"})
        self.assertEqual(rec.body(), {"query": "assume this failed", "include": {"facts": {}}, "response_schema": {"type": "object"}})
        self.assertEqual(r.based_on_ids, ("m1", "mm-x"))
        self.assertTrue(r.is_stale)
        self.assertEqual(r.structured, {"failure_modes": []})

    def test_curate_history_mm_ops(self) -> None:
        rec = Recorder({
            ("GET", "/v1/default/banks/msme%3Ao/memories/m%2F1/history"): (200, [{"event": "edit"}]),
            ("GET", "/v1/default/banks/msme%3Ao/mental-models/mm-a"): (200, {"id": "mm-a", "name": "A", "content": "c", "is_stale": True}),
            ("GET", "/v1/default/banks/msme%3Ao/operations/op1"): (200, {"operation_id": "op1", "status": "processing"}),
            ("GET", "/v1/default/banks/msme%3Ao/operations/op2"): (200, {"operation_id": "op2", "status": "completed"}),
            ("GET", "/v1/default/banks/msme%3Ao/operations/op3"): (404, {"detail": "nf"}),
        })
        mem = make(rec)
        mem.curate("msme:o", "m1", state="invalidated", reason="wrong")
        self.assertEqual(rec.requests[-1].method, "PATCH")
        self.assertEqual(rec.path(), "/v1/default/banks/msme%3Ao/memories/m1")
        self.assertEqual(rec.body(), {"state": "invalidated", "reason": "wrong"})
        mem.curate("msme:o", "m1", text="new text")
        self.assertEqual(rec.body(), {"text": "new text"})
        self.assertEqual(mem.memory_history("msme:o", "m/1"), [{"event": "edit"}])
        mm = mem.get_mental_model("msme:o", "mm-a")
        self.assertTrue(mm.is_stale)
        self.assertEqual(mem.operation_status("msme:o", "op1"), "pending")
        self.assertEqual(mem.operation_status("msme:o", "op2"), "completed")
        self.assertEqual(mem.operation_status("msme:o", "op3"), "failed")

    def test_provisioning_and_kb(self) -> None:
        rec = Recorder({
            ("GET", "/v1/default/knowledge-banks/kb%3Ao"): (404, {"detail": "nf"}),
            ("POST", "/v1/default/knowledge-banks/kb%3Ao/ingest"): (200, {"document_ids": ["udyam-1"], "operation_ids": ["k1"]}),
            ("POST", "/v1/default/knowledge-banks/kb%3Ao/search"): (200, {"results": [
                {"document_id": "udyam-1", "filename": "udyam.txt", "text": "Micro enterprise", "index": 0}]}),
        })
        mem = make(rec)
        self.assertEqual(mem.ensure_banks("o", "Apex"), ("msme:o", "kb:o"))
        methods = [(r.method, r.url.raw_path.decode()) for r in rec.requests]
        self.assertIn(("PUT", "/v1/default/banks/msme%3Ao"), methods)
        self.assertIn(("POST", "/v1/default/knowledge-banks"), methods)
        self.assertEqual(json.loads(rec.requests[-1].content), {"bank_id": "kb:o"})
        mem.import_template("msme:o", {"version": "1"}, dry_run=True)
        self.assertEqual(rec.path(), "/v1/default/banks/msme%3Ao/import?dry_run=true")
        mem.import_template("msme:o", {"version": "1"})
        self.assertEqual(rec.path(), "/v1/default/banks/msme%3Ao/import")
        self.assertEqual(mem.kb_ingest("kb:o", "udyam-1", "udyam.txt", b"Micro enterprise", ["kind:udyam"]), "udyam-1")
        self.assertEqual(rec.body()["items"][0], {"document_id": "udyam-1", "text": "Micro enterprise",
                                                  "filename": "udyam.txt", "tags": ["kind:udyam"]})
        hits = mem.kb_search("kb:o", "micro")
        self.assertEqual(hits[0].document_id, "udyam-1")
        mem.delete_bank("msme:o")
        self.assertEqual((rec.requests[-1].method, rec.path()), ("DELETE", "/v1/default/banks/msme%3Ao"))
        mem.delete_bank("kb:o")
        self.assertEqual((rec.requests[-1].method, rec.path()), ("DELETE", "/v1/default/knowledge-banks/kb%3Ao"))

    def test_errors_and_circuit_breaker(self) -> None:
        now = [100.0]
        rec = Recorder()
        rec.default = (503, {"detail": "down"})
        mem = make(rec, breaker=CircuitBreaker(threshold=3, cooldown=30, clock=lambda: now[0]))
        for _ in range(3):
            with self.assertRaises(MemoryUnavailable):
                mem.recall("msme:o", "q")
        self.assertEqual(len(rec.requests), 3)
        with self.assertRaises(MemoryUnavailable):
            mem.recall("msme:o", "q")
        self.assertEqual(len(rec.requests), 3, "breaker open: no request sent")
        self.assertFalse(mem.health())
        now[0] += 31
        rec.default = (200, {"results": []})
        self.assertEqual(mem.recall("msme:o", "q"), [])
        self.assertEqual(len(rec.requests), 4)

    def test_timeout_raises_unavailable(self) -> None:
        def boom(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=request)

        mem = HindsightHttpMemory(base_url="http://hs.test", transport=httpx.MockTransport(boom))
        with self.assertRaises(MemoryUnavailable):
            mem.recall("msme:o", "q")

    def test_from_settings(self) -> None:
        cfg = helpers.make_test_settings(hindsight_base_url="http://x:1", hindsight_read_timeout_s=2)
        mem = HindsightHttpMemory.from_settings(cfg)
        self.assertEqual(mem.base_url, "http://x:1")
        self.assertEqual(mem.read_timeout, 2.0)


if __name__ == "__main__":
    unittest.main()

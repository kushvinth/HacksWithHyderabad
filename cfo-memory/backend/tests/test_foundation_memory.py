from __future__ import annotations

import unittest

import helpers  # noqa: F401  (sys.path setup)

from app.memory.fake import FakeMemory
from app.memory.port import MemoryPort, MemoryUnavailable, MentalModel, RetainItem


def _item(doc: str, text: str, tags: tuple[str, ...] = (), mode: str = "replace") -> RetainItem:
    return RetainItem(content=text, document_id=doc, timestamp="2026-06-19T12:00:00", context="test",
                      tags=tags, metadata={}, update_mode=mode)  # type: ignore[arg-type]


class FakeMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mem = FakeMemory()
        self.bank, self.kb = self.mem.ensure_banks("org_a", "Apex")
        self.mem.retain(self.bank, [
            _item("d-founder", "Metro Auto paid late on Day 78", ("role:founder", "cp:metro-auto")),
            _item("d-ca", "Metro Auto GST filing missing", ("role:ca", "cp:metro-auto")),
            _item("d-both", "Metro Auto both roles", ("role:founder", "role:ca")),
            _item("d-untagged", "Metro Auto untagged note"),
        ])

    def _docs(self, **kw) -> set[str]:
        return {h.document_id for h in self.mem.recall(self.bank, "Metro Auto", **kw)}

    def test_protocol_and_bank_ids(self) -> None:
        self.assertIsInstance(self.mem, MemoryPort)
        self.assertEqual((self.bank, self.kb), ("msme:org_a", "kb:org_a"))

    def test_tags_match_semantics(self) -> None:
        self.assertEqual(self._docs(), {"d-founder", "d-ca", "d-both", "d-untagged"})
        self.assertEqual(self._docs(tags=["role:founder"], tags_match="any"), {"d-founder", "d-both", "d-untagged"})
        self.assertEqual(self._docs(tags=["role:founder"], tags_match="any_strict"), {"d-founder", "d-both"})
        self.assertEqual(self._docs(tags=["role:founder", "role:ca"], tags_match="all"), {"d-both", "d-untagged"})
        self.assertEqual(self._docs(tags=["role:founder", "role:ca"], tags_match="all_strict"), {"d-both"})
        self.assertEqual(self._docs(tags=["role:founder", "role:ca"], tags_match="any_strict"),
                         {"d-founder", "d-ca", "d-both"})

    def test_bank_isolation(self) -> None:
        bank_b, kb_b = self.mem.ensure_banks("org_b", "Other")
        self.mem.kb_ingest(self.kb, "udyam-murugan", "udyam.txt", "HDFC Bank Small Enterprise".encode(), [])
        self.assertEqual(self.mem.recall(bank_b, "Metro Auto"), [])
        self.assertEqual(self.mem.kb_search(kb_b, "HDFC Bank"), [])
        self.assertEqual(len(self.mem.kb_search(self.kb, "HDFC Bank")), 1)
        self.mem.delete_bank(self.bank)
        self.assertEqual(self.mem.recall(self.bank, "Metro Auto"), [])

    def test_append_mode_and_operations(self) -> None:
        res = self.mem.retain(self.bank, [_item("d-founder", "Outcome: broken_late", mode="append")])
        self.assertEqual(self.mem.operation_status(self.bank, res.operation_id), "completed")
        hits = [h for h in self.mem.recall(self.bank, "broken_late") if h.document_id == "d-founder"]
        self.assertEqual(len(hits), 1)
        self.assertIn("Day 78", hits[0].text)
        self.assertIn("broken_late", hits[0].text)
        self.mem.retain(self.bank, [_item("d-founder", "replaced")])
        hit = [h for h in self.mem.recall(self.bank, "replaced")][0]
        self.assertEqual(hit.text, "replaced")

    def test_reflect_curate_history_mental_model(self) -> None:
        ref = self.mem.reflect(self.bank, "Metro Auto late")
        self.assertTrue(ref.based_on_ids)
        self.assertIn(ref.based_on_ids[0], ref.text)
        hit = self.mem.recall(self.bank, "Day 78")[0]
        self.mem.curate(self.bank, hit.id, text="Metro Auto paid on Day 60", reason="CA correction")
        self.assertEqual(self.mem.memory_history(self.bank, hit.id)[-1]["event"], "curate")
        self.mem.curate(self.bank, hit.id, state="invalidated")
        self.assertNotIn(hit.id, [h.id for h in self.mem.recall(self.bank, "Metro Auto")])
        self.assertIsNone(self.mem.get_mental_model(self.bank, "mm-1"))
        self.mem.set_mental_model(self.bank, MentalModel("mm-1", "Customers", "Metro pays late"))
        self.assertEqual(self.mem.get_mental_model(self.bank, "mm-1").content, "Metro pays late")

    def test_unavailable_and_call_log(self) -> None:
        self.assertTrue(self.mem.health())
        self.mem.unavailable = True
        self.assertFalse(self.mem.health())
        with self.assertRaises(MemoryUnavailable):
            self.mem.recall(self.bank, "Metro")
        self.assertTrue(self.mem.calls_of("retain"))


if __name__ == "__main__":
    unittest.main()

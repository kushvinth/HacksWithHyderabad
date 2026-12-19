"""Outbox worker: send, confirm, retry/backoff, dead-letter, reprocess, tag validation (§11.5)."""

from __future__ import annotations

import asyncio
import unittest
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from helpers import make_org, make_test_app

from app.db.models import FeedItem, MemoryOutbox
from app.memory import templates as T
from app.memory.fake import FakeMemory
from app.memory.outbox import MAX_ATTEMPTS, backoff_seconds, drain, process_once
from app.memory.port import MemoryUnavailable
from app.services.common import enqueue_memory


class OutboxTest(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.fake = make_test_app()
        with self.sf() as s:
            fx = make_org(s)
            self.org_id = fx.org.id

    def _enqueue(self, doc: T.MemoryDoc) -> str:
        with self.sf() as s:
            from app.db.models import Org

            org = s.get(Org, self.org_id)
            row = T.enqueue_doc(s, org, doc)
            s.commit()
            return row.id

    def _row(self, row_id: str) -> MemoryOutbox:
        with self.sf() as s:
            row = s.get(MemoryOutbox, row_id)
            s.expunge(row)
            return row

    def _behaviour(self, on: date = date(2027, 2, 5)) -> T.MemoryDoc:
        return T.counterparty_behavior(
            cp_tag="metro-auto", cp_name="Metro Auto", on=on, statement="Pays 70 days late without signed GRN",
            condition_document="grn_signed", delay_with_document=25, delay_without_document=70,
            sample_invoice_ids=["inv_1", "inv_2"], profile_version=2,
        )

    def test_send_and_confirm(self) -> None:
        rid = self._enqueue(self._behaviour())
        stats = process_once(self.sf, self.fake)
        self.assertEqual(stats.leased, 1)
        row = self._row(rid)
        self.assertEqual(row.status, "confirmed")
        self.assertTrue(row.operation_id.startswith("op-"))
        (call,) = self.fake.calls_of("retain")
        self.assertEqual(call["bank_id"], f"msme:{self.org_id}")
        (item,) = call["items"]
        self.assertEqual(item.document_id, "cp-metro-auto-2027-02")
        self.assertEqual(item.update_mode, "append")
        self.assertEqual(item.timestamp, "2027-02-05T12:00:00")
        self.assertIn("role:founder", item.tags)
        self.assertIn("record_kind:counterparty_behavior", item.tags)
        self.assertIn("cp:metro-auto", item.tags)
        self.assertTrue(all(isinstance(v, str) for v in item.metadata.values()))
        self.assertEqual(self.fake.calls_of("operation_status")[0]["operation_id"], row.operation_id)
        hits = self.fake.recall(f"msme:{self.org_id}", "Metro Auto GRN", tags=["cp:metro-auto"], tags_match="any_strict")
        self.assertEqual(len(hits), 1)

    def test_pending_then_completed(self) -> None:
        rid = self._enqueue(self._behaviour())

        class Slow(FakeMemory):
            def operation_status(self, bank_id, operation_id):  # noqa: ANN001
                return "pending"

        slow = Slow()
        process_once(self.sf, slow)
        self.assertEqual(self._row(rid).status, "sent")
        with self.sf() as s:
            from app.services.common import memory_status
            from app.db.models import Org

            self.assertEqual(memory_status(s, s.get(Org, self.org_id)), "syncing")
        slow.operation_status = lambda b, o: "completed"  # type: ignore[method-assign]
        process_once(self.sf, slow)
        self.assertEqual(self._row(rid).status, "confirmed")

    def test_retry_backoff_and_dead(self) -> None:
        self.assertEqual([backoff_seconds(n) for n in (1, 2, 3, 8, 20)], [5, 10, 20, 600, 600])
        rid = self._enqueue(self._behaviour())
        self.fake.unavailable = True
        t0 = datetime(2027, 2, 5, 6, 0, tzinfo=timezone.utc)
        process_once(self.sf, self.fake, now=t0)
        row = self._row(rid)
        self.assertEqual((row.status, row.attempts), ("retry_wait", 1))
        self.assertIn("MemoryUnavailable", row.last_error)
        # Not due yet: nothing leased
        self.assertEqual(process_once(self.sf, self.fake, now=t0 + timedelta(seconds=2)).leased, 0)
        now = t0
        for _ in range(MAX_ATTEMPTS - 1):
            now = now + timedelta(seconds=601)
            process_once(self.sf, self.fake, now=now)
        row = self._row(rid)
        self.assertEqual((row.status, row.attempts), ("dead", MAX_ATTEMPTS))
        with self.sf() as s:
            feed = s.scalars(select(FeedItem).where(FeedItem.ref_id == rid)).all()
            self.assertEqual(len(feed), 1)

    def test_zero_facts_enqueues_one_reprocess(self) -> None:
        rid = self._enqueue(self._behaviour())

        class ZeroFacts(FakeMemory):
            def operation_detail(self, bank_id, operation_id):  # noqa: ANN001
                return {"status": "completed", "result_metadata": {"memory_unit_count": 0}}

        mem = ZeroFacts()
        drain(self.sf, mem)
        self.assertEqual(self._row(rid).memory_unit_count, 0)
        with self.sf() as s:
            rows = s.scalars(select(MemoryOutbox).where(MemoryOutbox.op == "reprocess")).all()
            self.assertEqual(len(rows), 1, "exactly one reprocess even though it also extracted zero facts")
            self.assertIn("RECORD TYPE: counterparty_behavior", rows[0].content)
            self.assertEqual(rows[0].status, "confirmed")

    def test_curate_and_kb_ingest_rows(self) -> None:
        self.fake.retain(f"msme:{self.org_id}", [__import__("app.memory.port", fromlist=["RetainItem"]).RetainItem(
            content="wrong belief", document_id="d1", timestamp="2027-01-01", tags=("role:founder",))])
        mid = self.fake.recall(f"msme:{self.org_id}", "wrong belief")[0].id
        with self.sf() as s:
            from app.db.models import Org

            org = s.get(Org, self.org_id)
            enqueue_memory(s, org, "curate", "correction-x", "", None, date(2027, 2, 5), [],
                           {"memory_id": mid, "state": "invalidated", "reason": "wrong"})
            enqueue_memory(s, org, "kb_ingest", "udyam-1", "Udyam micro enterprise", None, None, [],
                           {"filename": "udyam.txt"})
            s.commit()
        drain(self.sf, self.fake)
        self.assertEqual(self.fake.calls_of("curate")[0]["state"], "invalidated")
        self.assertEqual(self.fake.recall(f"msme:{self.org_id}", "wrong belief"), [])
        self.assertEqual(self.fake.kb_search(f"kb:{self.org_id}", "udyam")[0].document_id, "udyam-1")

    def test_tag_validation(self) -> None:
        with self.sf() as s:
            from app.db.models import Org

            org = s.get(Org, self.org_id)
            with self.assertRaises(ValueError):
                enqueue_memory(s, org, "retain", "d", "x", None, None, ["record_kind:decision_thesis"])
            with self.assertRaises(ValueError):
                enqueue_memory(s, org, "retain", "d", "x", None, None, ["role:founder"])
        with self.assertRaises(ValueError):
            T.build_tags(["not_a_kind"], ["founder"])
        with self.assertRaises(ValueError):
            T.build_tags(["decision_thesis"], ["viewer"])

    def test_template_builders(self) -> None:
        d = T.decision_thesis(decision_id="decision-2027-02-metro-order", title="Metro order", category="credit_order",
                              committed_on=date(2027, 2, 5), founder_name="Rajesh", thesis="Anchor customer",
                              chosen_option="advance", assumptions=[{"key": "metro_delay", "value": 70, "unit": "days"}],
                              cp_tag="metro-auto")
        self.assertEqual(d.document_id, "decision-2027-02-metro-order")
        self.assertTrue(d.context.startswith("Founder Rajesh speaking"))
        o = T.outcome_postmortem(decision_id=d.document_id, title="Metro order", review_kind="d90", reviewed_on=date(2027, 5, 6),
                                 summary="Paid on Day 78", verdicts={"metro_delay": "held"})
        self.assertEqual((o.op, o.document_id), ("retain_append", d.document_id))
        self.assertIn("90-day outcome attribution", o.context)
        g = T.gst_default(cp_tag="steel-co", cp_name="Steel Co", on=date(2027, 2, 5), blocked_itc="180000", reason="GSTR-1 not filed")
        self.assertEqual(g.document_id, "gst-2027-02-steel-co")
        self.assertIn("role:ca", g.tags)
        self.assertIn("record_kind:statutory_risk", g.tags)
        self.assertIn("₹1,80,000", g.content)
        c = T.correction(correction_id="cor_1", on=date(2027, 2, 5), by_role="ca", by_name="Priya", subject="Metro",
                         old="70", new="42", reason="ERP")
        self.assertEqual(c.document_id, "correction-cor_1")
        self.assertIn("role:ca", c.tags)

    def test_worker_start_stop(self) -> None:
        from app.workers import outbox_worker

        self._enqueue(self._behaviour())

        async def run() -> None:
            await outbox_worker.start(self.app)
            await asyncio.sleep(0.2)
            await outbox_worker.stop(self.app)

        asyncio.run(run())
        self.assertGreaterEqual(len(self.fake.calls_of("retain")), 1)
        self.assertIsNone(getattr(self.app.state, "outbox_worker_task", None))


if __name__ == "__main__":
    unittest.main()

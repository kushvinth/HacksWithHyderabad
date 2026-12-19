"""Runtime & memory review fixes: worker shutdown, correction memory_id scope, KB index_retry, curate 404."""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace

import httpx
from helpers import auth_headers, make_org, make_test_app
from sqlalchemy import select

from app.db.models import Correction, DeepReview, MemoryOutbox, SourceArtifact
from app.memory.adapter import HindsightHttpMemory
from app.memory.outbox import drain
from app.memory.port import RetainItem


class DeepReviewWorkerShutdownTests(unittest.TestCase):
    def test_stop_does_not_wait_for_inflight_reflect_and_requeues_the_row(self) -> None:
        from app.db.session import init_db, make_engine, make_session_factory
        from app.memory.fake import FakeMemory
        from app.workers import deep_review as worker

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        engine = make_engine(f"sqlite:///{tmp}/w.db")
        self.addCleanup(engine.dispose)
        init_db(engine)
        sf = make_session_factory(engine)
        with sf() as s:
            org = make_org(s).org
            row = DeepReview(org_id=org.id, level=2, status="queued", question="Should we take the order?")
            s.add(row)
            s.commit()
            rid = row.id
        fake = FakeMemory()
        real_reflect = fake.reflect
        started, release = threading.Event(), threading.Event()

        def slow_reflect(*a, **kw):  # stands in for a multi-minute CPU reflect
            started.set()
            release.wait(30)
            return real_reflect(*a, **kw)

        fake.reflect = slow_reflect
        app = SimpleNamespace(state=SimpleNamespace(
            settings=SimpleNamespace(hindsight_reflect_timeout_s=600), session_factory=sf, memory=fake))

        async def scenario() -> float:
            worker.start(app)
            self.assertTrue(await asyncio.to_thread(started.wait, 10), "reflect never started")
            t0 = time.monotonic()
            await worker.stop(app)
            return time.monotonic() - t0

        t_run = time.monotonic()
        stop_s = asyncio.run(scenario())  # asyncio.run joins the default executor: must not hang either
        total_s = time.monotonic() - t_run
        try:
            self.assertLess(stop_s, 2.0)
            self.assertLess(total_s, 10.0)
            self.assertFalse(release.is_set())
            with sf() as s:
                r = s.get(DeepReview, rid)
                self.assertEqual((r.status, r.lease_until, r.attempts), ("queued", None, 0))
        finally:
            release.set()
            for t in threading.enumerate():
                if t.name == "deep-review-reflect":
                    t.join(10)


class CorrectionMemoryScopeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app, self.client, self.sf, self.fake = make_test_app()
        with self.sf() as s:
            fx = make_org(s)
            other = make_org(s, founder_name="Other")
            self.org_id, self.token, self.other_id = fx.org.id, fx.token, other.org.id
        self.bank = f"msme:{self.org_id}"
        for org_id in (self.org_id, self.other_id):
            self.fake.ensure_banks(org_id, org_id)
            self.fake.retain(f"msme:{org_id}", [RetainItem(
                content=f"Metro Auto pays 33 days late ({org_id})", document_id="doc-1",
                timestamp="2027-01-10T10:00:00", context="note", tags=("role:founder",))])
        self.own_mid = self.fake.recall(self.bank, "Metro Auto pays late")[0].id
        self.foreign_mid = self.fake.recall(f"msme:{self.other_id}", "Metro Auto pays late")[0].id

    def _post(self, mid: str):
        return self.client.post(f"/api/v1/orgs/{self.org_id}/corrections", headers=auth_headers(self.token), json={
            "target_type": "memory", "memory_id": mid, "kind": "wrong", "reason": "never said"})

    def _outbox_count(self) -> int:
        with self.sf() as s:
            return len(s.scalars(select(MemoryOutbox).where(MemoryOutbox.org_id == self.org_id,
                                                            MemoryOutbox.op == "curate")).all())

    def test_unknown_and_foreign_memory_ids_are_404(self) -> None:
        for mid in ("does-not-exist", self.foreign_mid):
            r = self._post(mid)
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self._outbox_count(), 0)
        with self.sf() as s:
            self.assertFalse(s.scalars(select(Correction)).all())
        r = self._post(self.own_mid)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(self._outbox_count(), 1)

    def test_memory_down_accepts_and_outbox_settles(self) -> None:
        self.fake.unavailable = True
        r = self._post(self.own_mid)
        self.assertEqual(r.status_code, 201, r.text)
        self.fake.unavailable = False
        drain(self.sf, self.fake)
        with self.sf() as s:
            row = s.scalars(select(MemoryOutbox).where(MemoryOutbox.op == "curate")).one()
            self.assertEqual(row.status, "confirmed")

    def test_adapter_curate_404_is_permanent_and_memory_exists(self) -> None:
        def handler(req: httpx.Request) -> httpx.Response:
            if req.url.path.endswith("/memories/known"):
                return httpx.Response(200, json={"id": "known"})
            return httpx.Response(404, json={"detail": "not found"})

        mem = HindsightHttpMemory(transport=httpx.MockTransport(handler))
        with self.assertRaises(KeyError):
            mem.curate("msme:o", "missing", state="invalidated")
        mem.curate("msme:o", "known", state="invalidated")
        self.assertTrue(mem.memory_exists("msme:o", "known"))
        self.assertFalse(mem.memory_exists("msme:o", "missing"))
        self.assertEqual(mem.breaker.failures, 0)


class KbIndexRetryTests(unittest.TestCase):
    def test_kb_upload_while_down_keeps_blob_and_worker_indexes_it(self) -> None:
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        app, client, sf, fake = make_test_app(blob_dir=tmp)
        with sf() as s:
            fx = make_org(s)
        fake.ensure_banks(fx.org.id, "Kaveri")
        fake.unavailable = True
        body = b"Udyam registration certificate: Kaveri Castings, small enterprise, Hyderabad"
        r = client.post(f"/api/v1/orgs/{fx.org.id}/imports", headers=auth_headers(fx.token),
                        data={"kind": "udyam_pdf"}, files={"file": ("udyam_kaveri.txt", body, "text/plain")})
        self.assertEqual(r.status_code, 201, r.text)
        out = r.json()
        self.assertEqual((out["result"]["memory"], out["result"]["index_retry"]), ("degraded", True))
        self.assertEqual(out["artifact"]["status"], "uploaded")
        with sf() as s:
            art = s.get(SourceArtifact, out["artifact"]["id"])
            self.assertTrue(os.path.exists(art.blob_path))
        fake.unavailable = False
        drain(sf, fake)
        with sf() as s:
            self.assertEqual(s.get(SourceArtifact, out["artifact"]["id"]).status, "indexed")
            row = s.scalars(select(MemoryOutbox).where(MemoryOutbox.op == "kb_ingest")).one()
            self.assertEqual(row.status, "confirmed")
        hits = fake.kb_search(f"kb:{fx.org.id}", "Kaveri Castings small enterprise")
        self.assertTrue(hits)
        self.assertIn("Kaveri Castings", hits[0].text)


if __name__ == "__main__":
    unittest.main()

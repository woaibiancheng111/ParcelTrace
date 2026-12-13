import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from parcel.api import create_app
from parcel.carrier import app as carrier
from parcel.reconcile import SourceError


class LocalArchive:
    def __init__(self):
        self.client = TestClient(carrier)
        self.override = None

    def offer(self):
        return self.client.get("/offer").json()

    def fetch(self, rid, mode, lo, hi):
        r = self.client.get(f"/archive/{lo}/{hi}", params=dict(session=rid, mode=mode))
        if r.status_code != 200:
            raise SourceError(f"HTTP {r.status_code}")
        result = r.json()
        if self.override:
            self.override(result)
        return result


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.srv = create_app(Path(tmp.name) / "db", False)
        self.client = TestClient(self.srv).__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.source = LocalArchive()
        self.srv.state.rec.source = self.source

    def start(self, mode="clean"):
        r = self.client.post("/api/reconcile", json={"mode": mode})
        self.assertEqual(r.status_code, 201)
        st = r.json()
        self.url = "/api/reconcile/" + st["id"]
        return st

    def step(self, s):
        return self.client.post(self.url + "/step", params={"version": s["version"]})

    def ask(self, i):
        return self.client.post(self.url + "/ask", json={"intent": i}).json()

    def finish(self):
        s = self.start()
        for _ in range(3):
            s = self.step(s).json()
        self.assertTrue(s["published"])
        return s

    def test_watermark_not_max_seq(self):
        s = self.start()
        self.assertEqual(max(s["received"]), 12)
        self.assertEqual(len(s["received"]), 7)
        self.assertEqual(s["gaps"], [[3, 4], [7, 7], [10, 11]])
        self.assertTrue(self.ask("no_carrier_scan")["abstained"])
        self.assertEqual(self.client.get("/api/cases").json(), [])

    def test_progress_counts_only_verified_ranges(self):
        state = self.start("corrupt_once")
        for watermark, remaining in [(2, 3), (2, 3), (6, 2), (9, 1), (12, 0)]:
            self.assertEqual(state["watermark"], watermark)
            self.assertEqual(state["remaining_requests"], remaining)
            if remaining:
                state = self.step(state).json()
        self.assertTrue(state["published"])

    def test_corrupt_response_retry(self):
        s = self.start("corrupt_once")
        t = self.step(s).json()
        self.assertEqual(t["received"], s["received"])
        self.assertIn("摘要", t["history"][-1]["note"])
        self.assertEqual(self.step(t).json()["gaps"], [[7, 7], [10, 11]])

    def test_source_503(self):
        s = self.start("unavailable_once")
        t = self.step(s).json()
        self.assertIn("503", t["history"][-1]["note"])
        self.assertFalse(t["published"])
        self.assertEqual(self.step(t).json()["received"], [1, 2, 3, 4, 5, 6, 8, 9, 12])

    def test_invalid_range_atomic(self):
        s = self.start()
        self.source.override = lambda r: r["packets"].pop()
        t = self.step(s).json()
        self.assertEqual(t["received"], s["received"])
        self.assertEqual(t["history"][-1]["outcome"], "blocked")

    def test_foreign_batch(self):
        s = self.start()
        self.source.override = lambda r: r.update(batch="wrong")
        self.assertEqual(self.step(s).json()["received"], s["received"])

    def test_conflicting_parallel_steps(self):
        s = self.start()
        with ThreadPoolExecutor(6) as pool:
            codes = list(pool.map(lambda _: self.step(s).status_code, range(6)))
        self.assertCountEqual(codes, [200] + [409] * 5)

    def test_results(self):
        s = self.finish()
        self.assertEqual(self.step(s).json(), s)
        self.assertEqual(
            [x["item"] for x in self.ask("no_carrier_scan")["rows"]], ["HZ102"]
        )
        self.assertEqual(
            [x["item"] for x in self.ask("recovered_receipts")["rows"]],
            ["HZ101", "HZ103"],
        )
        self.assertEqual(len(self.client.get("/api/cases").json()), 3)
        self.assertIn("#3 / C3", self.ask("recovered_receipts")["rows"][0]["basis"])

    def test_semantic_planner_boundary(self):
        self.finish()
        with patch("parcel.handoff.plan", return_value="unsupported"):
            r = self.client.post(
                self.url + "/ask", json={"question": "赔多少钱？"}
            ).json()
            self.assertEqual(r["source"], "model")
            self.assertFalse(r["rows"])
        with patch.dict("os.environ", {"PARCEL_MODEL_URL": ""}):
            self.assertEqual(
                self.client.post(
                    self.url + "/ask", json={"question": "查轨迹"}
                ).status_code,
                503,
            )

    def test_model_plan_does_not_return_parcel_rows(self):
        self.finish()
        with patch("parcel.handoff.plan", return_value="no_carrier_scan"):
            r = self.client.post(
                self.url + "/ask", json={"question": "补回了哪些扫描"}
            ).json()
        self.assertTrue(r["needs_confirmation"])
        self.assertEqual(r["rows"], [])
        self.assertEqual(self.ask(r["intent"])["rows"][0]["item"], "HZ102")

    def test_partial_publish_rolls_back_all_cases_and_last_range(self):
        s = self.start()
        for _ in range(2):
            s = self.step(s).json()
        store = self.srv.state.store
        original = store.ingest_tx

        def fail_second(c, m):
            if m.id.endswith("-2"):
                raise SourceError("injected publication failure")
            return original(c, m)

        with patch.object(store, "ingest_tx", side_effect=fail_second):
            blocked = self.step(s).json()
        self.assertEqual(blocked["received"], s["received"])
        self.assertEqual(self.client.get("/api/cases").json(), [])
        self.assertEqual(blocked["history"][-1]["outcome"], "blocked")
        self.assertTrue(self.step(blocked).json()["published"])
        self.assertEqual(len(store.listing()), 3)

    def test_initial_offer_corruption_creates_no_session(self):
        offer = self.source.offer()
        offer["seal"]["hashes"][11] = "0" * 64
        with patch.object(self.source, "offer", return_value=offer):
            self.assertEqual(
                self.client.post("/api/reconcile", json={}).status_code, 502
            )
        self.assertEqual(self.client.get("/api/reconcile").json(), [])

    def test_reserved_namespace(self):
        s = self.finish()
        m = self.client.get("/api/cases/" + s["cases"][0]["case_id"]).json()["manifest"]
        self.assertEqual(self.client.post("/api/cases", json=m).status_code, 409)

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from pydantic import ValidationError
from parcel.api import create_app
from parcel.agent import investigate, model_tool
from parcel.demo import demos
from parcel.model import Manifest
from eval.run import evaluate


class DeskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "db"
        self.client = TestClient(create_app(self.db, False)).__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.m = demos()[0]
        self.raw = self.m.model_dump(mode="json")
        self.url = "/api/cases/" + self.m.id
        self.assertEqual(self.client.post("/api/cases", json=self.raw).status_code, 201)

    def get(self):
        return self.client.get(self.url).json()

    def run_case(self):
        response = self.client.post(self.url + "/run")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def vote(self, version, decision="approve"):
        return self.client.post(
            self.url + "/review",
            json={
                "decision": decision,
                "reviewer": "shift-a",
                "version": version,
                "note": "checked manifest",
            },
        )

    def test_json_schema_future(self):
        self.raw["scans"][0]["at"] = "2030-01-01T00:00:00Z"
        self.assertEqual(self.client.post("/api/cases", json=self.raw).status_code, 422)

    def test_timezone_required(self):
        self.raw["due"] = "2026-01-01T00:00:00"
        with self.assertRaises(ValidationError):
            Manifest.model_validate(self.raw)

    def test_idempotent_import(self):
        self.raw["scans"] = self.raw["scans"][::-1] * 2
        self.assertFalse(
            self.client.post("/api/cases", json=self.raw).json()["created"]
        )
        self.assertEqual(len(self.get()["audit"]), 1)

    def test_snapshot_conflict(self):
        self.raw["route"] = "DIFFERENT"
        self.assertEqual(self.client.post("/api/cases", json=self.raw).status_code, 409)

    def test_duplicate_scan_conflict(self):
        self.raw["scans"].append(dict(self.raw["scans"][0], site="elsewhere"))
        self.assertEqual(self.client.post("/api/cases", json=self.raw).status_code, 422)

    def test_reject_pre_run(self):
        self.assertEqual(self.vote(1).status_code, 409)

    def test_idempotent_run(self):
        self.assertEqual(self.run_case(), self.run_case())

    def test_parallel_run(self):
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _: self.run_case(), range(6)))
        self.assertTrue(all(r["version"] == 2 for r in results))
        self.assertEqual(len(self.get()["audit"]), 2)

    def test_parallel_approval(self):
        version = self.run_case()["version"]
        with ThreadPoolExecutor(8) as pool:
            codes = list(pool.map(lambda _: self.vote(version).status_code, range(8)))
        self.assertCountEqual(codes, [200] + [409] * 7)
        self.assertEqual(self.get()["workorder"]["id"], "WO-" + self.m.id)
        self.assertEqual(len(self.get()["audit"]), 3)

    def test_reject(self):
        self.assertEqual(
            self.vote(self.run_case()["version"], "reject").json()["status"], "rejected"
        )
        self.assertIsNone(self.get()["workorder"])

    def test_reopen_persists(self):
        before = self.run_case()
        with TestClient(create_app(self.db, False)) as other:
            self.assertEqual(other.get(self.url).json(), before)

    def test_no_cross_origin_write(self):
        self.assertEqual(
            self.client.post(
                self.url + "/run", headers={"origin": "https://other.test"}
            ).status_code,
            403,
        )

    def test_missing(self):
        self.assertEqual(self.client.get("/api/cases/missing").status_code, 404)

    def test_simulation_no_write(self):
        before = self.run_case()
        r = self.client.post(
            self.url + "/replay", json={"scenario": "pickup_received"}
        ).json()
        self.assertEqual(
            [r[x]["code"] for x in ("before", "after")], ["pickup_gap", "on_track"]
        )
        self.assertTrue(r["simulated"])
        self.assertEqual(self.get(), before)

    def test_immutable_review_boundary(self):
        m = demos()[-1]
        url = "/api/cases/" + m.id
        self.client.post("/api/cases", json=m.model_dump(mode="json"))
        self.assertEqual(self.client.post(url + "/run").json()["status"], "closed")
        self.assertEqual(
            self.client.post(
                url + "/review",
                json=dict(version=2, decision="approve", reviewer="a", note="x"),
            ).status_code,
            409,
        )


class AgentTests(unittest.TestCase):
    def test_untrusted_bad_tool(self):
        r = investigate(demos()[0], lambda *args: "approve")
        self.assertTrue(r["fallback"])
        self.assertEqual(r["code"], "pickup_gap")

    def test_timeout(self):
        def fail(*args):
            raise TimeoutError

        r = investigate(demos()[0], fail)
        self.assertTrue(r["fallback"])
        self.assertLessEqual(len(r["steps"]), 3)

    def test_alternate_path(self):
        for m in demos():
            a = investigate(m, lambda m, o, c: c[0])
            b = investigate(m, lambda m, o, c: c[-1])
            self.assertEqual((a["code"], a["refs"]), (b["code"], b["refs"]))

    def test_wire_adapter(self):
        raw = json.dumps(
            {"choices": [{"message": {"content": '{"tool":"warehouse"}'}}]}
        ).encode()
        with (
            patch.dict(
                "os.environ",
                {"PARCEL_MODEL_URL": "http://test/v1", "PARCEL_MODEL_NAME": "test"},
            ),
            patch("parcel.agent.urlopen", return_value=BytesIO(raw)) as send,
        ):
            self.assertEqual(
                model_tool(demos()[0], {}, ["carrier", "warehouse"]), "warehouse"
            )
            body = json.loads(send.call_args.args[0].data)
            self.assertEqual(body["model"], "test")
            self.assertNotIn("PT-61021", str(body))

    def test_benchmark(self):
        self.assertEqual(evaluate()["errors"], [])

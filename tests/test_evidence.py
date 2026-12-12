import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from parcel.api import create_app
from parcel.demo import demos
from parcel.evidence import checksum, verify


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.client = TestClient(create_app(self.root / "db", False)).__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.manifest = demos()[0]
        self.url = "/api/cases/" + self.manifest.id
        self.client.post("/api/cases", json=self.manifest.model_dump(mode="json"))

    def export(self):
        with patch.dict(os.environ, {"PARCEL_MODEL_URL": ""}):
            self.client.post(self.url + "/run")
        return self.client.get(self.url + "/evidence")

    def test_export_requires_investigation(self):
        self.assertEqual(self.client.get(self.url + "/evidence").status_code, 409)

    def test_export_after_review_and_verify_offline(self):
        document = self.export().json()
        reviewed = self.client.post(
            self.url + "/review",
            json={"version": document["payload"]["version"], "decision": "approve",
                  "reviewer": "shift-a", "note": "checked source ledger"},
        )
        self.assertEqual(reviewed.status_code, 200)
        response = self.client.get(self.url + "/evidence")
        self.assertIn("attachment", response.headers["content-disposition"])
        document = response.json()
        self.assertEqual(len(document["payload"]["audit"]), 3)
        self.assertIsNotNone(document["payload"]["workorder"])
        with patch("parcel.agent.model_tool", side_effect=AssertionError("must stay offline")):
            self.assertEqual(verify(document)["status"], "approved")
        path = self.root / "evidence.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        command = subprocess.run(
            [sys.executable, "-m", "parcel.evidence", str(path)], capture_output=True
        )
        self.assertEqual(command.returncode, 0, command.stderr)
        self.assertTrue(json.loads(command.stdout)["valid"])

    def test_changed_content_and_forged_result_are_rejected(self):
        document = self.export().json()
        damaged = copy.deepcopy(document)
        damaged["payload"]["manifest"]["route"] = "changed"
        with self.assertRaisesRegex(ValueError, "checksum"):
            verify(damaged)
        forged = copy.deepcopy(document)
        forged["payload"]["report"]["code"] = "delivered"
        forged["sha256"] = checksum(forged["payload"])
        with self.assertRaisesRegex(ValueError, "policy"):
            verify(forged)
        document["payload"]["report"]["refs"] = []
        document["sha256"] = checksum(document["payload"])
        with self.assertRaisesRegex(ValueError, "references"):
            verify(document)

    def test_cli_rejects_malformed_references_and_nonfinite_numbers(self):
        document = self.export().json()
        for bad_value in (["scan:missing", 7], float("nan")):
            with self.subTest(value=bad_value):
                damaged = copy.deepcopy(document)
                if isinstance(bad_value, list):
                    damaged["payload"]["report"]["refs"] = bad_value
                    damaged["sha256"] = checksum(damaged["payload"])
                else:
                    damaged["payload"]["version"] = bad_value
                path = self.root / "malformed.json"
                path.write_text(json.dumps(damaged), encoding="utf-8")
                command = subprocess.run(
                    [sys.executable, "-m", "parcel.evidence", str(path)], capture_output=True
                )
                self.assertEqual(command.returncode, 1)
                self.assertIn(b"Evidence verification failed", command.stderr)
                self.assertNotIn(b"Traceback", command.stderr)

"""Portable evidence with corruption detection and a deterministic policy recheck."""

import argparse
import hashlib
import json
from pathlib import Path

from .agent import investigate
from .db import Conflict
from .model import Manifest

FORMAT = "parceltrace.evidence.v1"
POLICY_FIELDS = ("code", "label", "action", "requires_review")


def checksum(payload):
    raw = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def bundle(detail):
    if not detail["report"]:
        raise Conflict("请先完成调查，再导出证据包。")
    return {"format": FORMAT, "payload": detail, "sha256": checksum(detail)}


def verify(document):
    if not isinstance(document, dict) or set(document) != {"format", "payload", "sha256"}:
        raise ValueError("invalid evidence envelope")
    if document["format"] != FORMAT:
        raise ValueError("unsupported evidence format")
    payload = document["payload"]
    if checksum(payload) != document["sha256"]:
        raise ValueError("evidence checksum mismatch")
    if not isinstance(payload, dict) or set(payload) != {
        "manifest", "report", "status", "version", "workorder", "audit"
    }:
        raise ValueError("invalid evidence payload")
    manifest = Manifest.model_validate(payload["manifest"])
    report = payload["report"]
    if not isinstance(report, dict):
        raise ValueError("missing investigation report")
    expected = investigate(manifest, planner=lambda m, observations, choices: choices[0])
    if any(report.get(field) != expected[field] for field in POLICY_FIELDS):
        raise ValueError("report does not match deterministic policy")
    if not isinstance(report.get("refs"), list) or sorted(report["refs"]) != sorted(expected["refs"]):
        raise ValueError("report evidence references do not match policy")
    return {
        "valid": True,
        "case_id": manifest.id,
        "code": expected["code"],
        "status": payload["status"],
        "sha256": document["sha256"],
        "scope": "content integrity and policy result; not source or reviewer authentication",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="downloaded evidence JSON")
    args = parser.parse_args()
    try:
        if args.path.stat().st_size > 2_000_000:
            raise ValueError("evidence file exceeds 2 MB")
        result = verify(json.loads(args.path.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.exit(1, f"Evidence verification failed: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

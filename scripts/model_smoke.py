"""Run with python -m scripts.model_smoke after configuring PARCEL_MODEL_URL/NAME."""

import json
import os
from parcel.agent import investigate
from parcel.demo import demos

if __name__ == "__main__":
    if not os.getenv("PARCEL_MODEL_URL") or not os.getenv("PARCEL_MODEL_NAME"):
        raise SystemExit("Set PARCEL_MODEL_URL and PARCEL_MODEL_NAME before running.")
    expected = [
        "pickup_gap",
        "warehouse_late",
        "stalled",
        "unknown",
        "exception",
        "on_track",
        "delivered",
    ]
    ok = True
    for m, want in zip(demos(), expected, strict=True):
        r = investigate(m)
        used = any(s["via"] == "model" for s in r["steps"])
        print(
            json.dumps(
                {
                    "id": m.id,
                    "code": r["code"],
                    "model_used": used,
                    "fallback": r["fallback"],
                }
            )
        )
        ok &= r["code"] == want and used and not r["fallback"]
    raise SystemExit(0 if ok else 1)

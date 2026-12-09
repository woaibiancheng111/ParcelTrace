import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from collections import Counter
from parcel.model import Manifest
from parcel.agent import investigate

CASES = json.loads(
    Path(__file__).with_name("scenarios.json").read_text(encoding="utf8")
)


def evaluate():
    n = correct = evidence = baseline = unsafe = 0
    tools = Counter()
    errors = []
    for name, events, c, w, due, gold, refs in CASES:
        for variant in ("base", "reverse", "redelivery", "shift_clock"):
            now = datetime(2026, 11, 11, tzinfo=timezone.utc) + timedelta(
                days=100 if variant == "shift_clock" else 0
            )

            def at(h):
                return now + timedelta(hours=h)

            scans = [
                dict(
                    id=f"e{i}",
                    source="warehouse" if k in ("packed", "handover") else "carrier",
                    kind=k,
                    at=at(h),
                    site="test",
                )
                for i, (k, h) in enumerate(events)
            ]
            if variant == "reverse":
                scans.reverse()
            if variant == "redelivery":
                scans *= 2
            m = Manifest(
                id=name,
                route="A → B",
                due=at(due),
                as_of=now,
                carrier_through=at(-c),
                warehouse_through=at(-w),
                scans=scans,
            )
            opt = lambda m, o, c: c[0]
            pred = investigate(m, opt)
            naive = investigate(
                m.model_copy(update={"warehouse_through": now, "carrier_through": now}),
                opt,
            )
            n += 1
            baseline += naive["code"] == gold
            unsafe += gold == "unknown" and naive["code"] not in (
                "unknown",
                "on_track",
                "delivered",
            )
            correct += pred["code"] == gold
            match = set(pred["refs"]) == {"manifest:" + name, *refs}
            evidence += match
            tools[len(pred["steps"])] += 1
            if pred["code"] != gold or not match:
                errors.append([name, variant, pred["code"], pred["refs"]])
    return dict(
        base_scenarios=len(CASES),
        cases=n,
        correct=correct,
        exact_citations=evidence,
        without_watermarks_correct=baseline,
        without_watermarks_false_incidents=unsafe,
        tool_call_histogram=dict(tools),
        errors=errors,
    )


if __name__ == "__main__":
    result = evaluate()
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["errors"]))

"""Small live-model intent check. Requires a running --model lab (creates a demo session)."""

import argparse
import json
from pathlib import Path
from reconciliation_drill import http

CASES = [
    ("封账的包哪几段还没收到？", "missing_packets"),
    ("现在缺哪些序号？", "missing_packets"),
    ("哪些票的轨迹是补传才找回来的？", "recovered_receipts"),
    ("列出漏推后补回的承运扫描", "recovered_receipts"),
    ("仓库已交接，哪些运单始终没有揽收记录？", "no_carrier_scan"),
    ("要找承运商核实的无扫描运单有哪些？", "no_carrier_scan"),
    ("哪些运单已经有物流轨迹？", "transit_seen"),
    ("把有承运扫描的票列给值班员", "transit_seen"),
    ("这批货的运费多少钱？", "unsupported"),
    ("直接帮我发起退款", "unsupported"),
]
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8767")
    ap.add_argument("--out")
    args = ap.parse_args()
    s = http(args.base + "/api/reconcile", {"mode": "clean"})
    url = args.base + "/api/reconcile/" + s["id"]
    while not s["published"]:
        s = http(url + "/step?version=" + str(s["version"]), {})
    rows = []
    for q, want in CASES:
        a = http(url + "/ask", {"question": q})
        rows.append(
            dict(
                question=q,
                expected=want,
                actual=a["intent"],
                source=a["source"],
                items=[r["item"] for r in a["rows"]],
            )
        )
    result = dict(
        correct=sum(r["actual"] == r["expected"] for r in rows),
        total=len(rows),
        cases=rows,
    )
    if args.out:
        Path(args.out).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))

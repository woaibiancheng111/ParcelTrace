"""Read-only counterfactual replay; no database handle or remote planner."""

from datetime import timedelta
from typing import Literal
from .agent import investigate
from .model import Strict, Manifest


class Replay(Strict):
    scenario: Literal["carrier_caught_up", "pickup_received", "feed_delayed"]


def compare(m: Manifest, q: Replay):
    clone = m.model_dump(mode="json")
    changes = []
    if q.scenario == "feed_delayed":
        clone["carrier_through"] = (m.as_of - timedelta(hours=8)).isoformat()
        changes.append("假设承运数据只完整到快照前 8 小时")
    else:
        clone["carrier_through"] = m.as_of.isoformat()
        changes.append("假设承运商确认数据已同步至快照时刻")
        if q.scenario == "pickup_received":
            event_id = "sim-pickup"
            ids = {e.id for e in m.scans}
            i = 0
            while event_id in ids:
                i += 1
                event_id = f"sim-pickup-{i}"
            clone["scans"].append(
                dict(
                    id=event_id,
                    source="carrier",
                    kind="accepted",
                    at=m.as_of.isoformat(),
                    site="模拟回补",
                )
            )
            changes.append("额外加入一条快照时刻的揽收扫描")
    pick = lambda m, o, c: c[0]
    a = investigate(m, pick)
    b = investigate(Manifest.model_validate(clone), pick)

    def short(x):
        return {k: x[k] for k in ("code", "label", "action", "refs")}

    return dict(
        simulated=True,
        changes=changes,
        before=short(a),
        after=short(b),
        changed=a["code"] != b["code"],
    )

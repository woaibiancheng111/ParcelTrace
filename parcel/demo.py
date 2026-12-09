from datetime import datetime, timedelta, timezone
from .model import Manifest

BASE = datetime(2026, 11, 11, 10, tzinfo=timezone.utc)
ROUTES = [
    "余杭良渚 → 上海青浦",
    "杭州下沙 → 苏州昆山",
    "萧山机场 → 宁波江北",
    "杭州临平 → 南京江宁",
    "嘉兴海宁 → 杭州拱墅",
    "金华义乌 → 杭州滨江",
    "湖州德清 → 绍兴柯桥",
]


def manifest(i, events, carrier_lag=0, warehouse_lag=0, due=-8):
    def ts(h):
        return (BASE + timedelta(hours=h)).isoformat()

    return Manifest.model_validate(
        dict(
            id=f"PT-{61021 + i}",
            route=ROUTES[i % 7],
            due=ts(due),
            as_of=ts(0),
            carrier_through=ts(-carrier_lag),
            warehouse_through=ts(-warehouse_lag),
            scans=[
                dict(
                    id=f"{i + 1}-{j + 1}",
                    source="warehouse" if k in ("packed", "handover") else "carrier",
                    kind=k,
                    at=ts(h),
                    site=ROUTES[i % 7].split(" → ")[int(k == "delivered")],
                )
                for j, (k, h) in enumerate(events)
            ],
        )
    )


def demos():
    return [
        manifest(0, [("packed", -12), ("handover", -6)]),
        manifest(1, [("packed", -20)]),
        manifest(2, [("accepted", -40), ("hub", -25)]),
        manifest(3, [("handover", -7)], carrier_lag=8),
        manifest(4, [("accepted", -8), ("exception", -2)]),
        manifest(5, [("hub", -2)]),
        manifest(6, [("delivered", -1)]),
    ]

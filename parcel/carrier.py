"""Independent loopback service. All fixtures and failure injection live here."""

from datetime import timedelta
from threading import Lock
from fastapi import FastAPI, HTTPException
from .protocol import Packet, Entry, Seal, Parcel, Mode, Offer, packet_hash
from .demo import BASE
from .model import Scan, Identifier

app = FastAPI(title="模拟承运商归档")
guard = Lock()
failed = set()


def fixture():
    parcels = [
        Parcel(
            id=k,
            route=r,
            handover=BASE - timedelta(hours=7),
            due=BASE - timedelta(hours=8),
        )
        for k, r in [
            ("HZ101", "杭州临平 → 南京江宁"),
            ("HZ102", "杭州下沙 → 苏州昆山"),
            ("HZ103", "杭州良渚 → 上海青浦"),
        ]
    ]
    packets = [Packet(seq=n, entries=[]) for n in range(1, 13)]
    for seq, parcel, kind, hour in [
        (3, "HZ101", "accepted", -6),
        (7, "HZ103", "accepted", -5),
        (11, "HZ103", "hub", -2),
    ]:
        packets[seq - 1].entries.append(
            Entry(
                parcel=parcel,
                scan=Scan(
                    id=f"C{seq}",
                    source="carrier",
                    kind=kind,
                    at=BASE + timedelta(hours=hour),
                    site="华东集散中心",
                ),
            )
        )
    s = Seal(
        batch="EAST-1111-PM",
        closed_at=BASE,
        parcels=parcels,
        hashes=[packet_hash(p) for p in packets],
    )
    return s, packets


@app.get("/offer")
def offer():
    s, packets = fixture()
    # Duplicate and out-of-order deliveries; the missing packet may carry zero or many events.
    return Offer(seal=s, pushed=[packets[i - 1] for i in (12, 9, 8, 6, 5, 2, 1, 8)])


@app.get("/archive/{start}/{end}")
def read(start: int, end: int, session: Identifier, mode: Mode = "clean"):
    s, packets = fixture()
    if not 1 <= start <= end <= len(packets):
        raise HTTPException(416, "invalid range")
    items = packets[start - 1 : end]
    with guard:
        fault = mode != "clean" and session not in failed
        if fault:
            failed.add(session)
    if fault and mode == "unavailable_once":
        raise HTTPException(503, "fixture: archive temporarily unavailable")
    if fault and mode == "corrupt_once":
        # A valid JSON packet with changed contents, not a JSON parse failure.
        items[0].entries = [] if items[0].entries else [packets[2].entries[0]]
    return {"batch": s.batch, "packets": items}

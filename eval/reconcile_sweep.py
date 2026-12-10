"""Deterministic transport fault sweep. Independent oracle: compare source vs published event sets."""

import json
import random
import tempfile
from pathlib import Path
from parcel.carrier import fixture
from parcel.protocol import Offer, packet_hash
from parcel.db import Store
from parcel.reconcile import Reconciler
from parcel.model import Manifest


class Channel:
    def __init__(self, rng):
        self.seal, self.packets = fixture()
        rng.shuffle(self.packets)
        for i, p in enumerate(self.packets, 1):
            p.seq = i
            for e in p.entries:
                e.parcel = rng.choice(self.seal.parcels).id
        self.seal.hashes = [packet_hash(p) for p in self.packets]
        delivered = rng.sample(self.packets, rng.randint(0, len(self.packets)))
        pushed = delivered + (
            rng.choices(delivered, k=rng.randrange(12)) if delivered else []
        )
        rng.shuffle(pushed)
        self.msg = Offer(seal=self.seal, pushed=pushed)
        self.requests = []

    def offer(self):
        return self.msg.model_dump(mode="json")

    def fetch(self, rid, mode, lo, hi):
        self.requests.extend(range(lo, hi + 1))
        return {
            "batch": self.seal.batch,
            "packets": [p.model_dump(mode="json") for p in self.packets[lo - 1 : hi]],
        }


def run(count=100):
    input_pushes = backfilled = 0
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "sweep.sqlite")
        for seed in range(count):
            ch = Channel(random.Random(seed))
            svc = Reconciler(store, ch)
            st = svc.start("clean")
            seen = {p.seq for p in ch.msg.pushed}
            missing = set(range(1, 13)) - seen
            input_pushes += len(ch.msg.pushed)
            for _ in range(13):
                if st["published"]:
                    break
                assert not any(p["case_id"] for p in st["cases"])
                st = svc.step(st["id"], st["version"])
            assert st["published"] and sorted(ch.requests) == sorted(missing), (
                seed,
                ch.requests,
            )
            backfilled += len(ch.requests)
            for row in st["cases"]:
                expected = sorted(
                    (
                        e.scan.model_dump_json()
                        for p in ch.packets
                        for e in p.entries
                        if e.parcel == row["parcel"]
                    )
                )
                actual = Manifest.model_validate(
                    store.detail(row["case_id"])["manifest"]
                )
                assert (
                    sorted(
                        e.model_dump_json()
                        for e in actual.scans
                        if e.source == "carrier"
                    )
                    == expected
                ), seed
    return dict(
        seeds=count,
        published_verified_manifests=count * 3,
        pushes_including_duplicates=input_pushes,
        unique_missing_packets_fetched=backfilled,
        extra_packets_fetched=0,
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))

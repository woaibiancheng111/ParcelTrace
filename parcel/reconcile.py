"""Sealed batch reconciliation, with durable progress and transactional publication."""

from uuid import uuid4
from urllib.request import urlopen
from urllib.parse import urlencode
import json
import os
from pydantic import ValidationError
from .db import Missing, Conflict
from .protocol import Offer, Packet, Seal, packet_hash, gaps
from .model import Manifest, Scan

MAX_PACKETS_PER_REQUEST = 4

DDL = """
CREATE TABLE IF NOT EXISTS rec_runs(id TEXT PRIMARY KEY, seal TEXT NOT NULL, mode TEXT NOT NULL,
 version INTEGER NOT NULL DEFAULT 1, published INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS rec_packets(run TEXT REFERENCES rec_runs(id),seq INTEGER,payload TEXT NOT NULL,
 PRIMARY KEY(run,seq));
CREATE TABLE IF NOT EXISTS rec_log(id INTEGER PRIMARY KEY,run TEXT REFERENCES rec_runs(id),
 outcome TEXT NOT NULL,lo INTEGER,hi INTEGER,note TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS rec_log_run ON rec_log(run,id);
"""


class SourceError(Exception):
    pass


class Archive:
    def __init__(self, url=None):
        self.url = (
            url or os.getenv("PARCEL_ARCHIVE_URL", "http://127.0.0.1:8768")
        ).rstrip("/")

    def read(self, path):
        try:
            with urlopen(self.url + path, timeout=3) as r:
                data = r.read(2_000_001)
                if len(data) > 2_000_000:
                    raise ValueError("response too large")
                return json.loads(data)
        except (OSError, ValueError) as exc:
            raise SourceError(str(exc)) from exc

    def offer(self):
        return self.read("/offer")

    def fetch(self, run, mode, lo, hi):
        return self.read(
            f"/archive/{lo}/{hi}?" + urlencode(dict(session=run, mode=mode))
        )


def check(s, p):
    if p.seq > len(s.hashes) or packet_hash(p) != s.hashes[p.seq - 1]:
        raise SourceError(f"分片 {p.seq} 摘要不匹配")
    ids = {o.id for o in s.parcels}
    if any(
        e.parcel not in ids or e.scan.source != "carrier" or e.scan.at > s.closed_at
        for e in p.entries
    ):
        raise SourceError("分片内容与封账范围不符")


def log(c, run, outcome, lo, hi, note):
    c.execute(
        "INSERT INTO rec_log(run,outcome,lo,hi,note) VALUES(?,?,?,?,?)",
        (run, outcome, lo, hi, note),
    )


class Reconciler:
    def __init__(self, store, source=None):
        self.store = store
        self.source = source or Archive()
        with store.tx() as c:
            c.executescript(DDL)

    def start(self, mode):
        try:
            o = Offer.model_validate(self.source.offer())
        except ValidationError as exc:
            raise SourceError("封账清单格式错误") from exc
        for p in o.pushed:
            check(o.seal, p)
        rid = uuid4().hex
        with self.store.tx() as c:
            c.execute(
                "INSERT INTO rec_runs(id,seal,mode) VALUES(?,?,?)",
                (rid, o.seal.model_dump_json(), mode),
            )
            c.executemany(
                "INSERT OR IGNORE INTO rec_packets VALUES(?,?,?)",
                [(rid, p.seq, p.model_dump_json()) for p in o.pushed],
            )
            log(
                c,
                rid,
                "receive",
                None,
                None,
                f"收到 {len(o.pushed)} 个推送分片（含重投）",
            )
            self._publish_if_ready(c, rid, o.seal)
        return self.state(rid)

    def runs(self):
        with self.store.tx() as c:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT id,mode,published FROM rec_runs ORDER BY rowid DESC LIMIT 30"
                )
            ]

    def state(self, rid):
        with self.store.tx() as c:
            c.execute("BEGIN")
            r = c.execute("SELECT * FROM rec_runs WHERE id=?", (rid,)).fetchone()
            if not r:
                raise Missing(rid)
            s = Seal.model_validate_json(r["seal"])
            seqs = [
                x[0]
                for x in c.execute(
                    "SELECT seq FROM rec_packets WHERE run=? ORDER BY seq", (rid,)
                )
            ]
            missing = gaps(len(s.hashes), set(seqs))
            return dict(
                id=rid,
                batch=s.batch,
                version=r["version"],
                mode=r["mode"],
                total=len(s.hashes),
                received=seqs,
                gaps=missing,
                watermark=missing[0][0] - 1 if missing else len(s.hashes),
                remaining_requests=sum(1 + (hi - lo) // MAX_PACKETS_PER_REQUEST for lo, hi in missing),
                published=bool(r["published"]),
                closed_at=s.closed_at,
                cases=[
                    dict(
                        parcel=p.id,
                        route=p.route,
                        case_id=self.cid(rid, i) if r["published"] else None,
                    )
                    for i, p in enumerate(s.parcels)
                ],
                history=[
                    dict(x)
                    for x in c.execute(
                        "SELECT outcome,lo,hi,note FROM rec_log WHERE run=? ORDER BY id",
                        (rid,),
                    )
                ],
            )

    def ledger(self, rid):
        with self.store.tx() as c:
            c.execute("BEGIN")
            r = c.execute(
                "SELECT seal,published FROM rec_runs WHERE id=?", (rid,)
            ).fetchone()
            if not r:
                raise Missing(rid)
            packets = [
                json.loads(x[0])
                for x in c.execute(
                    "SELECT payload FROM rec_packets WHERE run=? ORDER BY seq", (rid,)
                )
            ]
            recovered = {
                i
                for x in c.execute(
                    "SELECT lo,hi FROM rec_log WHERE run=? AND outcome='recover'",
                    (rid,),
                )
                for i in range(x[0], x[1] + 1)
            }
            return {
                "seal": json.loads(r["seal"]),
                "published": bool(r["published"]),
                "receipts": [
                    {
                        "packet": p,
                        "via": "backfill" if p["seq"] in recovered else "push",
                    }
                    for p in packets
                ],
            }

    @staticmethod
    def cid(rid, i):
        return f"RC-{rid}-{i + 1}"

    def _publish_if_ready(self, c, rid, s):
        rows = list(
            c.execute(
                "SELECT payload FROM rec_packets WHERE run=? ORDER BY seq", (rid,)
            )
        )
        if len(rows) != len(s.hashes):
            return
        entries = [e for r in rows for e in Packet.model_validate_json(r[0]).entries]
        for i, o in enumerate(s.parcels):
            try:
                m = Manifest(
                    id=self.cid(rid, i),
                    route=o.route,
                    due=o.due,
                    as_of=s.closed_at,
                    warehouse_through=s.closed_at,
                    carrier_through=s.closed_at,
                    scans=[
                        Scan(
                            id="W-handover",
                            source="warehouse",
                            kind="handover",
                            at=o.handover,
                            site=o.route.split(" → ")[0],
                        ),
                        *[e.scan for e in entries if e.parcel == o.id],
                    ],
                )
            except ValidationError as exc:
                raise SourceError("整批扫描不满足业务约束") from exc
            self.store.ingest_tx(c, m)
        c.execute("UPDATE rec_runs SET published=1 WHERE id=?", (rid,))
        log(c, rid, "publish", None, None, "完整性验证通过；已冻结运单证据，可发起调查")

    def step(self, rid, version):
        st = self.state(rid)
        if st["version"] != version:
            raise Conflict("版本过期，请刷新")
        if st["published"]:
            return st
        lo, end = st["gaps"][0]
        hi = min(end, lo + MAX_PACKETS_PER_REQUEST - 1)
        # Network I/O stays outside the write transaction. A competing request may read twice,
        # but the CAS prevents stale responses publishing or overwriting verified progress.
        error = None
        with self.store.tx() as c:
            s = Seal.model_validate_json(
                c.execute("SELECT seal FROM rec_runs WHERE id=?", (rid,)).fetchone()[0]
            )
        try:
            response = self.source.fetch(rid, st["mode"], lo, hi)
            if not isinstance(response, dict) or response.get("batch") != s.batch:
                raise SourceError("批次标识错误")
            items = [Packet.model_validate(x) for x in response["packets"]]
            if sorted(p.seq for p in items) != list(range(lo, hi + 1)):
                raise SourceError("分片范围不完整或重复")
            for p in items:
                check(s, p)
        except (KeyError, TypeError, ValidationError, SourceError) as exc:
            error = str(exc)[:240]
        with self.store.tx() as c:
            if not c.execute(
                "UPDATE rec_runs SET version=version+1 WHERE id=? AND version=?",
                (rid, version),
            ).rowcount:
                raise Conflict("另一客户端已更新对账进度")
            if error is None:
                c.execute("SAVEPOINT apply_range")
                try:
                    c.executemany(
                        "INSERT INTO rec_packets VALUES(?,?,?)",
                        [(rid, p.seq, p.model_dump_json()) for p in items],
                    )
                    log(c, rid, "recover", lo, hi, "摘要与清单一致，已持久化")
                    self._publish_if_ready(c, rid, s)
                except SourceError as exc:
                    c.execute("ROLLBACK TO apply_range")
                    error = str(exc)
                c.execute("RELEASE apply_range")
            if error is not None:
                log(c, rid, "blocked", lo, hi, error)
        return self.state(rid)

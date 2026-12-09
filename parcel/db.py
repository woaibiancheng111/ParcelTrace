import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .model import Manifest


class Conflict(Exception):
    pass


class Missing(Exception):
    pass


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.tx() as c:
            c.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, snapshot TEXT NOT NULL,
                report TEXT, status TEXT NOT NULL DEFAULT 'new',version INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS audits(seq INTEGER PRIMARY KEY, case_id TEXT NOT NULL REFERENCES cases(id),
                at TEXT NOT NULL DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')),event TEXT NOT NULL,actor TEXT NOT NULL,note TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS audit_by_case ON audits(case_id,seq);
            CREATE TABLE IF NOT EXISTS workorders(id TEXT PRIMARY KEY,case_id TEXT NOT NULL UNIQUE REFERENCES cases(id),action TEXT NOT NULL);
            """)

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=8)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA foreign_keys=ON")
            with c:
                yield c
        finally:
            c.close()

    def audit(self, c, id, event, actor, note):
        c.execute(
            "INSERT INTO audits(case_id,event,actor,note) VALUES(?,?,?,?)",
            (id, event, actor, note),
        )

    def ingest(self, m):
        raw = m.model_dump_json()
        with self.tx() as c:
            cur = c.execute(
                "INSERT OR IGNORE INTO cases(id,snapshot) VALUES(?,?)", (m.id, raw)
            )
            if cur.rowcount:
                self.audit(c, m.id, "import", "desk", "导入冻结快照")
            elif (
                c.execute("SELECT snapshot FROM cases WHERE id=?", (m.id,)).fetchone()[
                    0
                ]
                != raw
            ):
                raise Conflict("该编号已有不同快照，请使用新的快照编号。")
            return bool(cur.rowcount)

    def detail(self, id):
        with self.tx() as c:
            c.execute("BEGIN")
            r = c.execute("SELECT * FROM cases WHERE id=?", (id,)).fetchone()
            if not r:
                raise Missing(id)
            order = c.execute(
                "SELECT * FROM workorders WHERE case_id=?", (id,)
            ).fetchone()
            return dict(
                manifest=json.loads(r["snapshot"]),
                report=json.loads(r["report"]) if r["report"] else None,
                status=r["status"],
                version=r["version"],
                workorder=dict(order) if order else None,
                audit=[
                    dict(x)
                    for x in c.execute(
                        "SELECT * FROM audits WHERE case_id=? ORDER BY seq", (id,)
                    )
                ],
            )

    def listing(self):
        with self.tx() as c:
            return [
                dict(r)
                for r in c.execute("""SELECT id,status,json_extract(snapshot,'$.route') AS route,
                json_extract(report,'$.label') AS label FROM cases ORDER BY id""")
            ]

    def run(self, id, agent):
        d = self.detail(id)
        if d["report"]:
            return d
        # Never hold a SQLite writer lock while waiting for a planner.
        rep = agent(Manifest.model_validate(d["manifest"]))
        with self.tx() as c:
            cur = c.execute(
                """UPDATE cases SET report=?,status=?,version=version+1
                WHERE id=? AND report IS NULL""",
                (
                    json.dumps(rep, ensure_ascii=False),
                    "pending" if rep["requires_review"] else "closed",
                    id,
                ),
            )
            if cur.rowcount:
                self.audit(c, id, "investigate", "agent", rep["label"])
        return self.detail(id)

    def review(self, id, r):
        with self.tx() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM cases WHERE id=?", (id,)).fetchone()
            if not row:
                raise Missing(id)
            if row["version"] != r.version or row["status"] != "pending":
                raise Conflict("案件状态已变化，请刷新。")
            if r.decision == "approve":
                c.execute(
                    "INSERT INTO workorders VALUES(?,?,?)",
                    ("WO-" + id, id, json.loads(row["report"])["action"]),
                )
            c.execute(
                "UPDATE cases SET status=?,version=version+1 WHERE id=?",
                ("approved" if r.decision == "approve" else "rejected", id),
            )
            self.audit(c, id, r.decision, r.reviewer, r.note)
        return self.detail(id)

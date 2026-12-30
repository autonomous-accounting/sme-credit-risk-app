"""Audit store: assessments, the officer decisions that followed them, and the eventual loan outcomes.

Runs on PostgreSQL when DATABASE_URL is set (required in production) and on a local SQLite file otherwise.
The app only ever inserts: a corrected decision or outcome is a new row, the latest one counts, and the earlier
ones stay visible.

Who sees what (`Scope`): officers see the assessments they ran, managers also see their branch's, and
administrators see everything. Every read goes through the scope, so an assessment outside it looks the same as
one that does not exist.
"""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

from .auth import User

SUMMARY = ["id", "created_at", "kind", "model_version", "scoring_period", "pd", "tier", "sector", "district",
           "loan_ref", "branch", "user_name"]
LATEST = """(SELECT e.payload FROM assessment_events e WHERE e.assessment_id = a.id AND e.type = '{type}'
             ORDER BY e.created_at DESC, e.id DESC LIMIT 1)"""


def scope_sql(user: User | None) -> tuple[str, list]:
    """SQL condition limiting assessments `a` to what `user` may see. None means an internal, unrestricted call."""
    if user is None or user.is_admin:
        return "1=1", []
    if user.role == "manager" and user.branch:
        return "(a.user_id = ? OR a.branch = ?)", [user.id, user.branch]
    return "a.user_id = ?", [user.id]


class AuditStore:
    def __init__(self, sqlite_path: Path, database_url: str | None = None):
        self.path, self.url = Path(sqlite_path), database_url or None
        self._init()

    @property
    def backend(self) -> str:
        return "postgresql" if self.url else "sqlite"

    @contextmanager
    def _conn(self):
        """One transaction: commits on success, rolls back on error, always closes."""
        if self.url:
            import psycopg
            with psycopg.connect(self.url, connect_timeout=10) as c:
                yield c
        else:
            c = sqlite3.connect(self.path)
            try:
                with c:
                    yield c
            finally:
                c.close()

    def _run(self, c, sql: str, args=()):
        return c.execute(sql.replace("?", "%s") if self.url else sql, tuple(args))

    def _init(self):
        # ISO timestamps are compared as text, so PostgreSQL must order them by byte, not by locale
        text, real = ('TEXT COLLATE "C"', "DOUBLE PRECISION") if self.url else ("TEXT", "REAL")
        with self._conn() as c:
            if self.url:  # two workers starting together must not both create the tables
                c.execute("SELECT pg_advisory_xact_lock(727401)")
            c.execute(f"""CREATE TABLE IF NOT EXISTS assessments (id TEXT PRIMARY KEY, created_at {text}, kind TEXT,
                          model_version TEXT, scoring_period {text}, pd {real}, tier TEXT, inputs TEXT, result TEXT,
                          sector TEXT, district TEXT, user_id TEXT, user_name TEXT, loan_ref TEXT, branch TEXT)""")
            if not self.url:
                self._migrate_sqlite(c)
            c.execute(f"""CREATE TABLE IF NOT EXISTS assessment_events (id TEXT PRIMARY KEY,
                          assessment_id TEXT NOT NULL REFERENCES assessments(id), type TEXT NOT NULL,
                          created_at {text} NOT NULL, user_id TEXT, user_name TEXT, payload TEXT NOT NULL)""")
            c.execute("CREATE INDEX IF NOT EXISTS ix_events_assessment ON assessment_events (assessment_id, type, created_at)")
            c.execute("CREATE INDEX IF NOT EXISTS ix_assessments_user ON assessments (user_id, created_at)")
            c.execute("CREATE INDEX IF NOT EXISTS ix_assessments_branch ON assessments (branch, created_at)")
            c.execute("CREATE INDEX IF NOT EXISTS ix_assessments_loan ON assessments (loan_ref)")

    @staticmethod
    def _migrate_sqlite(c):
        """Bring audit files written by earlier versions up to date."""
        have = {r[1] for r in c.execute("PRAGMA table_info(assessments)")}
        for col in ("sector", "district", "user_id", "user_name", "loan_ref", "branch"):
            if col not in have:
                c.execute(f"ALTER TABLE assessments ADD COLUMN {col} TEXT")
        if "sector" not in have:
            c.execute("""UPDATE assessments SET sector = json_extract(inputs, '$.inputs.sme_sector'),
                         district = json_extract(inputs, '$.inputs.district') WHERE sector IS NULL""")

    # ------------------------------------------------------------------ writes
    def add_assessment(self, result: dict, stored_inputs: dict, user: User | None):
        row = {"id": result["id"], "created_at": result["created_at"], "kind": result["kind"],
               "model_version": result["model"]["version"], "scoring_period": result["scoring_period"],
               "pd": result["pd"], "tier": result["tier"], "inputs": json.dumps(stored_inputs), "result": json.dumps(result),
               "sector": result["inputs"].get("sme_sector"), "district": result["inputs"].get("district"),
               "user_id": user.id if user else None, "user_name": (user.name or user.email) if user else None,
               "loan_ref": result.get("loan_ref"), "branch": user.branch if user else None}
        with self._conn() as c:
            self._run(c, f"INSERT INTO assessments ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", row.values())

    def add_event(self, assessment_id: str, type_: str, payload: dict, created_at: str, user: User | None):
        with self._conn() as c:
            self._run(c, "INSERT INTO assessment_events (id, assessment_id, type, created_at, user_id, user_name, payload) "
                         "VALUES (?,?,?,?,?,?,?)",
                      (str(uuid.uuid4()), assessment_id, type_, created_at, user.id if user else None,
                       (user.name or user.email) if user else None, json.dumps(payload)))

    # ------------------------------------------------------------------ reads
    def get(self, assessment_id: str, user: User | None = None) -> dict | None:
        where, args = scope_sql(user)
        with self._conn() as c:
            r = self._run(c, f"SELECT a.result FROM assessments a WHERE a.id = ? AND {where}", [assessment_id, *args]).fetchone()
            if not r:
                return None
            ev = self._run(c, "SELECT type, created_at, user_name, payload FROM assessment_events WHERE assessment_id = ? "
                              "ORDER BY created_at DESC, id DESC", [assessment_id]).fetchall()
        res = json.loads(r[0])
        for name, type_ in (("decisions", "decision"), ("outcomes", "outcome")):
            res[name] = [{**json.loads(p), "recorded_at": at, "recorded_by": by} for t, at, by, p in ev if t == type_]
        return res

    def recent(self, limit: int, user: User | None = None, kind: str | None = None, tier: str | None = None,
               q: str | None = None) -> list[dict]:
        where, args = scope_sql(user)
        sql = (f"SELECT {', '.join('a.' + c for c in SUMMARY)}, {LATEST.format(type='decision')}, {LATEST.format(type='outcome')} "
               f"FROM assessments a WHERE {where}")
        if kind:
            sql += " AND a.kind = ?"; args.append(kind)
        if tier:
            sql += " AND a.tier = ?"; args.append(tier)
        if q:
            cols = ("id", "sector", "district", "user_name", "loan_ref")
            sql += " AND (" + " OR ".join(f"LOWER(a.{c}) LIKE ?" for c in cols) + ")"
            args += [f"%{q.lower()}%"] * len(cols)
        sql += " ORDER BY a.created_at DESC, a.id DESC LIMIT ?"; args.append(int(limit))
        with self._conn() as c:
            rows = self._run(c, sql, args).fetchall()
        out = []
        for *base, dec, res in rows:
            d = dict(zip(SUMMARY, base))
            d["assessed_by"] = d.pop("user_name")
            d["decision"] = json.loads(dec)["decision"] if dec else None
            d["outcome"] = json.loads(res)["status"] if res else None
            out.append(d)
        return out

    def scores(self, user: User | None = None) -> list[dict]:
        """Score, decision and outcome of every visible assessment, for the dashboard and the performance check."""
        where, args = scope_sql(user)
        cols = ["created_at", "kind", "pd", "tier", "scoring_period", "decision", "outcome"]
        with self._conn() as c:
            rows = self._run(c, f"SELECT a.created_at, a.kind, a.pd, a.tier, a.scoring_period, {LATEST.format(type='decision')}, "
                                f"{LATEST.format(type='outcome')} FROM assessments a WHERE {where}", args).fetchall()
        out = [dict(zip(cols, r)) for r in rows]
        for d in out:
            d["decision"] = json.loads(d["decision"]) if d["decision"] else None
            d["outcome"] = json.loads(d["outcome"]) if d["outcome"] else None
        return out

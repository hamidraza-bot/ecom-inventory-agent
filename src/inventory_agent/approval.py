"""Human-in-the-loop store. The system only PROPOSES.

State machine: proposed -> approved|rejected -> logged. Every decision needs a
named human and is audit-logged with a timestamp and an optional note. The
store is SQLite so proposals and alert idempotency survive restarts when a
file path is used (the CLI/dashboard default); ``:memory:`` stays available
for tests.
"""
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ALLOWED = {"proposed": {"approved", "rejected"}, "approved": {"logged"}, "rejected": {"logged"}}


def _iso(epoch):
    if epoch is None:
        return None
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat(timespec="seconds")


class POStore:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self._lock:
            self.db.executescript("""
              create table if not exists po(id integer primary key, asin text, qty int, risk text,
                status text, decided_by text, created real);
              create table if not exists alerts(asin text, sent_at real);""")
            # Lightweight migration for stores created by earlier versions.
            cols = {r[1] for r in self.db.execute("pragma table_info(po)")}
            for col, ddl in (("decided_at", "real"), ("note", "text"),
                             ("supplier", "text"), ("estimated_cost", "real")):
                if col not in cols:
                    self.db.execute(f"alter table po add column {col} {ddl}")
            self.db.commit()

    # --- proposals -------------------------------------------------------
    def propose(self, asin: str, qty: int, risk: str, supplier: str = "",
                estimated_cost=None) -> int:
        if qty < 0:
            raise ValueError("qty must be >= 0")
        with self._lock:
            cur = self.db.execute(
                "insert into po(asin,qty,risk,status,created,supplier,estimated_cost) "
                "values(?,?,?,?,?,?,?)",
                (asin, int(qty), risk, "proposed", time.time(), supplier, estimated_cost))
            self.db.commit()
            return cur.lastrowid

    def find_open_proposal(self, asin: str):
        """Existing undecided proposal for a product, if any (dedupe reruns)."""
        with self._lock:
            row = self.db.execute(
                "select * from po where asin=? and status='proposed' order by id desc limit 1",
                (asin,)).fetchone()
        return self._row(row) if row else None

    def get(self, po_id: int):
        with self._lock:
            row = self.db.execute("select * from po where id=?", (po_id,)).fetchone()
        if row is None:
            raise KeyError(f"purchase order {po_id} not found")
        return self._row(row)

    def list_pos(self, status: str = None) -> list:
        query = "select * from po"
        params = ()
        if status:
            query += " where status=?"
            params = (status,)
        query += " order by id desc"
        with self._lock:
            rows = self.db.execute(query, params).fetchall()
        return [self._row(r) for r in rows]

    @staticmethod
    def _row(row) -> dict:
        data = dict(row)
        data["created_at"] = _iso(data.get("created"))
        data["decided_at_iso"] = _iso(data.get("decided_at"))
        return data

    def status(self, po_id: int) -> str:
        return self.get(po_id)["status"]

    def transition(self, po_id: int, new: str, by: str = "", note: str = "") -> None:
        with self._lock:
            row = self.db.execute("select status from po where id=?", (po_id,)).fetchone()
            if row is None:
                raise KeyError(f"purchase order {po_id} not found")
            cur = row[0]
            if new not in ALLOWED.get(cur, set()):
                raise ValueError(f"illegal transition {cur} -> {new}")
            if new in ("approved", "rejected") and not by.strip():
                raise ValueError("a named human must make the decision")
            self.db.execute(
                "update po set status=?, decided_by=coalesce(nullif(?,''),decided_by), "
                "decided_at=case when ? in ('approved','rejected') then ? else decided_at end, "
                "note=coalesce(nullif(?,''),note) where id=?",
                (new, by.strip(), new, time.time(), note.strip(), po_id))
            self.db.commit()

    def approve(self, po_id, by, note=""):
        self.transition(po_id, "approved", by, note)

    def reject(self, po_id, by, note=""):
        self.transition(po_id, "rejected", by, note)

    def log(self, po_id):
        self.transition(po_id, "logged")

    def all_statuses(self) -> list:
        with self._lock:
            return [r[0] for r in self.db.execute("select status from po order by id")]

    def close(self):
        with self._lock:
            self.db.close()

    # --- alert idempotency ----------------------------------------------
    def last_alert(self, asin: str):
        with self._lock:
            r = self.db.execute("select max(sent_at) from alerts where asin=?", (asin,)).fetchone()
        return r[0]

    def record_alert(self, asin: str, now: float) -> None:
        with self._lock:
            self.db.execute("insert into alerts values(?,?)", (asin, now))
            self.db.commit()

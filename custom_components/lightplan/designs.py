"""The designs, their earlier versions and imported 3D models, in one SQLite file.

A design is kept exactly as the app sent it (compressed) and never rewritten, so an old one opens the
same way an old file does. Tables and columns are only ever added: what people saved must keep opening.
"""

from __future__ import annotations

from contextlib import closing
import json
import secrets
import sqlite3
import threading
import time

QUOTA = 500_000_000
DAY = 86_400_000


class Refused(Exception):
    """A request that cannot be done, with a message for the user."""

    def __init__(self, status: int, code: str, message: str, **extra) -> None:
        super().__init__(message)
        self.status, self.code, self.extra = status, code, extra


def now() -> int:
    """Milliseconds, as in the browser."""
    return int(time.time() * 1000)


def gone() -> Refused:
    return Refused(404, "gone", "This design no longer exists.")


def locked(method):
    """One call at a time, and all of it or nothing."""

    def call(self, *args):
        with self.lock, self.db:
            return method(self, *args)

    return call


class Designs:
    """Every method runs in an executor thread."""

    def __init__(self, path: str) -> None:
        self.path, self.lock, self.db = path, threading.Lock(), None

    def open(self) -> None:
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.db:
            for table in (
                "plans(id TEXT PRIMARY KEY, name TEXT, v INTEGER, rev INTEGER, refs TEXT, created INTEGER, saved INTEGER, body BLOB, stamp TEXT)",
                "versions(n INTEGER PRIMARY KEY AUTOINCREMENT, plan TEXT, name TEXT, v INTEGER, refs TEXT, saved INTEGER, made INTEGER, body BLOB)",
                "models(sha TEXT PRIMARY KEY, made INTEGER, data BLOB)",
            ):
                self.db.execute(f"CREATE TABLE IF NOT EXISTS {table}")

    def close(self) -> None:
        with self.lock:
            self.db.close()

    def one(self, query: str, *args):
        with closing(self.db.execute(query, args)) as cursor:
            return cursor.fetchone()

    def used(self) -> int:
        pages, free, size = (self.one(f"PRAGMA {p}")[0] for p in ("page_count", "freelist_count", "page_size"))
        return (pages - free) * size

    def room(self, size: int) -> None:
        if self.used() + size > QUOTA:
            raise Refused(507, "full", "LightPlan's storage is full. Delete designs you no longer need.")

    def check(self, refs: list[str]) -> None:
        if missing := [ref for ref in refs if not self.one("SELECT 1 FROM models WHERE sha=?", ref)]:
            raise Refused(409, "models", "Models are missing.", missing=missing)

    @locked
    def list(self) -> dict:
        plans = []
        for row in self.db.execute("SELECT id,name,saved,created,rev,LENGTH(body) size,refs FROM plans ORDER BY saved DESC").fetchall():
            plan = dict(row)
            for ref in json.loads(plan.pop("refs")):
                if model := self.one("SELECT LENGTH(data) FROM models WHERE sha=?", ref):
                    plan["size"] += model[0]
            plans.append(plan)
        return {"plans": plans, "quota": QUOTA, "used": self.used()}

    @locked
    def read(self, plan: str) -> tuple[str, int, bytes]:
        if not (row := self.one("SELECT name,rev,body FROM plans WHERE id=?", plan)):
            raise gone()
        return tuple(row)

    def _add(self, name: str, v: int, refs: list[str], body: bytes) -> dict:
        self.check(refs)
        self.room(len(body))
        plan, at = secrets.token_urlsafe(9), now()
        self.db.execute(
            "INSERT INTO plans(id,name,v,rev,refs,created,saved,body) VALUES(?,?,?,1,?,?,?,?)",
            (plan, name, v, json.dumps(refs), at, at, body),
        )
        return {"id": plan, "rev": 1}

    @locked
    def add(self, meta: dict, body: bytes) -> dict:
        return self._add(meta["name"], meta["v"], meta["refs"], body)

    @locked
    def save(self, plan: str, meta: dict, body: bytes) -> dict:
        """Save over a design, unless another device saved since `base`. See worker/plans.js for `stamp` and `sent`."""
        if not (row := self.one("SELECT rev,v,saved,stamp FROM plans WHERE id=?", plan)):
            raise gone()
        if row["rev"] != meta["base"] and not meta["force"] and not (row["stamp"] and row["stamp"] in meta["sent"]):
            raise Refused(409, "conflict", "This design was changed on another device.", rev=row["rev"], saved=row["saved"])
        self.check(meta["refs"])
        self.room(len(body))
        last = self.one("SELECT MAX(made) FROM versions WHERE plan=?", plan)[0] or 0
        if meta["force"] or row["v"] != meta["v"] or now() - last > 600_000:
            self.keep(plan)
        self.db.execute(
            "UPDATE plans SET name=?,v=?,rev=rev+1,refs=?,saved=?,body=?,stamp=? WHERE id=?",
            (meta["name"], meta["v"], json.dumps(meta["refs"]), now(), body, meta["stamp"], plan),
        )
        return {"id": plan, "rev": row["rev"] + 1}

    def keep(self, plan: str) -> None:
        """Set the current state aside. Kept: the last 10 versions, and one a day for 30 earlier days."""
        self.db.execute(
            "INSERT INTO versions(plan,name,v,refs,saved,made,body) SELECT id,name,v,refs,saved,?,body FROM plans WHERE id=?",
            (now(), plan),
        )
        days: set[int] = set()
        for row in self.db.execute("SELECT n,saved FROM versions WHERE plan=? ORDER BY n DESC", (plan,)).fetchall()[10:]:
            if (day := row["saved"] // DAY) in days or len(days) >= 30:
                self.db.execute("DELETE FROM versions WHERE n=?", (row["n"],))
            days.add(day)
        self.sweep()

    def sweep(self) -> None:
        """Remove models nothing uses. Fresh ones stay: their design may still be on its way."""
        used = {ref for row in self.db.execute("SELECT refs FROM plans UNION ALL SELECT refs FROM versions").fetchall() for ref in json.loads(row[0])}
        for (sha,) in self.db.execute("SELECT sha FROM models WHERE made<?", (now() - 3_600_000,)).fetchall():
            if sha not in used:
                self.db.execute("DELETE FROM models WHERE sha=?", (sha,))

    @locked
    def rename(self, plan: str, name: str) -> dict:
        if not self.db.execute("UPDATE plans SET name=?,rev=rev+1,stamp=NULL WHERE id=?", (name, plan)).rowcount:
            raise gone()
        return {"rev": self.one("SELECT rev FROM plans WHERE id=?", plan)[0]}

    @locked
    def copy(self, plan: str) -> dict:
        if not (row := self.one("SELECT * FROM plans WHERE id=?", plan)):
            raise gone()
        return self._add(f"{row['name']} copy"[:200], row["v"], json.loads(row["refs"]), row["body"])

    @locked
    def remove(self, plan: str) -> dict:
        self.db.execute("DELETE FROM plans WHERE id=?", (plan,))
        self.db.execute("DELETE FROM versions WHERE plan=?", (plan,))
        self.sweep()
        return {}

    @locked
    def versions(self, plan: str) -> dict:
        rows = self.db.execute("SELECT n,name,saved,LENGTH(body) size FROM versions WHERE plan=? ORDER BY n DESC", (plan,))
        return {"versions": [dict(row) for row in rows.fetchall()]}

    @locked
    def restore(self, plan: str, number: int) -> dict:
        if not (old := self.one("SELECT * FROM versions WHERE plan=? AND n=?", plan, number)):
            raise gone()
        self.room(len(old["body"]))
        self.keep(plan)
        self.db.execute(
            "UPDATE plans SET name=?,v=?,refs=?,body=?,rev=rev+1,stamp=NULL,saved=? WHERE id=?",
            (old["name"], old["v"], old["refs"], old["body"], now(), plan),
        )
        return {}

    @locked
    def put_model(self, sha: str, data: bytes) -> dict:
        if not self.one("SELECT 1 FROM models WHERE sha=?", sha):
            self.room(len(data))
            self.db.execute("INSERT INTO models VALUES(?,?,?)", (sha, now(), data))
        return {}

    @locked
    def get_model(self, sha: str) -> bytes:
        if not (row := self.one("SELECT data FROM models WHERE sha=?", sha)):
            raise Refused(404, "none", "Not found.")
        return row[0]

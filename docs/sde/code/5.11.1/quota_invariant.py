"""Atomic tenant byte accounting, accepted content, and replay identity in SQLite."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


class QuotaExceeded(ValueError):
    pass


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE quota(tenant TEXT PRIMARY KEY NOT NULL,
            used INTEGER NOT NULL CHECK(used>=0),
            maximum INTEGER NOT NULL CHECK(maximum>=used));
        CREATE TABLE accepted(tenant TEXT NOT NULL,request TEXT NOT NULL,
            document TEXT NOT NULL,digest TEXT NOT NULL,body BLOB NOT NULL,
            PRIMARY KEY(tenant,request),FOREIGN KEY(tenant) REFERENCES quota(tenant));
        INSERT INTO quota VALUES('acme',0,1000),('beta',0,1000);
        """)


def accept(path, tenant, request, document, body, fail=False):
    if (not all(isinstance(value, str) and value for value in (tenant, request, document))
            or not isinstance(body, bytes) or not body):
        raise ValueError("scoped identities and nonempty bytes required")
    digest = sha256(body).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT document,digest,body FROM accepted WHERE tenant=? AND request=?",
                           (tenant, request)).fetchone()
        if prior is not None:
            if prior != (document, digest, body):
                raise ValueError("request identity conflict")
            return tenant, request
        changed = db.execute("UPDATE quota SET used=used+? "
                             "WHERE tenant=? AND used+?<=maximum",
                             (len(body), tenant, len(body))).rowcount
        if changed != 1:
            raise QuotaExceeded("unknown tenant or insufficient quota")
        if fail:
            raise RuntimeError("injected failure after reservation")
        db.execute("INSERT INTO accepted VALUES(?,?,?,?,?)",
                   (tenant, request, document, digest, body))
        return tenant, request


def check(path):
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("""SELECT q.tenant,q.used,q.maximum,COALESCE(SUM(length(a.body)),0)
            FROM quota q LEFT JOIN accepted a ON a.tenant=q.tenant
            GROUP BY q.tenant,q.used,q.maximum""").fetchall()
        assert all(0 <= used <= maximum and used == stored
                   for tenant, used, maximum, stored in rows)
        return {tenant: used for tenant, used, maximum, stored in rows}


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "quota.db"
        setup(path)
        def contender(number):
            try:
                return accept(path, "acme", str(number), f"doc-{number}", b"a" * 700)
            except QuotaExceeded:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(contender, range(2)))
        assert sum(result is not None for result in results) == 1
        winner = next(result[1] for result in results if result is not None)
        assert accept(path, "acme", winner, f"doc-{winner}", b"a" * 700) == ("acme", winner)
        assert check(path)["acme"] == 700
        try:
            accept(path, "acme", winner, f"doc-{winner}", b"b" * 700)
        except ValueError:
            pass
        else:
            raise AssertionError("equal-size changed content accepted as replay")
        try:
            accept(path, "acme", "failed", "other", b"x" * 100, fail=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError("injected failure missing")
        assert check(path)["acme"] == 700
        accept(path, "beta", winner, "same-local-name", b"z" * 900)
        assert check(path) == {"acme": 700, "beta": 900}
    print("two 700-byte contenders: one accepted; replay, conflict, rollback, tenant checks passed")

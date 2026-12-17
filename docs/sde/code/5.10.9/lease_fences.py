"""SQLite-backed lease generations and recipient high-water fencing; logical seconds."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE lease(scope TEXT PRIMARY KEY NOT NULL,token INTEGER NOT NULL,
                           owner TEXT,expires INTEGER NOT NULL);
        CREATE TABLE resource(scope TEXT PRIMARY KEY NOT NULL,fence INTEGER NOT NULL,value TEXT);
        INSERT INTO lease VALUES('acme/index',0,NULL,0);
        INSERT INTO resource VALUES('acme/index',0,'initial');
        """)


def acquire(path, scope, owner, now, duration=10):
    if not owner or type(duration) is not int or duration <= 0:
        raise ValueError("owner and positive integer duration required")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        token, current, expires = db.execute(
            "SELECT token,owner,expires FROM lease WHERE scope=?", (scope,)).fetchone()
        if current is not None and now < expires:
            return None
        token += 1
        db.execute("UPDATE lease SET token=?,owner=?,expires=? WHERE scope=?",
                   (token, owner, now + duration, scope))
        return token


def renew(path, scope, owner, token, now, duration=10):
    if type(duration) is not int or duration <= 0:
        raise ValueError("positive integer duration required")
    with closing(sqlite3.connect(path)) as db, db:
        changed = db.execute("""UPDATE lease SET expires=?
            WHERE scope=? AND owner=? AND token=? AND expires>?""",
            (now + duration, scope, owner, token, now)).rowcount
        return changed == 1


def release(path, scope, owner, token):
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute("UPDATE lease SET owner=NULL,expires=0 "
                          "WHERE scope=? AND owner=? AND token=?",
                          (scope, owner, token)).rowcount == 1


def publish(path, scope, token, value):
    if type(token) is not int or token <= 0:
        raise ValueError("positive authority generation required")
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute("UPDATE resource SET fence=?,value=? "
                          "WHERE scope=? AND fence<=?",
                          (token, value, scope, token)).rowcount == 1


def read(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT fence,value FROM resource WHERE scope='acme/index'").fetchone()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "state.db"
        setup(path)
        old = acquire(path, "acme/index", "A", 0)
        assert old == 1 and acquire(path, "acme/index", "B", 9) is None
        new = acquire(path, "acme/index", "B", 10)
        assert new == 2
        assert not renew(path, "acme/index", "A", old, 10)
        assert not release(path, "acme/index", "A", old)
        assert publish(path, "acme/index", old, "old before new fence arrives")
        assert publish(path, "acme/index", new, "current")
        assert not publish(path, "acme/index", old, "late old")
        assert read(path) == (2, "current")
        assert publish(path, "acme/index", new, "same epoch second write")
        assert read(path) == (2, "same epoch second write")
        assert renew(path, "acme/index", "B", new, 19, 10)
        assert acquire(path, "acme/index", "C", 20) is None
        assert release(path, "acme/index", "B", new)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:
            attempts = list(pool.map(lambda i: acquire(path, "acme/index", str(i), 21), range(4)))
        assert sum(token is not None for token in attempts) == 1
        assert next(token for token in attempts if token is not None) == 3
    print("expiry equality, owner-safe renew/release, persisted high-water fencing passed")
    print("old write before new fence remains possible; same-epoch writes need more rules")

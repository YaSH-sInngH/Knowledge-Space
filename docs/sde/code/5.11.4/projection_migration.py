"""Actual local expand/backfill/read-cutover with version guards and reversible routing."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE source(tenant TEXT NOT NULL,document TEXT NOT NULL,version INTEGER NOT NULL,
            title TEXT NOT NULL,deleted INTEGER NOT NULL,PRIMARY KEY(tenant,document));
        CREATE TABLE control(tenant TEXT PRIMARY KEY NOT NULL,
            minimum_writer INTEGER NOT NULL,use_projection INTEGER NOT NULL);
        INSERT INTO source VALUES('acme','manual',1,'Manual',0),
                                 ('beta','manual',1,'Beta manual',0);
        INSERT INTO control VALUES('acme',1,0),('beta',1,0);
        """)


def expand(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TABLE projection(tenant TEXT NOT NULL,document TEXT NOT NULL,
            version INTEGER NOT NULL,title TEXT NOT NULL,normalized TEXT NOT NULL,
            deleted INTEGER NOT NULL,PRIMARY KEY(tenant,document))""")


def snapshot(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT tenant,document,version,title,deleted FROM source").fetchall()


def merge(db, row):
    tenant, document, version, title, deleted = row
    wanted = (version, title, title.casefold(), deleted)
    prior = db.execute("SELECT version,title,normalized,deleted FROM projection "
                       "WHERE tenant=? AND document=?", (tenant, document)).fetchone()
    if prior is not None and prior[0] == version and prior != wanted:
        raise ValueError("same version with different projection meaning")
    db.execute("""INSERT INTO projection VALUES(?,?,?,?,?,?)
        ON CONFLICT(tenant,document) DO UPDATE SET version=excluded.version,
        title=excluded.title,normalized=excluded.normalized,deleted=excluded.deleted
        WHERE excluded.version>projection.version""", (tenant, document, *wanted))


def backfill(path, rows):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            merge(db, row)


def write(path, tenant, document, title, deleted, binary_version, expected_version):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        minimum = db.execute("SELECT minimum_writer FROM control WHERE tenant=?", (tenant,)).fetchone()[0]
        if binary_version < minimum:
            raise PermissionError("legacy writer fenced")
        changed = db.execute("UPDATE source SET version=version+1,title=?,deleted=? "
                             "WHERE tenant=? AND document=? AND version=?",
                             (title, int(deleted), tenant, document, expected_version)).rowcount
        if changed != 1:
            raise ValueError("source version conflict")
        if binary_version >= 2:
            merge(db, (tenant, document, expected_version + 1, title, int(deleted)))


def fence_legacy(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE control SET minimum_writer=2")


def switch_reads(path, tenant, use_projection):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        minimum = db.execute("SELECT minimum_writer FROM control WHERE tenant=?", (tenant,)).fetchone()[0]
        if use_projection:
            source = db.execute("SELECT document,version,title,deleted FROM source WHERE tenant=?",
                                (tenant,)).fetchall()
            expected = {document: (version, title, title.casefold(), deleted)
                        for document, version, title, deleted in source}
            actual = {row[0]: row[1:] for row in db.execute(
                "SELECT document,version,title,normalized,deleted FROM projection WHERE tenant=?", (tenant,))}
            if minimum < 2 or actual != expected:
                raise ValueError("writers or projection not ready")
        db.execute("UPDATE control SET use_projection=? WHERE tenant=?", (int(use_projection), tenant))


def read(path, tenant, document):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN")
        enabled = db.execute("SELECT use_projection FROM control WHERE tenant=?", (tenant,)).fetchone()[0]
        source = db.execute("SELECT version,title,deleted FROM source WHERE tenant=? AND document=?",
                            (tenant, document)).fetchone()
        if source is None or source[2]:
            raise LookupError("current source unavailable")
        if not enabled:
            return source[1]
        projected = db.execute("SELECT version,title,deleted FROM projection WHERE tenant=? AND document=?",
                               (tenant, document)).fetchone()
        if projected != source:
            raise RuntimeError("projection not current")
        return projected[1]


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "migration.db"
        setup(path)
        expand(path)
        old_copy = snapshot(path)
        write(path, "acme", "manual", "Updated", False, 2, 1)
        backfill(path, old_copy)
        assert read(path, "acme", "manual") == "Updated"
        try:
            switch_reads(path, "acme", True)
        except ValueError:
            pass
        else:
            raise AssertionError("cutover allowed unfenced old writers")
        write(path, "beta", "manual", "Legacy update", False, 1, 1)
        fence_legacy(path)
        switch_reads(path, "acme", True)
        try:
            switch_reads(path, "beta", True)
        except ValueError:
            pass
        else:
            raise AssertionError("stale projection accepted for cutover")
        backfill(path, snapshot(path))
        switch_reads(path, "beta", True)
        assert read(path, "beta", "manual") == "Legacy update"
        write(path, "acme", "manual", "Deleted", True, 2, 2)
        backfill(path, old_copy)
        try:
            read(path, "acme", "manual")
        except LookupError:
            pass
        else:
            raise AssertionError("deleted source resurrected")
        try:
            write(path, "beta", "manual", "Old binary", False, 1, 2)
        except PermissionError:
            pass
        else:
            raise AssertionError("legacy writer survived fence")
        switch_reads(path, "beta", False)
        write(path, "beta", "manual", "After rollback", False, 2, 2)
        assert read(path, "beta", "manual") == "After rollback"
        switch_reads(path, "beta", True)
        assert read(path, "beta", "manual") == "After rollback"
        try:
            backfill(path, [("beta", "manual", 3, "Conflicting same version", 0)])
        except ValueError:
            pass
        else:
            raise AssertionError("equal-version conflicting meaning accepted")
        try:
            write(path, "beta", "manual", "Stale edit", False, 2, 2)
        except ValueError:
            pass
        else:
            raise AssertionError("stale expected version accepted")
        assert read(path, "beta", "manual") == "After rollback"
    print("stale backfill cannot overwrite live state or tombstone; incomplete cutover refused")
    print("legacy writer fenced; read-route rollback and recutover preserve new writes")

"""Real process exits across three local SQLite authorities; no actual message broker."""
from contextlib import closing
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

EVENT = "acme/export/7"
PAYLOAD = "revision=2"
STAGES = ("before_commit", "after_commit", "after_publish", "after_mark",
          "before_consumer_commit", "after_consumer_commit", "after_ack")


def setup(root):
    schemas = {
        "source": """CREATE TABLE domain(id TEXT PRIMARY KEY NOT NULL,payload TEXT NOT NULL);
            CREATE TABLE outbox(id TEXT PRIMARY KEY NOT NULL,payload TEXT NOT NULL,sent INTEGER NOT NULL);""",
        "broker": """CREATE TABLE messages(delivery INTEGER PRIMARY KEY,id TEXT NOT NULL,
            payload TEXT NOT NULL,acked INTEGER NOT NULL);""",
        "consumer": """CREATE TABLE inbox(id TEXT PRIMARY KEY NOT NULL,payload TEXT NOT NULL);
            CREATE TABLE effects(id TEXT PRIMARY KEY NOT NULL,payload TEXT NOT NULL);"""}
    for name, schema in schemas.items():
        with closing(sqlite3.connect(root / f"{name}.db")) as db:
            db.executescript(schema)


def crash(stage, point):
    if stage == point:
        os._exit(41)


def produce(root, stage):
    with closing(sqlite3.connect(root / "source.db")) as db, db:
        db.execute("INSERT INTO domain VALUES(?,?)", (EVENT, PAYLOAD))
        db.execute("INSERT INTO outbox VALUES(?,?,0)", (EVENT, PAYLOAD))
        crash(stage, "before_commit")
    crash(stage, "after_commit")


def relay(root, stage=None):
    with closing(sqlite3.connect(root / "source.db")) as source:
        pending = source.execute("SELECT id,payload FROM outbox WHERE sent=0").fetchall()
        for identity, payload in pending:
            with closing(sqlite3.connect(root / "broker.db")) as broker, broker:
                broker.execute("INSERT INTO messages(id,payload,acked) VALUES(?,?,0)",
                               (identity, payload))
            crash(stage, "after_publish")
            with source:
                source.execute("UPDATE outbox SET sent=1 WHERE id=?", (identity,))
            crash(stage, "after_mark")


def consume(root, stage=None):
    with closing(sqlite3.connect(root / "broker.db")) as broker:
        deliveries = broker.execute(
            "SELECT delivery,id,payload FROM messages WHERE acked=0 ORDER BY delivery").fetchall()
        for delivery, identity, payload in deliveries:
            with closing(sqlite3.connect(root / "consumer.db")) as consumer, consumer:
                consumer.execute("BEGIN IMMEDIATE")
                prior = consumer.execute("SELECT payload FROM inbox WHERE id=?", (identity,)).fetchone()
                if prior is None:
                    consumer.execute("INSERT INTO inbox VALUES(?,?)", (identity, payload))
                    consumer.execute("INSERT INTO effects VALUES(?,?)", (identity, payload))
                elif prior[0] != payload:
                    raise ValueError("event identity conflict")
                crash(stage, "before_consumer_commit")
            crash(stage, "after_consumer_commit")
            with broker:
                broker.execute("UPDATE messages SET acked=1 WHERE delivery=?", (delivery,))
            crash(stage, "after_ack")


def count(root, name, query):
    with closing(sqlite3.connect(root / f"{name}.db")) as db:
        return db.execute(query).fetchone()[0]


def verify(stage):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        setup(root)
        child = subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()),
                                "--child", str(root), stage], capture_output=True, timeout=15)
        assert child.returncode == 41, (stage, child.returncode, child.stderr)
        accepted = 0 if stage == "before_commit" else 1
        assert count(root, "source", "SELECT count(*) FROM domain") == accepted
        assert count(root, "source", "SELECT count(*) FROM outbox") == accepted
        expected_effect = int(stage in ("after_consumer_commit", "after_ack"))
        assert count(root, "consumer", "SELECT count(*) FROM effects") == expected_effect
        expected_pending = int(stage not in ("before_commit", "after_commit", "after_ack"))
        assert count(root, "broker", "SELECT count(*) FROM messages WHERE acked=0") == expected_pending
        relay(root)
        consume(root)
        assert count(root, "source", "SELECT count(*) FROM outbox WHERE sent=0") == 0
        assert count(root, "broker", "SELECT count(*) FROM messages WHERE acked=0") == 0
        assert count(root, "consumer", "SELECT count(*) FROM inbox") == accepted
        assert count(root, "consumer", "SELECT count(*) FROM effects") == accepted
        if stage == "after_publish":
            assert count(root, "broker", "SELECT count(*) FROM messages") == 2
        print(stage, "->", accepted, "accepted domain operation and consumer effect")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--child":
        root, stage = Path(sys.argv[2]), sys.argv[3]
        produce(root, stage)
        relay(root, stage)
        consume(root, stage)
        raise AssertionError("requested crash point was not reached")
    for stage in STAGES:
        verify(stage)
    print("7 real process-exit schedules recovered; broker model may duplicate deliveries")

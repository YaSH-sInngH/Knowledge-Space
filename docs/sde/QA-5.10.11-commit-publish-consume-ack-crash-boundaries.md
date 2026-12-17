<a id="topic-5-10-11"></a>
# 5.10.11 Trace commit, publish, consume, and acknowledgement crash boundaries

Acme's export is recorded successfully, but its “ready” event never reaches the consumer. A developer moves publishing before the database commit; now an event can announce an export whose transaction rolls back. Later, a successful consumer is redelivered the same event after a lost acknowledgement. We need to draw every retained decision and test what survives a process dying between them.

## 5.10.11.1 Draw three authorities instead of one optimistic arrow

The **producer** owns the export transaction. A **relay** moves retained outgoing intent to a message system. The **consumer** owns a local projection effect. An **acknowledgement** tells the message system that a delivery may be considered handled under its protocol; it is not the consumer transaction itself.

An **outbox** is outgoing intent stored in the same transaction as the producer's domain change. An **inbox** retains received logical identities in the same transaction as a consumer's local effect. [5.4.3](QA-5.4.3-outbox-pattern-and-enqueue-before-commit-race.md#topic-5-4-3) and [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4) developed those mechanisms. Here we trace their combined boundaries and terminate real child processes at the gaps.

```text
source DB           broker model          consumer DB
 domain + outbox -> accepted delivery -> inbox + effect
       commit           publish              commit
       sent mark                          broker ack
```

Each column has an independent commit. The script uses three SQLite files to model those authorities. The middle file is a durable local message-store model, not a RabbitMQ server or a claim about its network protocol. Separate files prevent a convenient local transaction from accidentally making all three stages atomic.

## 5.10.11.2 Stop before the first commit

The producer inserts its domain row and outbox row inside one transaction. The first fault point calls `os._exit(41)` before that transaction commits. This ends the child immediately without normal Python cleanup. The parent opens the database again and expects both rows absent.

The partial producer sequence is:

```python
db.execute("INSERT INTO domain VALUES(?,?)", (EVENT, PAYLOAD))
db.execute("INSERT INTO outbox VALUES(?,?,0)", (EVENT, PAYLOAD))
crash(stage, "before_commit")
```

`EVENT` is the scoped logical identity `acme/export/7`; `PAYLOAD` is `revision=2`. The two inserts describe one accepted domain operation and its future announcement. The unsent flag 0 belongs to relay progress, not to whether the domain fact committed.

At this early exit, recovery has no accepted operation to publish. The parent deliberately does not create a new producer request. A real caller could retry the original logical identity under its request protocol; the absence of a returned success alone would not reveal whether the commit occurred.

## 5.10.11.3 Stop after commit and let retained intent drive recovery

At the second fault point, the source transaction has committed but the relay has not published. The parent sees one domain row and one unsent outbox row. It can run the relay without asking the original client to resubmit business work.

This is the reason for the outbox: the obligation to publish survives the producer process. Publishing first would allow an event for a nonexistent domain fact. Publishing only in a callback after commit without retained intent can lose the obligation when the process stops at this exact boundary.

The relay scans unsent rows, commits a delivery into the broker-model file, then marks the source row sent in a separate transaction. In a real broker adapter, that mark follows the required acceptance evidence, such as a suitable publisher confirm, plus any routing/durability requirements of the chosen queue setup. A socket write returning is not automatically that evidence.

## 5.10.11.4 Stop between broker acceptance and the sent mark

At `after_publish`, one broker-model delivery exists, while the source row remains unsent. Recovery publishes it again and therefore creates two delivery rows with the same logical event identity. That duplicate is intentional: the relay cannot atomically know both authorities' states from its source marker alone.

The partial gap is:

```python
# Independent broker transaction has committed here.
crash(stage, "after_publish")
with source:
    source.execute("UPDATE outbox SET sent=1 WHERE id=?", (identity,))
```

A real publisher that loses a confirm can face the same uncertainty. Retry under retained logical identity rather than inventing a new event. The consumer must tolerate both duplicate transport delivery and repeated publication. A broker delivery number locates one delivery attempt; it is not the business event identity.

At `after_mark`, the sent marker and one accepted delivery survive. Recovery finds no need to publish again. A sent marker therefore means the relay obtained its defined broker acceptance evidence; it does not mean a consumer has applied the event.

## 5.10.11.5 Stop around the consumer's effect

The consumer begins its own transaction and reads the inbox identity. If absent, it inserts both inbox and effect. If present with matching payload, it skips the effect. A conflicting payload under the retained identity raises instead of being mistaken for a harmless retry.

The partial new-event path is:

```python
if prior is None:
    consumer.execute("INSERT INTO inbox VALUES(?,?)", (identity, payload))
    consumer.execute("INSERT INTO effects VALUES(?,?)", (identity, payload))
```

At `before_consumer_commit`, the immediate child exit leaves neither insert committed, and the broker delivery remains unacknowledged. Recovery processes it normally. At `after_consumer_commit`, both inserts survive while the delivery remains unacknowledged. Redelivery finds the inbox receipt and avoids another effect.

Only then does the consumer acknowledge that delivery in the broker model. At `after_ack`, both the committed effect and acknowledged delivery survive, so no further handling is required. Acknowledging first would make the broker free to discard the only remaining obligation before the effect exists.

## 5.10.11.6 Interpret the recovered states

| Exit point | Retained evidence | Recovery |
| --- | --- | --- |
| Before source commit | No accepted domain fact | No automatic publication |
| After source commit | Unsent outbox | Publish retained intent |
| After publish | Broker delivery, outbox still unsent | Republish same logical event |
| After sent mark | Accepted delivery | Consume it |
| Before consumer commit | Unacknowledged delivery, no effect | Process again |
| After consumer commit | Inbox and effect, delivery still pending | Skip effect and acknowledge |
| After acknowledgement | Effect and handled delivery | No repeated effect |

The successful final state is one local consumer effect for each committed source operation. This is a boundary-specific property from the source/inbox protocol and retained data. The code does not prove that every external effect in a handler is idempotent; [5.10.10](QA-5.10.10-limits-of-distributed-lock-side-effect-safety.md#topic-5-10-10) explains the independent provider gap.

The model has one tenant-qualified identity and no competing relay owners. Production implementations additionally need scoped uniqueness, claim/retry ownership, bounded backlog, poison-event handling, schema compatibility, and authorized serving of private results. A dead-letter queue, a retained place for failed deliveries, records an unresolved obligation; moving a message there does not mean the business operation completed.

## 5.10.11.7 Execute seven real process exits

Python 3.13 standard library and SQLite support are sufficient. Each case creates a separate temporary directory and starts this saved file in child mode through `subprocess.run`. It passes a fixed stage name, expects exit code 41, inspects surviving rows, then runs relay and consumer recovery. No shell interpolation, external broker, or provider operation is involved.

Unlike a raised exception, `os._exit` skips context-manager cleanup, exercising database transaction recovery after abrupt process termination. This remains a local process-failure test; it does not simulate a machine losing power, corrupt storage, a broker quorum failing, or network partitions. The fixture's finally-style parent cleanup removes only its own temporary files after the checks.

Runnable file: [crash_boundaries.py](code/5.10.11/crash_boundaries.py). From `docs/sde`, run `python code/5.10.11/crash_boundaries.py`. The complete saved file follows.

```python file=crash_boundaries.py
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
```

## 5.10.11.8 Try moving acknowledgement earlier

Exercise: acknowledge the broker delivery before the consumer transaction commits, then stop the child at `before_consumer_commit`. Which retained obligation remains to force recovery? Next move the outbox sent mark before broker acceptance and analyze the analogous producer failure.

Solution: the early acknowledgement removes the broker's retry obligation while the consumer transaction rolls back, so the effect can be lost. The early sent mark similarly suppresses relay retry even though no delivery exists. Correct sequencing keeps recoverable intent until the next authority supplies the evidence needed to discharge it.

For a second variation, add a real external email inside the consumer transaction and repeat `after_consumer_commit`. Database inbox deduplication alone cannot undo a send performed before a rolled-back consumer commit. Give that effect its own recoverable intent and receiver identity instead of expanding the database transaction's claimed scope.

A crash matters because it separates a fact that happened from the next record that says it happened. Preserve intent until the next boundary is evidenced, and make replay consult retained identity before repeating an effect.

## Sources

- [AWS Transactional Outbox Pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Atomic domain/outbox handoff and duplicate-aware consumers.
- [RabbitMQ 4.4 Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms) — Publisher acceptance evidence and consumer acknowledgements cover separate communication boundaries; no RabbitMQ server is used in this fixture.
- [SQLite Transaction Documentation](https://www.sqlite.org/lang_transaction.html) — Local commit/rollback and write transaction behavior underlying the actual process-exit checks.
- [Python 3.13 os._exit](https://docs.python.org/3.13/library/os.html#os._exit) — Immediate process exit without normal cleanup, as used at each injected boundary.

Verified on: 2026-12-17

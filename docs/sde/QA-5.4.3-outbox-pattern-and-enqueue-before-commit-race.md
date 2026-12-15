<a id="topic-5-4-3"></a>
# 5.4.3 Outbox pattern and enqueue-before-commit race

Guide inserts an accepted revision and sends its ingestion job to a queue while the database transaction is still open. The worker is quick: it receives the message, queries the database, and finds no job. Retrying later might hide the symptom, but the original transaction might also roll back. Queue speed has exposed a missing atomicity boundary.

## 5.4.3.1 Execute the tempting order before replacing it

A database transaction hides uncommitted changes from ordinary independent readers under the isolation used here. A queue publication has its own acceptance boundary. Putting the publication statement between SQL statements does not enroll it in the SQL transaction.

```text
API database: insert job 1 ----- rollback
transport:           publish job 1 -> delivery survives
worker read:             job 1 absent
```

The first part of our experiment performs exactly that order with two independent SQLite files. A second connection observes no job before the API raises an exception. The transport's committed delivery remains after the business rollback. A worker that treats the message as proof of committed acceptance can therefore perform unauthorized-by-state work.

Publishing after commit reverses the risk. Now job acceptance survives, but a process crash before publication can strand it without a queue message. A transaction callback such as “publish on commit” fixes early visibility but not the crash gap after commit unless the publication obligation is also retained. The [4.8.1 outbox lesson](QA-4.8.1-transactional-outbox-and-inbox.md#topic-4-8-1) introduced that obligation; here we isolate the race and both independent commits.

## 5.4.3.2 Record the promise in the accepting transaction

An **outbox** is retained publication intent stored with the domain change. Insert the accepted job and its immutable event in the same local transaction:

```python
with db:
    db.execute('INSERT INTO jobs VALUES (?,?,?)', (job, 'Acme', 2))
    db.execute('INSERT INTO outbox(event,job) VALUES (?,?)',
               (f'accepted:{job}', job))
```

This partial fragment from `accept` makes two facts inseparable: job 3 was accepted, and event `accepted:3` must be published. Failure rolls back both. Success commits both before a separate relay can discover the outbox row. In a complete Guide acceptance, the immutable revision, job, request receipt, and publication intent participate in the corresponding authoritative transaction; this fixture reduces them to job and event.

The event contains trusted identity selected by the producer. A consumer must not accept arbitrary tenant or destination fields from an untrusted source. Minimal metadata also reduces private-content exposure: a job ID and revision reference can be preferable to copying document text into retained transport payloads.

## 5.4.3.3 Recover relay progress without inventing unique delivery

A **relay** discovers pending outbox rows and publishes them. Read a pending row without holding the business transaction open across network work, publish it under its stable event identity, then record sent progress only after the chosen transport acceptance condition succeeds.

The partial ordering is:

```python
publish(transport, *row)
if lose_progress:
    raise RuntimeError('publication succeeded; source progress missing')
```

`row` remembers `(event, job)` from the source. `*row` unpacks those two fields into arguments; the relay does not create a new event ID on every attempt. The injected failure occurs after transport commit but before `sent=1` commits in the source.

After failure, the source still reports pending. Republishing can create a second delivery because the relay cannot prove whether the first acceptance happened. Marking sent first would create a lost-publication window instead. The outbox eliminates the unretained obligation, not every duplicate transport occurrence. Consumers need the idempotent effect boundary from [5.4.1](QA-5.4.1-idempotent-consumers-and-idempotency-keys.md#topic-5-4-1).

## 5.4.3.4 Run the broken and repaired histories together

The full Python 3.13 script uses two temporary SQLite files. The second represents a transport acceptance model, not a RabbitMQ broker. A successful insert there stands for retained acceptance solely within this experiment.

Runnable file: [outbox_race.py](code/5.4.3/outbox_race.py). From `docs/sde`, run `python code/5.4.3/outbox_race.py`. The complete file is reproduced below.

```python file=outbox_race.py
"""Two independent SQLite stores model database and transport commits."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(source, transport):
    with closing(sqlite3.connect(source)) as db:
        db.executescript('''
        CREATE TABLE jobs(id INTEGER PRIMARY KEY,tenant TEXT,revision INTEGER);
        CREATE TABLE outbox(event TEXT PRIMARY KEY,job INTEGER,sent INTEGER DEFAULT 0);
        ''')
    with closing(sqlite3.connect(transport)) as db:
        db.execute('CREATE TABLE deliveries(id INTEGER PRIMARY KEY,event TEXT,job INTEGER)')
        db.commit()


def publish(transport, event, job):
    with closing(sqlite3.connect(transport)) as db:
        with db:
            db.execute('INSERT INTO deliveries(event,job) VALUES (?,?)', (event, job))


def accept(source, job, fail=False):
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('INSERT INTO jobs VALUES (?,?,?)', (job, 'Acme', 2))
            db.execute('INSERT INTO outbox(event,job) VALUES (?,?)', (f'accepted:{job}', job))
            if fail:
                raise RuntimeError('rollback acceptance')


def relay(source, transport, lose_progress=False):
    with closing(sqlite3.connect(source)) as db:
        row = db.execute('SELECT event,job FROM outbox WHERE sent=0 ORDER BY event LIMIT 1').fetchone()
    if row is None:
        return False
    publish(transport, *row)
    if lose_progress:
        raise RuntimeError('publication succeeded; source progress missing')
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('UPDATE outbox SET sent=1 WHERE event=?', (row[0],))
    return True


def main():
    with TemporaryDirectory() as directory:
        source, transport = [Path(directory)/name for name in ('source.db', 'transport.db')]
        setup(source, transport)
        # Broken ordering: the transport commit survives the business rollback.
        try:
            with closing(sqlite3.connect(source)) as db:
                with db:
                    db.execute('INSERT INTO jobs VALUES (1,?,2)', ('Acme',))
                    publish(transport, 'broken:1', 1)
                    with closing(sqlite3.connect(source)) as observer:
                        assert observer.execute('SELECT id FROM jobs WHERE id=1').fetchone() is None
                    raise RuntimeError('business commit fails')
        except RuntimeError:
            pass
        with closing(sqlite3.connect(transport)) as db:
            assert db.execute('SELECT event FROM deliveries').fetchall() == [('broken:1',)]
        try:
            accept(source, 2, fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(source)) as db:
            assert db.execute('SELECT count(*) FROM outbox').fetchone() == (0,)
        accept(source, 3)
        try:
            relay(source, transport, lose_progress=True)
        except RuntimeError:
            pass
        assert relay(source, transport)
        assert not relay(source, transport)
        with closing(sqlite3.connect(transport)) as db:
            assert db.execute('SELECT event,job FROM deliveries WHERE event=?',
                              ('accepted:3',)).fetchall() == [('accepted:3', 3)] * 2
        with closing(sqlite3.connect(source)) as db:
            assert db.execute('SELECT id FROM jobs').fetchall() == [(3,)]
            assert db.execute('SELECT sent FROM outbox').fetchone() == (1,)
    print('early visibility race, atomic rollback, relay replay with stable identity passed')


if __name__ == '__main__':
    main()
```


The assertions distinguish three outcomes. The broken flow leaves `broken:1` in transport with no accepted job. A failed outbox acceptance for job 2 leaves no outbox row. Accepted job 3 survives, and losing relay progress yields two copies of `accepted:3` while only one job and one sent marker exist.

These checks were executed with CPython 3.13.11 and SQLite 3.45.1. The observer uses a separate source connection, so the absence is actually observed rather than inferred from a diagram. Exceptions exercise transactional rollback and progress loss; this does not test power failure, replicated broker durability, or multi-relay failover. The deliberately broken transport delivery remains only inside a temporary demonstration directory that is removed afterward.

## 5.4.3.5 Let operating constraints grow from the retained rows

Pending rows are useful only if something keeps finding them. Monitor oldest pending age, publication errors, attempts, and throughput. Count alone can hide one stuck acceptance behind a busy relay. Keep a recovery path for messages whose payload cannot be published, and distinguish a recoverable dependency outage from a permanently invalid record.

Multiple relays can select one row. Claims or leases can reduce duplicate sends, but lease expiry introduces stale workers and requires an explicit ownership policy. [5.3.21](QA-5.3.21-distributed-locks.md#topic-5-3-21) explains why an expired lease does not stop a paused process. This small relay permits repeats and does not promise ordering under multiple relays.

Ordering per document is a separate requirement. Two relays can publish revision 3 before revision 2 even if each source row has an increasing identifier. Use a verified per-entity ordering mechanism or consumers whose version rules safely handle disorder. Reading `ORDER BY event` in this one-row fixture does not establish a production causal order.

A polling relay is one implementation. **Change data capture**, or CDC, reads committed database changes through a supported log or change interface and can feed an outbox stream. Its checkpoint, restart, retention, and schema behavior must be verified too. Replacing polling with a log reader changes the transport of the obligation, not the need to recover progress safely.

## 5.4.3.6 Try reducing the gap the wrong way

Put `sent=1` before `publish`, then interrupt the relay. What remains?

The outbox says publication is finished, but transport may contain no delivery. Normal pending-row discovery now skips the lost obligation. Publish before recording progress and make duplicate handling safe instead.

For another exercise, use an in-memory after-commit callback with no outbox and kill the process immediately after SQL commits. The accepted job remains, but nothing durable remembers the callback. A table of retained intent supplies the evidence the process's memory cannot.

The outbox moves a fragile memory of “publish next” into the transaction that made publication necessary. Once that obligation survives, recovery can tolerate repeated sending instead of gambling on an uninterrupted process.

## Sources

- [AWS: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Dual-write failure windows, atomic local intent, duplicate delivery, and ordering considerations.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Local transaction and connection behavior used by the two-store experiment.
- [RabbitMQ confirms and acknowledgements](https://www.rabbitmq.com/docs/confirms) — Distinguishes transport publication acceptance from consumer delivery completion; documentation version 4.4.

Verified on: 2026-12-15

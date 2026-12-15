<a id="topic-5-4-1"></a>
# 5.4.1 Idempotent consumers and idempotency keys

Guide accepts Acme's request to ingest document 7, but the reply disappears. The caller retries. Later, a worker records completion, loses its delivery acknowledgement, and receives the event again. These interruptions happen at different boundaries, yet both ask the same question: how can a receiver recognize one logical operation across several attempts?

The examples extend [4.7.3's identity lifetime rules](QA-4.7.3-idempotency-key-scope-and-expiry.md#topic-4-7-3) and [5.3.11's redelivery trace](QA-5.3.11-queue-stream-ordering-acknowledgement-redelivery-and-dlq.md#topic-5-3-11). We will connect caller acceptance to consumer effects without claiming a single transaction spans them.

## 5.4.1.1 Let the repeated operation explain idempotence

A function that sets a document's status to “ready” may leave the same state when repeated. Incrementing a usage counter does not: `0 -> 1 -> 2`. An **idempotent operation** preserves its specified effect when the same logical operation is applied repeatedly. That property concerns the protected outcome, not whether the handler's instructions execute only once.

Our consumer increments Acme's completed-ingestion count. It therefore needs retained event identity to make one logical increment safe to retry. The API likewise needs a caller-supplied **idempotency key**, a value reused for retries of one intended acceptance. Creating a fresh key after a timeout tells the server a different story: it names a new operation.

Identical payloads do not necessarily mean the same intent. A user may legitimately request the same export twice. Conversely, the same key with a changed document must not replay an unrelated receipt. Separate operation identity from request meaning.

## 5.4.1.2 Remember acceptance where the job becomes real

The API ledger uses `(tenant, operation, key)`. Tenant is trusted authenticated context, and operation is the server-selected `ingest` route. Key `k7` in Acme is independent of key `k7` in Beta. If permissions vary within a tenant, the serving boundary must additionally enforce who may replay the receipt; the fixture does not implement HTTP authentication.

Normalize validated input into a stable meaning before comparing it. Here the only business input is a positive integer document ID, encoded as compact JSON. A production request with omitted defaults, unordered sets, or semantically equivalent representations needs a more careful normalization policy; see [4.7.4](QA-4.7.4-request-fingerprints.md#topic-4-7-4).

The initial branch, shown as a partial fragment from `accept`, is:

```python
if prior:
    if prior[0] != meaning:
        raise ValueError('same identity, different request')
    return prior[1]
```

`prior[0]` is the retained meaning and `prior[1]` the original receipt. For `(Acme, ingest, k7)` and document 7, the second attempt returns the same serialized job identity. For document 8 under `k7`, the comparison rejects conflicting intent. It does not overwrite the previous record or quietly create another job.

When identity is absent, insert the job and receipt ledger row in one transaction. Commit failure leaves neither. Returning success before that transaction commits would let the caller believe an unretained operation exists. A process-local dictionary is insufficient across process crashes and independent API instances.

```text
attempt 1 -> [job + identity + receipt] -> COMMIT
                    |
reply lost          |
attempt 2 ----------+-> same receipt, no new job
```

SQLite's `BEGIN IMMEDIATE` serializes writers in this local demonstration. The primary key preserves the identity rule in stored data. This is not a PostgreSQL concurrency recipe: a PostgreSQL implementation can arbitrate with a targeted unique constraint and `ON CONFLICT`, then obtain and compare the accepted row under its transaction semantics. A precheck alone reserves nothing.

## 5.4.1.3 Give the consumer its own retained boundary

The API key and the event ID are different identities. One describes the caller's acceptance; the other describes a producer's committed fact. At the consumer, use `(consumer, event)` so usage counting and search indexing can each process an event independently. Include producer namespace too if event IDs are not unique across trusted producers.

An **inbox** records which event the consumer has handled. The consumer inserts identity and increments the count in the same database transaction. An exception before commit rolls both back. If commit succeeds but acknowledgement is lost, redelivery finds the inbox and skips the increment.

Trace `e7`: initially no inbox row and count 0. The first attempt inserts `e7`, increments to 1, then our injected exception rolls both changes back. The next attempt commits inbox `e7` and count 1. The repeated delivery finds `e7` and leaves count 1. Inserting the identity in an earlier separate transaction would suppress recovery after an effect failure; incrementing before a separate identity commit would allow duplication.

We retain a small immutable meaning beside the event too. Reusing `e7` for a different tenant is a conflict to investigate, not a duplicate to acknowledge blindly. This fixture uses globally unique event strings from one trusted synthetic producer.

## 5.4.1.4 Run the acceptance and delivery interruptions

Python 3.13 and its standard-library SQLite are the only dependencies. The script uses a temporary database and closes every connection explicitly. A SQLite connection context commits or rolls back but does not itself close the connection, so `closing` handles that separate resource lifetime.

Runnable file: [retained_identity.py](code/5.4.1/retained_identity.py). From `docs/sde`, run `python code/5.4.1/retained_identity.py`. The complete file is reproduced below.

```python file=retained_identity.py
"""Local acceptance and consumer atomicity; no external API calls."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE requests (
          tenant TEXT NOT NULL, operation TEXT NOT NULL, key TEXT NOT NULL,
          meaning TEXT NOT NULL, receipt TEXT NOT NULL,
          PRIMARY KEY(tenant,operation,key));
        CREATE TABLE jobs (
          id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, document INTEGER NOT NULL);
        CREATE TABLE inbox (
          consumer TEXT NOT NULL, event TEXT NOT NULL, meaning TEXT NOT NULL,
          PRIMARY KEY(consumer,event));
        CREATE TABLE counts (tenant TEXT PRIMARY KEY, completed INTEGER NOT NULL);
        INSERT INTO counts VALUES ('Acme',0);
        ''')


def accept(path, tenant, key, document, fail=False):
    # tenant is trusted authenticated context; this fixture is not an HTTP API.
    if tenant not in {'Acme', 'Beta'} or type(document) is not int or document <= 0:
        raise ValueError('invalid trusted scope or document')
    if type(key) is not str or not key:
        raise ValueError('nonempty request key required')
    meaning = json.dumps({'document': document}, sort_keys=True, separators=(',', ':'))
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT meaning,receipt FROM requests '
                               'WHERE tenant=? AND operation=? AND key=?',
                               (tenant, 'ingest', key)).fetchone()
            if prior:
                if prior[0] != meaning:
                    raise ValueError('same identity, different request')
                return prior[1]
            job = db.execute('INSERT INTO jobs(tenant,document) VALUES (?,?)',
                             (tenant, document)).lastrowid
            receipt = json.dumps({'job': job}, separators=(',', ':'))
            db.execute('INSERT INTO requests VALUES (?,?,?,?,?)',
                       (tenant, 'ingest', key, meaning, receipt))
            if fail:
                raise RuntimeError('before acceptance commit')
        return receipt


def consume(path, event, tenant, fail=False):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT meaning FROM inbox WHERE consumer=? AND event=?',
                             ('usage', event)).fetchone()
            if old:
                if old != (tenant,):
                    raise ValueError('event identity conflict')
                return 'duplicate'
            db.execute('INSERT INTO inbox VALUES (?,?,?)', ('usage', event, tenant))
            changed = db.execute('UPDATE counts SET completed=completed+1 WHERE tenant=?',
                                 (tenant,)).rowcount
            if changed != 1:
                raise ValueError('unknown counter')
            if fail:
                raise RuntimeError('before consumer commit')
        return 'committed'


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'identity.db'
        setup(path)
        try:
            accept(path, 'Acme', 'failed-key', 7, fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (0,)
        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts = list(pool.map(lambda _: accept(path, 'Acme', 'k7', 7), range(4)))
        assert len(set(receipts)) == 1
        assert accept(path, 'Beta', 'k7', 7) != receipts[0]
        try:
            accept(path, 'Acme', 'k7', 8)
        except ValueError:
            pass
        else:
            raise AssertionError('changed meaning accepted')
        try:
            consume(path, 'e7', 'Acme', fail=True)
        except RuntimeError:
            pass
        assert consume(path, 'e7', 'Acme') == 'committed'
        assert consume(path, 'e7', 'Acme') == 'duplicate'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (2,)
            assert db.execute('SELECT completed FROM counts').fetchone() == (1,)
            assert db.execute('SELECT count(*) FROM inbox').fetchone() == (1,)
    print('concurrent replay, scope, conflict, rollback, and consumer repeat passed')


if __name__ == '__main__':
    main()
```


The four thread-pool calls exercise real concurrent calls to this local file, although SQLite serializes their write transactions. All four return one receipt, and a Beta request creates an independent job. The changed-document case raises a conflict. The final assertions require exactly two accepted jobs, one completed count, and one consumer identity.

The file was executed with CPython 3.13.11 and SQLite 3.45.1. It tests transaction rollback, concurrent replay, scope separation, conflicting meaning, and repeat delivery after commit. Thread scheduling is not a model of database failover, and raising an exception is not a power-loss test. The fixtures omit outbox publication, permission middleware, and external provider calls so each transaction's responsibility stays visible.

## 5.4.1.5 Decide when forgetting permits repetition

The ledger deliberately has no expiry in this small experiment. Deleting identities later changes the promise: an old retry can look new. Separate response retention from duplicate-prevention retention. A retained tombstone can reserve an identity after its response body is removed, but retaining it has storage and privacy costs. An acceptance horizon or another durable business identity may support bounded retention; a client clock alone cannot enforce one.

Stripe's documented API v1 idempotency behavior is a concrete example: it retains outcomes under keys, compares request parameters, and can treat a key as new after pruning. Those are provider-specific rules, not an indefinite global guarantee. The same documentation distinguishes API v2 behavior; do not apply v1 replay rules to every Stripe endpoint or another provider.

A consumer inbox also does not make an arbitrary remote effect atomic with SQL. If a worker calls the model, then dies before recording its answer, the local transaction cannot undo the provider's work. Use the provider's supported retained request identity when available, or preserve intent and reconcile ambiguous outcomes. The guaranteed scope must end where the coordinating transaction ends.

## 5.4.1.6 Try breaking one boundary

Move the counter increment into a second transaction after inserting the inbox row. Inject a failure between the two commits. What will a repeated `e7` do?

It will find the inbox and skip a count that never happened. The fix is to commit identity with the protected effect, not merely to store both eventually.

For a second exercise, use a document payload hash as the API key. Two deliberate identical ingestion requests can then collapse into one. Keep a caller intent identity separate from the normalized meaning used to detect accidental key reuse.

Idempotence lets a service recover when a caller cannot tell whether work happened. Its strongest form remembers intent and outcome at the exact boundary where the protected state becomes real.

## Sources

- [AWS: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — Caller intent identities, atomic acceptance, and semantic replay decisions.
- [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests) — Explicitly scoped API v1/v2 behavior, request comparison, and retention; no Stripe call executed.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Transaction contexts and binding APIs used by the local fixture.
- [PostgreSQL 18 INSERT](https://www.postgresql.org/docs/18/sql-insert.html) — Targeted conflict handling and concurrent unique identity arbitration.

Verified on: 2026-12-15

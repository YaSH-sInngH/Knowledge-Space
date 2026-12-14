<a id="topic-4-8-1"></a>
# 4.8.1 Transactional outbox and inbox

Acme accepts Guide for processing and commits job 7. Before the API publishes the worker message, its process stops. The dashboard has a job, but no worker knows to run it. Publishing first is no better: a worker might receive work whose acceptance later rolls back. Neither order makes two independent stores commit together.

This hypothetical handoff develops [4.8.1](README.md#topic-4-8-1). Use [4.7.1](QA-4.7.1-explicit-business-invariants.md#topic-4-7-1) for atomic business changes and [4.4.3](QA-4.4.3-rabbitmq-acknowledgements-redelivery-and-dead-letter-queues.md#topic-4-4-3) for publisher confirms versus consumer acknowledgements. Here we construct a recoverable chain across producer, transport, and consumer rather than relying on one uninterrupted request.

## 4.8.1.1 Remember the obligation where acceptance commits

An outbox is a table of messages the application has committed to publish. Insert its row in the same database transaction as the business decision. For our fixed, server-authorized job, acceptance inserts `(acme,7,revision=1)` and an immutable event named `acme:7:accepted:1`. The event contains that tenant, job, revision, and schema version; no caller-controlled destination or credential is included.

```python
with db:
    db.execute('INSERT INTO jobs VALUES (?,?,?)', ('acme', 7, 1))
    db.execute('INSERT INTO outbox(event,payload) VALUES (?,?)', (event, payload))
```

This partial fragment is inside `accept`. If an exception occurs before commit, neither row survives. After commit, the outbox is the local evidence that publication remains necessary. An API can now return an acceptance receipt without requiring the broker to be reachable at that instant. Charging, request-key replay, and permissions remain part of the surrounding acceptance transaction/protocol; this fixed-ID fixture does not reimplement them.

Putting these tables in separate databases would lose this local atomicity unless another verified commit protocol coordinated them. The property comes from the transaction, not from naming a table outbox. AWS's documented outbox pattern addresses this dual-write problem and also warns about duplicate messages and consumer idempotency.

## 4.8.1.2 Let a relay retry publication without pretending it is unique

A relay is a separate process or task that reads unpublished outbox records and sends them to the transport. It must retain the original event identity on every attempt. This example's relay reads one pending row, closes that source connection, publishes, then marks the outbox sent in another source transaction.

```text
source transaction: job + outbox -> COMMIT
                              |
relay reads pending ----------+
        |
        v
transport accepts -> source marks sent
                         ^
                 failure can occur here
```

If transport acceptance succeeds but the relay loses progress before marking sent, the outbox still looks pending. Republishing is necessary because the relay cannot prove whether the previous send arrived. The consumer can therefore receive two deliveries of one event. Marking sent before publication would replace this duplicate window with a lost-message window.

A real broker adapter must wait for the selected acceptance/confirmation and routing contract before marking progress. RabbitMQ publisher confirms and consumer acknowledgements answer different handoff questions; neither commits our source database. The script below uses a separate SQLite file as a **transport model**, not RabbitMQ. Returning from its publication transaction represents a retained transport record for this experiment. It does not implement broker replication, network confirmations, routing, or queue recovery.

Multiple relays may read the same pending row here and publish repeats. Claims or leases can reduce duplicate traffic; ordering per business entity and stale-owner fencing need additional design when those properties matter. Do not hold a business transaction open across a slow provider call merely to make this example appear atomic. The reference intentionally closes the source read before publication and makes no multi-relay ordering guarantee.

## 4.8.1.3 Move transport ownership into a durable inbox

An inbox is the consumer's retained record of an accepted incoming event. In this design, a transport delivery is retired only after the inbox transaction commits. Processing can happen later by polling pending inbox rows, so transport retirement does not imply business completion.

```text
transport delivery -> inbox commit -> retire delivery
                           |
                           v
                    pending local work
```

The inbox primary key is the producer's event identity. Our fixture has one producer namespace and one consumer; a broader system must include the relevant producer/consumer scope. A delivery number is only a transport occurrence, not that event identity. If acknowledgement is lost after inbox commit, redelivery finds the retained event and does not add another obligation.

Inside `retain`, obtain a SQLite write transaction before checking and inserting. The comparison branch is:

```python
prior = db.execute('SELECT payload FROM inbox WHERE event=?', (event,)).fetchone()
if prior is not None:
    if prior != (payload,):
        raise ValueError('event identity conflict')
    return False
```

`prior` is None for a new event or a one-element tuple containing its original payload. An exact repeat returns False, meaning no new inbox row was needed. Different immutable content under the same identity is an investigation-worthy conflict. This producer constructs one stable serialized payload and republishes it unchanged; raw text comparison is appropriate to that declared fixture contract. General business normalization and provider envelope differences require the policy from [4.7.4](QA-4.7.4-request-fingerprints.md#topic-4-7-4).

After insertion, an exception rolls the row back and the transport delivery must remain outstanding. Once it commits, transport acknowledgement can safely repeat. Do not commit an inbox row and then rely on an unretained in-memory background task to finish it: polling or a transactionally retained dispatch obligation must still find the pending work.

## 4.8.1.4 Trace each interruption through retained state

| Failure point | Source outbox | Transport | Consumer inbox |
|---|---|---|---|
| Before acceptance commit | Absent | Absent | Absent |
| After acceptance, before relay | Pending | Absent | Absent |
| After send, before sent marker | Pending | One delivery; retry can add another | Possibly absent |
| Before inbox commit | Sent or pending | Delivery still outstanding | Absent |
| After inbox commit, before acknowledgement | Sent or pending | Delivery may return | One pending event |

The last row is safe for transport retirement because the local obligation survives independently. It does not prove the eventual computation succeeds. Progress still depends on healthy polling, retained records, sufficient storage, and operational recovery. Monitor the oldest pending outbox and inbox ages as well as counts: one stuck job can disappear inside an otherwise small queue.

Payload retention is also a security decision. Keep secrets out of messages, restrict producer and consumer identities, and define archival/deletion horizons consistent with deduplication and recovery. A correct handoff can still deliver unauthorized work if the publishing boundary trusts arbitrary tenant fields. The fixture accepts only its own fixed trusted producer; it is not an authentication or general message-validation adapter.

## 4.8.1.5 Run three independent local stores

Save `handoffs.py` and run `python handoffs.py`. Executed with CPython 3.13.11 and SQLite 3.45.1; no third-party dependencies, server, or provider credentials are required. The three files have separate commits. Each connection is explicitly closed; Python's SQLite transaction context alone does not close it.

```python file=handoffs.py
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile


def setup(source, transport, target):
    for path, schema in ((source, '''
      CREATE TABLE jobs(tenant TEXT NOT NULL,id INTEGER NOT NULL,revision INTEGER NOT NULL,
        PRIMARY KEY(tenant,id));
      CREATE TABLE outbox(event TEXT PRIMARY KEY NOT NULL,payload TEXT NOT NULL,sent INTEGER NOT NULL DEFAULT 0);
    '''), (transport, '''
      CREATE TABLE deliveries(id INTEGER PRIMARY KEY,event TEXT NOT NULL,payload TEXT NOT NULL);
    '''), (target, '''
      CREATE TABLE inbox(event TEXT PRIMARY KEY NOT NULL,payload TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending');
    ''')):
        with closing(sqlite3.connect(path)) as db:
            db.executescript(schema)


def accept(source, fail=False):
    # Fixed, server-authorized synthetic Acme job and immutable revision.
    event = 'acme:7:accepted:1'
    payload = json.dumps({'event': event, 'tenant': 'acme', 'job': 7, 'revision': 1,
                          'schema': 1}, sort_keys=True, separators=(',', ':'))
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('INSERT INTO jobs VALUES (?,?,?)', ('acme', 7, 1))
            db.execute('INSERT INTO outbox(event,payload) VALUES (?,?)', (event, payload))
            if fail:
                raise RuntimeError('before acceptance commit')
    return event


def relay(source, transport, lose_progress=False):
    with closing(sqlite3.connect(source)) as db:
        row = db.execute('SELECT event,payload FROM outbox WHERE sent=0 ORDER BY event LIMIT 1').fetchone()
    if row is None:
        return False
    event, payload = row
    with closing(sqlite3.connect(transport)) as broker:
        with broker:
            broker.execute('INSERT INTO deliveries(event,payload) VALUES (?,?)', row)
    # Transport commit above and source progress below are independent commits.
    if lose_progress:
        raise RuntimeError('after publication, before source progress')
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('UPDATE outbox SET sent=1 WHERE event=?', (event,))
    return True


def retain(target, event, payload, fail=False):
    # This boundary accepts only the trusted fixture producer's immutable bytes.
    with closing(sqlite3.connect(target, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT payload FROM inbox WHERE event=?', (event,)).fetchone()
            if prior is not None:
                if prior != (payload,):
                    raise ValueError('event identity conflict')
                return False
            db.execute('INSERT INTO inbox(event,payload) VALUES (?,?)', (event, payload))
            if fail:
                raise RuntimeError('before inbox commit')
    return True


def main():
    with tempfile.TemporaryDirectory() as directory:
        source, transport, target = [Path(directory) / name for name in ('source.db', 'transport.db', 'target.db')]
        setup(source, transport, target)
        try:
            accept(source, fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(source)) as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (0,)
            assert db.execute('SELECT count(*) FROM outbox').fetchone() == (0,)
        event = accept(source)
        try:
            relay(source, transport, lose_progress=True)
        except RuntimeError:
            pass
        assert relay(source, transport)
        assert not relay(source, transport)
        with closing(sqlite3.connect(transport)) as broker:
            deliveries = broker.execute('SELECT id,event,payload FROM deliveries ORDER BY id').fetchall()
            assert len(deliveries) == 2
            try:
                retain(target, *deliveries[0][1:], fail=True)
            except RuntimeError:
                pass
            with closing(sqlite3.connect(target)) as db:
                assert db.execute('SELECT count(*) FROM inbox').fetchone() == (0,)
            assert retain(target, *deliveries[0][1:])
            assert not retain(target, *deliveries[0][1:])  # acknowledgement was lost
            assert not retain(target, *deliveries[1][1:])
            for delivery, _, _ in deliveries:
                with broker:
                    broker.execute('DELETE FROM deliveries WHERE id=?', (delivery,))
            assert broker.execute('SELECT count(*) FROM deliveries').fetchone() == (0,)
        with closing(sqlite3.connect(target)) as db:
            assert db.execute('SELECT event,state FROM inbox').fetchall() == [(event, 'pending')]
    print('PASS: atomic acceptance, duplicate publication, retained inbox before transport retirement')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: atomic acceptance, duplicate publication, retained inbox before transport retirement`. A failed acceptance leaves both source tables empty. Failure after transport publication leaves the outbox pending, so the retry creates two transport records carrying the same event. Inbox failure leaves no accepted row; repeated retention after a successful commit produces one pending event. Only then does the test delete the transport records, modeling acknowledgement.

The injected exceptions exercise application transaction boundaries, not process kills, disk failures, RabbitMQ protocol behavior, failover, or measured delivery latency. The transport is a teaching model. The existing 4.4.3 experiment exercises a real broker boundary; this page isolates the application records that must cooperate with it.

## 4.8.1.6 Try adding one more unreliable handoff

**Exercise:** The inbox commits, the transport delivery is acknowledged, and a normal Celery publish fails. Is the business work recoverable?

**Solution:** Only if another durable path still finds the pending inbox row. Poll it directly or retain a dispatch intent atomically with acceptance. The inbox's existence is useful evidence, but a forgotten row with no recovery process does not create progress by itself.

**Implementation variation:** Two relays publish the same event simultaneously. Which identity should the consumer compare?

**Worked solution:** Both sends retain `acme:7:accepted:1`, while their transport delivery numbers may differ. The inbox's unique event identity and transactional comparison admit one obligation. A changed payload under that event identity must conflict rather than silently replace accepted work. Test two consumer connections against the same inbox and an injected commit failure; do not substitute a shared Python set for retained storage. Business-result deduplication is the next question, developed in 4.8.2.

A reliable handoff leaves its obligation somewhere recoverable before letting the previous owner forget it. Outbox and inbox records make that evidence explicit, while duplicate-safe processing makes recovery tolerable.

## Sources

- [AWS Prescriptive Guidance: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — dual-write failure, transactional publication intent, and duplicate-consumer considerations.
- [RabbitMQ 4.4: Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms) — distinct publication and delivery-retirement boundaries; documented comparison, not executed by this transport model.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — single-writer coordination and independent local transaction boundaries used in the experiment.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — explicit connection lifecycle, bound SQL, and commit/rollback contexts.

Verified on: 2026-12-13

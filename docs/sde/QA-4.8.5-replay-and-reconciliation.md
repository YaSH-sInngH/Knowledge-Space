<a id="topic-4-8-5"></a>
# 4.8.5 Replay and reconciliation

Acme's dashboard loses Guide's completed row during a faulty repair. The consumer still remembers processing all three lifecycle events. An operator replays them, but each event is skipped as already done, so the dashboard stays wrong. Deleting every deduplication record might rebuild the dashboard—and might also resend customer emails if the same handler performs those effects.

This hypothetical recovery develops [4.8.5](README.md#topic-4-8-5). Use [4.8.2](QA-4.8.2-consumer-deduplication.md#topic-4-8-2) for completed-event evidence and [4.7.6](QA-4.7.6-schema-compatibility.md#topic-4-7-6) for old serialized formats. We will compare retained truth with a derived view, rebuild in isolation, and keep external actions outside the projection replay path.

## 4.8.5.1 Decide what is authoritative before repairing it

A projection is derived state arranged for reading, such as a dashboard row containing the latest job state. In this scenario, an authoritative retained journal records job 7 at sequence 1 queued, sequence 2 running, and sequence 3 succeeded. Sequence numbers are ordered positions within one job's history, not wall-clock timestamps or a global ordering across tenants.

Replay means feeding retained history through a chosen handler again. Reconciliation means comparing authoritative evidence with observed state and deciding how to explain or repair differences. They are related, but replay alone does not prove that the result matches the intended source. An incorrect handler can reproduce the same wrong projection repeatedly.

```text
retained job history -> projection handler -> dashboard view
          |                                      |
          +----------- comparison ---------------+
```

The lab assumes a trusted, validated, immutable journal snapshot, represented by a tuple of synthetic events. It does not require every service to adopt event sourcing or implement a production journal store. Microsoft's event-sourcing guidance explains reconstruction from ordered history and its costs; those ideas are useful here without making an event log the answer to every storage problem.

## 4.8.5.2 Recognize why ordinary deduplication cannot rebuild a missing view

The live namespace remembers `(acme,7,sequence=1..3)` as processed. Namespace means the identity of this particular projection generation. Its marker says those events were applied historically; it does not prove the corresponding rows have never been deleted or corrupted afterward.

Replaying into live finds the markers and skips. That is correct behavior for normal repeated delivery, but it cannot repair this independent projection deletion. Reconciliation compares the journal's expected `(3,succeeded)` with an absent row and reports the discrepancy. The repair is a separate controlled rebuild rather than pretending ordinary redelivery is an integrity check.

For this fixed snapshot, `audit` derives the expected latest sequence/state per job and reads the namespace's actual rows under the authorized tenant. It compares the union of their job IDs, so it can find missing rows, stale/different rows, and extra rows with no source history. It reports differences; it does not automatically decide that the observed side should always be overwritten.

## 4.8.5.3 Build a candidate with its own processing memory

Create candidate, a separate projection namespace with separate processed-event keys. Apply the trusted history there without deleting live markers. The effect in this handler is only the derived database row; it performs no notification, payment, or model call.

The next sequence must be exactly the previous sequence plus one:

```python
expected = 1 if old is None else old[0] + 1
if seq != expected:
    raise Gap('retrieve missing history or rebuild this projection')
```

This partial fragment from `apply` uses `old[0]` as the last stored sequence. With no row, only sequence 1 is admitted. After queued/1, running/2 is admitted. Receiving succeeded/3 first raises Gap and stores neither a view nor a processed marker. Skipping directly to the newest event could lose consequences of intermediate transitions in a richer projection.

A repeated older event is handled before this check: if its stored meaning matches the existing marker, it is a no-op rather than an instruction to move the current state backward. Different content under the same journal identity is rejected. For an unseen sequence at the wrong position, investigate missing or inconsistent history instead of guessing that arrival order is authoritative.

The allowed transition set separately checks that queued can become running and running can become succeeded. Contiguous numbering alone does not prove the lifecycle is valid. This small projector supports only the three states in its scenario; a real lifecycle must include its actual cancellation/failure semantics and versioned event interpretation.

## 4.8.5.4 Commit the view and its replay progress together

The reference updates the projection and inserts the marker in one transaction. The update uses SQLite's `excluded` values, the row proposed by the insert, when the namespace/tenant/job primary key already exists:

```python
db.execute('INSERT INTO projections VALUES (?,?,?,?,?) '
           'ON CONFLICT(namespace,tenant,job) DO UPDATE SET seq=excluded.seq,state=excluded.state',
           (*key, seq, state))
```

This partial fragment's key is `(candidate,acme,7)`. Applying sequence 2 replaces `(1,queued)` with `(2,running)`. It does not update Beta's same-numbered job or a row in live. The preceding guarded history checks run inside the same write transaction, so this upsert is not an unrestricted arrival-order overwrite.

Insert the seen marker only after the row update, before commit. An exception between them rolls both back. Otherwise a candidate could remember an event without retaining its contribution, recreating the original failure through the recovery process itself.

After sequences 1, 2, and 3, candidate contains `(3,succeeded)` for job 7 and `(1,queued)` for job 9. Reconciliation now finds no differences for the fixed Acme snapshot. Live can remain available while candidate is examined. The lab does not switch production readers or prove a live cutover protocol.

## 4.8.5.5 Make replay selection and cutover explicit

A production rebuild needs an identified source cutoff, code/schema version, tenant selection, and owned destination. If the source continues changing, replay a consistent boundary and catch up later events before switching readers. Comparing a projection at one sequence with a different source moment can report ordinary lag as corruption. Decide what lag is allowed and compare corresponding progress.

A snapshot accelerates reconstruction only when its content and checkpoint agree; otherwise it can skip required history. A checkpoint is a retained position indicating how far a particular consumer/projection has progressed. It is not proof of arbitrary external effects. Preserve enough history and decoder support for the recovery horizon, including restored backups and quarantine redrives.

For an ambiguous provider action, reconciliation asks another question: does the provider have an operation with the retained business/provider reference, and does its meaning match? Rebuilding this dashboard cannot answer it. Read authoritative provider evidence under its documented contract, then conditionally repair local state with audit evidence. Do not replay a payment or email merely because a projection generation is new.

## 4.8.5.6 Run the failed replay and isolated rebuild

Save `replay_reconcile.py` and run `python replay_reconcile.py`. Executed with CPython 3.13.11 and SQLite 3.45.1; only the standard library is required. EVENTS is a trusted fixed journal snapshot, not an untrusted ingestion endpoint. Rebuild namespaces and tenant selection are controlled by an authorized operator/service outside this lab.

```python file=replay_reconcile.py
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile


EVENTS = (
    {'tenant': 'acme', 'job': 7, 'seq': 1, 'state': 'queued'},
    {'tenant': 'acme', 'job': 7, 'seq': 2, 'state': 'running'},
    {'tenant': 'acme', 'job': 7, 'seq': 3, 'state': 'succeeded'},
    {'tenant': 'acme', 'job': 9, 'seq': 1, 'state': 'queued'},
    {'tenant': 'beta', 'job': 7, 'seq': 1, 'state': 'queued'},
)
EDGES = {(None, 'queued'), ('queued', 'running'), ('running', 'succeeded')}


class Gap(Exception):
    pass


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
          CREATE TABLE projections(namespace TEXT NOT NULL,tenant TEXT NOT NULL,job INTEGER NOT NULL,
            seq INTEGER NOT NULL,state TEXT NOT NULL,PRIMARY KEY(namespace,tenant,job));
          CREATE TABLE seen(namespace TEXT NOT NULL,tenant TEXT NOT NULL,job INTEGER NOT NULL,
            seq INTEGER NOT NULL,meaning TEXT NOT NULL,PRIMARY KEY(namespace,tenant,job,seq));
        ''')


def apply(path, namespace, event, fail=False):
    # namespace and events belong to a trusted, authorized rebuild controller.
    tenant, job, seq, state = (event[name] for name in ('tenant', 'job', 'seq', 'state'))
    meaning = json.dumps(event, sort_keys=True, separators=(',', ':'))
    key = (namespace, tenant, job)
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT meaning FROM seen WHERE namespace=? AND tenant=? AND job=? AND seq=?',
                               (*key, seq)).fetchone()
            if prior is not None:
                if prior != (meaning,):
                    raise ValueError('journal identity conflict')
                return False
            old = db.execute('SELECT seq,state FROM projections WHERE namespace=? AND tenant=? AND job=?', key).fetchone()
            expected = 1 if old is None else old[0] + 1
            if seq != expected:
                raise Gap('retrieve missing history or rebuild this projection')
            if (None if old is None else old[1], state) not in EDGES:
                raise ValueError('invalid lifecycle history')
            db.execute('INSERT INTO projections VALUES (?,?,?,?,?) '
                       'ON CONFLICT(namespace,tenant,job) DO UPDATE SET seq=excluded.seq,state=excluded.state',
                       (*key, seq, state))
            if fail:
                raise RuntimeError('after projection, before seen')
            db.execute('INSERT INTO seen VALUES (?,?,?,?,?)', (*key, seq, meaning))
    return True


def replay(path, namespace, tenant, events):
    for event in events:
        if event['tenant'] == tenant:
            apply(path, namespace, event)


def audit(path, namespace, tenant, snapshot):
    expected = {}
    for event in snapshot:
        if event['tenant'] == tenant:
            if event['job'] not in expected or event['seq'] > expected[event['job']][0]:
                expected[event['job']] = (event['seq'], event['state'])
    with closing(sqlite3.connect(path)) as db:
        actual = {job: (seq, state) for job, seq, state in db.execute(
            'SELECT job,seq,state FROM projections WHERE namespace=? AND tenant=?', (namespace, tenant))}
    return [(job, expected.get(job), actual.get(job)) for job in sorted(expected.keys() | actual.keys())
            if expected.get(job) != actual.get(job)]


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'rebuild.db'
        setup(path)
        replay(path, 'live', 'acme', EVENTS)
        assert audit(path, 'live', 'acme', EVENTS) == []
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute("DELETE FROM projections WHERE namespace='live' AND tenant='acme' AND job=7")
        replay(path, 'live', 'acme', EVENTS)  # processed-event evidence suppresses normal reapplication
        assert audit(path, 'live', 'acme', EVENTS) == [(7, (3, 'succeeded'), None)]
        try:
            apply(path, 'candidate', EVENTS[2])
        except Gap:
            pass
        else:
            raise AssertionError('history gap accepted')
        try:
            apply(path, 'candidate', EVENTS[0], fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT count(*) FROM seen WHERE namespace='candidate'").fetchone() == (0,)
            assert db.execute("SELECT count(*) FROM projections WHERE namespace='candidate'").fetchone() == (0,)
        replay(path, 'candidate', 'acme', EVENTS)
        assert audit(path, 'candidate', 'acme', EVENTS) == []
        assert not apply(path, 'candidate', EVENTS[0])
        try:
            apply(path, 'candidate', dict(EVENTS[2], state='running'))
        except ValueError:
            pass
        else:
            raise AssertionError('changed journal identity accepted')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT count(*) FROM projections WHERE namespace='candidate' AND tenant='beta'").fetchone() == (0,)
            with db:
                db.execute("INSERT INTO projections VALUES ('live','acme',99,1,'queued')")
        assert audit(path, 'live', 'acme', EVENTS) == [(7, (3, 'succeeded'), None), (99, None, (1, 'queued'))]
    print('PASS: missing/extra reconciliation, dedup-aware rebuild, gap refusal, rollback, tenant scope')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: missing/extra reconciliation, dedup-aware rebuild, gap refusal, rollback, tenant scope`. The test deliberately deletes live's Guide row while leaving its markers. Ordinary replay does not repair it; audit still reports the missing expected state. Candidate rejects sequence 3 before its prerequisites, rolls back a failure between row and marker, then reconstructs Acme from ordered history. A conflicting journal identity is refused, and an extra live row is detected. Beta is not copied into the Acme rebuild.

The experiment does not establish production journal durability, schema migration, live catch-up, snapshot correctness, operator authorization, cutover, or provider reconciliation. No external effect is executed. A new projection namespace is safe here precisely because the handler only derives read state; applying the same reset to external-effect identity would change the business operation.

## 4.8.5.7 Try rebuilding through a handler that also sends email

**Exercise:** A new candidate namespace has no seen markers. Its handler updates the dashboard and sends a completion email for succeeded. Will result-row deduplication prevent another email?

**Solution:** Not by itself. The new namespace intentionally reprocesses history. Separate projection construction from external actions, and keep any external-effect intent keyed by the original business operation independently of the projection namespace. A rebuilt view is not a newly completed customer job.

**Implementation variation:** Sequence 3 arrives before sequence 2 during recovery.

**Worked solution:** Retain the gap as unresolved work and retrieve the missing history, or restart this isolated build from a verified snapshot/checkpoint. After sequence 2 commits, apply sequence 3 and compare the result with the same authoritative cutoff. Do not mark sequence 3 completed while merely waiting for its predecessor. Bound unresolved-gap age and give persistent gaps an owner; ordering checks without recovery can leave a projection permanently stalled.

Replay reconstructs an interpretation; reconciliation checks whether that interpretation agrees with retained evidence. Keeping recovery isolated from irreversible actions lets operators repair a view without buying the original work again.

## Sources

- [Microsoft Azure Architecture Center: Event Sourcing pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/event-sourcing) — ordered event history, reconstruction, projections, snapshots, and evolution trade-offs; no Azure service is executed here.
- [Apache Kafka 4.1: Design](https://kafka.apache.org/41/design/design/) — consumer positions, replay-related progress, and the distinction between delivery processing and external effects; documented comparison, not a Kafka experiment.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) and [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — the executed atomic view/marker updates, upserts, and rollback boundary.

Verified on: 2026-12-13

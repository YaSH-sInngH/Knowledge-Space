<a id="topic-5-5-14"></a>
# 5.5.14 Tier 2: event/analytics ingestion

Guide's dashboard counts completed questions per minute. A mobile client reconnects and resends yesterday's event; a consumer restarts after updating the count but before recording progress. The displayed total can now be too high, too low, or assigned to the wrong minute. A useful ingestion service must explain acceptance, identity, time, and sink progress separately.

## 5.5.14.1 Accept an event envelope, not arbitrary JSON forever

An event records a fact under a producer identity. Its envelope should include source, event ID, schema/type version, event time, and validated data. Tenant scope comes from an authenticated producer's permissions, not an arbitrary `tenant` field. Apply event-size limits, schema checks, rate budgets, and explicit response semantics before expensive processing.

CloudEvents defines a common event-description format, including identity scoped by source. It does not authenticate the sender, deduplicate a database, or determine event-time completeness. Our fixture uses `(tenant, source, id)` as stored identity but does not implement the entire CloudEvents wire format.

A successful ingress acknowledgement should mean the event is retained according to the service's chosen durability contract. It need not mean every dashboard is updated. Keep an immutable raw or normalized retained event log plus processing progress so replay and backfill have a defined source. Reject a reused identity with changed immutable meaning rather than overwriting accepted history.

```text
producers -> validate/admit -> retained event log
                                      |
                              partitioned processors
                                      |
                            aggregate sink + progress
                                      |
                             dashboard/read models
```

## 5.5.14.2 Choose the partition key from the required order

Partitioning by tenant keeps some tenant operations local but can create a hot partition for a large customer. Partitioning by user or entity spreads load while weakening tenant-wide ordering. An aggregate that sums independent events may tolerate arrival disorder; an account state machine may require per-entity version rules.

Kafka's ordinary topic partitions provide an ordered retained log within each partition, not one total order across the topic or a transaction with an arbitrary external warehouse. A consumer offset says where a consumer resumes; the sink must be coordinated with that progress through a suitable transactional or idempotent contract.

Assume a hypothetical 100,000 events per second at 500 bytes each. Raw payload arrival is about 50 megabytes per second and 4.32 terabytes per day before replication, indexes, compression, and retention overhead. A one-hour processing outage adds roughly 180 gigabytes of raw backlog at that rate. Estimate recovery capacity above incoming rate; matching steady input exactly never drains the backlog.

## 5.5.14.3 Separate event time from the clock of observation

**Event time** is when the producer says the fact occurred. **Processing time** is when the pipeline handles it. A delayed question-completion event can arrive today but belong to an earlier minute. Producer timestamps need validation and skew policy; a device clock can be wrong or malicious.

A **watermark** estimates progress through event time under a processor/runner policy. It is not proof that no earlier event can ever arrive. **Allowed lateness** defines how much late data the online calculation will still handle before using another path. Triggers and window-retention behavior are framework-specific; Apache Beam documents those distinctions.

Our small policy receives an externally supplied trusted progress value and allows timestamps back to `watermark-60`. Older events are retained in a `late` state for separate correction rather than silently discarded from all history. That cutoff is our simplified policy, not a reimplementation of Beam's full window lifecycle.

The event-time minute is:

```python
window = event_time // 60 * 60
```

For event times 70 and 80 seconds, integer division yields minute index 1 and multiplying restores start time 60. Processing both at a later time still assigns them to the same event-time window.

## 5.5.14.4 Commit the aggregate with its local progress

Incrementing a sink, crashing, and retrying from an old progress marker repeats the increment. Advancing progress first can lose the effect instead. The local fixture updates the count and event state in the same SQL transaction. Its `version` increases with each incorporated event so readers or a later sink can distinguish aggregate revisions.

A separate warehouse cannot join that local transaction automatically. Alternatives include idempotent upserts by event identity, writing a versioned full aggregate rather than an increment, or a connector whose transaction/checkpoint contract has actually been verified. A Kafka exactly-once topic-processing feature must not be generalized into exactly-once side effects in every database.

Runnable file: [event_windows.py](code/5.5.14/event_windows.py). From `docs/sde`, run `python code/5.5.14/event_windows.py`. The complete file is reproduced below.

```python file=event_windows.py
"""Durable event identity and transactional online aggregation; logical seconds."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE events(tenant TEXT NOT NULL,source TEXT NOT NULL,id TEXT,event_time INTEGER,
          state TEXT DEFAULT 'pending',PRIMARY KEY(tenant,source,id));
        CREATE TABLE counts(tenant TEXT NOT NULL,window INTEGER NOT NULL,n INTEGER,version INTEGER,
                            PRIMARY KEY(tenant,window));
        ''')


def ingest(path, tenant, source, identity, event_time):
    if type(event_time) is not int or event_time < 0:
        raise ValueError('invalid event time')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO events(tenant,source,id,event_time) VALUES (?,?,?,?) '
                       'ON CONFLICT DO NOTHING',(tenant,source,identity,event_time))
            old = db.execute('SELECT event_time FROM events WHERE tenant=? AND source=? AND id=?',
                             (tenant,source,identity)).fetchone()
            if old != (event_time,):
                raise ValueError('event identity conflict')


def process_one(path, watermark, allowed_lateness=60, fail=False):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT tenant,source,id,event_time FROM events WHERE state='pending' "
                             'ORDER BY rowid LIMIT 1').fetchone()
            if row is None:
                return False
            tenant,source,identity,event_time = row
            state = 'late' if event_time < watermark-allowed_lateness else 'processed'
            if state == 'processed':
                window = event_time//60*60
                db.execute('INSERT INTO counts VALUES (?,?,1,1) ON CONFLICT(tenant,window) '
                           'DO UPDATE SET n=n+1,version=version+1',(tenant,window))
            db.execute('UPDATE events SET state=? WHERE tenant=? AND source=? AND id=?',
                       (state,tenant,source,identity))
            if fail:
                raise RuntimeError('before sink/progress commit')
        return True


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'analytics.db'; setup(path)
        ingest(path,'Acme','gateway','e1',70)
        try:
            process_one(path,100,fail=True)
        except RuntimeError:
            pass
        assert process_one(path,100)
        ingest(path,'Acme','gateway','e1',70)
        ingest(path,'Acme','gateway','e2',80)
        assert process_one(path,100)
        ingest(path,'Acme','gateway','e3',10)
        assert process_one(path,200)
        assert not process_one(path,200)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT window,n,version FROM counts').fetchall() == [(60,2,2)]
            assert db.execute("SELECT count(*) FROM events WHERE state='late'").fetchone() == (1,)
    print('ingress dedupe, atomic sink/progress, event-time window, and late lane passed')


if __name__ == '__main__':
    main()
```


The executed trace injects failure after a count update but before transaction completion. Rollback leaves the event pending, and retry produces one contribution. Re-ingesting `e1` does not recreate pending work. `e2` adds the second contribution to window 60. The much older `e3` is retained as late rather than added to the online window.

Execution used CPython 3.13.11 and SQLite 3.45.1. Ingress and aggregation use real local transactions, while transport partitions and watermark progress are supplied models. No Kafka cluster, Beam runner, warehouse connector, event-time clock validation, or throughput benchmark was executed.

## 5.5.14.5 Preserve corrections, deletion, and observability

A late lane needs an owner and a replay policy. If a batch correction changes an already published count, write a new version or explicit adjustment that readers can reconcile. Never call the online count complete while known late events await correction under a requirement for final totals.

Schema evolution also needs a durable strategy. A missing optional field can be compatible; changing units from milliseconds to seconds under the same field name can silently corrupt windows. Pin schema versions and verify old retained events remain replayable with the intended semantics. Poison events should be quarantined with reason and source identity, not block a partition forever without visibility.

Analytics data can contain sensitive user behavior. Minimize payloads, restrict raw-log access, and define deletion/retention behavior across replicas, aggregates, and exports. An immutable transport log is an implementation property, not an exemption from the product's data obligations.

Monitor acknowledged ingress versus retained records, consumer lag in time and bytes, duplicate/conflict rates, late-event volume, sink retry counts, and aggregate freshness. A low HTTP error rate can coexist with a dashboard hours behind. Test restoring checkpoints and replaying to a clean sink before promising recovery time.

## 5.5.14.6 Try treating arrival as business time

An event occurred at second 70 but is processed at second 190. Should it automatically belong to the minute starting at 180?

Only if the product intentionally defines a processing-time metric. An event-time completion metric needs the original validated event time, a late-data policy, and possibly a correction path.

For another exercise, move `state='processed'` to a separate transaction before incrementing the count. After a crash, the processor skips a contribution that never committed. Progress is useful only when its relationship to the sink effect is explicit.

An ingestion pipeline is trustworthy when it can explain which facts were retained, which time they belong to, and which effects a checkpoint actually covers. Everything else is a potentially attractive counter with an unexplained history.

## Sources

- [CloudEvents specification 1.0.2](https://github.com/cloudevents/spec/blob/v1.0.2/cloudevents/spec.md) — Event-envelope and source/ID identity semantics; not an authentication protocol.
- [Apache Kafka 4.1 design](https://kafka.apache.org/41/design/design/) — Partition order, offsets, and the scope of transactional processing.
- [Apache Beam: Watermarks and late data](https://beam.apache.org/documentation/programming-guide/#watermarks-and-late-data) — Event-time progress, windowing, and late-data concepts; no Beam runner tested.

Verified on: 2026-12-15

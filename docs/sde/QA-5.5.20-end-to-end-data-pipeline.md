<a id="topic-5-5-20"></a>
# 5.5.20 Tier 3 (AI/data): end-to-end data pipeline

Guide's operations dashboard reports settled order totals by tenant. A nightly job reads live orders, writes half its output, crashes, and reruns after a refund changes the source. The resulting table combines two different input moments and contains duplicate totals. A green scheduler status would not repair the meaning. We need a pipeline whose input, transformation, output, and published generation can each be named and recovered.

## 5.5.20.1 Follow one business fact through the whole path

An end-to-end data pipeline moves data from operational sources through retained ingestion, validation, transformation, and serving. **ETL** extracts, transforms, then loads a serving form; **ELT** loads retained data before later transformations. Those labels describe placement of work, not a correctness guarantee.

Define the product first: a tenant-scoped total of settled orders under a specified source position and transformation version. Refunds should reduce the next published settled total. A source timestamp printed on the dashboard must mean something precise, such as the transaction/log boundary incorporated, rather than merely when the scheduler started.

```text
operational source -> consistent snapshot/change history
                                      |
                            retained input generation
                                      |
                         validate -> transform -> staged data
                                      |
                           quality gate -> publish manifest
                                      |
                              authorized serving query
```

The ingestion design in [5.5.14](QA-5.5.14-event-and-analytics-ingestion.md#topic-5-5-14) explained event identity, time, and sink progress. This design extends that reasoning to a reproducible dataset and its publication lifecycle.

## 5.5.20.2 Choose snapshot and change boundaries that fit together

A full snapshot is easy to reason about only if its rows describe one consistent source view. Reading table pages at unrelated moments can mix a pre-refund order with post-refund metadata. Capture the source position and rows under a suitable snapshot mechanism, then retain that input or a durable way to reconstruct it.

**CDC**, change data capture, incrementally records committed changes. Combining a baseline copy with CDC needs a known overlap boundary, duplicate handling, and a rule preventing missing changes during the copy. Hard deletes require tombstones or another retained deletion signal; a stream of inserts alone cannot reconstruct current state.

The fixture uses two SQLite stores. A read transaction captures `source_meta.position` and all order rows from one source snapshot. The source updater changes the order and position together. This supplied position is an application model, not a Kafka offset or database log sequence implementation.

For scale planning, a hypothetical 100-gigabyte daily input retained for 30 days occupies three terabytes before compression, replication, indexes, and intermediate outputs. A transformation that copies input several times can dominate storage and transfer. Estimate partition sizes, source impact, and replay time before choosing a nominal worker count.

## 5.5.20.3 Make a run refer to stable input, not whatever is latest

A run identity names a source/input generation plus transformation meaning. Persist a source position, input fingerprint, schema/transform version, and lineage. **Lineage** records which inputs and processing rules produced an output. It enables investigation and replay; a hash alone does not establish that the data was correct or authorized.

On retry of an already staged run, return its retained result instead of rereading mutable latest source. The partial branch is:

```python
if old:
    if old != (transform,):
        raise ValueError('run meaning conflict')
    return
```

Our input snapshot is retained with the dataset metadata in the target store, and rows are derived deterministically from it. The supported transform sums cents only for `status='settled'`. Reject unsupported transformations rather than keeping the same label while changing computation silently.

Airflow's best-practice guidance emphasizes repeatable task outcomes and stable input partitions. A scheduler can retry code, but it cannot make an unpinned “read latest” task reproduce its earlier meaning. Its dependency graph, a **directed acyclic graph** or DAG, orders tasks; it does not itself prove data quality or external sink atomicity.

## 5.5.20.4 Stage complete output before moving the serving pointer

Write output rows under a new generation and validate them before publication. This avoids readers seeing half a rebuilt table. Retain row count and useful reconciliation checks, such as source-to-output amount totals under the chosen filter. Unique output keys prevent duplicate tenant rows within a generation.

Publishing updates a manifest or active-generation pointer under an authority whose atomicity is known. A cloud object upload alone is not a multi-object dataset transaction. Table formats such as Delta Lake use their own transaction-log protocols; the original paper documents that architecture in its 2020 context. Its historical discussion of object-store guarantees should not be copied as a claim about every provider's current behavior.

The local pointer update occurs in a SQLite transaction and refuses a source position older than the active one. That prevents a delayed old run from silently replacing newer source data. A deliberate historical rollback or a new transform at the same source position requires an explicit release policy; source order is only one part of dataset generation identity.

Runnable file: [dataset_publication.py](code/5.5.20/dataset_publication.py). From `docs/sde`, run `python code/5.5.20/dataset_publication.py`. The complete file is reproduced below.

```python file=dataset_publication.py
"""Two-store snapshot-to-dataset fixture; publication is a local SQL pointer."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(source, target):
    with closing(sqlite3.connect(source)) as db:
        db.executescript('''CREATE TABLE source_meta(position INTEGER);
          INSERT INTO source_meta VALUES (3);
          CREATE TABLE orders(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,cents INTEGER,status TEXT);
          INSERT INTO orders VALUES (1,'Acme',100,'settled'),(2,'Acme',50,'settled'),(3,'Beta',200,'settled');''')
    with closing(sqlite3.connect(target)) as db:
        db.executescript('''CREATE TABLE datasets(run TEXT PRIMARY KEY,position INTEGER,transform TEXT,
          fingerprint TEXT,input_snapshot TEXT,row_count INTEGER);
          CREATE TABLE totals(run TEXT,tenant TEXT NOT NULL,cents INTEGER,PRIMARY KEY(run,tenant));
          CREATE TABLE active(id INTEGER PRIMARY KEY,run TEXT);
          INSERT INTO active VALUES (1,NULL);''')


def stage(source, target, run, transform='sum-settled-v1'):
    if transform != 'sum-settled-v1':
        raise ValueError('unsupported transform')
    with closing(sqlite3.connect(target)) as db:
        old = db.execute('SELECT transform FROM datasets WHERE run=?',(run,)).fetchone()
        if old:
            if old != (transform,):
                raise ValueError('run meaning conflict')
            return  # retained run never rereads mutable latest source
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('BEGIN')
            position = db.execute('SELECT position FROM source_meta').fetchone()[0]
            rows = db.execute('SELECT id,tenant,cents,status FROM orders ORDER BY id').fetchall()
    totals = {}
    for _,tenant,cents,status in rows:
        if status not in {'settled','refunded'}:
            raise ValueError('unknown source state requires review')
        if type(cents) is not int or cents < 0:
            raise ValueError('invalid source amount')
        if status == 'settled':
            totals[tenant] = totals.get(tenant,0)+cents
    assert sum(totals.values()) == sum(row[2] for row in rows if row[3] == 'settled')
    snapshot = json.dumps({'position':position,'rows':rows,'transform':transform},sort_keys=True)
    fingerprint = hashlib.sha256(snapshot.encode()).hexdigest()
    with closing(sqlite3.connect(target)) as db:
        with db:
            db.execute('INSERT INTO datasets VALUES (?,?,?,?,?,?)',
                       (run,position,transform,fingerprint,snapshot,len(totals)))
            db.executemany('INSERT INTO totals VALUES (?,?,?)',
                           [(run,tenant,cents) for tenant,cents in sorted(totals.items())])


def publish(target, run):
    with closing(sqlite3.connect(target)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT position,row_count FROM datasets WHERE run=?',(run,)).fetchone()
            if row is None or db.execute('SELECT count(*) FROM totals WHERE run=?',(run,)).fetchone()[0] != row[1]:
                raise ValueError('incomplete dataset')
            current = db.execute('SELECT d.position FROM active a JOIN datasets d ON a.run=d.run').fetchone()
            if current and row[0] < current[0]:
                raise ValueError('obsolete source position')
            db.execute('UPDATE active SET run=? WHERE id=1',(run,))


def visible(target):
    with closing(sqlite3.connect(target)) as db:
        return db.execute('SELECT t.tenant,t.cents FROM totals t JOIN active a ON t.run=a.run '
                          'ORDER BY t.tenant').fetchall()


def main():
    with TemporaryDirectory() as directory:
        source,target = [Path(directory)/name for name in ('source.db','warehouse.db')]
        setup(source,target)
        stage(source,target,'g1'); publish(target,'g1')
        assert visible(target) == [('Acme',150),('Beta',200)]
        with closing(sqlite3.connect(source)) as db:
            with db:
                db.execute("UPDATE orders SET status='refunded' WHERE id=2")
                db.execute('UPDATE source_meta SET position=4')
        stage(source,target,'g2')  # interruption before publication: old generation stays visible
        assert visible(target) == [('Acme',150),('Beta',200)]
        stage(source,target,'g2'); publish(target,'g2')
        assert visible(target) == [('Acme',100),('Beta',200)]
        try:
            publish(target,'g1')
        except ValueError:
            pass
        else:
            raise AssertionError('old source generation replaced new')
        with closing(sqlite3.connect(target)) as db:
            assert db.execute('SELECT count(*) FROM datasets').fetchone() == (2,)
        with closing(sqlite3.connect(source)) as db:
            with db:
                db.execute("UPDATE orders SET status='unrecognized' WHERE id=1")
        try:
            stage(source,target,'bad-run')
        except ValueError:
            pass
        else:
            raise AssertionError('unknown source state was silently excluded')
        assert visible(target) == [('Acme',100),('Beta',200)]
    print('consistent source snapshot, retained input, repeat build, atomic publication, stale-run refusal passed')


if __name__ == '__main__':
    main()
```


The executed first run publishes Acme=150 and Beta=200 from source position 3. A refund changes Acme's settled total to 100 at position 4. Staging `g2` without publication leaves the old complete generation visible. Retrying `g2` does not add duplicate rows or reread a different source moment; publishing it changes the visible dataset together. Re-publishing older `g1` is refused.

Execution used CPython 3.13.11 and SQLite 3.45.1. Source and target are real separate files, and the source snapshot plus target publication transactions are exercised. The pause between stage and publish is a controlled interruption point, not an operating-system crash. Distributed snapshot/CDC handoff, lakehouse protocols, orchestration, schema registry, and large-data throughput were not tested.

The small builder assumes one producer per run identity; concurrent builders would need target-side conflict arbitration and immutable input-meaning comparison, not only its initial existence check. Serving reads must still enforce tenant permission; the test inspects both tenants as a trusted diagnostic, not as a customer API.

## 5.5.20.5 Make quality and recovery operational contracts

Check schema compatibility, required fields, uniqueness, referential scope, freshness, completeness, and domain-specific reconciliation. A pipeline can have valid types and still omit an entire tenant partition. Compare expected source partitions and counts where appropriate, and distinguish a genuine zero from missing data.

Quarantine invalid inputs with reason and recoverable identity. Decide whether publication waits for all partitions or exposes a clearly labeled partial dataset. A failed quality gate should leave the last acceptable generation visible only under the product's freshness policy; otherwise report unavailable or stale explicitly.

Backfills need bounded impact and pinned code/input versions. Reprocessing historical data can compete with current updates and cause old outputs to overwrite fresh ones if publication lacks generation rules. Use separate resources or priorities where necessary, then verify how corrected partitions enter serving state.

Monitor source-position lag, oldest unpublished run, partition completeness, transformation failures, quality-gate refusals, sink publication time, and serving freshness. Scheduler success is one process observation; product data correctness requires independent checks. Restoration must preserve active manifests, source replay history, transformation versions, and access-control state needed to reproduce the promised dataset.

## 5.5.20.6 Try making the rerun look successful

A failed job reruns `INSERT total=total+input` against the same tenant row with no run identity. What can happen?

Already incorporated input is added again. Use immutable generation output or an idempotent keyed update under a defined progress contract, and retain the input identity that proves which work belongs to that output.

For another exercise, compute the dashboard's “fresh as of” value from the machine's current clock after a retry, without retaining source position. The timestamp can look recent while the output still reflects old data. Freshness should describe incorporated source evidence, not merely the latest process activity.

An end-to-end pipeline is complete when the served answer can name the input and decisions that produced it. Stable generations and explicit publication let a retry repair progress without changing history underneath the reader.

## Sources

- [Apache Airflow best practices](https://airflow.apache.org/docs/apache-airflow/stable/best-practices.html) — Repeatable tasks, pinned partitions, and avoiding incomplete outputs; stable documentation consulted on the verification date.
- [Armbrust et al.: Delta Lake](https://www.vldb.org/pvldb/vol13/p3411-armbrust.pdf) — Original PVLDB 2020 paper on transaction-log-backed table generations over object storage; no Delta implementation tested.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Read and write transaction behavior used by the two-store snapshot/publication fixture.

Verified on: 2026-12-15

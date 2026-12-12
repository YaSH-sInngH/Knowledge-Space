<a id="topic-3-8-5"></a>
# 3.8.5 Vacuum and bloat

The document service deletes 4,000 of its 5,000 old records, but the table file remains the same size. A manual VACUUM runs, and an export still reads all 5,000 records. Someone declares vacuum broken and proposes VACUUM FULL during peak traffic.

The missing explanation is the lifetime of a version. [3.8.4](QA-3.8.4-mvcc-snapshots.md#topic-3-8-4) showed why an older reader can still need a tuple that newer readers no longer see. Cleanup must respect that need before deciding what space can be reused or returned.

## 3.8.5.1 Separate invisible, removable, reusable, and returned

A DELETE changes which tuples newer snapshots see. It does not promise to erase their bytes immediately. An older snapshot may still retrieve those records, so physically removing them would violate its view.

After no relevant transaction needs an obsolete version, cleanup can remove it and make capacity reusable. Reusable space remains part of the relation: later inserts or updates can use it without extending the file. Returning space to the operating system is a separate action.

```text
old version still needed -> retain
                |
       no relevant reader needs it
                |
         reclaim for reuse
                |
     later write can use the space
```

The arrows describe prerequisites, not a promise about when background work runs. A table with reusable capacity is not automatically unhealthy. Bloat describes excess allocated storage relative to the useful live data and the workload's intended free-space reserve. Diagnosing it requires a baseline and an operational consequence, not merely noticing that file bytes exceed live payload bytes.

## 3.8.5.2 Let an old snapshot hold the cleanup boundary

The fixture inserts 5,000 documents, vacuums them, and opens a Repeatable Read transaction that counts all 5,000. Another connection deletes IDs 1 through 4,000 and commits. A fresh count is 1,000; the old transaction still counts 5,000.

The maintenance connection performs one cleanup attempt, then inspects the physical table:

```sql
VACUUM (TRUNCATE FALSE) vacuum_lab.documents;
SELECT table_len,dead_tuple_count,free_space
FROM pgstattuple('vacuum_lab.documents');
```

The Python variable `held` stores these three fields while the old reader is open. The later variable `cleaned` stores them after that reader ends and another cleanup runs. Comparing dead count, free space, and total length separately prevents one success criterion from hiding another.

Running standard VACUUM while that snapshot is open cannot reclaim the versions the reader needs. A physical `pgstattuple` scan reports 4,000 dead tuples in this controlled case, yet that label alone does not establish that vacuum may remove them under the current visibility horizon. The old reader proves they still have a visibility obligation.

After the old transaction rolls back, another VACUUM reclaims those versions. The measured dead-tuple count becomes zero and measured free space rises from 10,616 to 570,120 bytes. The main relation remains 712,704 bytes because this experiment explicitly uses `TRUNCATE FALSE` to keep tail truncation from obscuring reuse.

This makes two claims separable: cleanup succeeded, and the file did not shrink. Both can be true. Before escalating to a rewrite, inspect old snapshots and the actual reuse state rather than using file size as the only success criterion.

## 3.8.5.3 Understand what normal vacuum can and cannot shrink

Standard VACUUM can run alongside ordinary reads and writes, though it still acquires locks and consumes I/O and CPU. It normally makes obsolete tuple space reusable. It can also truncate completely empty trailing pages when allowed and when it can acquire the required lock; it does not compact every internal hole into a smaller file.

The fixture next inserts 4,000 comparable rows into the reclaimed space. The heap remains 712,704 bytes. Reuse avoided growth even though no earlier bytes were returned to the operating system. This is a positive outcome when the service is expected to grow again.

VACUUM FULL instead rewrites the table compactly and requires an ACCESS EXCLUSIVE lock that blocks ordinary access. It needs additional storage while rewriting and can rebuild associated indexes. In this experiment, after removing the replacement rows, FULL reduces the main relation to 147,456 bytes while retaining 1,000 logical rows.

That measured shrink does not justify running FULL routinely or during peak traffic. Choose a rewrite only after establishing that persistent excess space matters, normal reuse is insufficient for the workload, and the lock, disk, and recovery budget are acceptable. A growing table may quickly need the freed capacity again.

## 3.8.5.4 Connect vacuum to an index-only read

Vacuum also maintains the visibility map. Its all-visible bit records that a heap page's tuples are known visible to all relevant transactions. An index-only scan can use that evidence instead of fetching the heap to establish visibility for each candidate.

In the fixture, selecting indexed ID 4,900 initially produces zero heap fetches. Updating its unindexed payload changes the page state and clears relevant visibility evidence. The same index-only query now needs one heap fetch. After vacuum, the query returns to zero heap fetches.

The node name stays Index Only Scan throughout. It describes the eligible access shape, not a guarantee that no heap access occurs in every execution. The visibility map is conservative: an unset bit does not prove a page contains invisible rows; it means the shortcut is not available.

An all-frozen bit serves a different maintenance purpose, helping identify pages whose tuples no longer need ordinary old-XID processing. All-visible and all-frozen are not interchangeable labels. Tuple freezing preserves safe visibility interpretation as transaction IDs age; it is not an instruction to discard valid old business data.

## 3.8.5.5 Keep automatic maintenance ahead of sustained churn

Autovacuum is PostgreSQL's background machinery for vacuum and automatic analysis. Its work supports space reuse, visibility information, statistics maintenance, and protection against transaction-ID or multitransaction-ID wraparound. ANALYZE refreshes planner statistics; vacuum's physical cleanup is not a replacement for understanding those statistics.

The 32-bit transaction-ID space wraps. PostgreSQL must ensure sufficiently old tuple transaction metadata remains safely interpretable before wraparound becomes dangerous. A database with little apparent dead space may still need anti-wraparound maintenance. Do not disable autovacuum globally because one table seems read-only or because a vacuum competes with application work.

Monitor modification rates and per-table maintenance progress, not just a cluster-wide default. Large or heavily updated tables can need different thresholds and resource budgets. Investigate long transactions, prepared transactions, relevant replication feedback, and slot horizons when cleanup cannot advance. WAL retention and heap-version retention are related operational concerns but are not the same storage accounting problem.

Statistics such as `n_dead_tup` are estimates, while extension-based scans can inspect physical tuples more directly at additional cost. An inspection itself runs over changing data, so capture scope, time, and concurrent activity. Avoid converting one sampled number into a universal bloat percentage without explaining its method.

The fixture disables autovacuum only on its short-lived scratch table so the two cleanup phases are observable. Dropping the schema removes that altered table configuration. This is not a recommended production maintenance policy.

## 3.8.5.6 Execute retention, reuse, visibility, and rewrite separately

Use `internals_lab.py` and the disposable setup from 3.8.1. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. The `pgstattuple` extension requires appropriate installation and inspection privileges; this isolated lab uses an administrative connection.

Save the following as `vacuum_check.py` and run `.venv/bin/python vacuum_check.py`. `stats` reports physical length, dead tuples, and free space. `heap_fetches` reads the relevant execution-plan field. The old connection exists only to retain a snapshot; all VACUUM statements run on the autocommit connection outside an explicit transaction block.

```python file=vacuum_check.py
from internals_lab import connect,scalar,plan,nodes

def heap_fetches(db):
    p=plan(db,'SELECT id FROM vacuum_lab.documents WHERE id=4900')
    scans=[n for n in nodes(p) if n['Node Type']=='Index Only Scan']
    assert len(scans)==1
    return scans[0]['Heap Fetches']

def stats(db):
    return db.execute("SELECT table_len,dead_tuple_count,free_space FROM pgstattuple('vacuum_lab.documents')").fetchone()

with connect() as db,connect() as old:
    db.execute('CREATE EXTENSION IF NOT EXISTS pgstattuple')
    db.execute('DROP SCHEMA IF EXISTS vacuum_lab CASCADE')
    db.execute('CREATE SCHEMA vacuum_lab')
    db.execute('''CREATE TABLE vacuum_lab.documents(id integer PRIMARY KEY,payload text)
        WITH(autovacuum_enabled=false)''')
    db.execute("INSERT INTO vacuum_lab.documents SELECT n,repeat('x',100) FROM generate_series(1,5000) g(n)")
    db.execute('VACUUM (ANALYZE) vacuum_lab.documents')
    initial_bytes=scalar(db,"SELECT pg_relation_size('vacuum_lab.documents')")
    first_fetches=heap_fetches(db)
    old.execute('BEGIN ISOLATION LEVEL REPEATABLE READ')
    assert scalar(old,'SELECT count(*) FROM vacuum_lab.documents')==5000
    db.execute('DELETE FROM vacuum_lab.documents WHERE id<=4000')
    db.execute('VACUUM (TRUNCATE FALSE) vacuum_lab.documents')
    held=stats(db)
    assert held[1]==4000
    assert scalar(old,'SELECT count(*) FROM vacuum_lab.documents')==5000
    assert scalar(db,'SELECT count(*) FROM vacuum_lab.documents')==1000
    old.execute('ROLLBACK')
    db.execute('VACUUM (TRUNCATE FALSE,ANALYZE) vacuum_lab.documents')
    cleaned=stats(db)
    assert cleaned[1]==0 and cleaned[2]>held[2]
    assert cleaned[0]==initial_bytes
    db.execute("UPDATE vacuum_lab.documents SET payload='changed' WHERE id=4900")
    changed_fetches=heap_fetches(db)
    db.execute('VACUUM (TRUNCATE FALSE) vacuum_lab.documents')
    final_fetches=heap_fetches(db)
    assert first_fetches==0 and changed_fetches>0 and final_fetches==0
    db.execute("INSERT INTO vacuum_lab.documents SELECT n,repeat('x',100) FROM generate_series(6001,10000) g(n)")
    reused_bytes=scalar(db,"SELECT pg_relation_size('vacuum_lab.documents')")
    assert reused_bytes<=initial_bytes
    db.execute('DELETE FROM vacuum_lab.documents WHERE id>=6001')
    db.execute('VACUUM (TRUNCATE FALSE) vacuum_lab.documents')
    db.execute('VACUUM FULL vacuum_lab.documents')
    compact_bytes=scalar(db,"SELECT pg_relation_size('vacuum_lab.documents')")
    assert compact_bytes<initial_bytes
    assert scalar(db,'SELECT count(*) FROM vacuum_lab.documents')==1000
    print('held/cleaned',held,cleaned,'heap fetches',first_fetches,changed_fetches,final_fetches)
    print('initial/reused/rewritten bytes',initial_bytes,reused_bytes,compact_bytes)
    db.execute('DROP SCHEMA vacuum_lab CASCADE')
```

The executed checks confirmed 5,000 versus 1,000 visible rows during the held snapshot, retained versus reclaimed physical versions, unchanged bytes after standard cleanup, reuse without growth, heap fetches 0/1/0, and shrink after a controlled FULL rewrite. Exact byte counts can change with types, storage settings, or server versions.

No wraparound event, autovacuum scheduling load test, standby feedback case, production rewrite outage, or index-bloat repair was executed. The evidence concerns this table's heap and one visibility-dependent lookup; diagnosing a real index's excess storage requires inspecting that index separately.

## 3.8.5.7 Try responding to a large file

A table stays large after a bulk delete, but incoming inserts reuse its free space and latency meets the service target. What evidence would justify an immediate FULL rewrite?

Size alone is insufficient. Establish whether the retained allocation creates a meaningful disk, scan, cache, backup, or operating-budget problem, then compare that cost with rewrite blocking and extra disk requirements. Reuse and stable performance may justify leaving the capacity allocated.

For an investigation variation, leave the old reader open after the application stops fetching rows and inspect its transaction state and snapshot horizon. Predict that another VACUUM still cannot erase its required versions. Then end the transaction and compare physical cleanup, rather than repeatedly increasing vacuum frequency against an unchanged blocker.

Vacuum is the maintenance side of allowing several versions to coexist. Its success is often capacity safely reused, not a smaller file, and its limits often reveal a reader or workload whose lifetime the system has not budgeted.

## Sources

- [PostgreSQL 18: Routine Vacuuming](https://www.postgresql.org/docs/18/routine-vacuuming.html) — reuse, truncation, autovacuum, statistics, and wraparound prevention.
- [PostgreSQL 18: VACUUM](https://www.postgresql.org/docs/18/sql-vacuum.html) — FULL, locking, truncation controls, and transaction restrictions.
- [PostgreSQL 18: Visibility Map](https://www.postgresql.org/docs/18/storage-vm.html) — all-visible/all-frozen bits and modification behavior.
- [PostgreSQL 18: pgstattuple](https://www.postgresql.org/docs/18/pgstattuple.html) — physical tuple/free-space inspection and privileges.
- [PostgreSQL 18: Index-Only Scans](https://www.postgresql.org/docs/18/indexes-index-only-scans.html) — visibility-dependent heap fetches.

Verified on: 2026-12-12

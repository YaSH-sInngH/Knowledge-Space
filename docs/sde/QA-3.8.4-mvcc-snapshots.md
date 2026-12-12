<a id="topic-3-8-4"></a>
# 3.8.4 MVCC snapshots

An export starts reading a document while another request corrects its heading. After the correction commits, the export still reads the old heading, while a new request sees the corrected one. Inspection shows both tuple versions on the same page. Which one is “the row”?

Multiversion concurrency control, abbreviated MVCC, lets different transactions read appropriate versions of shared data. [3.4.2](QA-3.4.2-isolation-levels.md#topic-3-4-2) established the user-visible isolation behavior. Here we connect that behavior to tuple metadata and snapshots, extending [3.8.1's physical update](QA-3.8.1-pages-and-storage-layout.md#topic-3-8-1).

## 3.8.4.1 Preserve an old version instead of making readers wait for the new one

Our document begins as `Guide`. Updating it to `Revised` creates a new tuple version and marks the old version with information about the updating transaction. The old version does not immediately become unreadable to every transaction.

A tuple's xmin identifies its creating transaction. Its xmax can record a deleting/updating transaction, but can also encode row-lock-related information, including multitransaction state. Therefore “xmax is nonzero, so this row is deleted” is not a valid general visibility rule. Status bits and transaction state matter too.

```text
old tuple: Guide   xmin=creator   xmax=updater
                         |
                  update relationship
                         |
new tuple: Revised xmin=updater   xmax=not deleted
```

This is a simplified update case, not a full decoding of every header state. PostgreSQL combines tuple metadata, transaction commit/abort information, and the reading transaction's visibility rules to decide which version qualifies.

An ordinary MVCC SELECT can read an appropriate committed version without waiting for a row updater to commit. That does not eliminate all locking: reads still acquire table locks, schema changes can conflict, and SELECT FOR UPDATE deliberately participates in row locking. Read/write version visibility and lock acquisition answer different questions.

## 3.8.4.2 Remember which transactions were unfinished at the boundary

A snapshot records a visibility boundary rather than copying the database's pages. Its representation includes a lower transaction-ID boundary, an upper boundary, and relevant transactions still in progress within those boundaries.

On the reader connection, the experiment establishes and records its view with:

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT pg_current_snapshot()::text;
```

The returned text is saved in the Python variable `snapshot`. Later diagnostics pass that saved value back as a bound parameter, so they examine the same boundary rather than accidentally obtaining a newer snapshot from another connection. The writer remains uncommitted at this point in the schedule.

In the measured run, the snapshot text was `797:799:797`. The writer's transaction ID was 797. Transaction 798 had already committed, but 797 was unfinished when the reader established its snapshot. These numerical identifiers are one run's observations; later executions allocate different numbers.

The list matters. Transaction IDs are assigned in an order, but their transactions need not commit in that order. A rule that simply accepts every numerically smaller transaction would incorrectly accept an unfinished writer. The snapshot retains the fact that writer 797 was in progress even after it later commits.

The fixture uses `pg_snapshot_xip` to inspect the in-progress list and `pg_visible_in_snapshot` to ask whether that writer transaction is visible under the stored snapshot. It returns false. This function is not a complete tuple-visibility oracle: it does not replace all checks of tuple headers, abort state, self-writes, and related details.

PostgreSQL's 32-bit stored transaction IDs also wrap, while exposed xid8-based diagnostic functions provide a wider representation. Do not compare raw stored IDs as permanent chronological timestamps. Maintenance must preserve the ability to interpret old versions safely; the vacuum lesson develops that consequence.

## 3.8.4.3 A commit does not rewrite an existing reader's history

The controlled schedule is:

```text
writer:  update Guide -> Revised, still uncommitted
other:   complete a later transaction
reader:  establish Repeatable Read snapshot, read Guide
writer:  commit
reader:  read Guide again
fresh:   read Revised
```

Repeatable Read keeps the transaction's snapshot from its first relevant statement. BEGIN alone does not freeze the data at that wall-clock instant. The fixture separately begins a transaction, lets a correction commit before its first read, and confirms that first read sees the correction.

Read Committed ordinarily takes a fresh statement snapshot, so a later SELECT can see the newly committed version. Repeatable Read retains the earlier view. Neither requires copying a table for the reader; both resolve version visibility against their applicable snapshot.

The reader also sees its own writes. After the external correction, it edits a different, unchanged document from `Draft` to `Own edit` and reads that new value. A simplistic interpretation of its old snapshot as “nothing after this boundary is visible” would fail to explain self-writes.

This stable snapshot is useful for a coherent export, but does not by itself prove all application decisions are serializable. Write-skew cases from 3.4.2 still matter. Snapshot stability and correctness of concurrent business rules are separate properties.

## 3.8.4.4 Reading an old version does not guarantee permission to update it

After reading `Guide` again, the Repeatable Read transaction attempts to change that same document. Another transaction has changed it since the reader's snapshot. PostgreSQL rejects the attempted update with serialization failure, SQLSTATE 40001, rather than letting the old snapshot silently overwrite the newer committed version.

The transaction must roll back, including its earlier `Own edit` to the other document. The test verifies that a fresh reader still sees `Draft` there. Catching the update error without rolling back would leave the transaction failed, not ready to continue meaningful work.

Retry, when appropriate, means restarting the complete transaction and recomputing the decisions based on fresh reads. It does not mean replaying only the final UPDATE while retaining old assumptions. Keep retries bounded and account separately for external effects or an unknown outcome around COMMIT.

Under Read Committed, UPDATE has its own rules for waiting on a changed target and checking the updated row's condition. Do not extrapolate this Repeatable Read rejection into a claim that every concurrent update always produces 40001. [3.8.7](QA-3.8.7-inspect-actual-plans-and-transaction-interleavings.md#topic-3-8-7) will combine a real lock wait with the actual plan of that path.

## 3.8.4.5 Connect visibility to retained storage

While the old reader remains open, the old tuple may still be needed. Inspection in this fixture finds an old version whose xmax is the writer's ID and a new version whose xmin is that same ID. The old version's update pointer leads to the new physical item.

The inspection reads raw page contents through `pageinspect`; it is not an ordinary MVCC SELECT. Physical presence therefore does not imply the inspecting SQL transaction may retrieve that tuple as a visible business row. Raw diagnostics and application queries deliberately expose different abstractions.

Long-held snapshots can delay cleanup even when no query is actively consuming rows. An idle application transaction can therefore impose maintenance costs without visibly using CPU. Age, transaction state, backend snapshot horizons, and replication-related retention deserve investigation when dead versions accumulate.

A snapshot is a boundary on what a reader may see, not a guarantee that the system retains an arbitrary historic view forever for later requests. Exported snapshots and long-lived transactions have specific lifetimes and operating costs. Reproducible historical analytics may need stored data versions rather than an indefinitely open transaction.

## 3.8.4.6 Inspect the transaction and its tuple versions

Use `internals_lab.py` and the disposable PostgreSQL setup from 3.8.1. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and pageinspect. Save as `snapshot_check.py` and run `.venv/bin/python snapshot_check.py`.

The four connections have distinct roles: setup inspects pages, writer changes the document, reader retains a snapshot, and fresh performs later observations. The otherwise unrelated transaction on fresh intentionally commits a later assigned ID so the snapshot's in-progress list demonstrates why an upper ID boundary alone is insufficient.

```python file=snapshot_check.py
from internals_lab import connect,scalar
from psycopg import errors

with connect() as setup,connect() as reader,connect() as writer,connect() as fresh:
    setup.execute('CREATE EXTENSION IF NOT EXISTS pageinspect')
    setup.execute('DROP SCHEMA IF EXISTS snapshot_lab CASCADE')
    setup.execute('CREATE SCHEMA snapshot_lab')
    setup.execute('''CREATE TABLE snapshot_lab.documents(id integer PRIMARY KEY,title text)
        WITH(autovacuum_enabled=false,fillfactor=70)''')
    setup.execute("INSERT INTO snapshot_lab.documents VALUES(1,'Guide'),(2,'Draft')")
    with writer.transaction():
        writer.execute("UPDATE snapshot_lab.documents SET title='Revised' WHERE id=1")
        writer_xid = str(scalar(writer,'SELECT pg_current_xact_id()'))
        scalar(fresh,'SELECT pg_current_xact_id()')  # Commit a later assigned XID.
        reader.execute('BEGIN ISOLATION LEVEL REPEATABLE READ')
        snapshot = scalar(reader,'SELECT pg_current_snapshot()::text')
        in_progress = scalar(reader,'SELECT array_agg(x::text) FROM pg_snapshot_xip(%s::pg_snapshot) x',(snapshot,))
        assert writer_xid in in_progress
        assert scalar(reader,'SELECT title FROM snapshot_lab.documents WHERE id=1') == 'Guide'
    assert scalar(fresh,'SELECT title FROM snapshot_lab.documents WHERE id=1') == 'Revised'
    assert scalar(reader,'SELECT title FROM snapshot_lab.documents WHERE id=1') == 'Guide'
    assert scalar(reader,'SELECT pg_visible_in_snapshot(%s::xid8,%s::pg_snapshot)',(writer_xid,snapshot)) is False
    versions = setup.execute("""SELECT lp,t_xmin::text,t_xmax::text,t_ctid::text
        FROM heap_page_items(get_raw_page('snapshot_lab.documents',0))
        WHERE lp_flags=1 ORDER BY lp""").fetchall()
    assert any(row[1]==writer_xid for row in versions)
    assert any(row[2]==writer_xid for row in versions)
    reader.execute("UPDATE snapshot_lab.documents SET title='Own edit' WHERE id=2")
    assert scalar(reader,'SELECT title FROM snapshot_lab.documents WHERE id=2') == 'Own edit'
    try:
        reader.execute("UPDATE snapshot_lab.documents SET title='Stale edit' WHERE id=1")
    except errors.SerializationFailure:
        reader.execute('ROLLBACK')
    else:
        raise AssertionError('expected snapshot update conflict')
    assert scalar(fresh,'SELECT title FROM snapshot_lab.documents WHERE id=2') == 'Draft'
    reader.execute('BEGIN ISOLATION LEVEL REPEATABLE READ')
    fresh.execute("UPDATE snapshot_lab.documents SET title='Newest' WHERE id=1")
    assert scalar(reader,'SELECT title FROM snapshot_lab.documents WHERE id=1') == 'Newest'
    reader.execute('ROLLBACK')
    print('snapshot',snapshot,'writer XID',writer_xid,'physical versions',versions)
    print('old snapshot=Guide/fresh=Revised; own write visible; stale update 40001 rolled back; BEGIN alone did not freeze snapshot')
    setup.execute('DROP SCHEMA snapshot_lab CASCADE')
```

The executed assertions confirmed the writer in the in-progress list, old/fresh readers disagreeing as expected, old and new physical metadata, visibility of a self-write, rollback after a 40001 conflict, and the first-read rather than BEGIN boundary. The example's IDs and physical offsets can change in another run.

No exported-snapshot integration, wraparound experiment, production long-transaction workload, or exhaustive tuple-header visibility implementation was tested. The simplified metadata explanation is bounded by this controlled ordinary update; use PostgreSQL's documented and implemented visibility machinery rather than attempting to recreate it from xmin/xmax comparisons in application SQL.

## 3.8.4.7 Try identifying the expensive idle reader

An export finishes generating its file but leaves its Repeatable Read transaction open for an hour. No rows are being fetched. Why can that still matter to a busy document table?

Its retained snapshot can require old versions to remain available, preventing reclamation that newer readers would permit. End the transaction promptly after the coherent read is complete. For a long export, evaluate the consistency requirement and operating budget rather than assuming inactivity makes the snapshot free.

For an investigation variation, run the same two-read schedule at Read Committed and compare snapshot text and visible titles before and after the writer's commit. Predict that the second statement can see `Revised`; then explain why an explicitly retained Repeatable Read snapshot behaves differently without blocking the writer.

MVCC separates physical existence from visibility. The same page can support several honest views of a document, provided the snapshot rules and the lifetime of those views remain explicit.

## Sources

- [PostgreSQL 18: MVCC Introduction](https://www.postgresql.org/docs/18/mvcc-intro.html) — multiversion reads and concurrency.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — snapshot boundaries, self-writes, update conflicts, and retries.
- [PostgreSQL 18: Transaction ID and Snapshot Information](https://www.postgresql.org/docs/18/functions-info.html#FUNCTIONS-PG-SNAPSHOT) — snapshot representations and xid8 diagnostic functions.
- [PostgreSQL 18: Database Page Layout](https://www.postgresql.org/docs/18/storage-page-layout.html) — tuple transaction fields and update links.
- [PostgreSQL 18: pageinspect](https://www.postgresql.org/docs/18/pageinspect.html) — physical tuple inspection used in the experiment.

Verified on: 2026-12-12

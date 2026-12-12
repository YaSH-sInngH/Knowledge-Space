<a id="topic-3-11-4"></a>
# 3.11.4 Rehearse a backfill under writes

The queue now has a workable access path. A new search feature needs a lowercase title beside each document's original title. Filling old rows is easy while the application is stopped. The deployment cannot stop editing documents, so the real question is whether yesterday's migration work can overwrite today's edit—or leave tomorrow's insert unfinished.

This hypothetical rehearsal covers [3.11.4](README.md#topic-3-11-4). It builds on [3.5.1 safe schema and data changes](QA-3.5.1-safe-add-backfill-not-null-and-rename-operations.md#topic-3-5-1) and [3.5.2 phased migrations](QA-3.5.2-zero-downtime-and-phased-migrations.md#topic-3-5-2). Here `normalized_title` means exactly PostgreSQL `lower(title)` under the fixture's locale. It is a derived field, not an independently editable display title, a multilingual search specification, or a security identity.

## 3.11.4.1 Turn “under writes” into specific interference

Before implementing the repair, design two schedules. In the first, a worker selects missing rows and an editor changes one before the worker updates it. In the second, the editor holds an uncommitted row update while the worker tries to fill that row. After both schedules, every completed value must derive from the current title.

Start with six documents, `Guide 1` through `Guide 6`. Add a nullable text column for the new value. NULL is a marker for missing data, so `normalized_title IS NULL` identifies unfinished work. A one-time copy would fill the six existing rows but do nothing for later inserts or edits. A default does not continuously derive this column from another column's current value.

The first repair therefore belongs on the write path. A BEFORE row trigger executes before an inserted or updated row is stored. Its `NEW` record contains the proposed row. Assigning `NEW.normalized_title=lower(NEW.title)` makes every ordinary write derive the new field from that same write's title. Returning NEW lets PostgreSQL store the revised record.

```sql
CREATE FUNCTION normalize_title() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.normalized_title=lower(NEW.title);
    RETURN NEW;
END $$;
```

This is a construction fragment; the complete program also installs the trigger. The dollar-delimited body encloses procedural SQL without escaping its internal quotes. The trigger fires on every INSERT or UPDATE, so a client that tries to set only the derived field has that supplied value replaced by the canonical derivation. That is intentional for this requirement. It would be wrong for a user-owned override field.

## 3.11.4.2 Close new omissions before repairing history

Publish the nullable column, function, trigger, and two checks in one short transaction. This prevents a visible deployment interval with a new field but no compatibility rule. The old application continues writing `title`; the database supplies its derived companion.

The presence check requires a non-NULL new value. The matching check requires equality with `lower(title)`. Adding them as NOT VALID postpones checking historical rows while enforcing them on newly inserted or updated rows. A plain equality check alone would not reject NULL because SQL's unknown result does not violate a CHECK condition. The separate presence check closes that gap.

Existing missing rows are allowed to remain until backfilled. Any updated old row passes through the trigger first and becomes complete before its checks run. A writer that disables the trigger, uses a path where it does not fire, or changes the derivation protocol falls outside this compatibility assumption. Permissions and deployment ownership must keep those paths controlled.

The fixture has short session lock timeouts. Those turn an unexpectedly blocked schema operation into a failure rather than an indefinite wait. The rehearsal does not establish that a real deployment's ALTER TABLE operations meet its request-latency budget; measure lock acquisition against the actual workload.

## 3.11.4.3 Recheck the missing-work premise at the write

The worker selects at most two IDs, ordered by primary key. It must not carry a precomputed old title across the interval before updating. Its UPDATE derives from the row being modified and repeats the missing-value predicate:

```sql
UPDATE documents
SET normalized_title=lower(title)
WHERE id=ANY(%s) AND normalized_title IS NULL
RETURNING id;
```

This partial fragment is sent through Psycopg with a bound list of integer IDs. `ANY` compares an ID against the array adapted from that list. The second condition says an ID being selected earlier does not authorize replacing a value that is now complete. RETURNING reports what this execution actually changed.

The first selection returns IDs 1 and 2. An editor changes row 2 to `REVISED TWO`. The trigger stores `revised two`, and the editor commits. The worker then skips 2 and fills only 1. Selection size two is not a promise that two rows will be modified.

For row 3, make the overlap stronger:

```text
editor: BEGIN -> title='REVISED THREE' -> hold lock
worker: UPDATE missing row 3 ------------> waits
editor: COMMIT
worker: recheck NULL condition -> no update
row 3: REVISED THREE / revised three
```

The observer verifies that the editor's database process is blocking the worker through `pg_blocking_pids`. When the editor commits, PostgreSQL Read Committed rechecks the worker's condition against the updated row. The trigger has already populated `normalized_title`, so it no longer qualifies. The worker returns an empty ID list. A zero-sized update here means a competing writer completed this selected work, not that the whole table is finished.

## 3.11.4.4 Resume by finding unfinished work

After those interleavings, rows 1–3 are complete. Simulate discarding all worker-local selection state and call the same selection function again. It finds 4 and 5, then 6. Committed data remembers progress; an in-memory cursor is unnecessary for correctness in this single-worker rehearsal.

Do not use OFFSET over the shrinking missing set. After completing two rows, skipping two remaining rows would skip work. Likewise, an empty UPDATE result for one stale selection should lead to another selection, rather than unconditional termination. The reference loop stops only when its fresh selection has no missing rows.

Once the final audit finds neither missing nor mismatching values, validate both checks and add NOT NULL. New writes are already protected, so validation establishes the historical part of the promise. The final constraint makes presence explicit in the column definition. Only then can readers rely on the new column without a fallback for old rows.

The walrus operator `ids := candidates(worker)` assigns the freshly returned list while testing whether it is nonempty. Each `fill` transaction commits at most two selected rows. This bounds its row-change batch; it does not guarantee a bounded scan cost, waiting time, total migration duration, or WAL volume. WAL is the write-ahead log used for recovery and replication, so a backfill can pressure replicas even when its individual commits are small.

## 3.11.4.5 Run the rehearsal and challenge its assumptions

Use the exact `scale_lab.py` from [3.11.1](QA-3.11.1-reproduce-a-lost-update-or-write-skew-case.md#topic-3-11-1) beside `backfill_drill.py`. The tested environment is local Docker, PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Run `python backfill_drill.py`. All objects and destructive negative controls live inside the disposable fixture.

```python file=backfill_drill.py
from concurrent.futures import ThreadPoolExecutor
import time
import psycopg
from scale_lab import ScaleLab, scalar


def candidates(db):
    return [r[0] for r in db.execute('SELECT id FROM documents WHERE normalized_title IS NULL ORDER BY id LIMIT 2')]


def fill(db,ids):
    with db.transaction():
        return [r[0] for r in db.execute('UPDATE documents SET normalized_title=lower(title) WHERE id=ANY(%s) AND normalized_title IS NULL RETURNING id', (ids,))]


with ScaleLab() as lab:
    db,writer,worker = lab.db,lab.connect(),lab.connect()
    db.execute('CREATE TABLE documents(id integer PRIMARY KEY,title text NOT NULL)')
    db.execute("INSERT INTO documents SELECT i,'Guide '||i FROM generate_series(1,6) g(i)")
    with db.transaction():
        db.execute('ALTER TABLE documents ADD COLUMN normalized_title text')
        db.execute("""CREATE FUNCTION normalize_title() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN NEW.normalized_title=lower(NEW.title); RETURN NEW; END $$""")
        db.execute('CREATE TRIGGER keep_normalized BEFORE INSERT OR UPDATE ON documents FOR EACH ROW EXECUTE FUNCTION normalize_title()')
        db.execute('ALTER TABLE documents ADD CONSTRAINT normalized_present CHECK(normalized_title IS NOT NULL) NOT VALID')
        db.execute('ALTER TABLE documents ADD CONSTRAINT normalized_matches CHECK(normalized_title=lower(title)) NOT VALID')
    assert candidates(db) == [1,2]
    selected = candidates(db)
    writer.execute("UPDATE documents SET title='REVISED TWO' WHERE id=2")
    assert fill(worker,selected) == [1]
    assert db.execute('SELECT title,normalized_title FROM documents WHERE id=2').fetchone() == ('REVISED TWO','revised two')
    print('selected [1,2]; writer repaired 2; backfill changed [1]')

    writer.execute('BEGIN')
    writer.execute("UPDATE documents SET title='REVISED THREE' WHERE id=3")
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fill,worker,[3])
        deadline = time.monotonic()+1.5
        while not scalar(db,'SELECT %s=ANY(pg_blocking_pids(%s))', (writer.info.backend_pid,worker.info.backend_pid)):
            assert not future.done(), 'expected blocked backfill'
            assert time.monotonic()<deadline, 'lock wait not observed'
            time.sleep(0.01)
        writer.execute('COMMIT')
        assert future.result(timeout=3) == []
    assert scalar(db,'SELECT normalized_title FROM documents WHERE id=3') == 'revised three'
    print('blocked backfill rechecked predicate: changed []')

    # Restart the algorithm without an in-memory cursor/checkpoint.
    sizes = []
    while ids := candidates(worker):
        sizes.append(len(fill(worker,ids)))
    assert sizes == [2,1]
    assert scalar(db,'SELECT count(*) FROM documents WHERE normalized_title IS NULL OR normalized_title IS DISTINCT FROM lower(title)') == 0
    for constraint in ('normalized_present','normalized_matches'):
        db.execute('ALTER TABLE documents VALIDATE CONSTRAINT '+constraint)
    db.execute('ALTER TABLE documents ALTER COLUMN normalized_title SET NOT NULL')
    writer.execute("INSERT INTO documents(id,title) VALUES(7,'LATE GUIDE')")
    assert scalar(db,'SELECT normalized_title FROM documents WHERE id=7') == 'late guide'
    try:
        with db.transaction():
            db.execute('DROP TRIGGER keep_normalized ON documents')
            db.execute("INSERT INTO documents(id,title) VALUES(8,'BROKEN WRITER')")
    except psycopg.errors.NotNullViolation:
        pass
    else:
        raise AssertionError('missing value escaped final constraint')
    assert scalar(db,'SELECT count(*) FROM documents') == 7
    assert scalar(db,"SELECT count(*) FROM pg_trigger WHERE tgname='keep_normalized' AND NOT tgisinternal") == 1
    print('resumed batches:',sizes,'late insert normalized; bypass rejected; trigger rollback preserved')
```

The executed run selected `[1,2]` but changed only `[1]`, observed row 3's lock wait and zero-row recheck, then completed remaining batches of sizes `[2,1]`. A late old-style insert acquired `late guide`. The final negative control temporarily dropped the trigger inside a transaction and attempted an omitted normalized value. NOT NULL rejected it, and transaction rollback restored the trigger itself. That control demonstrates enforcement after completion rather than merely trusting a zero missing-row count.

Before reading the explanation, remove the second NULL predicate from the worker's UPDATE. Would the demonstrated schedules now necessarily produce a stale normalized value?

**Explanation:** not with this trigger still installed: every UPDATE recomputes from NEW.title, including the worker's update. The predicate prevents unnecessary writes and guards the worker's missing-only contract, while the trigger enforces the derivation on writes. Attribute the property to the component actually supplying it. If you remove the trigger as well and write a previously cached title, the stale edit can reappear in the derived field. That altered design also loses compatibility for future inserts.

For a substantial variation, use a second backfill worker, enlarge the table, and introduce a continuously edited document. Propose worker coordination and an access path for missing rows; measure conflicts, query plans, and remaining-work counts. Add a stop/restart at a committed batch boundary in a separate process. The provided rehearsal discards algorithm state but does not simulate an operating-system process crash or establish throughput under sustained writes.

**Solution approach:** let selection reserve its rows inside the same short transaction that fills them. `FOR UPDATE` locks selected rows; `SKIP LOCKED` asks the selector to pass over rows another transaction already holds. One possible batch statement, replacing the separate selection/fill calls for this variation, is:

```sql
WITH batch AS (
    SELECT id FROM documents
    WHERE normalized_title IS NULL
    ORDER BY id LIMIT 2 FOR UPDATE SKIP LOCKED
)
UPDATE documents AS d
SET normalized_title=lower(d.title)
FROM batch
WHERE d.id=batch.id AND d.normalized_title IS NULL
RETURNING d.id;
```

Keep the existing trigger and constraints. Run each batch in its own transaction and commit before selecting again. With missing IDs 1–6, worker A can lock 1 and 2 while worker B skips them and reserves 3 and 4. When A commits, its completed rows leave the missing set. If A fails before commit, rollback releases its locks and leaves its unfinished rows eligible. Restarting needs no saved offset.

An index on `documents(id) WHERE normalized_title IS NULL` is a candidate access path for the shrinking work set. Inspect the actual batch plan and its maintenance cost on the larger fixture rather than assuming the index is beneficial. Build it using the deployment procedure appropriate to live writers; the simple six-row setup is not evidence about index construction under traffic.

An empty SKIP LOCKED batch means no eligible *unlocked* rows were selected. It cannot certify completion while another worker holds unfinished rows. Wait for all batch transactions to finish and audit globally, including NULL and mismatching values, before validation. A continuously locked row can be skipped repeatedly, so record skipped-progress symptoms and bound the rehearsal. When editors release that row, the trigger may already have completed it; otherwise a later batch must fill it.

Evaluate the separate-process restart by stopping a worker after one acknowledged batch commit, leaving the database running, and launching a fresh worker with no cursor state. Compare the global unfinished count and exact values before stopping and after convergence. For failure during an open batch, use a disposable connection whose termination rolls the transaction back, then verify its rows remain eligible. Accept the variation when every row is correct, late writes stay correct, and no skipped row is mistaken for completed work. These are solution reasoning and acceptance criteria; the supplied program measures the single-worker schedules above.


A backfill is complete when history satisfies the new rule and the live write path keeps it true. Watching the missing count reach zero is useful evidence only after you understand who can make it nonzero again.

## Sources

- [PostgreSQL 18: Trigger Functions](https://www.postgresql.org/docs/18/plpgsql-trigger.html) — NEW records and returned rows in BEFORE row triggers.
- [PostgreSQL 18: ALTER TABLE](https://www.postgresql.org/docs/18/sql-altertable.html) — NOT VALID constraints, validation, NOT NULL, and locking qualifications.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — Read Committed concurrent-update waiting and predicate rechecking.
- [PostgreSQL 18: SELECT](https://www.postgresql.org/docs/18/sql-select.html) — row-locking clauses and the queue-processing use and inconsistent-view limitation of SKIP LOCKED in the exercise solution.
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — CHECK treatment of NULL and why an explicit presence constraint is needed.

Verified on: 2026-12-12

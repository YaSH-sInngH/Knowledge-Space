<a id="topic-3-5-2"></a>
# 3.5.2 Zero-downtime and phased migrations

The new document API is ready, but replacing every running process at once is unrealistic. A background worker still writes `title`; a new server wants to write `display_title`; an administrator may restart yesterday's binary during an incident. A correct final schema cannot rescue these processes if the intermediate schema rejects their queries.

The previous lesson established [3.5.1's safe primitives](QA-3.5.1-safe-add-backfill-not-null-and-rename-operations.md#topic-3-5-1). Now the problem is time: several versions of the application must share a database while its interface changes.

## 3.5.2.1 Compatibility is a property of every intermediate state

An expand–migrate–contract rollout first adds a compatible representation, then moves data and callers, and finally removes the obsolete representation. Expansion gives us both names. Migration makes them agree and moves traffic. Contraction removes the old name only after nobody needs it.

“Zero downtime” describes the service outcome sought by this rollout. It does not mean every database operation takes no locks, every request has zero extra latency, or a production availability target has been demonstrated by a local test. Define the actual availability and latency target before choosing a rollout budget.

Call the old binary V0: it reads and writes only `title`. V1 understands the transition: it can read `COALESCE(display_title,title)` and writes equal values to both columns. V2 uses only `display_title`. `COALESCE` returns the first non-NULL argument, so V1 can still read rows not yet repaired.

| Database state | V0 | V1 | V2 |
|---|---|---|---|
| Original: title only | Works | References missing column | References missing column |
| Both columns, bridge, backfill incomplete | Works | Works with fallback | May read missing values |
| Both columns, bridge, backfill validated | Works | Works | Works |
| Old column removed | Fails | Fails | Works |

This matrix exposes two separate rollout gates. Do not enable V2's new-only reads before repair and validation. Do not drop the old column while either V0 **or V1** remains. A process that knows the new field can still depend on the old one.

## 3.5.2.2 Why copying once cannot keep two names equivalent

After an initial copy, V0 might change document 2's title from `Legacy` to `Revised`. Without coordination the old and new readers now see different headings. Dual writing in V1 cannot fix V0's behavior, because V0 does not know the second column exists.

For this rename, the two columns represent the same value. We can temporarily bridge writes inside the database using a trigger: a function PostgreSQL invokes for each affected row. A BEFORE trigger edits the proposed row before constraints check it and before it is stored. This places old and new field updates inside the same database write.

On an INSERT there is no old row. If only one title is supplied, copy it into the other field. If both are supplied and disagree, reject the statement rather than silently choosing an authority. If both are missing, the original title's NOT NULL requirement rejects the row after the trigger.

On an UPDATE, compare the proposed fields with the old row. `IS DISTINCT FROM` compares values while treating NULL as an ordinary comparable marker; unlike `<>`, it gives a definite result when one side is NULL. Two booleans remember which alias changed.

```text
old row:       title=Legacy    display_title=Legacy
new proposal:  title=Legacy    display_title=Revised
                            |
                  new_changed = true
                            |
stored row:    title=Revised   display_title=Revised
```

If only the old alias changes, copy it forward. If only the new alias changes, copy it backward. If both change to unequal values, reject the ambiguity. If neither changes, fill a previously missing new alias from the old one. When both change to the same value, no correction is needed.

The runnable reference's `sync_titles` function implements those decisions. `NEW` means the proposed row and `OLD` the previously stored row; `TG_OP` identifies INSERT versus UPDATE. `:=` assigns a value inside PostgreSQL's PL/pgSQL function language. Returning `NEW` asks the trigger to store the corrected proposal. The exception uses SQLSTATE `23514`, the database's check-violation code, so the test can catch the intended rejection precisely.

This bridge supports aliases with identical meaning. It is unsuitable if one field is a lossy transformation of the other, or if the values must legitimately diverge. It also does not prevent one user's stale edit from overwriting another user's edit; that requires the version checks taught in [3.4.5](QA-3.4.5-optimistic-locking.md#topic-3-4-5).

## 3.5.2.3 Build the bridge before letting traffic cross

Add the new column and install its trigger in one short transaction. The schema locks prevent an external write from slipping into a committed state where the new field exists but the bridge does not. Avoid a long data repair inside that transaction: the locks stay held until commit.

Once expansion commits, old inserts populate both fields and new-only inserts can populate both fields. Repair the historical rows in bounded batches as developed in 3.5.1. The fixture has one historical row and uses one repair statement; a real large-table rollout must substitute the bounded worker and monitor progress.

Then install and validate the non-null check and set NOT NULL. The ordering here is safe because the bridge already makes writes compatible. Run V1 during migration if fallback reads are needed. Enable V2's new-only read path only when the missing-value audit is clean and validation succeeds.

Next suppose a new query needs an index on `display_title`. A normal index build blocks writes during its build. `CREATE INDEX CONCURRENTLY` permits ordinary writes, at the cost of extra work and transaction/snapshot waits. It must run outside an explicit transaction block; the reference's autocommit connection provides that boundary.

A failed concurrent build can leave an invalid index. An object with the expected name is therefore insufficient evidence of success. Inspect `pg_index.indisvalid` and `indisready`, the catalog flags describing whether the index is valid for queries and ready for writes. Diagnose failed builds and follow the documented rebuild/drop procedure rather than hiding them behind `IF NOT EXISTS`. A concurrent unique index also has uniqueness-enforcement subtleties during a failing build; account for those if adding uniqueness instead of this nonunique lookup index.

These phases need independent operational checkpoints. Record the schema revision, remaining missing-row count, which writers are deployed, index state, lock waits, database write load, replication lag, and request errors. Stop or reduce backfill work when those signals exceed the agreed budget. A retry should have a bounded acquisition window and a deliberate delay; repeatedly queued schema changes can themselves interfere with traffic.

## 3.5.2.4 Remove an interface only after its last user leaves

After V2 is deployed, inventory more than web servers. Scheduled jobs, queue workers, reports, command-line tools, old connection sessions, and rollback artifacts may still send SQL naming `title`. Deployment completion is evidence about binaries, whereas query observation is evidence about actual usage; use both over a representative workload window.

Contraction removes the bridge and old column in one short transaction. V2 can write before and after that boundary. Removing only the bridge first while old callers remain would allow divergence. Removing the old column while V1 remains would break its fallback expression even when the new column contains every value.

Before contraction, rolling back to V0 can remain possible because the bridge has kept `title` current. After contraction, the old binary is incompatible. A reverse schema operation could recreate a column, but doing so is another migration with its own synchronization and rollout requirements. Distinguish rolling back application code, undoing a schema operation, and restoring deleted data; they are different actions.

## 3.5.2.5 Execute a mixed-version rehearsal

Use `migration_lab.py` and the disposable PostgreSQL setup from 3.5.1. This reference was executed with PostgreSQL 18.1 and Psycopg 3.3.10. Save it beside that helper as `phased_check.py` and run it with the same `LESSON_DSN`.

Read it in four pieces: the original row, atomic expansion and bridge installation, mixed writes plus validation, and contraction. The operations after contraction deliberately use V2's INSERT and V0's SELECT to test both sides of the compatibility boundary.

```python file=phased_check.py
from migration_lab import connect, scalar
from psycopg import errors

with connect() as db:
    db.execute('DROP SCHEMA IF EXISTS migration_phases CASCADE')
    db.execute('CREATE SCHEMA migration_phases')
    db.execute('SET search_path TO migration_phases')
    db.execute('CREATE TABLE documents(id integer PRIMARY KEY,title text NOT NULL)')
    db.execute("INSERT INTO documents VALUES(1,'Guide')")
    with db.transaction():
        db.execute('ALTER TABLE documents ADD COLUMN display_title text')
        db.execute('''CREATE FUNCTION sync_titles() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE old_changed boolean; new_changed boolean;
        BEGIN
          IF TG_OP='INSERT' THEN
            IF NEW.title IS NOT NULL AND NEW.display_title IS NOT NULL
               AND NEW.title IS DISTINCT FROM NEW.display_title THEN
              RAISE EXCEPTION 'conflicting titles' USING ERRCODE='23514';
            END IF;
            NEW.display_title := COALESCE(NEW.display_title, NEW.title);
            NEW.title := NEW.display_title;
          ELSE
            old_changed := NEW.title IS DISTINCT FROM OLD.title;
            new_changed := NEW.display_title IS DISTINCT FROM OLD.display_title;
            IF old_changed AND new_changed
               AND NEW.title IS DISTINCT FROM NEW.display_title THEN
              RAISE EXCEPTION 'conflicting titles' USING ERRCODE='23514';
            ELSIF old_changed THEN
              NEW.display_title := NEW.title;
            ELSIF new_changed THEN
              NEW.title := NEW.display_title;
            ELSE
              NEW.display_title := COALESCE(NEW.display_title, NEW.title);
            END IF;
          END IF;
          RETURN NEW;
        END $$''')
        db.execute('''CREATE TRIGGER title_bridge BEFORE INSERT OR UPDATE
            ON documents FOR EACH ROW EXECUTE FUNCTION sync_titles()''')
    db.execute("INSERT INTO documents(id,title) VALUES(2,'Legacy')")
    db.execute("UPDATE documents SET display_title='Revised' WHERE id=2")
    assert db.execute('SELECT title,display_title FROM documents WHERE id=2').fetchone() == ('Revised','Revised')
    db.execute('UPDATE documents SET display_title=title WHERE display_title IS NULL')
    try:
        db.execute("UPDATE documents SET title='A',display_title='B' WHERE id=1")
    except errors.CheckViolation:
        print('conflicting alias update rejected')
    else:
        raise AssertionError('conflict accepted')
    db.execute('ALTER TABLE documents ADD CONSTRAINT present CHECK(display_title IS NOT NULL) NOT VALID')
    db.execute('ALTER TABLE documents VALIDATE CONSTRAINT present')
    db.execute('ALTER TABLE documents ALTER COLUMN display_title SET NOT NULL')
    db.execute('ALTER TABLE documents DROP CONSTRAINT present')
    db.execute('CREATE INDEX CONCURRENTLY display_lookup ON documents(display_title)')
    assert db.execute("SELECT indisvalid,indisready FROM pg_index WHERE indexrelid='display_lookup'::regclass").fetchone() == (True,True)
    db.execute("INSERT INTO documents(id,display_title) VALUES(3,'New only')")
    with db.transaction():
        db.execute('DROP TRIGGER title_bridge ON documents')
        db.execute('ALTER TABLE documents DROP COLUMN title')
        db.execute('DROP FUNCTION sync_titles()')
    db.execute("INSERT INTO documents(id,display_title) VALUES(4,'After contract')")
    try:
        db.execute('SELECT title FROM documents')
    except errors.UndefinedColumn:
        print('old SQL rejected after contract')
    else:
        raise AssertionError('old interface retained')
    assert scalar(db,'SELECT count(*) FROM documents') == 4
    print('legacy and new writes bridged; index valid; new-only survives contract')
```

The executed assertions confirmed that a legacy INSERT was mirrored, a new-field UPDATE changed both aliases, contradictory values were rejected, the concurrent index was ready and valid, and new-only INSERTs worked on both sides of contraction. The final table contained four rows; old SQL failed only when the old interface had been removed.

This is a serial rehearsal of compatibility decisions, not a concurrent deployment or a load experiment. It does not establish a production availability target. Rehearse representative long transactions, interrupted batches, failed index builds, and application-version overlap on staging data before committing to a live window.

## 3.5.2.6 Try finding the unsafe rollback

A deployment operator says: “V2 is healthy, so we can drop `title` now. If needed, we will roll back to V1.” Explain the flaw before reading further.

V1's fallback expression still names `title`. SQL resolves that identifier before it evaluates which COALESCE argument supplies a value. The fact that `display_title` is nonmissing cannot save a reference to a nonexistent column. Contraction therefore removes V1 from the set of usable rollback binaries.

For a practical variation, add tests for old-only UPDATE, equal dual-field UPDATE, conflicting INSERT, and an INSERT omitting both aliases. Predict the stored row or precise rejection before running each statement. Then extend the compatibility matrix with a reporting job that reads both fields and decide what evidence permits its retirement.

For those cases, an old-only change to `title='Old edit'` must copy `Old edit` to the new alias. Equal dual-field updates remain equal. Conflicting supplied INSERT values raise the bridge's check violation, while omitting both values reaches the original NOT NULL rejection. A reporting job that names both aliases blocks contraction until its queries change and the old version is retired.

A safe rollout maintains a usable interface through every intermediate state. The final DROP is small because the long work of making it unnecessary has already happened.

## Sources

- [PostgreSQL 18: ALTER TABLE](https://www.postgresql.org/docs/18/sql-altertable.html) — schema locks, staged validation, and column removal.
- [PostgreSQL 18: CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html#SQL-CREATEINDEX-CONCURRENTLY) — concurrent-build transaction boundaries, waits, and invalid indexes.
- [PostgreSQL 18: PL/pgSQL Trigger Functions](https://www.postgresql.org/docs/18/plpgsql-trigger.html) — BEFORE triggers, NEW, OLD, TG_OP, and returned rows.
- [PostgreSQL 18: Comparison Functions and Operators](https://www.postgresql.org/docs/18/functions-comparison.html) — NULL-safe IS DISTINCT FROM comparisons.

Verified on: 2026-12-12

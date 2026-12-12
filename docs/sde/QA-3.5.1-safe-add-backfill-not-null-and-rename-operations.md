<a id="topic-3-5-1"></a>
# 3.5.1 Safe add, backfill, NOT NULL, and rename operations

A document service stores a heading in `title`. A new API calls it `display_title`, and eventually every document must have that field. Renaming the column looks like a one-line job. The first old worker that asks for `title` turns that convenience into a failed request.

We will separate four decisions: make room for the value, populate existing rows, prevent future omissions, and retire an old name. These decisions change different things. A schema describes which data is permitted; a backfill changes data already stored; a deployment changes which statements clients send.

## 3.5.1.1 Make room before making a promise

Start with document 1, whose title is `Guide`. Adding a nullable text column leaves its new value NULL, the SQL marker for a missing value. The old title remains available. This gives us a state that both the old application and a migration worker can understand.

```sql
ALTER TABLE documents ADD COLUMN display_title text;
```

This fragment is the first operation in the complete experiment below. It changes the table definition without choosing a display title for every document. That distinction matters when the eventual value depends on each existing row.

A default is a value PostgreSQL supplies when an INSERT omits a column. It is not an instruction to copy another column on every write. PostgreSQL 18 can add a column with a constant default without immediately updating each stored row. A volatile default, such as `clock_timestamp()`, requires per-row evaluation instead. Therefore “adding a default always rewrites the table” is an unsafe rule; examine the actual expression and database version.

Even an addition that avoids rewriting rows needs a table lock. A transaction that has merely read the table can delay an operation requiring ACCESS EXCLUSIVE, the lock mode that conflicts with every other table lock mode. Keep the migration transaction short and bound lock acquisition with `lock_timeout`. A timed-out attempt must roll back before retrying; retrying indefinitely during busy traffic is not a deployment plan.

## 3.5.1.2 Fill missing values without erasing deliberate ones

Our fixture has four missing display titles and a fifth document whose display title is deliberately `Override`. A backfill is a controlled process for deriving old rows' new values. It must distinguish missing work from an intentional value.

The following is the batch statement used in the runnable program:

```sql
WITH batch AS (
    SELECT id FROM documents WHERE display_title IS NULL
    ORDER BY id LIMIT 2
)
UPDATE documents AS d SET display_title=d.title
FROM batch WHERE d.id=batch.id
  AND d.display_title IS NULL RETURNING d.id;
```

`batch` names the selected row IDs for this statement. Ordering by the primary key makes the small fixture's selection predictable; limiting it to two bounds the number of updated rows in this transaction. `FROM batch` connects those IDs to the target rows. The second NULL condition keeps the write restricted to values that are still missing when the update applies.

Initially IDs 1 and 2 qualify, so they become `Guide` and `Draft`. Their rows no longer qualify on the next iteration. IDs 3 and 4 follow. ID 5 never qualifies, and `Override` survives. The returned batch sizes are 2, 2, and 0. Zero means this pass found no remaining work; a later incompatible writer could still create more work unless we close that path.

Do not paginate this shrinking set with OFFSET. After updating the first two rows, skipping two qualifying rows would skip unfinished work. Repeating the missing-value predicate also makes interruption recoverable: committed batches stay done, and the next run finds the remaining rows.

This fixture uses one backfill worker. Multiple workers need an explicit coordination design, and large tables need representative query plans, suitable access paths, batch tuning, and monitoring of database load and replication lag. Small commits reduce each transaction's footprint; they do not remove the total write work or the storage needed for old row versions.

## 3.5.1.3 Close the write path, then prove the old rows

Suppose the batch worker catches up and an old client immediately inserts another title-only row. A count of zero missing values was true at an instant, but it did not prevent the next omission.

A staged check can close this race:

```sql
ALTER TABLE documents ADD CONSTRAINT title_present
    CHECK (display_title IS NOT NULL) NOT VALID;
```

`NOT VALID` postpones checking the rows already present. It does **not** disable enforcement for new inserts or updated rows. Even an unrelated update to an old row with a missing display title can now fail. Installing this constraint while incompatible writers remain is a service-breaking action.

The fixture deliberately attempts that failure to expose the boundary. For a live service, first deploy compatible writes, install a compatibility bridge as developed in the next lesson, or explicitly pause writes. Then install the check and complete the backfill. Existing bad rows remain repairable because changing their display title to a nonmissing value satisfies the check.

After repair, validate the check. PostgreSQL scans the old rows under SHARE UPDATE EXCLUSIVE, a table lock that permits ordinary reads and writes but conflicts with some maintenance and schema operations. Validation has real scan cost. Once validation succeeds, the constraint is evidence that every row is nonmissing, while enforcement keeps later writes from invalidating that evidence.

```sql
ALTER TABLE documents VALIDATE CONSTRAINT title_present;
ALTER TABLE documents ALTER COLUMN display_title SET NOT NULL;
ALTER TABLE documents DROP CONSTRAINT title_present;
```

These are separate statements in the experiment. PostgreSQL can use a valid check proving non-nullness to avoid a redundant scan during `SET NOT NULL`. Keep that check present for that command; drop it afterward. Setting the column property still requires its schema lock, so avoiding the scan does not imply avoiding lock acquisition.

```text
nullable column -> compatible writes -> enforced check
       |                                    |
       +---------- bounded repair ----------+
                                            |
                                  validate old rows
                                            |
                                    set NOT NULL
```

The arrows express dependencies, rather than a promise that each stage is instantaneous. The two preparations converge before the stronger column requirement becomes safe.

## 3.5.1.4 Run the failures as well as the happy path

Use a disposable PostgreSQL instance. The experiment drops only its named fixture schema; never point this lab at a shared or production database. Tested here with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Psycopg is the Python PostgreSQL driver.

One local setup uses Docker, an empty socket directory, and temporary database storage:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install 'psycopg[binary]==3.3.10'
mkdir -m 777 migration-socket
docker run --rm -d --network none --name migration-lab   --tmpfs /var/lib/postgresql   -v "$PWD/migration-socket:/var/run/postgresql"   -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18
export LESSON_DSN="host=$PWD/migration-socket user=postgres dbname=postgres"
```

Wait for the container log to report that PostgreSQL is ready. The network is disabled and access is through this local socket. Trust authentication and the writable socket directory are disposable lab conveniences; use an isolated local working directory. The database disappears when its container stops. The major-version image tag may resolve to a newer patch release, so record `SHOW server_version` when reproducing results.

Save this helper as `migration_lab.py`. `autocommit=True` keeps individual statements out of an accidental long transaction. A `transaction()` block below creates an explicit transaction for a batch or failure experiment. `scalar` returns the first field of the first result row.

```python file=migration_lab.py
import os
import psycopg

def connect():
    return psycopg.connect(
        os.environ['LESSON_DSN'], autocommit=True,
        connect_timeout=3,
        options='-c statement_timeout=6000 -c lock_timeout=4000',
    )

def scalar(connection, statement, parameters=()):
    return connection.execute(statement, parameters).fetchone()[0]
```

Save the following beside it as `add_check.py`, then run `.venv/bin/python add_check.py`. The exception handlers catch only the expected failure class; an unexpected failure stops the experiment. Context managers roll back failed explicit transactions before another statement uses the connection.

```python file=add_check.py
from migration_lab import connect, scalar
from psycopg import errors

with connect() as db:
    print('server', scalar(db, 'SHOW server_version'))
    db.execute('DROP SCHEMA IF EXISTS migration_add CASCADE')
    db.execute('CREATE SCHEMA migration_add')
    db.execute('SET search_path TO migration_add')
    db.execute('CREATE TABLE documents(id integer PRIMARY KEY, title text NOT NULL)')
    db.execute("INSERT INTO documents VALUES (1,'Guide'),(2,'Draft'),(3,'Notes')")
    db.execute('ALTER TABLE documents ADD COLUMN display_title text')
    db.execute("INSERT INTO documents VALUES (4,'Legacy',NULL)")
    db.execute("INSERT INTO documents VALUES (5,'Original','Override')")
    db.execute('ALTER TABLE documents ADD CONSTRAINT title_present CHECK(display_title IS NOT NULL) NOT VALID')
    try:
        db.execute("INSERT INTO documents(id,title) VALUES (6,'Late legacy')")
    except errors.CheckViolation:
        print('NOT VALID still rejects a new NULL')
    else:
        raise AssertionError('missing enforcement')
    counts = []
    while True:
        with db.transaction():
            changed = db.execute('''
                WITH batch AS (
                    SELECT id FROM documents WHERE display_title IS NULL
                    ORDER BY id LIMIT 2
                )
                UPDATE documents AS d SET display_title=d.title
                FROM batch WHERE d.id=batch.id
                  AND d.display_title IS NULL RETURNING d.id
            ''').fetchall()
        counts.append(len(changed))
        if not changed:
            break
    assert counts == [2,2,0]
    assert scalar(db, 'SELECT display_title FROM documents WHERE id=5') == 'Override'
    db.execute('ALTER TABLE documents VALIDATE CONSTRAINT title_present')
    db.execute('ALTER TABLE documents ALTER COLUMN display_title SET NOT NULL')
    db.execute('ALTER TABLE documents DROP CONSTRAINT title_present')
    try:
        db.execute("INSERT INTO documents(id,title) VALUES (6,'Late legacy')")
    except errors.NotNullViolation:
        print('physical NOT NULL enforced')
    else:
        raise AssertionError('missing NOT NULL')
    with connect() as blocker:
        with blocker.transaction():
            blocker.execute('SELECT * FROM migration_add.documents')
            try:
                with db.transaction():
                    db.execute("SET LOCAL lock_timeout='50ms'")
                    db.execute('ALTER TABLE documents ADD COLUMN extra text')
            except errors.LockNotAvailable:
                print('nullable ADD timed out behind reader')
            else:
                raise AssertionError('expected lock conflict')
    try:
        with db.transaction():
            db.execute('ALTER TABLE documents RENAME COLUMN title TO legacy_title')
            db.execute('SELECT title FROM documents')
    except errors.UndefinedColumn:
        print('rename breaks old SQL; experiment rolled back')
    else:
        raise AssertionError('old column should be absent')
    assert scalar(db,'SELECT count(*) FROM documents') == 5
    print('backfill batches', counts, 'preserved Override; rows=5')
```

The executed run reported batches `[2, 2, 0]`, preserved `Override`, and retained five rows. It also observed a check violation before validation, a NOT NULL violation afterward, and a lock timeout while another transaction held a reader lock. These are controlled correctness observations, not production timing measurements.

Finally the experiment renames `title` inside a transaction and executes an old query. That query fails because the identifier no longer exists. Rolling back restores the name for this demonstration. A committed rename would keep breaking old callers. A rename preserves stored values, but it does not preserve the interface consumed by deployed SQL.

## 3.5.1.5 Try changing the sequence

Before reading the answer, predict two outcomes. First, move installation of the check until after the backfill, while leaving old writers active. Second, replace `WHERE display_title IS NULL` with an update of every row.

The first change permits a new missing value between repair and enforcement. Installing a NOT VALID check afterward blocks future omissions but does not repair that intervening row; validation will find it. The second change overwrites ID 5's deliberate value with `Original`. Both mistakes arise from ignoring which actor may change which state.

For a substantial variation, add a sixth row between the last two batches, then interrupt and restart the worker. Verify that all committed values survive and the remaining NULL rows are filled. Explain separately how you would make writes compatible before enforcing the check; a successful rerun does not answer that deployment question.

A migration succeeds when its promises match both the stored rows and the statements still arriving. Adding a column creates space for a new promise; repairing data and retiring old callers are the work that makes the promise true.

## Sources

- [PostgreSQL 18: Modifying Tables](https://www.postgresql.org/docs/18/ddl-alter.html) — addition, default evaluation, and column renaming.
- [PostgreSQL 18: ALTER TABLE](https://www.postgresql.org/docs/18/sql-altertable.html) — lock requirements, NOT VALID enforcement, validation, and using an existing check for SET NOT NULL.
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — check and non-null semantics.

Verified on: 2026-12-12

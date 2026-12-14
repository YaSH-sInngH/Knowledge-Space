<a id="topic-4-7-6"></a>
# 4.7.6 Schema compatibility

Acme renames a document's title to display_title. The new server works in its own test, but an old mobile client still reads title, and a background worker still updates the old database column. During rollout, the same document can show two different names. Renaming one property turned out to involve several independent readers and writers.

This hypothetical rollout develops [4.7.6](README.md#topic-4-7-6). [4.1.4](QA-4.1.4-api-versioning-pagination-and-errors.md#topic-4-1-4) introduces API versions. Here we investigate compatibility during overlap: old/new application binaries, database columns, public representations, and retained messages do not all change at the same instant.

## 4.7.6.1 Name the producer and consumer before saying compatible

A schema describes the structure and interpretation of data: field names, types, optionality, and constraints. Compatibility asks whether a particular consumer can correctly use what a particular producer supplies. A newer reader accepting older stored records is one direction; an older reader accepting newer output is the reverse. Terms such as backward and forward compatibility are easy to reverse across tools, so always state the writer/reader pair too.

Our old response is `{"id":7,"title":"Guide"}`. The new response is `{"id":7,"display_title":"Guide"}`. An old client indexing `payload['title']` fails on the new response. Adding display_title while retaining title may preserve that client, but an exact-key validator might reject the additional property. “Additive” describes the shape change; actual consumer behavior determines whether it is safe.

Google's API guidance distinguishes source compatibility, wire compatibility, and semantic compatibility. Those separate questions matter here: a generated client may fail to compile, a parser may reject received data, or the program may parse it successfully and misunderstand it. Changing duration from seconds to milliseconds while keeping an integer is a semantic break with no obvious JSON type error.

| Producer / consumer pair | What our change requires |
|---|---|
| New server / old mobile client | Keep the old API representation or a declared compatible adapter |
| Old database writer / new database reader | Preserve a trusted source of truth during mixed writes |
| New writer / old reader | Continue maintaining the old column until those readers retire |
| Old queued message / new worker | Retain an old-format decoder or migrate/reconcile that message |

## 4.7.6.2 Expand storage before requiring the new field

Dropping title immediately would break old writers. Instead, expand the schema by adding nullable display_title. Nullable means existing rows may initially lack a value; it does not mean the product accepts nameless documents. The expansion preserves the old column so existing binaries can still operate.

The local migration begins with this statement:

```sql
ALTER TABLE documents ADD COLUMN display_title TEXT
```

Afterward Guide has title Guide and display_title NULL. A new reader that immediately selects only display_title returns no name. A naive fix reads `COALESCE(display_title,title)`, choosing the first non-NULL value. That handles unfilled rows but does not handle later old-writer updates. Follow the more revealing sequence:

```text
step                   title           display_title
expand                 Guide           NULL
new writer dual-writes Release Guide   Release Guide
old writer edits       Legacy edit     Release Guide
```

Both columns are now non-NULL and disagree. COALESCE chooses the stale value. A one-time backfill before the last old writer disappears cannot prevent this sequence from recurring.

## 4.7.6.3 Keep one authority during the overlap

Our bridge release keeps title authoritative while old writers still exist. New writes update both columns atomically; bridge reads still use title and map it to whatever public field the selected API version needs.

```python
with db:
    db.execute('UPDATE documents SET title=?,display_title=? WHERE id=7', (title, title))
```

This partial `bridge_write` fragment binds the same value twice in one statement. It avoids creating a new disagreement when the bridge writes, but it cannot force an old binary to maintain the new column. That is why `bridge_read` deliberately selects title. After the old writer's Legacy edit in the diagram, bridge_read returns Legacy edit rather than the stale shadow value.

Only after retiring or fencing **all old writers** do we backfill the new field from the authoritative old one:

```sql
UPDATE documents SET display_title=title
```

In this small fixture, the backfill is one transaction with no old writers remaining. New bridge writers maintain both values together, so after that boundary readers can switch to display_title. The exercise takes the operational retirement condition as an explicit prerequisite; a SQL statement cannot prove that every old worker, scheduled task, repair script, or restored process has stopped.

For a large database, batching and concurrent writes need a verified cutover protocol. If backfill reads a value and updates later, it can overwrite a newer write; predicates, locking, change capture, or another authority mechanism must match the deployment's database semantics. A trigger could instead synchronize old writes during overlap, but that is an alternative design requiring its own tests, not a property supplied by this script.

## 4.7.6.4 Contract only after the rollback boundary is understood

Once old database readers and writers are gone and rollback to those binaries is no longer required, remove the old column. This is the contract phase of expand-and-contract: expand what can coexist, migrate participants, then remove obsolete structure. Reverting application code after contraction can fail because its expected column no longer exists.

Before removing title, preserve the constraint it carried. The old column was NOT NULL, while the expanded display_title column was temporarily nullable. Backfilling today's rows does not prohibit a future nameless row. Dropping title at this point would silently weaken the storage contract.

The pinned SQLite 3.45.1 runtime needs a table rebuild to establish the replacement NOT NULL constraint. Our fixture has one table with a primary key and no dependent indexes, triggers, views, or foreign keys. Its `contract` helper explicitly starts a write transaction, constructs the final table, copies rows into it, and replaces the old table only after that copy succeeds:

```sql
CREATE TABLE documents_next(
    id INTEGER PRIMARY KEY, display_title TEXT NOT NULL
);
INSERT INTO documents_next SELECT id,display_title FROM documents;
DROP TABLE documents;
ALTER TABLE documents_next RENAME TO documents;
```

This partial sequence belongs inside the helper's explicit `BEGIN IMMEDIATE` transaction. Copying document 7 with display_title Ready preserves its ID and value. Copying a NULL display_title fails the new constraint before the old table is dropped; the transaction rolls back the new table too. If an injected failure occurs after DROP but before RENAME, rollback restores the old schema and rows. Explicitly beginning the transaction matters: a Python connection context alone does not start a transaction for every DDL statement in this runtime's default transaction mode.

After commit, there is no title column, and display_title is NOT NULL. Both a NULL insertion and a NULL update now fail at storage. For a real schema with dependencies, follow the database's complete migration procedure, recreate required dependent objects, and validate referential integrity. This small rebuild must not be copied over a richer schema without that inventory.

Public API support has a separate lifetime. An adapter can still emit v1's title from the new internal display_title column. Database names do not have to dictate JSON names. The complete script's renderer therefore selects between `{'id':7,'title':value}` and `{'id':7,'display_title':value}` while both versions use one internal value.

The fixture replaces its table only inside a disposable database. It is not a production migration recipe. PostgreSQL ALTER TABLE operations have documented lock levels and operation-dependent validation/rewrite costs; measure the chosen migration on a representative copy, set appropriate operational limits, and validate constraints before treating the new column as required. A locally successful SQLite DDL statement does not establish a zero-downtime PostgreSQL rollout.

## 4.7.6.5 Evolve messages and defaults without changing old meaning

Stored job messages may outlive the binaries that produced them. If queued jobs name title, a new worker that only accepts display_title can fail long after deployment. Include an explicit supported message version or a decoder that preserves the old meaning, and keep it through the replay/recovery horizon. “All web servers upgraded” is insufficient evidence that no old serialized work remains.

Field encodings also matter. Protocol Buffers binary messages identify fields by numbers; its documentation warns against reusing deleted field numbers and recommends reserving them. JSON representations use field names and have different compatibility rules. A safe binary change does not automatically imply safe JSON behavior. No Protobuf compiler or generated runtime is exercised here; this is a documented comparison to show why compatibility must name the format.

Enums and defaults can break behavior without breaking parsing. An old client receiving a new cancel_requested status should not map it silently to succeeded. Define an unknown-state display and refuse unsafe state-dependent actions until the client can interpret them. Changing the omitted processing mode also changes [4.7.4's request fingerprint](QA-4.7.4-request-fingerprints.md#topic-4-7-4); preserve the normalization contract for old retries rather than treating a default change as cosmetic.

## 4.7.6.6 Execute the mixed-writer failure and staged repair

Save `compatibility.py` and run `python compatibility.py`. Executed with CPython 3.13.11 and SQLite 3.45.1, using only the standard library. It operates on one fixed document in a temporary database to expose rollout semantics. Tenant authorization and editing-version protection are outside this migration fixture; carry the protections from earlier lessons into a real service.

```python file=compatibility.py
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile


def old_write(db, title):
    with db:
        db.execute('UPDATE documents SET title=? WHERE id=7', (title,))


def bridge_write(db, title):
    with db:
        db.execute('UPDATE documents SET title=?,display_title=? WHERE id=7', (title, title))


def bridge_read(db):
    # Old writers still exist: title remains the authoritative column.
    return db.execute('SELECT title FROM documents WHERE id=7').fetchone()[0]


def cutover_read(db):
    return db.execute('SELECT display_title FROM documents WHERE id=7').fetchone()[0]


def contract(db, fail=False):
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE documents_next(id INTEGER PRIMARY KEY,display_title TEXT NOT NULL)')
        db.execute('INSERT INTO documents_next SELECT id,display_title FROM documents')
        db.execute('DROP TABLE documents')
        if fail:
            raise RuntimeError('injected after dropping old table')
        db.execute('ALTER TABLE documents_next RENAME TO documents')


def render(version, title):
    if version == 1:
        return {'id': 7, 'title': title}
    if version == 2:
        return {'id': 7, 'display_title': title}
    raise ValueError('unsupported API contract')


def old_client(payload):
    # Tolerates additions but still requires its contracted title field.
    return payload['title']


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'rollout.db'
        with closing(sqlite3.connect(path)) as db:
            db.executescript('''CREATE TABLE documents(id INTEGER PRIMARY KEY,title TEXT NOT NULL);
                               INSERT INTO documents VALUES (7,'Guide');''')
            with db:
                db.execute('ALTER TABLE documents ADD COLUMN display_title TEXT')
            assert bridge_read(db) == 'Guide'
            assert cutover_read(db) is None  # not safe to cut over yet
            bridge_write(db, 'Release Guide')
            old_write(db, 'Legacy edit')
            assert cutover_read(db) == 'Release Guide'  # stale shadow column
            assert bridge_read(db) == 'Legacy edit'
            # Operational prerequisite: all old writers have now been retired.
            with db:
                db.execute('UPDATE documents SET display_title=title')
            assert cutover_read(db) == 'Legacy edit'
            bridge_write(db, 'Ready')  # compatible with both reader generations
            v1, v2 = render(1, cutover_read(db)), render(2, cutover_read(db))
            assert old_client(v1) == v2['display_title'] == 'Ready'
            assert old_client(dict(v1, locale='en')) == 'Ready'
            try:
                old_client(v2)
            except KeyError:
                pass
            else:
                raise AssertionError('renamed payload unexpectedly compatible')
            # Operational prerequisite: old readers and rollback need are retired too.
            with db:
                db.execute('UPDATE documents SET display_title=NULL WHERE id=7')
            try:
                contract(db)
            except sqlite3.IntegrityError:
                pass
            else:
                raise AssertionError('invalid source row passed migration')
            assert bridge_read(db) == 'Ready'  # original schema survived
            with db:
                db.execute('UPDATE documents SET display_title=title')
            try:
                contract(db, fail=True)
            except RuntimeError:
                pass
            else:
                raise AssertionError('failure not injected')
            assert bridge_read(db) == cutover_read(db) == 'Ready'
            assert db.execute("SELECT count(*) FROM sqlite_schema WHERE name='documents_next'").fetchone() == (0,)
            contract(db)
            for invalid in ('INSERT INTO documents VALUES (8,NULL)',
                            'UPDATE documents SET display_title=NULL WHERE id=7'):
                try:
                    with db:
                        db.execute(invalid)
                except sqlite3.IntegrityError:
                    pass
                else:
                    raise AssertionError('required-title constraint lost')
            with db:
                db.execute('UPDATE documents SET display_title=? WHERE id=7', ('Final',))
            assert cutover_read(db) == 'Final'
            assert render(1, cutover_read(db))['title'] == 'Final'  # API adapter can outlive column
            try:
                old_write(db, 'Rollback')
            except sqlite3.OperationalError:
                pass
            else:
                raise AssertionError('old writer survived contract phase')
    encoded = json.dumps(render(1, 'Guide'))
    assert old_client(json.loads(encoded)) == 'Guide'
    print('PASS: mixed-writer drift, bridge reads, backfill/cutover, API adapters, contract boundary')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: mixed-writer drift, bridge reads, backfill/cutover, API adapters, contract boundary`. Assertions first demonstrate a missing new value and then a stale new value despite dual-writing by the new binary. Bridge reads preserve the latest old-column edit. After the declared retirement boundary and backfill, the new reader agrees. The constrained rebuild rejects a source NULL, rolls back an injected failure after the old table is dropped, and preserves the original rows and schema on failure. After successful contraction, NULL inserts and updates are rejected. The v1 adapter still works from the replacement column, while an old database writer fails as expected.

This controlled sequence verifies neither concurrent production backfill nor worker retirement, zero downtime, generated SDK compatibility, Protobuf wire behavior, or database lock duration. Those require the actual consumer versions and deployment environment. The expected old-writer failure is a test of the destructive boundary, not an instruction to remove production columns before consumers are inventoried.

## 4.7.6.7 Try finding the writer that outlives deployment

**Exercise:** Every API instance is upgraded, but a nightly import still writes title only. Can readers switch permanently to display_title after the next backfill?

**Solution:** Not under this protocol. The import can recreate the stale-shadow state after backfill. Migrate or fence that writer first, or add and verify another synchronization mechanism. Inventory writers by behavior and access, not just deployment labels.

**Implementation variation:** Retire v1 HTTP clients while keeping old job messages replayable for thirty days. Which compatibility code can be removed?

**Worked solution:** The v1 response adapter may be retired under the declared client-support policy, but the old message decoder must remain through the permitted replay horizon or a verified message migration. They are different consumers with different lifetimes. Test an old serialized job after deploying the new worker and again after restoring a recovery backlog. Record how unsupported versions are quarantined without losing the obligation, rather than guessing a new default and processing different work.

A schema change succeeds when the remaining readers and writers still agree about meaning. Treating overlap and retirement as part of the design makes a rename manageable instead of turning it into an accidental coordinated outage.

## Sources

- [Google AIP-180: Backwards compatibility](https://google.aip.dev/180) — source, wire, and semantic compatibility and qualifications around apparently additive changes; API design guidance checked on the verification date.
- [SQLite: ALTER TABLE](https://www.sqlite.org/lang_altertable.html) and [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — column expansion, table-rebuild migration, and local transactional adapter experiment, executed on SQLite 3.45.1.
- [PostgreSQL 18: ALTER TABLE](https://www.postgresql.org/docs/18/sql-altertable.html) — operation-specific locking, validation, and schema-change behavior; production PostgreSQL migration was not tested here.
- [Protocol Buffers: proto3 Language Guide](https://protobuf.dev/programming-guides/proto3/) — field numbers, reserved deleted identifiers, and format-dependent evolution; no Protobuf runtime experiment is claimed.

Verified on: 2026-12-13

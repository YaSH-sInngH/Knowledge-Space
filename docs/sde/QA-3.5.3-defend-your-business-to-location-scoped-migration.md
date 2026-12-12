<a id="topic-3-5-3"></a>
# 3.5.3 Defend your business-to-location-scoped migration

A business has two locations. Both need a document called `guide`, but the service currently permits that key only once per business. Adding `location_id` looks straightforward until an old document could belong to either location, an old cache returns the wrong guide, and the proposed rollback encounters two rows where the old model allowed one.

This lesson uses a **hypothetical worked migration**. The roadmap names your business-to-location migration, but the repository supplies no original schema, migration files, mapping decisions, deployment records, or measured outcomes for it. The example is preparation for analyzing that work, not a verified account of your contribution. The evidence worksheet below identifies what must be supplied before presenting it as personal experience.

## 3.5.3.1 Explain what changed in the meaning of an identifier

Originally `(business_id, external_key)` identifies a document. For business 1, `guide` means exactly one row. The new rule permits one such key per location, so the identifying tuple becomes `(business_id, location_id, external_key)`.

A scope is the domain within which a name or rule applies. Moving this rule to location scope changes which pairs of rows count as duplicates. It does not automatically change ownership: business 1 still owns locations 10 and 11, while business 2 owns location 20.

```text
business 1                   business 2
  |                            |
  +-- location 10: guide       +-- location 20: guide
  |
  +-- location 11: guide
```

Business 1's two guides are distinct under the new rule. The database must still reject a document that claims business 1 while pointing to business 2's location 20. A foreign key on `location_id` alone cannot express that relationship unless the referenced key also establishes the required owner relationship. Here we deliberately use the pair `(business_id, location_id)` as the location's primary key and reference that pair.

Document IDs remain global stable primary keys. A job referencing document 1 need not switch to a mutable human-readable key. Preserving identity reduces the changes required in dependent tables, even while a natural key—the business meaning of the document name—changes.

Before proposing SQL, state the actual product decision. Should a document shared across locations remain one shared object, become several independent copies, or have location-specific overrides? Our fixture assigns each existing document to exactly one location. If the real requirement is many-to-many sharing, this model is wrong; a linking table and different uniqueness rules may be necessary.

## 3.5.3.2 Refuse to invent information during the backfill

The fixture starts with four documents. An explicit routing table maps document 1 to business 1/location 10, document 2 to business 1/location 11, and document 3 to business 2/location 20. Document 4 is unresolved.

Choosing the smallest location ID would make the NULL disappear, but it would manufacture an ownership decision from an ordering convention. A row can satisfy a database constraint while still describing the wrong business reality.

The routing table therefore stores one decision per document, with its own primary key preventing duplicate assignments. One composite foreign key connects the mapping to the document and its business. Another connects it to a location owned by that same business. The attempted mapping `(document 1, business 1, location 20)` fails because the location pair does not exist.

Add the nullable column and a NOT VALID composite foreign key first. With the ordinary default foreign-key matching rule, a NULL location is temporarily allowed; a populated location must match an existing business/location pair. This stages structural safety without pretending every old row is mapped.

The repair statement is:

```sql
UPDATE documents d SET location_id=r.location_id
FROM routing r WHERE d.id=r.document_id
  AND d.business_id=r.business_id
  AND d.location_id IS NULL RETURNING d.id;
```

Each joined routing row supplies the chosen location. The primary key on `routing.document_id` makes that choice unambiguous for the update. The NULL predicate preserves already populated values; it does not verify that those values agree with a later edited mapping. Freeze approved mappings during repair or add a deliberate reconciliation process rather than silently rewriting assignments.

The first pass updates three rows. A missing-value query still returns document 4, so cutover stops. The fixture then records a clearly hypothetical operator-confirmed decision assigning it to location 10. The next repair updates one row, and another pass updates zero. Only then do we validate the foreign key and establish NOT NULL using [3.5.1's staged proof](QA-3.5.1-safe-add-backfill-not-null-and-rename-operations.md#topic-3-5-1).

Four rows fit in a single statement. A production repair needs bounded committed batches, restart logic, mapping audit records, and a policy for incoming or edited documents. Record who or what supplied each mapping and how ambiguous cases were resolved. A clean missing-value count proves completeness of the assignment, not correctness of its business meaning.

## 3.5.3.3 Change uniqueness only when every caller understands it

Build the new unique index on `(business_id,location_id,external_key)` before removing the old uniqueness constraint. The old rule is stronger for this fixture: if a key is unique across the whole business, it is also unique inside each location. Keeping both constraints temporarily preserves old caller assumptions.

The example uses `CREATE UNIQUE INDEX CONCURRENTLY` outside an explicit transaction, then attaches the completed index as a unique constraint with `UNIQUE USING INDEX`. Attaching requires a suitable unique index, without expressions or a partial predicate, and still needs a short schema lock. Inspect build success and catalog state before attaching; the fixture's successful attachment is not a strategy for handling failed live builds.

While the old constraint exists, inserting a second `guide` in location 11 still fails. This is expected. Removing that constraint is the moment the database permits data that old business-only callers cannot identify uniquely.

After the old rule is dropped, the insert succeeds. A second `guide` in the same location still fails under the new rule. But a query for business 1 and `guide`, without a location, now returns two rows. A `LIMIT 1` would conceal the ambiguity rather than resolve it.

An authorization check must establish that the caller may access the requested business and location. A correct composite foreign key prevents an inconsistent stored relationship; it does not authorize an incoming user. Likewise, a cache key must include location scope before the second guide can exist, or one location's result may be served to another. Queue messages, deduplication keys, search filters, exports, audit queries, and analytics must each adopt the intended scope.

Use the [3.5.2 compatibility process](QA-3.5.2-zero-downtime-and-phased-migrations.md#topic-3-5-2) to stage those changes. In a real rollout, older clients must either remain behind an explicitly documented single-location behavior, be upgraded, or be rejected with a clear compatibility policy. There is no generic bridge that can infer a missing location after business-wide names become ambiguous.

## 3.5.3.4 Preserve relationships and identify the point of no simple return

Job 101 references `(business_id, document_id)=(1,1)`. That relationship remains valid because document 1 keeps its identity and business. The test follows the relationship after cutover and still reaches document 1.

If a child table also stores location scope, a business/document foreign key alone does not prove the child's location matches its document. Either derive location through the parent, or establish a suitable parent unique key and a composite child foreign key including the relevant columns. Do not duplicate location into every table without deciding which representation is authoritative.

Now try to restore business-wide uniqueness. Business 1 has a guide in each of locations 10 and 11. Both are valid new data, and both cannot coexist under the old rule. The attempted unique constraint fails. Dropping `location_id` would lose information and would not resolve the duplicate key.

This is a semantic rollback boundary. Before new location-specific duplicates are admitted, old rules may still be restorable after checking the data. Afterward, recovery requires an explicit data decision—merge, rename, archive, or otherwise reconcile documents—or a forward fix that preserves the new scope. An automatically generated downgrade cannot choose on the business's behalf.

An honest defense distinguishes a reversible schema step from a reversible product decision. Keep the old constraint until the necessary new readers, writers, authorization, and cache behavior are verified. Once it is removed, the recovery plan must acknowledge the additional valid states.

## 3.5.3.5 Reproduce the data decisions

Use the disposable PostgreSQL setup and `migration_lab.py` from 3.5.1. Save this reference as `scope_check.py`. It was executed with PostgreSQL 18.1 and Psycopg 3.3.10. This is a controlled cutover with no concurrent application clients; it deliberately does not claim a live deployment rehearsal.

The script first creates the old identifiers and a dependent job, then creates explicit mappings and repairs the data. Its final part changes uniqueness and tests the rollback boundary. The `original` list captures every original ID, business, external key, and title, so an exact comparison after repair checks more than row count alone.

```python file=scope_check.py
from migration_lab import connect, scalar
from psycopg import errors

with connect() as db:
    db.execute('DROP SCHEMA IF EXISTS migration_scope CASCADE')
    db.execute('CREATE SCHEMA migration_scope')
    db.execute('SET search_path TO migration_scope')
    db.execute('CREATE TABLE businesses(id integer PRIMARY KEY)')
    db.execute('INSERT INTO businesses VALUES(1),(2)')
    db.execute('''CREATE TABLE locations(
        business_id integer REFERENCES businesses, location_id integer,
        PRIMARY KEY(business_id,location_id))''')
    db.execute('INSERT INTO locations VALUES(1,10),(1,11),(2,20)')
    db.execute('''CREATE TABLE documents(
        id integer PRIMARY KEY, business_id integer NOT NULL REFERENCES businesses,
        external_key text NOT NULL, title text NOT NULL,
        CONSTRAINT old_key UNIQUE(business_id,external_key),
        UNIQUE(business_id,id))''')
    db.execute("""INSERT INTO documents VALUES
        (1,1,'guide','Guide'),(2,1,'draft','Draft'),
        (3,2,'guide','Other guide'),(4,1,'ambiguous','Unassigned')""")
    db.execute('''CREATE TABLE jobs(id integer PRIMARY KEY,
        business_id integer NOT NULL, document_id integer NOT NULL,
        FOREIGN KEY(business_id,document_id) REFERENCES documents(business_id,id))''')
    db.execute('INSERT INTO jobs VALUES(101,1,1)')
    original = db.execute('SELECT id,business_id,external_key,title FROM documents ORDER BY id').fetchall()
    db.execute('ALTER TABLE documents ADD COLUMN location_id integer')
    db.execute('''ALTER TABLE documents ADD CONSTRAINT location_owner
        FOREIGN KEY(business_id,location_id)
        REFERENCES locations(business_id,location_id) NOT VALID''')
    db.execute('''CREATE TABLE routing(
        document_id integer PRIMARY KEY,business_id integer NOT NULL,
        location_id integer NOT NULL,
        FOREIGN KEY(business_id,document_id) REFERENCES documents(business_id,id),
        FOREIGN KEY(business_id,location_id) REFERENCES locations(business_id,location_id))''')
    try:
        db.execute('INSERT INTO routing VALUES(1,1,20)')
    except errors.ForeignKeyViolation:
        print('cross-business location rejected')
    else:
        raise AssertionError('bad ownership accepted')
    db.execute('INSERT INTO routing VALUES(1,1,10),(2,1,11),(3,2,20)')
    def repair():
        return db.execute('''UPDATE documents d SET location_id=r.location_id
            FROM routing r WHERE d.id=r.document_id AND d.business_id=r.business_id
            AND d.location_id IS NULL RETURNING d.id''').fetchall()
    assert len(repair()) == 3
    assert db.execute('SELECT id FROM documents WHERE location_id IS NULL').fetchall() == [(4,)]
    print('unresolved row 4 blocks cutover')
    # Hypothetical operator-confirmed decision for this fixture only.
    db.execute('INSERT INTO routing VALUES(4,1,10)')
    assert len(repair()) == 1 and repair() == []
    assert db.execute('SELECT id,business_id,external_key,title FROM documents ORDER BY id').fetchall() == original
    db.execute('ALTER TABLE documents VALIDATE CONSTRAINT location_owner')
    db.execute('ALTER TABLE documents ADD CONSTRAINT located CHECK(location_id IS NOT NULL) NOT VALID')
    db.execute('ALTER TABLE documents VALIDATE CONSTRAINT located')
    db.execute('ALTER TABLE documents ALTER COLUMN location_id SET NOT NULL')
    db.execute('ALTER TABLE documents DROP CONSTRAINT located')
    db.execute('CREATE UNIQUE INDEX CONCURRENTLY location_key ON documents(business_id,location_id,external_key)')
    db.execute('ALTER TABLE documents ADD CONSTRAINT new_key UNIQUE USING INDEX location_key')
    try:
        db.execute("INSERT INTO documents VALUES(5,1,'guide','Second location',11)")
    except errors.UniqueViolation:
        print('old uniqueness still blocks new scope')
    else:
        raise AssertionError('old uniqueness missing')
    # This is a controlled cutover, not a live-client rollout.
    db.execute('ALTER TABLE documents DROP CONSTRAINT old_key')
    db.execute("INSERT INTO documents VALUES(5,1,'guide','Second location',11)")
    try:
        db.execute("INSERT INTO documents VALUES(6,1,'guide','Duplicate',11)")
    except errors.UniqueViolation:
        print('same-location duplicate rejected')
    else:
        raise AssertionError('new uniqueness missing')
    assert scalar(db,"SELECT count(*) FROM documents WHERE business_id=1 AND external_key='guide'") == 2
    assert scalar(db,'SELECT d.id FROM jobs j JOIN documents d ON (j.business_id,j.document_id)=(d.business_id,d.id) WHERE j.id=101') == 1
    try:
        with db.transaction():
            db.execute('ALTER TABLE documents ADD CONSTRAINT restored_old UNIQUE(business_id,external_key)')
    except errors.UniqueViolation:
        print('old uniqueness cannot be restored without a data decision')
    else:
        raise AssertionError('unexpected downgrade')
    print('backfill preserved four originals; new scope permits fifth; job still points to 1')
```

The executed checks rejected a cross-business mapping, exposed unresolved document 4, preserved all four original rows and their original fields, rejected a same-location duplicate, and retained job 101's reference. A fifth row became legal only after dropping the old key. Restoring that old key then failed, exactly as the changed data model predicts.

The count increases from four to five because the experiment deliberately inserts a new document after migration. On a live system, compare data at a defined snapshot or reconcile concurrent inserts and deletes; equal counts at two unrelated times would not prove preservation. Also verify assignment accuracy, orphan relationships, duplicates, and representative scoped reads. A row count alone cannot detect a location swap.

## 3.5.3.6 Build your defense from artifacts

For your real migration, fill this worksheet with repository paths, query results, deployment records, and clearly stated limits. Leave unavailable evidence marked as missing rather than borrowing numbers or decisions from this fixture.

| Question an interviewer can probe | Evidence to bring |
|---|---|
| What was wrong with business scope? | Concrete old behavior and the product requirement |
| What exactly changed? | Before/after keys, relationships, and example queries |
| How did you assign historical rows? | Mapping source, ambiguous cases, approval and audit trail |
| Which processes could still write the old format? | API, worker, job, integration, and rollback inventory |
| How did repair resume safely? | Predicate, checkpoint strategy, batch transactions, rerun evidence |
| How did you constrain operational impact? | Actual lock limits, plans, load signals, and pause criteria |
| What proved correctness? | Missing mappings, ownership joins, duplicates, relationships, and preserved fields |
| When did rollback become harder? | Last old-compatible state and reconciliation plan after new-scope writes |
| What did you personally do? | Your code, design decisions, reviews, investigation, and observed outcomes |

A short **hypothetical** defense can sound like this: “Business-wide document names prevented two locations from using the same key. I would preserve document IDs, establish explicit location assignments, and use a composite foreign key to retain business ownership. I would keep business-wide uniqueness until scoped callers were ready, because admitting a second location's key makes a simple return to the old model impossible.”

That paragraph demonstrates reasoning, not your personal history. Replace “would” with “did” only where evidence supports it. If the actual design used a different relationship, explain its assumptions rather than forcing it into this fixture. Describe measured results with their observation window and workload; if you only observed an absence of reported errors, say precisely that.

For a longer defense, walk one real row through the old state, assignment, backfill, scoped query, and recovery boundary. Then explain one alternative you rejected and why the actual requirement made it unsuitable. This gives a reviewer something concrete to challenge and shows whether you can reconstruct the design.

## 3.5.3.7 Try attacking the proposal

A reviewer suggests putting every unresolved document in a business's first location and cleaning up later. What evidence is missing, and why would the new constraints fail to reveal the mistake?

The location exists and belongs to the business, so the foreign key accepts it. NOT NULL accepts any nonmissing valid assignment. Neither knows where the document belongs operationally. Correctness therefore needs a reliable mapping source or an explicit reviewed decision, alongside structural constraints.

Next suppose job 101 stores location 11 while its parent document is assigned to location 10. Implement a check query that finds such disagreements, then decide whether the child should derive location or enforce a composite relationship. Explain how both tables would be repaired before enabling that constraint.

One solution for the investigation is the following query, after adding a `location_id` column to the child for this variation:

```sql
SELECT j.id
FROM jobs j JOIN documents d
  ON (j.business_id,j.document_id)=(d.business_id,d.id)
WHERE j.location_id IS DISTINCT FROM d.location_id;
```

With job 101 set to location 11, it returns 101 because its document belongs to location 10. This query was executed against the fixture inside a rolled-back variation. If the child has no independent location meaning, removing its duplicate field and deriving scope from the parent avoids disagreement. If independent queries require storing it, first reconcile each mismatch and missing value, establish an appropriate unique parent tuple, and then validate a composite foreign key and required non-null fields. That constraint must match the intended relationship, rather than accepting any location belonging to the business.

Changing scope changes what a name can mean, which rows may coexist, and which recovery choices remain possible. A convincing migration defense follows those consequences through real data and real callers, with evidence strong enough to distinguish an intended transition from a fortunate outcome.

## Sources

- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — composite keys, uniqueness, foreign-key matching, and nullability.
- [PostgreSQL 18: ALTER TABLE](https://www.postgresql.org/docs/18/sql-altertable.html) — NOT VALID, validation, and attaching suitable unique indexes as constraints.
- [PostgreSQL 18: CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html#SQL-CREATEINDEX-CONCURRENTLY) — concurrent unique-index construction and failure considerations.

Verification limitation: personal project artifacts, actual mapping decisions, production rollout behavior, and claimed outcomes were unavailable. Only the labelled fixture and documented database behavior were verified.

Verified on: 2026-12-12

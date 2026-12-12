<a id="topic-3-4-5"></a>

# 3.4.5 Optimistic locking

Alice and Bob open Guide's edit form. Both read the same title. Alice saves a correction, then Bob submits an older form that overwrites it. Each UPDATE succeeds in a transaction; no database row is left half-written. The failure is accepting a decision based on an obsolete version of the document.

Holding a row lock while a human edits would keep a transaction open for an unpredictable time. Instead we can remember the revision that was read and make saving conditional on that revision still being current.

**Scope:** [3.4.5 Optimistic locking](README.md#topic-3-4-5): lost updates, version predicates, compare-and-swap, conflict handling, ABA, and writer-protocol limits. Prerequisites are [3.4.2 Isolation levels](QA-3.4.2-isolation-levels.md#topic-3-4-2) and [3.4.3 Row locks](QA-3.4.3-row-locks-and-select-for-update.md#topic-3-4-3). Save lab.py from 3.4.1 beside the checker and use that disposable setup. Executed examples use PostgreSQL 18.1, Psycopg 3.3.10, and CPython 3.13.11; no web endpoint or ORM implementation is claimed.

## 3.4.5.1 Make the missing premise visible

The document row contains tenant_id, doc_id, title, and a nonnegative version counter. Guide begins at version zero. Both editors remember zero alongside the title.

An unconditional `UPDATE ... SET title=...` does not tell PostgreSQL which version the editor saw. After Alice commits, Bob's UPDATE legitimately targets the current row and replaces its title. The database cannot infer that Bob intended "only if no one has changed the document since I opened the form."

Add that premise to the write: match both the complete identity and version zero, then update the title and increment version in the same statement. This is a compare-and-swap pattern: compare a remembered state token, then change the state only if the comparison still holds.

```text
Alice reads: Guide, version 0
Bob reads:   Guide, version 0
Alice saves WHERE version=0 -> Alice, version 1
Bob saves   WHERE version=0 -> no matching row
```

This is called optimistic locking because the application does not hold a pessimistic row lock throughout the read/think interval. It detects an intervening change when attempting the write. The UPDATE itself still acquires database locks and can wait; optimistic does not mean lock-free.

## 3.4.5.2 Put comparison and increment in one operation

The complete helper uses bound values in this shape:

```sql
UPDATE tx_optimistic.documents
SET title='Alice',version=version+1
WHERE tenant_id='acme' AND doc_id=1 AND version=0
RETURNING version;
```

The title is the requested new value. Tenant and document ID select the authorized resource. expected_version is the saved premise. version+1 advances the state token as part of the same row change. RETURNING supplies the new token only for an actually updated row.

After Alice's save, the stored version is one. Bob's zero no longer matches, so his statement changes nothing and returns no row. The application must preserve that distinction instead of reporting a successful save with Bob's text. A zero-row result can also mean a missing or invisible identity, so its API interpretation must respect the authorization and existence policy rather than expose data indiscriminately.

Do not implement this as a fresh SELECT of the version followed by an unconditional UPDATE. Another writer can change the row between those statements. The comparison belongs in the modifying statement itself. Under PostgreSQL Read Committed, a competing write can cause waiting and predicate rechecking; at stronger isolation levels a conflicting update can instead raise a serialization failure. None/zero rows is this fixture's stale-token outcome, not the only possible concurrency outcome at every level.

## 3.4.5.3 Preserve a generation even when the content returns

Suppose Guide changes to Alice, then back to Guide. A value-only comparison can see the same title it originally read and miss both intervening changes. This is commonly called the ABA problem: apparent state A returns after another state B.

With our protocol, versions move from zero to one to two. The title can return to Guide while version two still rejects a stale version-zero write. The token identifies a generation of the protected state, not merely a rendering of its current value.

The test's version is a bigint rather than an update timestamp. Wall-clock precision, equal timestamps, and clock semantics do not automatically provide the same generation guarantee. Even an integer token depends on the protocol: do not reset or reuse it during the lifetime in which stale edits may still exist. Replacing a deleted/recreated identity with a reused initial version can create a similar stale-token hazard unless incarnation identity is preserved.

A version does not have to represent every possible field in the database. Define what changes it covers. If job-state edits or related-row updates must invalidate a document edit, those changes need a compatible versioning or coordination rule. Incrementing only the title's row does not detect an unrelated table change automatically.

## 3.4.5.4 Decide what to do with a rejected edit

A human title replacement usually should not be silently retried against the newest revision. Doing so can turn "save only my original version" into "overwrite Alice regardless." Return an appropriate conflict result, reload, present differences, or apply a deliberately defined merge policy.

A commutative counter operation can have a different policy: a fresh attempt may re-read and recompute safely. The operation's meaning determines whether automatic retry is appropriate. Even then, bound retries and deadlines and distinguish a known rejected comparison from an unknown outcome around commit.

Every relevant writer must participate. A version column's DEFAULT and CHECK do not force arbitrary SQL to increment it. The checker first demonstrates two blind writes that both leave version zero while Bob overwrites Alice. It then resets the scratch row for a separate controlled versioned experiment. That reset is test setup, not a production versioning strategy.

ORM support has its own boundary. SQLAlchemy 2.0 documents mapper version counters during its per-object flush process and qualifications for multirow update/delete paths. Verify background jobs, scripts, bulk operations, and raw SQL rather than assuming a model-level option protects every writer. That framework documentation was researched; this lesson executes plain Psycopg SQL.

## 3.4.5.5 Execute the stale-form schedule

Save optimistic_check.py. The two real connections first read version zero. The broken phase proves the overwrite. After a fixture reset, edit wraps its conditional statement in an explicit transaction and returns the token only after successful context exit. The parameter tuple follows the placeholders' order: new title, tenant, document ID, then expected version.

The stale writer gets None, and the final row remains Alice/version one. A current-token update returns Guide/version two; the old zero is still rejected. The other tenant's local document 1 remains Private. These are controlled interleavings of operations from overlapping edit lifetimes, not a stress test of many simultaneous writers.

```python file=optimistic_check.py
from lab import connect,scalar,closing


def edit(connection,tenant,doc_id,expected_version,title):
    with connection.transaction():
        row=connection.execute('''UPDATE tx_optimistic.documents
            SET title=%s,version=version+1
            WHERE tenant_id=%s AND doc_id=%s AND version=%s
            RETURNING version''',(title,tenant,doc_id,expected_version)).fetchone()
    return None if row is None else row[0]


if __name__=='__main__':
    with closing(connect()) as a,closing(connect()) as b:
        a.execute('CREATE SCHEMA IF NOT EXISTS tx_optimistic')
        a.execute('''CREATE TABLE IF NOT EXISTS tx_optimistic.documents (
            tenant_id text NOT NULL,doc_id integer NOT NULL,title text NOT NULL,
            version bigint NOT NULL DEFAULT 0 CHECK(version>=0),
            PRIMARY KEY(tenant_id,doc_id))''')
        a.execute('TRUNCATE tx_optimistic.documents')
        a.execute("INSERT INTO tx_optimistic.documents VALUES ('acme',1,'Guide',0),('other',1,'Private',0)")
        old_a=scalar(a,"SELECT version FROM tx_optimistic.documents WHERE tenant_id='acme' AND doc_id=1")
        old_b=scalar(b,"SELECT version FROM tx_optimistic.documents WHERE tenant_id='acme' AND doc_id=1")
        # Deliberately broken writes do not participate in version checking.
        a.execute("UPDATE tx_optimistic.documents SET title='Alice' WHERE tenant_id='acme' AND doc_id=1")
        b.execute("UPDATE tx_optimistic.documents SET title='Bob' WHERE tenant_id='acme' AND doc_id=1")
        assert scalar(a,"SELECT title FROM tx_optimistic.documents WHERE tenant_id='acme' AND doc_id=1")=='Bob'
        a.execute("UPDATE tx_optimistic.documents SET title='Guide',version=0 WHERE tenant_id='acme' AND doc_id=1")
        assert old_a==old_b==0
        assert edit(a,'acme',1,old_a,'Alice')==1
        assert edit(b,'acme',1,old_b,'Bob') is None
        assert a.execute("SELECT title,version FROM tx_optimistic.documents WHERE tenant_id='acme' AND doc_id=1").fetchone()==('Alice',1)
        assert edit(a,'acme',1,1,'Guide')==2
        assert edit(b,'acme',1,0,'Old edit') is None
        assert edit(b,'missing',1,0,'Wrong scope') is None
        assert scalar(a,"SELECT title FROM tx_optimistic.documents WHERE tenant_id='other' AND doc_id=1")=='Private'
        print('PASS: blind overwrite, stale version rejected, current version succeeds, ABA, scoped identity')
```

```bash
.venv/bin/python optimistic_check.py
```

Using the pinned environment and LESSON_DSN from 3.4.1, all checks passed: blind overwrite, rejection of the stale version, success for a current version, the return-to-same-title case, and scoped identity. The literal SQL above is the successful title/version update exercised by the bound helper, not a separate production API. The fixture provides no authorization or cross-row aggregate guarantee.

## 3.4.5.6 Try identifying which state the token protects

**Exercise 1.** Two workers each have separate version counters and both disable themselves after counting two enabled workers. Does checking their independent versions repair 3.4.2's write skew?

**Solution.** No. They update different rows whose own versions can both remain current. The shared enabled-set invariant needs appropriate shared coordination or serialization, not merely individual freshness checks.

**Exercise 2.** An edit updates title and version, but a repair script updates title alone. Which guarantee is lost?

**Solution.** A stale client may still hold the current version even though the repair changed content. All writers covered by the token must maintain it, or a server-side mechanism must enforce the intended protocol. Merely storing the column is insufficient.

**Exercise 3.** A stale title edit fails and the server automatically retries with the latest token but the original replacement text. Why is that not a neutral recovery?

**Solution.** It changes the request's premise and can overwrite the intervening edit. A retry policy must preserve the operation's business meaning, not just make the SQL eventually affect one row.

## 3.4.5.7 Closing thought

Optimistic locking carries the reader's premise into the write. Its value comes from making stale decisions observable, not from pretending that all conflicts can be retried away.

## Sources

- PostgreSQL 18, [UPDATE](https://www.postgresql.org/docs/18/sql-update.html) and [Returning Data from Modified Rows](https://www.postgresql.org/docs/18/dml-returning.html). Support atomic predicates, version assignments, and returning only affected rows.
- PostgreSQL 18, [Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html). Supports Read Committed predicate rechecking and stronger-level conflict qualifications.
- SQLAlchemy 2.0, [Configuring a Version Counter](https://docs.sqlalchemy.org/en/20/orm/versioning.html). Supports versioned-write reasoning and ORM/multirow-operation limits; no SQLAlchemy runtime test is claimed. The Psycopg outcomes came from the executed original fixture.

Verified on: 2026-12-12

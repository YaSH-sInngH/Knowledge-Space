<a id="topic-5-5-10"></a>
# 5.5.10 Tier 2: multi-tenant SaaS

Acme and Beta both have document 7. Guide's database query includes a tenant predicate, but a shared cache uses only `document:7`, so Beta receives Acme's text. The SQL was correct; the serving system was not. Multi-tenant design must carry identity and current permission across every path that can retain, retrieve, or publish customer data.

## 5.5.10.1 Choose the isolation boundary from the promise

A **tenant** is a customer organization with a data and administrative boundary. **SaaS**, software as a service, exposes the application as a managed product. A user may belong to several tenants with different roles; a valid identity token does not independently grant access to every tenant named in a request.

Establish trusted principal identity, select a requested tenant, and verify membership/permission before using that scope. Keep the result in immutable request context rather than a mutable process-global variable. Worker tasks and replay routes need an equivalent verified context; HTTP middleware alone does not protect an administrative script or a delayed job.

A pooled design shares tables with tenant-qualified rows. Schema-per-tenant or database-per-tenant designs provide different operational isolation and costs. Dedicated databases may simplify some restoration or residency requirements while multiplying migrations and connection management. None automatically solves application authorization or prevents a logging pipeline from mixing customer data.

```text
principal -> tenant/role decision -> scoped operations
                                      |
                         SQL, cache, blobs, index, jobs
                                      |
                             current serving eligibility
```

## 5.5.10.2 Let tenant identity reach the schema

Use composite keys where local IDs can repeat: `(tenant, document)` and `(tenant, job)`. References should include tenant too. A job in Beta referring to document 8 should not succeed merely because Acme owns document 8. A composite foreign key turns that ownership relationship into a stored constraint.

The local schema includes:

```sql
FOREIGN KEY(tenant,document)
REFERENCES documents(tenant,id)
```

This protects referential scope even if an application writer forgets a check. It does not prove the caller may create the job or read the referenced document. Constraints and authorization cooperate at different boundaries.

Queries, unique request identities, object keys, search filters, message identities, and cache keys need matching scope. A globally unique opaque document ID can reduce accidental collision, but permission still must be checked. Export and backup tools need explicit tenant selection too; a bulk path that ignores scope can defeat careful interactive endpoints.

## 5.5.10.3 Recheck permission before using a private cache

The cache key includes `(tenant, document, revision)`. That makes cached bytes belong to one immutable source identity. Current membership is checked before lookup, so a previously authorized caller cannot continue receiving private text merely because it is hot in cache.

The partial sequence is:

```python
key = (context.tenant, document, row[0])
if key not in cache:
    cache[key] = ...
```

`row[0]` is the authoritative revision from the document lookup in the current local read snapshot. A cache of the current revision pointer would create an additional freshness contract; versioning content alone cannot make a stale eligibility pointer authoritative.

Revocation semantics need precision. The fixture checks membership per call under a transaction snapshot. It does not promise to retract bytes already delivered or instantly stop a stream authorized earlier. Long-lived subscriptions, staged exports, and model context assembly need an explicit point where current membership and document eligibility are re-evaluated.

## 5.5.10.4 Execute failures that equal local IDs conceal

The complete Python 3.13 file uses SQLite foreign-key enforcement and a cache shared by both tenants. A `Context` is an immutable dataclass; it carries requested scope but is still checked against current membership on every load.

Runnable file: [tenant_boundaries.py](code/5.5.10/tenant_boundaries.py). From `docs/sde`, run `python code/5.5.10/tenant_boundaries.py`. The complete file is reproduced below.

```python file=tenant_boundaries.py
"""Application boundary and composite-key fixture; not PostgreSQL RLS."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Context:
    subject: str
    tenant: str


def connect(path):
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    return db


def setup(path):
    with closing(connect(path)) as db:
        db.executescript('''
        CREATE TABLE members(tenant TEXT NOT NULL,user TEXT NOT NULL,PRIMARY KEY(tenant,user));
        INSERT INTO members VALUES ('Acme','alice'),('Beta','bob');
        CREATE TABLE documents(tenant TEXT NOT NULL,id INTEGER,revision INTEGER NOT NULL,body TEXT,
                               PRIMARY KEY(tenant,id));
        INSERT INTO documents VALUES ('Acme',7,2,'Acme private'),('Beta',7,1,'Beta private'),
                                     ('Acme',8,1,'Acme only');
        CREATE TABLE jobs(tenant TEXT NOT NULL,id INTEGER,document INTEGER NOT NULL,
          PRIMARY KEY(tenant,id),FOREIGN KEY(tenant,document) REFERENCES documents(tenant,id));
        ''')


def load(path, context, document, cache):
    with closing(connect(path)) as db:
        with db:
            db.execute('BEGIN')
            if not db.execute('SELECT 1 FROM members WHERE tenant=? AND user=?',
                              (context.tenant,context.subject)).fetchone():
                raise PermissionError('membership unavailable')
            row = db.execute('SELECT revision FROM documents WHERE tenant=? AND id=?',
                             (context.tenant,document)).fetchone()
            if row is None:
                raise LookupError('document unavailable')
            key = (context.tenant,document,row[0])
            if key not in cache:
                cache[key] = db.execute('SELECT body FROM documents WHERE tenant=? AND id=?',
                                       (context.tenant,document)).fetchone()[0]
            return cache[key]


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'tenants.db'; setup(path)
        cache = {}
        assert load(path,Context('alice','Acme'),7,cache) == 'Acme private'
        assert load(path,Context('bob','Beta'),7,cache) == 'Beta private'
        try:
            load(path,Context('alice','Beta'),7,cache)
        except PermissionError:
            pass
        else:
            raise AssertionError('forged scope accepted')
        with closing(connect(path)) as db:
            try:
                with db:
                    db.execute('INSERT INTO jobs VALUES (?,?,?)', ('Beta',1,8))
            except sqlite3.IntegrityError:
                pass
            else:
                raise AssertionError('cross-tenant reference accepted')
            with db:
                db.execute("DELETE FROM members WHERE tenant='Acme' AND user='alice'")
        try:
            load(path,Context('alice','Acme'),7,cache)
        except PermissionError:
            pass
        else:
            raise AssertionError('cache bypassed revocation')
    print('equal local IDs, current membership, composite references, cache revocation passed')


if __name__ == '__main__':
    main()
```


The executed checks load both document-7 bodies without collision, refuse Alice's forged Beta context, reject Beta's reference to Acme-only document 8, and refuse an Acme cache hit after Alice is removed. `PRAGMA foreign_keys=ON` is applied on every SQLite connection because declaration alone does not enable that engine's enforcement.

Execution used CPython 3.13.11 and SQLite 3.45.1. It tests local application and schema boundaries, not PostgreSQL row-level security, cloud identity, index permissions, encrypted storage, or pooled connection configuration. The body lookup intentionally illustrates scope rather than optimizing every database round trip.

## 5.5.10.5 Add database policy without overclaiming it

PostgreSQL **row-level security**, or RLS, can restrict visible and writable rows under the active database role and policy. It can provide defense in depth against omitted predicates. Superusers and roles with `BYPASSRLS` bypass it; table owners normally do too unless the relevant forced-policy behavior is configured. Testing as a privileged migration account does not establish the production request role is isolated.

If policies depend on connection tenant context, scope that context to the transaction and reset it safely under pooling. A session value accidentally retained from Acme can contaminate Beta's next request. Test the real role, pool reuse, failed transactions, background workers, and privileged recovery paths. [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1) supplies the earlier object-level authorization reasoning.

Separate tenant administration from platform operations. A support tool may need exceptional access, but that should be explicit, narrowly scoped, and audited rather than hidden behind a wildcard tenant. Authentication establishes who uses the tool; authorization establishes which tenant operations are permitted now.

## 5.5.10.6 Capacity isolation is part of the customer experience

Even perfect data separation can leave a **noisy neighbor**, a tenant whose resource use harms others. Per-tenant request, concurrency, queued-byte, storage, and model-cost budgets can reduce that interference. Schedule large imports separately from low-latency questions when their resource profiles differ.

Assume 1,000 tenants each allowed 20 active jobs. Multiplying that quota gives 20,000 possible active jobs; it does not mean the shared worker pool can run them all. Couple per-tenant fairness with global capacity, as [5.5.2](QA-5.5.2-rate-limiter.md#topic-5-5-2) demonstrated. Database-per-tenant isolation also still shares underlying host, network, and provider limits unless those are separately allocated.

Onboarding should provision policy, storage scope, default quotas, and audit identities consistently. Offboarding should revoke access, stop new jobs, and track deletion across raw objects, derived artifacts, caches, exports, and retained recovery copies under the chosen contract. Restoring one tenant from a shared backup requires a tested tenant-selective recovery path; a full database backup does not automatically provide it.

## 5.5.10.7 Try fixing only the SQL predicate

Keep `WHERE tenant=?` in every query but use a global background job key `refresh:7`. Can two tenants interfere?

Yes. A dedupe record can suppress one tenant's legitimate job or replay another's result. Scope every retained identity, not just rows returned to an HTTP handler.

For another exercise, enable RLS and test it as the table owner. Why can the result be misleading? The owner can bypass the ordinary policy boundary. Test with the actual least-privileged request role and connection context lifecycle, including reuse after an exception.

A tenant boundary is a property of the whole serving and recovery path. Carrying trusted scope through every identity and checking current permission before use is what makes shared infrastructure feel like each customer's own system.

## Sources

- [OWASP Multi Tenant Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) — Primary guidance for tenant context, isolation, caches, and pooled database boundaries.
- [PostgreSQL 18 row security](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) — Policy behavior, role/owner bypass qualifications, and enforcement scope.
- [SQLite foreign-key support](https://www.sqlite.org/foreignkeys.html) — Connection-level enforcement requirements for the executed composite-reference fixture.

Verified on: 2026-12-15

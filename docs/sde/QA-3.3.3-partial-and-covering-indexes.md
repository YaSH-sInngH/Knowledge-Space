<a id="topic-3-3-3"></a>

# 3.3.3 Partial and covering indexes

The latest-ready-documents screen now has the right key order, but most indexed documents are still pending. The application also follows each matching index entry back to the table just to obtain its short title. Could the index contain fewer documents while carrying enough information to answer the screen directly?

Those are two separate changes. A partial index chooses which rows belong in the structure; a covering index supplies the values a particular query needs. We will combine them, then update a title and discover why "covering" does not guarantee zero table visits.

**Scope:** [3.3.3](README.md#topic-3-3-3), preserving the roadmap ID. Prerequisites are [3.3.2 Composite indexes](QA-3.3.2-composite-indexes-and-leftmost-prefix-behavior.md#topic-3-3-2) and [3.2.5 Soft deletes](QA-3.2.5-soft-deletes-and-audit-columns.md#topic-3-2-5). The hypothetical fixture uses PostgreSQL 18.1 and CPython 3.13.11, with no Python packages beyond the standard library. Tenant authorization and production migrations are outside the fixture.

## 3.3.3.1 Stop storing entries the screen never asks for

The screen asks for one tenant's ready documents whose deleted_at is NULL, newest first. Our previous composite index grouped statuses correctly, but still represented pending documents and tombstones. If this particular access path serves only the ready-active workflow, those other entries need not belong to it.

A partial index is built over rows satisfying a predicate, a Boolean condition. The proposed key is `(tenant_id,created_seq DESC,doc_id DESC)` and its predicate is `status='ready' AND deleted_at IS NULL`. Status no longer needs a key position for this query: every admitted entry already satisfies that value. The tenant remains a search key because the structure contains ready rows from several customers.

```text
all documents
      |
      v
ready AND not deleted?
      |
      +-- no  --> absent from this index
      |
      +-- yes --> tenant, time, ID ordering
```

A row missing from this index is not missing from the table. Pending-document queries need another path. Nor is this filtering an authorization boundary: the application's allowed tenant must still be established independently.

The planner must prove that the query cannot need excluded rows. A query explicitly requiring ready and not deleted supplies that proof. A query allowing pending documents does not. Predicate recognition happens during planning and is not an arbitrary theorem prover; express the intended condition consistently instead of assuming every equivalent formulation will be recognized.

Parameterization needs particular care. A generic prepared plan with `status=$1` must work for several possible statuses, so it cannot assume all requested rows belong to the ready-only index. A custom plan with a known parameter value can behave differently. Binding the tenant while keeping the workflow's fixed ready predicate in SQL does not create that same unknown-status problem. The executable check deliberately requests a generic plan and verifies that it does not use ready_cover.

## 3.3.3.2 Carry the title without making it an ordering key

The screen returns doc_id and title. doc_id is already a search/order key, but title lives only in the heap, PostgreSQL's main table storage. Adding title to INCLUDE stores it as payload available from leaf entries without making it another search-order component.

```sql
CREATE INDEX ready_cover ON cover_lesson.documents
    (tenant_id,created_seq DESC,doc_id DESC) INCLUDE (title)
    WHERE status='ready' AND deleted_at IS NULL;
```

This one declaration has three jobs. The key determines navigation and output order. WHERE determines membership. INCLUDE supplies title. Title does not become a useful leading search key, and an included column does not participate in a unique index's uniqueness test. If title itself must determine navigation, that is a different index design.

Coverage is relative to a query, not a property saying that the index can answer every request. Selecting a large document body not present in this index requires another source for it. Making every payload column an included column is costly: larger entries take space, updates to those fields require maintenance, and oversized entries can exceed index limits. The fixture uses short titles deliberately.

The ready-active predicate also has write costs. A status transition or deletion changes index membership. Including a frequently edited title adds another maintained value. Compare the read benefit with the actual status/title churn rather than treating a smaller filtered index as free.

## 3.3.3.3 Explain the table visit that coverage cannot eliminate

Even with every needed value available, PostgreSQL must determine which row version the query is allowed to see. Multiple versions can coexist while transactions run; the index entry alone does not carry all that visibility information.

PostgreSQL maintains a visibility map with an all-visible flag for heap pages. When that flag establishes visibility for the referenced page, an index-only scan can return its values without visiting the heap row. When it cannot, the scan fetches the heap to check visibility. "Index Only Scan" names an eligible access method, not a promise that Heap Fetches equals zero.

```text
covered index entry
        |
        v
heap page known all-visible?
        |
        +-- yes --> return indexed values
        |
        +-- no  --> inspect heap visibility first
```

Our experiment first vacuums an otherwise idle fixture and observes zero heap fetches. It then updates a selected title and observes one heap fetch while the plan still says Index Only Scan. Explicit index cleanup during vacuum restores zero in this controlled run. This does not mean every production vacuum can immediately remove every old version: long-lived transactions and other conditions can prevent that.

Autovacuum is disabled only on this disposable table so an autonomous cleanup cannot erase the intended observation before it is measured. A real service needs appropriate maintenance; disabling it is not the optimization being taught. Partial membership, payload coverage, and visibility are independent questions.

## 3.3.3.4 Construct and run the experiment

Save cover_setup.sql. It creates 100,000 hypothetical documents, one hundred ready documents per tenant, and the single filtered covering index. Run setup once in a fresh database. VACUUM must be executed outside an explicit transaction block.

```sql file=cover_setup.sql
CREATE SCHEMA cover_lesson;
CREATE TABLE cover_lesson.documents (
    tenant_id integer NOT NULL,
    doc_id integer NOT NULL,
    status text NOT NULL,
    deleted_at timestamptz,
    created_seq integer NOT NULL,
    title text NOT NULL,
    PRIMARY KEY (tenant_id,doc_id)
) WITH (autovacuum_enabled=false);
INSERT INTO cover_lesson.documents
SELECT t,n,CASE WHEN n%100=0 THEN 'ready' ELSE 'pending' END,
       NULL,n,'Document '||n
FROM generate_series(1,10) t CROSS JOIN generate_series(1,10000) n;
CREATE INDEX ready_cover ON cover_lesson.documents
    (tenant_id,created_seq DESC,doc_id DESC) INCLUDE (title)
    WHERE status='ready' AND deleted_at IS NULL;
VACUUM (ANALYZE) cover_lesson.documents;
```

The query fixes the predicate and tenant, then asks for three titles in the indexed order. The checker first verifies the result IDs. It reads JSON plans through psql, finds index-only nodes recursively, and checks their Heap Fetches field before and after a write. A nonzero subprocess exit becomes an exception before any result assertion.

The first VACUUM in the checker makes reruns start from a cleaned fixture. INDEX_CLEANUP ON explicitly requests index cleanup for this experiment; it is not a universal production tuning recommendation. A rolled-back status update confirms the original population remains, and a generic prepared plan checks the unknown-predicate limitation. Each call opens a separate psql session, so the generic-plan setting cannot leak into later calls.

Save cover_check.py beside the SQL file:

```python file=cover_check.py
import json
import os
import subprocess

def sql(statement):
    result = subprocess.run(
        ['docker','exec','-i',os.environ.get('SDE_CH33','sde-chapter33'),
         'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','postgres'],
        input=statement,text=True,capture_output=True,timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout.strip()

def plan(query):
    return json.loads(sql('EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) '+query))[0]['Plan']

def nodes(p):
    yield p
    for child in p.get('Plans',[]):
        yield from nodes(child)

QUERY = """SELECT doc_id,title FROM cover_lesson.documents
WHERE tenant_id=4 AND status='ready' AND deleted_at IS NULL
ORDER BY created_seq DESC,doc_id DESC LIMIT 3"""

if __name__=='__main__':
    sql('VACUUM (ANALYZE,INDEX_CLEANUP ON) cover_lesson.documents;')
    assert sql('SELECT count(*) FROM cover_lesson.documents')=='100000'
    assert [line.split('|')[0] for line in sql(QUERY).splitlines()]==['10000','9900','9800']
    before=plan(QUERY)
    print('clean:',[(n['Node Type'],n.get('Heap Fetches')) for n in nodes(before)])
    assert any(n['Node Type']=='Index Only Scan' and n['Heap Fetches']==0 for n in nodes(before))
    sql("UPDATE cover_lesson.documents SET title='Changed' WHERE tenant_id=4 AND doc_id=10000")
    dirty=plan(QUERY)
    print('after update:',[(n['Node Type'],n.get('Heap Fetches')) for n in nodes(dirty)])
    assert 'Changed' in sql(QUERY)
    assert any(n.get('Heap Fetches',0)>0 for n in nodes(dirty))
    sql('VACUUM (ANALYZE,INDEX_CLEANUP ON) cover_lesson.documents;')
    clean=plan(QUERY)
    assert any(n['Node Type']=='Index Only Scan' and n['Heap Fetches']==0 for n in nodes(clean))
    sql("BEGIN; UPDATE cover_lesson.documents SET status='pending' WHERE tenant_id=4 AND doc_id=10000; "
        "SELECT 1; ROLLBACK;")
    assert sql("SELECT count(*) FROM cover_lesson.documents WHERE tenant_id=4 AND status='ready'")=='100'
    generic=sql("SET plan_cache_mode=force_generic_plan; PREPARE uncertain(text) AS "
                "SELECT doc_id,title FROM cover_lesson.documents WHERE tenant_id=4 "
                "AND status=$1 AND deleted_at IS NULL ORDER BY created_seq DESC,doc_id DESC LIMIT 3; "
                "EXPLAIN (FORMAT JSON) EXECUTE uncertain('ready');")
    assert 'ready_cover' not in generic
    print('PASS: distribution, ordered rows, coverage, visibility, vacuum, rollback, generic predicate')
```

Use an empty disposable PostgreSQL 18 container named sde-chapter33. No host PostgreSQL installation or Python driver is required for these scripts.

```bash
docker run --rm -d --network none --name sde-chapter33 \
  --tmpfs /var/lib/postgresql \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18
docker exec sde-chapter33 pg_isready -U postgres
```

Repeat readiness until it reports accepting connections. There are no published ports; trust authentication is confined to this disposable fixture. The local image ran PostgreSQL 18.1, while the mutable tag may resolve differently later.

```bash
docker exec -i sde-chapter33 \
  psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres < cover_setup.sql
python3.13 cover_check.py
```

The observed clean plan contained an Index Only Scan with Heap Fetches 0. After the title update it contained the same scan type with Heap Fetches 1. The script's final checks passed after explicit cleanup. Counters depend on this layout and execution sequence; no latency ratio or production throughput is claimed. The checker intentionally enforces these controlled fixture conditions rather than claiming every eligible production query must choose the same plan.

## 3.3.3.5 Try changing membership and payload

**Exercise 1.** Add deleted_at to the SELECT list. Does a predicate requiring it to be NULL automatically make every possible covered-query implementation obvious?

**Solution.** The predicate establishes its value for admitted rows, but planner capabilities determine whether the particular query is considered index-only. Inspect the plan instead of inferring physical coverage merely from the logical value. If a different returned field is absent entirely, supplying it requires additional storage or heap access.

**Exercise 2.** Change the endpoint to accept any status parameter. Why is a generic ready-only plan unsafe, and what can remain bound safely?

**Solution.** A pending request needs rows deliberately excluded from the index. A plan valid for all parameter values cannot assume ready. A tenant parameter does not invalidate an explicitly fixed ready-active predicate because the index contains qualifying rows for every tenant. Tenant authorization remains separate from binding.

**Exercise 3.** A title changes repeatedly while the query remains index-only. Which two costs can grow even though the projection is covered?

**Solution.** Included payload must be maintained, and recently modified heap pages can require visibility checks. Coverage does not promise either cheap writes or zero heap fetches. Measure both under representative churn and transaction lifetimes.

## 3.3.3.6 Closing thought

Choose partial membership by the rows a workflow can legitimately request, and coverage by the values it needs to return. Then inspect visibility and maintenance costs before turning a plausible index into a performance claim.

## Sources

- PostgreSQL 18, [Partial Indexes](https://www.postgresql.org/docs/18/indexes-partial.html). Supports predicate implication, partial membership, and parameterized-planning limitations.
- PostgreSQL 18, [Index-Only Scans and Covering Indexes](https://www.postgresql.org/docs/18/indexes-index-only-scans.html). Supports INCLUDE payload, query-relative coverage, visibility maps, and possible heap access.
- PostgreSQL 18, [CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html) and [Routine Vacuuming](https://www.postgresql.org/docs/18/routine-vacuuming.html). Support index construction/maintenance qualifications and visibility-map cleanup. Numerical observations are from the executed fixture, not these sources.

Verified on: 2026-12-12

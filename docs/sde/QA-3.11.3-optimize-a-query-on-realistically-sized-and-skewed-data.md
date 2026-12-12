<a id="topic-3-11-3"></a>
# 3.11.3 Optimize a query on realistically sized and skewed data

The document-processing service can charge correctly, but opening one tenant's queue still feels slow. The screen asks for only 50 jobs. An engineer points to the primary-key index and concludes the database cannot have much work to do. That conclusion confuses the size of the answer with the effort needed to find it.

This hypothetical investigation is [3.11.3](README.md#topic-3-11-3). Use [3.3.4 EXPLAIN ANALYZE](QA-3.3.4-explain-analyze.md#topic-3-3-4) and [3.8.3 planner statistics](QA-3.8.3-planner-statistics-selectivity-and-join-strategies.md#topic-3-8-3) as prerequisites. The goal is to preserve the exact ordered answer while reducing observed work on a substantial, deliberately uneven local dataset.

## 3.11.3.1 Decide what “representative” must preserve

Attempt the drill before reading the index below. Generate 300,000 jobs with a 200-character payload. Tenant 1 owns 270,000 rows and tenant 2 owns 30,000. Each has 1,000 queued jobs, but those queued jobs are at the old end of its ID range. The rest are done. Query a busy tenant, a smaller tenant, and an absent tenant.

These choices represent mechanisms worth testing: unequal tenant sizes, a small active subset, and correlation between age and state. They are declared experimental inputs, not reported company traffic. The fixture's table occupied 76,800,000 bytes in the executed run, about 73.2 MiB. It is large enough to expose substantial wasted scanning here, while remaining small enough for a laptop. It does not represent a production database's memory pressure or total scale.

The queue screen uses IDs as a deterministic recency order for this dataset. A real service whose requirement is event time must order by that time with a tie-breaker and design its index accordingly. We do not silently substitute IDs for a different product requirement.

```sql
SELECT id FROM jobs
WHERE tenant_id=1 AND state='queued'
ORDER BY id DESC LIMIT 50;
```

Before optimizing, record the returned IDs. The highest queued ID for tenant 1 is 1000, so its answer is 1000 down to 951. Returning any 50 jobs would fail the requirement even if it ran faster.

## 3.11.3.2 Follow why an ordered index can still do too much

The primary-key index orders all jobs by ID. Reading it backward supplies the requested descending order, but it does not isolate tenant 1's queued jobs. Starting at ID 300000, the executor encounters other-tenant rows and completed jobs before reaching the old queued range.

```text
primary-key backward scan:
300000 ... 271001 -> wrong tenant / completed
271000 ... 270001 -> wrong tenant / queued
270000 ...   1001 -> tenant 1 / completed
  1000 ...    951 -> tenant 1 / queued: return 50
```

This is the small mental model behind the larger fixture. The actual baseline for tenant 1 used an Index Scan and removed 299,000 rows by its filter. `LIMIT 50` stopped the scan after 50 matches; it did not guarantee that the first 50 candidates would match.

Use `EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)`. ANALYZE executes the query and reports actual node behavior. BUFFERS reports block accesses; turning node timing off avoids collecting per-node clock measurements while retaining execution observations. JSON gives the Python checker a structured tree. `Actual Rows` is per execution of a node, so the checker multiplies filtered-row counts by `Actual Loops` when summarizing parallel or repeated work. Rounded per-loop values can make such totals approximate on other plans.

The `inspect` helper returns four things: the answer, filtered candidates, top-node shared-buffer hits plus reads, and a compact plan description. The top-node counters include descendants; summing every node's buffer counts would double-count their work. A buffer hit is a block found in PostgreSQL's shared buffers; a shared read does not establish a physical disk read because the operating system may also cache data.

## 3.11.3.3 Give the search an ordering within its useful subset

A partial index contains entries only for rows satisfying its predicate. Here the screen always asks for queued jobs, so completed history need not appear in its search structure. Within that subset, put tenant identity first and descending ID second:

```sql
CREATE INDEX queued_by_tenant
ON jobs(tenant_id,id DESC) WHERE state='queued';
```

The leading tenant value brings that tenant's entries together. The next key already supplies their requested order. The database can find tenant 1's section and return its first 50 entries instead of walking almost all historical jobs. Its contents are 2,000 queued rows rather than 300,000 total rows.

In the executed run the index occupied 65,536 bytes. The optimized queries used Index Only Scan nodes, which can return the requested indexed columns while checking row visibility as required. The lesson does not assume that this node name guarantees zero heap visits; freshly changed rows and visibility-map state can still require heap checks.

The observed shared-buffer accesses fell from 10,166 to 5 for tenant 1 and from 990 to 4 for tenant 2. The absent tenant's plan changed from a parallel table scan to an empty index lookup, with observed accesses falling from 9,375 to 2. These are one run's block counters, not latency ratios, cold-disk measurements, or a throughput benchmark. Different statistics samples, visibility state, and settings can change exact plans and counters.

The experiment leaves planner choices enabled. It checks ordered-result equality and absence of post-index filter removals, rather than asserting a universal speedup factor. After marking job 1000 done, the tenant 1 result must become 999 down to 950. This exercises index maintenance, not just a static read.

## 3.11.3.4 Run the investigation end to end

Save `query_drill.py` beside the exact `scale_lab.py` from [3.11.1](QA-3.11.1-reproduce-a-lost-update-or-write-skew-case.md#topic-3-11-1). Tested dependencies are PostgreSQL 18.1 in local Docker, CPython 3.13.11, and Psycopg 3.3.10. Run `python query_drill.py`; the fixture is disposable and its rows are synthetic.

`generate_series` generates integer IDs on the server. Each CASE expression chooses a tenant or state from the ID range; `repeat` supplies payload width without transferring 300,000 Python objects. ANALYZE then collects planner statistics. The dictionary `before` keeps evidence for each tenant so comparisons are made against the same query and data. The one subsequent state transition happens only after those comparisons.

```python file=query_drill.py
from scale_lab import ScaleLab, scalar, plan, nodes

QUERY = "SELECT id FROM jobs WHERE tenant_id=%s AND state='queued' ORDER BY id DESC LIMIT 50"


def inspect(db,tenant):
    rows = db.execute(QUERY,(tenant,)).fetchall()
    root = plan(db,QUERY,(tenant,))
    removed = sum(n.get('Rows Removed by Filter',0)*n.get('Actual Loops',1) for n in nodes(root))
    buffers = root.get('Shared Hit Blocks',0)+root.get('Shared Read Blocks',0)
    description = [(n['Node Type'],n.get('Index Name'),n['Actual Rows']) for n in nodes(root)]
    return rows,removed,buffers,description


with ScaleLab() as lab:
    db = lab.db
    db.execute('CREATE TABLE jobs(id integer PRIMARY KEY,tenant_id integer NOT NULL,state text NOT NULL,payload text NOT NULL)')
    db.execute("""INSERT INTO jobs
        SELECT i,CASE WHEN i<=270000 THEN 1 ELSE 2 END,
               CASE WHEN i<=1000 OR i BETWEEN 270001 AND 271000 THEN 'queued' ELSE 'done' END,
               repeat('x',200)
        FROM generate_series(1,300000) AS g(i)""")
    db.execute('ANALYZE jobs')
    assert db.execute('SELECT tenant_id,count(*),count(*) FILTER(WHERE state=\'queued\') FROM jobs GROUP BY tenant_id ORDER BY tenant_id').fetchall() == [(1,270000,1000),(2,30000,1000)]
    print('heap bytes:',scalar(db,"SELECT pg_relation_size('jobs')"))
    before = {tenant:inspect(db,tenant) for tenant in (1,2,3)}
    db.execute("CREATE INDEX queued_by_tenant ON jobs(tenant_id,id DESC) WHERE state='queued'")
    db.execute('ANALYZE jobs')
    for tenant in (1,2,3):
        after = inspect(db,tenant)
        assert before[tenant][0] == after[0]
        assert len(after[0]) == (0 if tenant==3 else 50)
        assert after[1] == 0
        print('tenant',tenant,'before',before[tenant][1:], 'after',after[1:])
    print('index bytes:',scalar(db,"SELECT pg_relation_size('queued_by_tenant')"))
    # A state transition must remove an entry from the partial index.
    db.execute("UPDATE jobs SET state='done' WHERE id=1000")
    ids = [row[0] for row in db.execute(QUERY,(1,)).fetchall()]
    assert ids == list(range(999,949,-1))
    print('after completion: IDs 999 through 950')
```

The executed checks preserved all three query answers, observed zero filter removals after the new index, and verified the completed-job transition. Exact counters above describe the first recorded run. Repeating a read against a warm cache is useful for plan inspection, but cannot establish an uncached storage benefit.

## 3.11.3.5 Defend the improvement under a changed workload

Predict what happens if the endpoint starts accepting `state` as a parameter and most calls request done jobs. Should this index replace every other access path?

**Explanation:** a query must imply the index predicate for this partial index to be usable. Done jobs are absent from it. A generic prepared plan with an unknown state parameter may also be unable to prove that the predicate holds. The current query deliberately binds the tenant but keeps `state='queued'` explicit. Reassess a general `(tenant_id,state,id DESC)` index for a broader workload, accounting for its larger footprint and the cost of maintaining completed-history entries.

For an independent extension, move half the queued jobs into recent ID ranges, increase tenant 1 to a million rows, and add a query that returns payload. Compare estimated and actual row counts, buffer accesses, ordered answers, and plan changes. Explain which observation supports each recommendation. Do not force an index and then describe the forced plan as the planner's natural preference.

**Solution and evaluation guide:** keep tenant 1's queued population at 1,000: place 500 queued IDs near the beginning of its million-row range and 500 near the end, with its other rows done. Give tenant 2 a separate ID range so its 30,000 rows remain distinct. Collect fresh statistics after constructing the new distribution. Record the actual ranges you chose; otherwise “recent” is not reproducible.

An ID-only query may now find its first 50 matches quickly even through the primary key because recent queued rows lie near the start of a backward scan. This reduces the deliberately unfavorable age/state correlation from the original experiment. The partial index still narrows by tenant and state, but a smaller observed advantage is a valid result, not evidence that the experiment failed. The absent tenant remains a useful control because no early matches can stop a broad search.

Next project `id,payload` while retaining exactly the same filters, order, and limit. Check the expected descending IDs and each payload as well as before/after equality. The partial index contains no payload, so it cannot supply this entire projection through index-only access. Inspect whether heap visits and the chosen scan change; do not assume their exact cost. A trial covering index could INCLUDE payload, but storing a 200-character value in each entry adds size and write work. Measure that footprint before recommending it.

For each tenant and projection, record scan-node estimated rows, actual rows and loops, filter removals, sorts, and top-level shared-buffer accesses. A LIMIT node's 50 output rows do not establish that the underlying selectivity estimate was accurate, and a scan stopped early by LIMIT does not reveal its full matching population. Use a separate count to establish that population. Distinguish fewer candidates from warmer caches and avoid double-counting parent and child buffer counters. Accept a recommendation only when it preserves the specified answer and explains the work and maintenance costs it changes; there is no required timing ratio or universal winning plan. These are predictions and evaluation criteria for the variation, not additional measured results.


The fixture builds an ordinary index while no application writers run. On a busy service, assess concurrent index construction, extra work and storage, invalid-index cleanup after failure, and the deployment's lock budget; [3.5.2 phased migrations](QA-3.5.2-zero-downtime-and-phased-migrations.md#topic-3-5-2) supplies that context. Frequent queued-to-done transitions also have a maintenance cost because entries must leave this partial index.

A small response can conceal a long search. The strongest optimization explains which candidates no longer need examination, then proves that removing that work preserved the answer.

## Sources

- [PostgreSQL 18: Using EXPLAIN](https://www.postgresql.org/docs/18/using-explain.html) — actual rows, loops, buffer counters, plan interpretation, and measurement caveats.
- [PostgreSQL 18: Partial Indexes](https://www.postgresql.org/docs/18/indexes-partial.html) — indexed subsets and the requirement that a query imply the index predicate.
- [PostgreSQL 18: CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html) — key ordering, partial-index syntax, and concurrent-build qualifications.
- [PostgreSQL 18: Index-Only Scans and Covering Indexes](https://www.postgresql.org/docs/18/indexes-index-only-scans.html) — indexed-column coverage, heap visibility checks, and visibility-map dependence.

Verified on: 2026-12-12

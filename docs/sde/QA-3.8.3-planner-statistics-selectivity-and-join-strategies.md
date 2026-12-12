<a id="topic-3-8-3"></a>
# 3.8.3 Planner statistics, selectivity, and join strategies

A document-status index works for a rare queue state, but the same query shape uses a sequential scan for the common state. Later a bulk import changes the distribution, and a report processes thousands of rows where the planner expected a few hundred. The SQL did not change; the planner's picture of the data did.

We will connect that picture to access-path and join decisions. [3.3.4](QA-3.3.4-explain-analyze.md#topic-3-3-4) established how to read a plan; this unit explains why estimates differ and how the engine turns them into a strategy.

## 3.8.3.1 Estimate how much of the table survives

Selectivity is the fraction of candidate rows expected to satisfy a condition. Our fixture has 20,000 documents: 200 rare and 19,800 common. The rare condition selects 1%; the common condition selects 99%.

An indexed lookup for the rare state can avoid examining most rows. Fetching almost the entire table through an index can instead add overhead compared with reading the heap sequentially. In the observed fixture the rare query uses an Index Scan, while the common query uses a Seq Scan. Neither choice follows from the predicate's syntax alone.

The planner estimates work using table size, distribution statistics, indexes, ordering, settings, and alternative plan shapes. Its costs are comparison units, not measured milliseconds. A limit, desired ordering, or different projection can change the best path even with the same filter.

ANALYZE samples data and updates statistics used for these estimates. Typical single-column information includes the fraction of NULLs, estimated distinct count, common values with their frequencies, and histogram boundaries for the remaining distribution. These summarize data; they are not a copy of every value and relationship.

The statistics target controls how much detail is collected for applicable statistics. A higher target can help some skewed distributions but increases analysis/storage/planning work. It is not a universal way to make estimates exact. Inspect which information the query needs before changing it.

## 3.8.3.2 Follow an independence assumption to the wrong answer

The fixture's region and language are perfectly related: east documents are English, and west documents are French. Half the documents are east; half are English. Every east document is also English, so `region='east' AND language='en'` returns 10,000 rows.

With only separate column summaries, a useful baseline approximation treats predicates as independent. Multiplying one-half by one-half gives one-quarter of 20,000, or 5,000. The observed plan makes exactly that estimate while execution returns 10,000.

```text
separate facts:  east fraction = 1/2
                en fraction   = 1/2

independent estimate:  20000 * 1/2 * 1/2 = 5000
observed dependency:   all east rows are en = 10000
```

This is a model error, not stale data. Repeating ordinary ANALYZE without representing the relationship does not teach an independent-column model the missing dependency.

The experiment creates extended statistics:

```sql
CREATE STATISTICS region_language(dependencies)
ON region,language FROM documents;
ANALYZE documents;
```

Dependency statistics describe relationships between columns for supported estimation cases. After collection, this query's estimate becomes 10,000. Other extended-statistics kinds include multivariate distinct counts and common-value lists, useful for different questions such as grouped cardinalities and combinations of frequent values.

Do not generalize this success to every expression or join. Extended statistics have supported-use restrictions and do not automatically repair cross-table correlations. They improve estimates for applicable cases; they do not create an index, change the true row count, or encode an application constraint.

## 3.8.3.3 Let cardinalities explain the join mechanism

The report joins documents to their tenants. A join strategy is a mechanism for finding matching pairs, not a different SQL meaning. Assuming the same logical join and correct implementation, several strategies can produce the same answer with different work.

A nested loop takes an outer row and searches the inner input for matches, repeating for each outer row. With tenant ID 1 selected, the fixture has one tenant and 200 documents. An indexed document lookup makes that repetition small and targeted. The observed top node is Nested Loop.

A hash join builds a hash table from one input's join keys and probes it with the other input. A hash table organizes keys into buckets to accelerate equality matching. For all 20,000 documents joined to 100 tenants, the observed plan uses Hash Join. It avoids independently searching the tenant table for every document, though building and probing still require memory and CPU.

A merge join consumes inputs in join-key order and advances through their matching ranges. Ordered indexes can supply an order, or explicit Sort nodes can create it. Duplicate key groups need additional handling; merging is not simply a promise to compare each row once regardless of duplicates and output size.

The fixture temporarily discourages hash and nested-loop joins to expose a Merge Join on the same broad query. That is a diagnostic contrast, not evidence that merge is faster. SET LOCAL keeps those changes inside one transaction so later observations use the ordinary settings again.

| Strategy | Work that may fit well | Condition that can make it costly |
|---|---|---|
| Nested loop | Small outer input and targeted inner access | Many repeated inner probes |
| Hash join | Equality joins with suitable build input | Large build state or partitioning to disk |
| Merge join | Inputs already suitably ordered | Sorting and large duplicate groups |

A bad cardinality estimate can choose the wrong outer/build input or understate memory needs. Before blaming a join name, compare estimated and actual rows at the inputs that made the strategy appear attractive.

## 3.8.3.4 Distinguish stale summaries from missing relationships

Next the experiment changes the first 5,000 documents to rare. Fifty were already rare, so the new rare total is `200 + 5000 - 50 = 5150`.

Before reanalysis, the observed estimate is 250 while execution returns 5,150. The estimate is not exactly the old 200 because PostgreSQL can scale its stored relation estimate using current physical size. The distribution summary is nevertheless stale. After ANALYZE the estimate becomes 5,150.

Autovacuum normally schedules automatic analysis based on modification thresholds and settings. It is disabled only on this disposable table to make the stale phase reproducible. A real bulk change may justify an explicit ANALYZE after loading, alongside an appropriate ongoing maintenance policy.

An estimate can also differ because parameters are unknown at planning time, an expression lacks useful statistics, predicates correlate, or data is highly skewed. A prepared statement's generic plan and a value-specific plan may therefore behave differently. Reproduce the application's actual execution path and bind values before treating an administrator's literal query as the same workload.

## 3.8.3.5 Execute the distribution changes

Reuse `internals_lab.py` and the disposable PostgreSQL setup from 3.8.1. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Save as `planner_check.py` and run `.venv/bin/python planner_check.py`.

The fixture's 20,000 rows fit within the default analysis sample target, helping make its exact expectations reproducible here. Other versions or settings may yield different paths or estimates. The script disables parallel query for clearer trees, changes no global settings, and drops its isolated schema afterward.

```python file=planner_check.py
from internals_lab import connect,plan,nodes

def summary(p):
    return (p['Node Type'],p['Plan Rows'],p['Actual Rows'])

with connect() as db:
    db.execute('DROP SCHEMA IF EXISTS storage_planner CASCADE')
    db.execute('CREATE SCHEMA storage_planner')
    db.execute('SET search_path TO storage_planner,public')
    db.execute('SET max_parallel_workers_per_gather=0')
    db.execute('''CREATE TABLE documents(id integer PRIMARY KEY,tenant_id integer,
        region text,language text,status text) WITH(autovacuum_enabled=false)''')
    db.execute("""INSERT INTO documents SELECT n,n%100+1,
        CASE WHEN n%100<50 THEN 'east' ELSE 'west' END,
        CASE WHEN n%100<50 THEN 'en' ELSE 'fr' END,
        CASE WHEN n%100=0 THEN 'rare' ELSE 'common' END
        FROM generate_series(1,20000) g(n)""")
    db.execute('CREATE INDEX status_lookup ON documents(status)')
    db.execute('CREATE INDEX tenant_lookup ON documents(tenant_id)')
    db.execute('ANALYZE documents')
    rare = plan(db,"SELECT id FROM documents WHERE status='rare'")
    common = plan(db,"SELECT id FROM documents WHERE status='common'")
    assert rare['Actual Rows'] == 200 and common['Actual Rows'] == 19800
    query = "SELECT id FROM documents WHERE region='east' AND language='en'"
    independent = plan(db,query)
    db.execute('CREATE STATISTICS region_language(dependencies) ON region,language FROM documents')
    db.execute('ANALYZE documents')
    dependent = plan(db,query)
    assert independent['Plan Rows'] == 5000 and dependent['Plan Rows'] == 10000
    assert dependent['Actual Rows'] == 10000
    db.execute('CREATE TABLE tenants(id integer PRIMARY KEY,name text)')
    db.execute("INSERT INTO tenants SELECT n,'tenant-'||n FROM generate_series(1,100) g(n)")
    db.execute('ANALYZE tenants')
    join = 'SELECT d.id,t.name FROM documents d JOIN tenants t ON d.tenant_id=t.id'
    selective = plan(db,join+' WHERE t.id=1')
    broad = plan(db,join)
    assert selective['Actual Rows'] == 200 and broad['Actual Rows'] == 20000
    with db.transaction():
        db.execute('SET LOCAL enable_hashjoin=off')
        db.execute('SET LOCAL enable_nestloop=off')
        merge = plan(db,join)
    assert any(n['Node Type']=='Merge Join' for n in nodes(merge))
    db.execute("UPDATE documents SET status='rare' WHERE id<=5000")
    stale = plan(db,"SELECT id FROM documents WHERE status='rare'")
    db.execute('ANALYZE documents')
    fresh = plan(db,"SELECT id FROM documents WHERE status='rare'")
    assert stale['Actual Rows'] == fresh['Actual Rows'] == 5150
    assert stale['Plan Rows'] < stale['Actual Rows']/5
    assert fresh['Plan Rows'] == 5150
    print('rare/common',summary(rare),summary(common))
    print('correlated before/after',summary(independent),summary(dependent))
    print('join nodes',selective['Node Type'],broad['Node Type'],merge['Node Type'])
    print('stale/fresh',summary(stale),summary(fresh))
    db.execute('DROP SCHEMA storage_planner CASCADE')
```

The executed observations were rare Index Scan 200/200 and common Seq Scan 19,800/19,800, expressed as estimated/actual rows. Correlated filtering moved from 5,000/10,000 to 10,000/10,000 after dependency statistics. Selective and broad joins used Nested Loop and Hash Join; the deliberately constrained contrast used Merge Join. The stale rare estimate 250 became 5,150 after reanalysis, matching actual rows.

These are plan and cardinality observations, not elapsed-time benchmarks. No hash spill, production sampling error, generic prepared-plan regression, or cross-table extended-statistics improvement was tested.

## 3.8.3.6 Try choosing the right repair

A query estimates 5,000 east-English rows and observes 10,000 immediately after ANALYZE. A teammate schedules ANALYZE every minute. What evidence suggests another mechanism is needed?

Fresh separate summaries still do not describe the relationship. Inspect correlated columns and whether appropriate extended statistics apply. Increasing analysis frequency addresses stale observations, not every missing statistical relationship.

For a practical variation, add a third language with a highly skewed regional distribution. Inspect `pg_stats`, compare the conjunction estimate with actual rows, and evaluate a multivariate common-value statistic. Explain what changed in the planner's information before discussing whether the selected plan improved.

The planner chooses a route using a compressed model of the data. Investigating a bad route means finding where that model lost the fact that mattered, then testing a correction rather than prescribing a favorite scan or join.

## Sources

- [PostgreSQL 18: Statistics Used by the Planner](https://www.postgresql.org/docs/18/planner-stats.html) — relation estimates, sampled column summaries, and extended statistics.
- [PostgreSQL 18: Multivariate Statistics Examples](https://www.postgresql.org/docs/18/multivariate-statistics-examples.html) — dependencies, multivariate distinct counts, and common-value combinations.
- [PostgreSQL 18: Using EXPLAIN](https://www.postgresql.org/docs/18/using-explain.html) — estimated/actual rows, scan choices, and join mechanisms.
- [PostgreSQL 18: ANALYZE](https://www.postgresql.org/docs/18/sql-analyze.html) — sampling and collection behavior.

Verified on: 2026-12-12

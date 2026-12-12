<a id="topic-3-7-3"></a>
# 3.7.3 Top-N per group

A dashboard promises the two busiest documents at every location. The developer sorts all documents by processed pages and adds LIMIT 2. Both winners belong to location 10; location 11 disappears, even though it has activity of its own.

The hypothetical service needs several independent leaderboards, not one global shortlist. Before partitioning those leaderboards, we must also turn job-level page counts into the document-level metric the customer actually requested.

## 3.7.3.1 Build the thing you intend to rank

One row in the input table represents one processing job. Document 1 has two completed jobs, with 70 and 50 pages. Its completed processing volume is therefore 120 pages. This metric counts processing work, so processing the same page again contributes again. It is not a count of unique pages in the document.

Document 2 has 80, document 3 has 80, and document 4 has 30 completed pages. A failed job for document 4 reports 999 pages but is excluded by the chosen metric. Location 11 has two documents with 7 and 5 completed pages. Location 12 exists but has no jobs.

Ranking raw jobs would put an 80-page job above each of document 1's separate jobs and misidentify the busiest document. Aggregate at the intended output grain first:

```sql
SELECT tenant_id,location_id,doc_id,SUM(pages) AS pages
FROM jobs WHERE tenant_id='acme' AND status='done'
GROUP BY tenant_id,location_id,doc_id;
```

The result has one row per tenant/location/document. SUM now measures all qualifying jobs belonging to that row. Defining the input predicate before aggregation makes the failed 999 irrelevant rather than allowing it to win a rank and then hiding its status afterward.

If the source contains retry deliveries rather than distinct processing jobs, canonicalize those events as in [3.7.1](QA-3.7.1-deduplication-with-row-number.md#topic-3-7-1) before adding their pages. A window function cannot detect accidental duplicated business events for you.

## 3.7.3.2 Restart the competition at each location

The shared ranking order is completed pages descending, followed by document ID ascending when two documents tie. PARTITION BY restarts position numbering for each tenant/location pair:

```sql
ROW_NUMBER() OVER (
    PARTITION BY tenant_id,location_id
    ORDER BY pages DESC,doc_id
) AS position
```

This fragment belongs after the aggregation stage. For location 10, positions become document 1 at 1, document 2 at 2, document 3 at 3, and document 4 at 4. For location 11, numbering starts again: document 6 at 1 and document 7 at 2.

```text
location 10:  doc1=120 -> 1   doc2=80 -> 2
              doc3=80 -> 3   doc4=30 -> 4

location 11:  doc6=7   -> 1   doc7=5  -> 2

location 12:  no ranked document rows
```

Keeping position at most 2 yields four rows across the two active locations. The final ORDER BY arranges locations and their already-calculated positions; it does not replace the per-location window order.

The complete query uses nested CTEs: totals creates the document metric, ranked adds the window values, and the outer query filters positions. These stages make each decision visible. They are not a guarantee that the engine physically stores each CTE as a separate intermediate table.

## 3.7.3.3 Decide whether a tie may enlarge the answer

[3.7.2](QA-3.7.2-nth-highest-values.md#topic-3-7-2) distinguished row positions from distinct-value ranks. The same choice decides whether “top two” is a fixed row budget or a score threshold.

For exactly two documents when available, use ROW_NUMBER with a deterministic tie-breaker. For top two row positions including boundary ties, use RANK ordered only by pages and keep rank at most 2. Location 10 then returns documents 1, 2, and 3, because both 80s share rank 2. This policy can return more than N rows.

For the two highest distinct page totals, use DENSE_RANK ordered only by pages. That happens to return the same three documents here, but the meanings are not interchangeable. With scores 120, 120, and 80, RANK is 1, 1, 3, so rank at most 2 retains the two 120s. DENSE_RANK is 1, 1, 2, so dense rank at most 2 also retains the 80.

| Promise | Ranking rule | Output bound |
|---|---|---|
| At most N documents per active location | ROW_NUMBER <= N | At most N |
| Top N row positions, boundary ties included | RANK <= N | May exceed N |
| N highest distinct values, all tied documents | DENSE_RANK <= N | May exceed N |

An ID in the RANK ordering would distinguish equal page totals and destroy the desired tie. Keep IDs in the display order and in exact-position ranking, not in a value-group comparison that must preserve equal values.

## 3.7.3.4 A partition cannot manufacture an empty location

Location 12 has no rows in totals, so no window partition is created for it. If the dashboard must display an empty section, start from the location table and left join the ranked documents.

Place the position limit in the join condition:

```sql
LEFT JOIN ranked r
  ON (l.tenant_id,l.location_id)=(r.tenant_id,r.location_id)
 AND r.position<=2
```

This is the join fragment from the complete program. With no qualifying document, the left join preserves location 12 and supplies NULL for its document fields. A later `WHERE r.position<=2` would reject that NULL-extended row and erase the empty location again.

The outer WHERE can still restrict `l.tenant_id` to the authorized tenant. Both sides need the correct scope: comparing location IDs alone could match another tenant's location 10. A placeholder row with `doc_id=NULL` means no qualifying document, not a document whose measured pages are zero.

## 3.7.3.5 Match the plan to the number of groups and candidates

A partitioned ranking query can process a large candidate population even when only a few rows survive per group. Aggregation, ordering, and skew matter. One busy location may dominate memory or sort work while thousands of small locations remain cheap.

For a small selected set of locations, a correlated LATERAL subquery with a per-location ORDER BY and LIMIT is another possible shape. LATERAL lets the subquery refer to the current outer location. With a suitable stored document metric and index, this can support focused lookups. If every request recomputes the metric from raw jobs, that derivation still costs work; moving LIMIT into a subquery does not erase it.

Compare actual plans for the intended workload rather than asserting either strategy is always faster. A projection of maintained document totals can change the problem again, as [3.6.2](QA-3.6.2-redis-vs-postgres-for-caching.md#topic-3-6-2) developed. The metric's freshness contract then becomes part of the report.

A parameterized API should validate N, bound its maximum, define handling of ties, and enforce scope independently of ranking. Stable ordering handles fixed input; concurrent completed jobs can still move documents between positions across requests.

## 3.7.3.6 Run the grouped report and its failure cases

Reuse `analytics_lab.py` and the disposable PostgreSQL setup from 3.7.1. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Save the following as `topn_check.py` and run `.venv/bin/python topn_check.py`. Its tables are connection-local and temporary.

`TOTALS` fixes the candidate population and metric. `RANKED` adds exact positions, boundary ranks, and distinct-value ranks. The tests then change only the selection policy, making their different output counts directly comparable.

```python file=topn_check.py
from analytics_lab import connect

TOTALS = '''
SELECT tenant_id,location_id,doc_id,SUM(pages) AS pages
FROM jobs WHERE tenant_id=%s AND status='done'
GROUP BY tenant_id,location_id,doc_id
'''
RANKED = f'''WITH totals AS ({TOTALS})
SELECT *,ROW_NUMBER() OVER(
    PARTITION BY tenant_id,location_id ORDER BY pages DESC,doc_id) AS position,
    RANK() OVER(PARTITION BY tenant_id,location_id ORDER BY pages DESC) AS boundary_rank,
    DENSE_RANK() OVER(PARTITION BY tenant_id,location_id ORDER BY pages DESC) AS value_rank
FROM totals'''

with connect() as db:
    db.execute('''CREATE TEMP TABLE locations(tenant_id text,location_id integer,
        PRIMARY KEY(tenant_id,location_id))''')
    db.execute("INSERT INTO locations VALUES('acme',10),('acme',11),('acme',12),('other',10)")
    db.execute('''CREATE TEMP TABLE jobs(tenant_id text,location_id integer,
        job_id integer,doc_id integer,pages integer NOT NULL CHECK(pages>=0),
        status text NOT NULL CHECK(status IN ('done','failed')),
        PRIMARY KEY(tenant_id,job_id),
        FOREIGN KEY(tenant_id,location_id) REFERENCES locations)''')
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO jobs VALUES(%s,%s,%s,%s,%s,%s)',[
            ('acme',10,1,1,70,'done'),('acme',10,2,1,50,'done'),
            ('acme',10,3,2,80,'done'),('acme',10,4,3,80,'done'),
            ('acme',10,5,4,30,'done'),('acme',10,6,4,999,'failed'),
            ('acme',11,7,6,7,'done'),('acme',11,8,7,5,'done'),
            ('other',10,1,1,900,'done')])
    exact = db.execute(f'''WITH ranked AS ({RANKED})
        SELECT location_id,doc_id,pages FROM ranked WHERE position<=2
        ORDER BY location_id,position''',('acme',)).fetchall()
    assert exact == [(10,1,120),(10,2,80),(11,6,7),(11,7,5)]
    tied = db.execute(f'''WITH ranked AS ({RANKED})
        SELECT location_id,doc_id FROM ranked WHERE boundary_rank<=2
        ORDER BY location_id,pages DESC,doc_id''',('acme',)).fetchall()
    assert tied == [(10,1),(10,2),(10,3),(11,6),(11,7)]
    empty_preserved = db.execute(f'''WITH ranked AS ({RANKED})
        SELECT l.location_id,r.doc_id FROM locations l
        LEFT JOIN ranked r ON (l.tenant_id,l.location_id)=(r.tenant_id,r.location_id)
            AND r.position<=2
        WHERE l.tenant_id=%s ORDER BY l.location_id,r.position''',('acme','acme')).fetchall()
    assert empty_preserved == [(10,1),(10,2),(11,6),(11,7),(12,None)]
    global_two = db.execute(f'''WITH totals AS ({TOTALS})
        SELECT location_id,doc_id FROM totals ORDER BY pages DESC,doc_id LIMIT 2''',('acme',)).fetchall()
    assert global_two == [(10,1),(10,2)]
    distinction = db.execute('''WITH x(score) AS (VALUES(120),(120),(80)),r AS (
        SELECT RANK() OVER(ORDER BY score DESC) AS a,
               DENSE_RANK() OVER(ORDER BY score DESC) AS b FROM x)
        SELECT COUNT(*) FILTER(WHERE a<=2),COUNT(*) FILTER(WHERE b<=2) FROM r''').fetchone()
    assert distinction == (2,3)
    print('exact top2 per location=4 rows; boundary ties=5; empty location retained; global LIMIT loses location11; RANK vs DENSE_RANK differs')
```

The executed checks returned four rows for exact top two per active location and five with boundary ties. They preserved location 12 with no document, reproduced the global LIMIT losing location 11, and used the 120/120/80 counterexample to distinguish RANK from DENSE_RANK. The two jobs for document 1 contributed 120, and the failed job did not affect the report.

No LATERAL implementation, large-data execution plan, pagination protocol, or production load was tested. Those are implementation investigations for a real workload, not consequences proved by these fixture counts.

## 3.7.3.7 Try moving a filter

The product asks for the busiest two documents with at least 100 completed pages. Should the threshold be applied to raw job rows, document totals before ranking, or after ranking?

It must apply to document totals; filtering raw jobs at 100 would discard both of document 1's jobs, even though 70+50=120 qualifies as a document total. Applying the threshold before ranking clearly defines the eligible document population. For this monotone descending pages threshold, filtering totals after selecting exact top two yields the same selected documents, but that equivalence does not hold for arbitrary later filters such as document category. State the population rather than relying on accidental equivalence.

For a substantial variation, return each location's top two invoice documents while still showing empty locations. Add the category condition before ranking, keep the location table as the outer population, and retain the rank limit in ON. Explain why ranking every category and only then hiding non-invoices can leave a location with fewer than two invoice winners despite eligible invoices being available.

A per-group leaderboard is a sequence of decisions: derive the metric, define each competition, resolve ties, and preserve the intended group population. The window is reliable when those decisions are already precise.

## Sources

- [PostgreSQL 18: Window Functions](https://www.postgresql.org/docs/18/functions-window.html) — ranking and peer semantics.
- [PostgreSQL 18: Window Functions Tutorial](https://www.postgresql.org/docs/18/tutorial-window.html) — partitions and outer filtering of calculated ranks.
- [PostgreSQL 18: Table Expressions](https://www.postgresql.org/docs/18/queries-table-expressions.html) — GROUP BY, outer-join predicate placement, and LATERAL.
- [PostgreSQL 18: SELECT](https://www.postgresql.org/docs/18/sql-select.html) — global limiting and ordering semantics.

Verified on: 2026-12-12

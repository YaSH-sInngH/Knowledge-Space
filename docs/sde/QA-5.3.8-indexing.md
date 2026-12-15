<a id="topic-5-3-8"></a>
# 5.3.8 Indexing

Guide needs the newest stored revision for one document. Its first query scans every revision and sorts matching rows. Moving the table to a larger server postpones the pain; sharding can merely repeat it on smaller machines. Before changing ownership, give the database a way to find the relevant rows without inspecting unrelated tenants' histories.

## 5.3.8.1 Arrange a second path through the data

An **index** is an auxiliary structure that helps locate rows satisfying particular conditions. Think of the query's work: discard other tenants, discard other documents, then put this document's revisions in newest-first order. An ordered index on `(tenant, document, revision DESC)` arranges keys in that same hierarchy.

A **B-tree** is a balanced search-tree family whose nodes contain ordered keys and child references. Searching narrows to a relevant child repeatedly rather than testing every row. Database implementations arrange such structures in storage pages and keep the tree balanced as it changes. The tree's height grows slowly because each node can direct the search among many children.

```text
ordered keys: tenant -> document -> revision descending
                    |
                    v
            matching document range
                    |
                    v
              first stored revision
```

This is an ordering sketch, not a literal page layout. Within tenant 3 and document 7, revisions 5, 4, 3, 2, 1 appear in the desired order. The engine can often stop after the first qualifying result instead of sorting the whole history. An index entry may still require visiting the table for `body`; finding a key and returning all requested data are different steps.

[3.8.2](QA-3.8.2-b-tree-behavior.md#topic-3-8-2) develops B-tree storage behavior. Here the design task is choosing a structure from an access pattern and checking that the engine uses it. This query returns the newest stored row, not necessarily Guide's current eligible source. Readiness, deletion, authorization, and supersession remain application and schema concerns.

## 5.3.8.2 Construct the experiment from the query

We will create 20 tenants, 50 documents each, and five revisions per document: 5,000 rows. The expected answer for tenant 3, document 7 is revision 5 with `body-5`. No timestamps or deletion flags are hidden in the model.

The query is:

```sql
SELECT revision, body FROM revisions
WHERE tenant=? AND document=?
ORDER BY revision DESC LIMIT 1;
```

The question marks are bound parameters supplied separately from SQL text. They preserve data as data rather than interpolating caller input into executable SQL. `LIMIT 1` restricts the result, but without a useful access path it does not promise that only one row is examined.

The index follows the equality predicates with the ordering column:

```sql
CREATE INDEX revision_lookup
ON revisions (tenant, document, revision DESC);
```

`tenant` groups tenant rows; `document` narrows within that group; `revision DESC` supplies newest-first order inside the document. Reversing these columns would describe a different useful grouping. PostgreSQL 18 can sometimes use skip scans for constraints that omit an earlier column, so “a composite index can never help without its first column” is too absolute. The dependable design principle is to align the common predicate and order pattern, then inspect the actual plan.

## 5.3.8.3 Read the plan, not just the stopwatch

The following self-contained Python 3.13 script uses bundled SQLite, not PostgreSQL. It collects a plan before the index, creates the index, refreshes statistics with `ANALYZE`, and collects another plan. Save as `index_plan.py` and run directly.

Runnable file: [index_plan.py](code/5.3.8/index_plan.py). Run from `docs/sde` with `python code/5.3.8/index_plan.py`. The complete file is reproduced below.

```python file=index_plan.py
import sqlite3

with sqlite3.connect(':memory:') as db:
    db.execute('CREATE TABLE revisions (tenant TEXT, document INTEGER, revision INTEGER, body TEXT)')
    rows = [(f'tenant-{t}', d, r, f'body-{r}')
            for t in range(20) for d in range(50) for r in range(1, 6)]
    db.executemany('INSERT INTO revisions VALUES (?, ?, ?, ?)', rows)
    sql = ('SELECT revision, body FROM revisions WHERE tenant=? AND document=? '
           'ORDER BY revision DESC LIMIT 1')
    args = ('tenant-3', 7)
    before = db.execute('EXPLAIN QUERY PLAN ' + sql, args).fetchall()
    expected = db.execute(sql, args).fetchall()
    db.execute('CREATE INDEX revision_lookup ON revisions (tenant, document, revision DESC)')
    db.execute('ANALYZE')
    after = db.execute('EXPLAIN QUERY PLAN ' + sql, args).fetchall()
    assert db.execute(sql, args).fetchall() == expected == [(5, 'body-5')]
    assert any('revision_lookup' in row[3] for row in after)
    print('SQLite', sqlite3.sqlite_version)
    print('before:', [row[3] for row in before])
    print('after:', [row[3] for row in after])
print('same result; selected index appears in observed plan')
```


`executemany` binds each tuple into the insert statement. `fetchall` materializes the small result or plan for inspection. Each plan row's fourth field describes an operation in this SQLite interface; that display text is version-dependent, not an application protocol. The index-name assertion is a fixture check for the observed environment, not a portable plan parser.

This experiment was executed with Python 3.13.11. Its output reports the actual SQLite version and observed plan. The before plan scans and sorts in this environment; the after plan searches using `revision_lookup`. The result assertion checks that the optimization preserves the answer. No latency speedup, disk-read reduction, PostgreSQL plan, or production throughput is claimed from this in-memory fixture.

For a PostgreSQL deployment, inspect `EXPLAIN` and, on a safe representative workload, `EXPLAIN ANALYZE` with buffer information. `ANALYZE` in that command executes the query, so do not treat it as harmless for arbitrary writes. Estimated cost units are planner quantities, not milliseconds. Compare estimated and actual row counts to investigate misleading statistics before forcing a preferred plan.

## 5.3.8.4 The extra path must be maintained

Every inserted revision now changes the table and the index. More indexes consume storage and cache space and add write work. Indexing every column separately does not necessarily reproduce a carefully ordered composite path. Conversely, a query returning most of a table may reasonably use a sequential scan because many scattered row fetches can cost more than reading the table directly.

A **covering** index contains the data needed by a query, potentially avoiding some table fetches. Database visibility rules still matter; a PostgreSQL index-only plan may need heap visibility checks. A **partial** index contains only rows matching a predicate, useful when a stable common subset is much smaller. The query must imply that predicate for the index to be useful. These are refinements of the access path, not substitutes for knowing the workload.

Uniqueness is another separate responsibility. Our nonunique performance index does not prevent duplicate `(tenant, document, revision)` rows. If that identity must be unique, enforce it with an appropriate database constraint and consider the index that supports it before adding a redundant one.

## 5.3.8.5 Try changing the question

Now ask for all documents at revision 5 across all tenants. Does our index keep those rows in one narrow contiguous range?

No. Revision is ordered only inside each tenant/document group. Another access pattern may justify another index, or a scan may be appropriate. Do not conclude that the first index is defective because it was designed for a different question.

For a second exercise, remove the tenant predicate. The answer can mix equal document IDs from different tenants, even if the database finds it quickly. Index performance never repairs an incomplete authorization or identity predicate.

An index is a stored shortcut for a particular way of asking about data. The strongest explanation starts with the query's work, shows what the shortcut avoids, and verifies that the database actually takes it.

## Sources

- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Binding parameters and database APIs used by the fixture.
- [SQLite EXPLAIN QUERY PLAN](https://sqlite.org/eqp.html) — Scan/search interpretation and warning that plan display format can change.
- [PostgreSQL 18 multicolumn indexes](https://www.postgresql.org/docs/18/indexes-multicolumn.html) — Column ordering, leading constraints, and skip-scan qualifications.
- [PostgreSQL 18 EXPLAIN](https://www.postgresql.org/docs/18/using-explain.html) — Planner estimates versus executed plans and execution caveats.

Verified on: 2026-12-15

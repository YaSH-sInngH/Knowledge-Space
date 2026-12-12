<a id="topic-3-7-2"></a>
# 3.7.2 Nth-highest values

A customer asks for the third-highest document score. The service returns 80. Their spreadsheet says 30. Both used the same five measured scores: 120, 80, 80, 30, and 0. Nobody made an arithmetic mistake; the request contains two different possible meanings.

We will make that ambiguity explicit before implementing the query. The hypothetical document dashboard needs both a scalar threshold and the documents that share a chosen score. Equal values, missing measurements, and too-small populations are part of the result's meaning.

## 3.7.2.1 Count rows or count different values

The scores are illustrative stored integers, not measured model-quality results. Document IDs 2 and 3 both have 80. Document 5 has NULL, meaning no measurement, and document 6 has a measured zero. The report excludes missing measurements but retains zero.

If “third” means the third document after sorting, the answer is document 3 with score 80, using ascending document ID to break the 80 tie. If it means the third different score, first collapse equal score values: 120, 80, 30, 0. The answer becomes 30.

The [3.1.5 window lesson](QA-3.1.5-window-functions.md#topic-3-1-5) introduced three ranking functions. Here their consequences decide the API's behavior:

| doc_id | score | ROW_NUMBER | RANK | DENSE_RANK |
|---|---|---|---|---|
| 1 | 120 | 1 | 1 | 1 |
| 2 | 80 | 2 | 2 | 2 |
| 3 | 80 | 3 | 2 | 2 |
| 4 | 30 | 4 | 4 | 3 |
| 6 | 0 | 5 | 5 | 4 |

ROW_NUMBER counts rows. RANK gives equal scores the same rank, then leaves a gap for occupied row positions. DENSE_RANK counts distinct ordered score groups without gaps. Therefore rank 3 does not exist under RANK even though a third document and a third distinct score both exist.

Do not solve every ambiguity by adding an ID to every ranking order. An ID tie-breaker belongs in ROW_NUMBER when we want reproducible document positions. Adding it to DENSE_RANK would split the two 80s into different groups and change the requested distinct-value meaning.

## 3.7.2.2 Find a threshold without discarding its meaning

For one scalar distinct score, an understandable starting point is to list the distinct measured values in descending order, skip the first `n-1`, and take one:

```sql
SELECT DISTINCT score FROM document_scores
WHERE tenant_id='acme' AND score IS NOT NULL
ORDER BY score DESC OFFSET 2 LIMIT 1;
```

For the third-highest distinct score, OFFSET 2 skips 120 and 80 and returns 30. OFFSET counts rows of the query result after DISTINCT, not the raw table's duplicate 80 rows. Without DISTINCT the same offset reaches the second 80 instead.

The complete function wraps that query as a scalar subquery. A scalar subquery is an expression whose result must have at most one row and one column; if it has no rows, PostgreSQL supplies NULL. The inner LIMIT 1 ensures it cannot return several values here.

This gives `nth_value` one Python result: an integer or `None`, Psycopg's representation of SQL NULL. Since we deliberately excluded missing score values, None unambiguously means the nth measured distinct score does not exist. The fourth score is 0; the fifth is absent. Replacing that missing result with zero would erase a distinction the data needs.

An alternative contract could return an explicit found flag or an empty result collection. Choose it deliberately and keep the distinction visible to callers. Do not rely on whatever shape an interview platform happens to expect without understanding it.

## 3.7.2.3 Keep the tied documents when the caller needs them

A scalar score cannot identify all documents sharing it. To return those rows, calculate DENSE_RANK over measured scores and filter the calculated group in an outer query:

```sql
WITH ranked AS (
    SELECT doc_id,score,
           DENSE_RANK() OVER(ORDER BY score DESC) AS value_rank
    FROM document_scores
    WHERE tenant_id='acme' AND score IS NOT NULL
)
SELECT doc_id,score FROM ranked
WHERE value_rank=2 ORDER BY doc_id;
```

The result contains `(2,80)` and `(3,80)`. DENSE_RANK observes equal score values as peers, rows equal under its ordering expressions. The final document-ID ordering arranges the response without changing peer membership. This is why the order inside OVER and the final ORDER BY need not match.

Both query forms scope to the selected tenant before deriving rank. The other tenant's 900 cannot become acme's first value. Filtering NULLs before ranking also avoids assigning missing measurements a value-group rank. Merely saying NULLS LAST would still leave a NULL group that could become the requested nth group.

The functions assume caller authorization for the bound tenant. SQL partitioning and filtering are not proof that the caller is entitled to choose any tenant string.

## 3.7.2.4 Make the input and changing population explicit

A rank begins at 1, so n must be a positive integer. The Python reference rejects zero, negative values, fractional values, strings, and booleans. Booleans deserve attention because Python treats bool as an int subclass; `type(n) is int` intentionally rejects True rather than treating it as 1.

Bind n and tenant as parameters. The fixed query text stays separate from data, and OFFSET uses `n-1` only after validation. For a production API, impose a sensible upper bound too: a valid but enormous requested position can still require substantial database work.

The query answers a snapshot question: what occupies this value rank among rows visible to this statement? If a higher score arrives between separate requests, the third-highest value can change. A stable document tie-breaker cannot preserve a leaderboard across edits. Reproducible exports need a documented cutoff or snapshot protocol.

Repeated nested MAX queries can express “second distinct value” by excluding the maximum, then finding the next maximum. Extending that pattern to arbitrary n makes the exclusion logic cumbersome. A distinct ordered set or a rank calculation exposes the general mechanism directly. Neither guarantees a particular execution plan: sorting and scanning depend on indexes, selectivity, n, and the planner.

## 3.7.2.5 Run the three interpretations together

Reuse `analytics_lab.py`, the PostgreSQL setup, and `LESSON_DSN` from [3.7.1](QA-3.7.1-deduplication-with-row-number.md#topic-3-7-1). Executed here with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Each run creates its own temporary table, so no earlier fixture rows are required.

Save the following as `nth_check.py` and run `.venv/bin/python nth_check.py`. `RANKS` calculates the three meanings on the same filtered population. `nth_value` returns a scalar distinct score; `nth_documents` returns every document in one distinct-score group. The latter's fixed f-string inserts RANKS, while both caller inputs remain bound parameters.

```python file=nth_check.py
from analytics_lab import connect

RANKS = '''
SELECT doc_id,score,
       ROW_NUMBER() OVER(ORDER BY score DESC,doc_id) AS position,
       RANK() OVER(ORDER BY score DESC) AS competition_rank,
       DENSE_RANK() OVER(ORDER BY score DESC) AS value_rank
FROM document_scores WHERE tenant_id=%s AND score IS NOT NULL
'''

def positive_n(n):
    if type(n) is not int or n < 1:
        raise ValueError('n must be a positive integer')

def nth_value(db, tenant, n):
    positive_n(n)
    return db.execute('''SELECT (
        SELECT DISTINCT score FROM document_scores
        WHERE tenant_id=%s AND score IS NOT NULL
        ORDER BY score DESC OFFSET %s LIMIT 1
    )''',(tenant,n-1)).fetchone()[0]

def nth_documents(db, tenant, n):
    positive_n(n)
    return db.execute(f'''WITH ranked AS ({RANKS})
        SELECT doc_id,score FROM ranked WHERE value_rank=%s ORDER BY doc_id''',
        (tenant,n)).fetchall()

with connect() as db:
    db.execute('''CREATE TEMP TABLE document_scores(
        tenant_id text,doc_id integer,score integer,
        PRIMARY KEY(tenant_id,doc_id))''')
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO document_scores VALUES(%s,%s,%s)',[
            ('acme',1,120),('acme',2,80),('acme',3,80),
            ('acme',4,30),('acme',5,None),('acme',6,0),('other',1,900)])
    rows = db.execute(RANKS+' ORDER BY score DESC,doc_id',('acme',)).fetchall()
    assert rows == [(1,120,1,1,1),(2,80,2,2,2),(3,80,3,2,2),
                    (4,30,4,4,3),(6,0,5,5,4)]
    assert nth_value(db,'acme',3) == 30
    assert nth_documents(db,'acme',2) == [(2,80),(3,80)]
    assert nth_documents(db,'acme',3) == [(4,30)]
    assert nth_value(db,'acme',4) == 0
    assert nth_value(db,'acme',5) is None
    assert nth_documents(db,'acme',5) == []
    assert nth_value(db,'absent',1) is None
    assert nth_value(db,'other',1) == 900
    assert db.execute(f'''WITH ranked AS ({RANKS})
        SELECT doc_id FROM ranked WHERE competition_rank=3''',('acme',)).fetchall() == []
    for invalid in [0,-1,True,2.5,'2']:
        try:
            nth_value(db,'acme',invalid)
        except ValueError:
            pass
        else:
            raise AssertionError('invalid n accepted')
    print('third row=80; third distinct=30; competition rank 3 absent; tied second returns 2/3; zero distinct from missing; inputs scoped/validated')
```

The executed assertions confirmed third row 80, third distinct value 30, an absent competition rank 3, both documents tied at second distinct value, measured zero at fourth distinct value, and missing results beyond the population. They also checked tenant separation, an empty tenant, and rejection of five invalid input forms.

The fixture does not benchmark ranking or offset performance, verify authorization infrastructure, or preserve a rank across changing requests. For a large report, compare plans for the actual requested output and input distribution; a query returning one value may still inspect many rows.

## 3.7.2.6 Try changing the question without changing the data

The customer now asks for “the third document, but include anyone tied with it.” Which score threshold applies, and which documents should appear?

The third document's score is 80. If the request is for the boundary tie alone, return documents 2 and 3. If it means the top three positions with boundary ties, return documents 1, 2, and 3. It does not mean the third distinct score, 30. Write the response contract before choosing RANK, DENSE_RANK, or a threshold query.

For an independent variation, request the nth distinct value for every location, including locations with no measured documents. A rank partition per location handles measured rows, but cannot invent an absent location's row. Start from the location dimension and left join the ranked or scalar result, preserving a missing value where no nth group exists. The next lesson develops this per-group reporting shape.

“Nth highest” becomes precise only after deciding what is being counted. Make ties, missing values, and absent positions explicit, and the correct window or ordered-set query follows from the question.

## Sources

- [PostgreSQL 18: Window Functions](https://www.postgresql.org/docs/18/functions-window.html) — ROW_NUMBER, RANK, DENSE_RANK, and peer behavior.
- [PostgreSQL 18: SELECT](https://www.postgresql.org/docs/18/sql-select.html) — DISTINCT, ORDER BY, OFFSET, and LIMIT.
- [PostgreSQL 18: Scalar Subqueries](https://www.postgresql.org/docs/18/sql-expressions.html#SQL-SYNTAX-SCALAR-SUBQUERIES) — scalar cardinality and NULL when no row exists.

Verified on: 2026-12-12

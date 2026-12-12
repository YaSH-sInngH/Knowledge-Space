<a id="topic-3-3-4"></a>

# 3.3.4 EXPLAIN ANALYZE

The document report returns just three rows, yet a larger version becomes slow. Its author points to the result count and says the database barely did any work. The report includes a job count for each document; those counts may hide repeated access beneath a tiny result.

We need a way to distinguish the answer's size from the work used to produce it. A plan gives the operations; execution instrumentation gives evidence about their behavior. Neither is a substitute for checking that the query answers the intended question.

**Scope:** [3.3.4](README.md#topic-3-3-4): plan trees, estimates versus observations, loops, row counts, filter removal, costs, buffers, timing limitations, and safe experiments. Prerequisites are [3.3.1 B-trees](QA-3.3.1-b-tree-indexes.md#topic-3-3-1) and [3.1.4 Subqueries](QA-3.1.4-subqueries-and-ctes-including-recursive-ctes.md#topic-3-1-4). Executed examples use PostgreSQL 18.1 and CPython 3.13.11. Fixtures are hypothetical and omit application authorization.

## 3.3.4.1 Ask for the route before measuring its journey

EXPLAIN shows the planner's proposed operations. EXPLAIN ANALYZE actually executes the statement and adds observations. ANALYZE as a standalone SQL command instead collects distribution statistics; it does not mean the same thing as the option on EXPLAIN.

The planner compares estimated alternatives using cost units, not milliseconds. A node's startup cost estimates work before the first result can emerge; total cost estimates completion. A LIMIT or EXISTS can stop early, so the route with the lowest full-completion cost need not be the best route to a few results.

Our report selects documents 1 through 3 and computes each job count with a correlated subquery, a subquery referring to its current outer document. Before looking at the plan, predict the answer: every document has two jobs, so the output must be `1|2`, `2|2`, `3|2`. The plan is useful only after that contract is understood.

## 3.3.4.2 Read a tree as cooperating operations

A plan node is one operation such as an index scan, filter, join, aggregate, or sort. A parent consumes rows supplied by child operations. Execution is not simply a printed list of independent tasks: a parent may ask for more rows, stop early, or invoke a child repeatedly.

```text
outer document scan -> document 1 -> count its jobs
                    -> document 2 -> count its jobs
                    -> document 3 -> count its jobs
```

In the observed report, the job aggregate has Actual Rows 1 and Actual Loops 3. Its job-index child has Actual Rows 2 and Actual Loops 3. Each invocation of the aggregate emits one count value; each index invocation supplies two matching jobs. Six job matches therefore support three output rows.

Actual Rows is generally a per-loop average when a node executes repeatedly; multiply by loops to understand approximate total output through that node. Rounded averages are not always exact event counts. An inner node reporting two rows is not proof of two rows for the whole query. A never-executed branch needs different interpretation from an executed branch returning zero.

Costs and elapsed node times include descendant work. Adding every node's total time or buffer count would count some work more than once. Identify where the work originates and how many times it runs rather than summing every printed number.

## 3.3.4.3 Locate discarded work and estimation mistakes

The fixture has ten rare documents and 9,990 common ones. Its common-category query selects 9,990 titles. The observed sequential scan emits 9,990 rows and reports ten Rows Removed by Filter. The output count describes accepted rows, not every row inspected.

An index condition narrows or checks an indexed access path; a Filter rejects candidates at its plan node. A bitmap plan can also report rechecks. These labels describe where conditions are enforced. As [3.3.2](QA-3.3.2-composite-indexes-and-leftmost-prefix-behavior.md#topic-3-3-2) showed, an Index Cond is not an exact count of traversed index entries.

Compare estimated Plan Rows with actual per-loop rows at the same node. A serious mismatch early in a tree can distort later join and memory decisions. Stale statistics, skewed values, correlated columns, and unknown parameters are possible explanations, not a diagnosis to declare without evidence. Standalone ANALYZE refreshes sampled statistics; it does not guarantee perfect estimates or automatically solve every correlation.

For this report, the next investigative question is whether the per-document subquery repeats too much work at the real page size. For a sorting problem, inspect how many candidates reach the sort and whether it spills to temporary storage. For a join, inspect its inputs and repetition. Start with the observed expensive mechanism, not the assumption that every sequential scan needs an index.

## 3.3.4.4 Interpret buffers and elapsed time carefully

BUFFERS adds PostgreSQL buffer activity. A shared hit finds a block already in the database's shared cache. A shared read brings one into that cache and can still be served by the operating-system cache. These are neither unique-page counts nor a direct measurement of physical disk latency. Temporary read/write activity can reveal work spilling beyond memory, but does not by itself identify the business cause.

With timing enabled, actual times are measured in milliseconds, unlike estimated costs. Repeated-node values and inclusive parent timings need care, and instrumentation has overhead. The checker uses TIMING OFF to retain row and buffer evidence without measuring every node's elapsed time. This is not a claim that end-to-end latency is unimportant.

EXPLAIN's server-side execution is also not the full application request: network round trips, Python object construction, serialization, connection waiting, and downstream calls can dominate elsewhere. Reproduce the actual query shape, bind values, role, tenant context, and relevant settings when investigating an application. A fast administrator plan does not prove the runtime role or its policies behave identically.

## 3.3.4.5 Construct a reproducible report

Save explain_setup.sql and load it once in an empty PostgreSQL 18 database. This creates independent scratch tables, indexes, and two jobs per document. VACUUM ANALYZE prepares an idle fixture; it is not an instruction to vacuum before every production request.

```sql file=explain_setup.sql
CREATE SCHEMA explain_lesson;
CREATE TABLE explain_lesson.documents (
    doc_id integer PRIMARY KEY, category text NOT NULL, title text NOT NULL
);
INSERT INTO explain_lesson.documents
SELECT n,CASE WHEN n<=10 THEN 'rare' ELSE 'common' END,'Document '||n
FROM generate_series(1,10000) n;
CREATE INDEX documents_category ON explain_lesson.documents(category);
CREATE TABLE explain_lesson.jobs (job_id integer PRIMARY KEY,doc_id integer NOT NULL
    REFERENCES explain_lesson.documents(doc_id));
INSERT INTO explain_lesson.jobs SELECT n,(n+1)/2 FROM generate_series(1,20000) n;
CREATE INDEX jobs_document ON explain_lesson.jobs(doc_id);
VACUUM (ANALYZE) explain_lesson.documents;
VACUUM (ANALYZE) explain_lesson.jobs;
```

The checker encodes the result contract before inspecting the plan. Its plan function asks for JSON, and nodes recursively yields each node. A list comprehension isolates nodes running three times; the fixture checks that one emits two rows per invocation. It separately checks the rare/common result sizes. These are focused checks of this PostgreSQL fixture, not universal optimizer-plan assertions.

Finally it measures a real UPDATE inside BEGIN/ROLLBACK and verifies that Document 1's title is restored. Save explain_check.py:

```python file=explain_check.py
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

REPORT = """SELECT d.doc_id,
    (SELECT count(*) FROM explain_lesson.jobs j WHERE j.doc_id=d.doc_id) AS jobs
FROM explain_lesson.documents d WHERE d.doc_id<=3 ORDER BY d.doc_id"""

if __name__=='__main__':
    assert sql(REPORT).splitlines()==['1|2','2|2','3|2']
    report=plan(REPORT)
    repeated=[n for n in nodes(report) if n.get('Actual Loops',0)==3]
    print('repeated:',[(n['Node Type'],n['Actual Rows'],n['Actual Loops']) for n in repeated])
    assert any(n['Actual Rows']==2 for n in repeated)
    common=plan("SELECT title FROM explain_lesson.documents WHERE category='common'")
    print('common:',[(n['Node Type'],n['Actual Rows'],n.get('Rows Removed by Filter',0)) for n in nodes(common)])
    assert common['Actual Rows']==9990
    rare=plan("SELECT title FROM explain_lesson.documents WHERE category='rare'")
    assert rare['Actual Rows']==10
    assert sql("BEGIN; EXPLAIN (ANALYZE,FORMAT JSON) UPDATE explain_lesson.documents SET title='Probe' WHERE doc_id=1; ROLLBACK;")
    assert sql('SELECT title FROM explain_lesson.documents WHERE doc_id=1')=='Document 1'
    print('PASS: report, repeated loops, selectivity, rollback of measured update')
```

Run these commands against the disposable container described in [3.3.3](QA-3.3.3-partial-and-covering-indexes.md#topic-3-3-3):

```bash
docker exec -i sde-chapter33 \
  psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres < explain_setup.sql
python3.13 explain_check.py
```

Observed repeated nodes included Aggregate with rows 1, loops 3, and Index Only Scan with rows 2, loops 3. The common query used Seq Scan with 9,990 output rows and ten filter removals. The rare query returned ten rows; the measured update rolled back successfully. The script checks failures before interpreting output.

EXPLAIN ANALYZE executes writes. Rollback protects the transactional document change here, but is not a general undo mechanism for sequence allocation or external side effects invoked by a function. Use an appropriate isolated environment and understand the statement before instrumenting it. No production data or latency benchmark is involved in this experiment.

## 3.3.4.6 Try following the work rather than the final row count

**Exercise 1.** An aggregate emits one row after reading a million inputs. Is Actual Rows 1 evidence that the query was cheap?

**Solution.** No. Inspect the aggregate's input and its loops. The single output is a summary, not an account of the work needed to compute it. The document counts demonstrate the same distinction at smaller scale.

**Exercise 2.** A child reports three rows and 100 loops. Its parent reports one elapsed duration. Should you add the parent's duration to 100 copies of its child's duration to obtain request latency?

**Solution.** No. Roughly 300 child outputs may be useful work accounting, but parent timings include child work and loop values are averaged. Adding them double-counts time. Application request latency also includes work outside this server plan.

**Exercise 3.** A developer disables sequential scans and observes an index plan. Has that established a production improvement?

**Solution.** It demonstrates an alternative under changed settings, not a better default workload outcome. Compare correct answers, representative values, buffers, elapsed behavior, and write costs under relevant conditions. Keep experimental settings scoped and distinguish forced diagnostics from observed planner choice.

## 3.3.4.7 Closing thought

The last row of a report tells you what the query answered. Its plan tells you where to look for the work, and measured execution tells you whether that explanation matches this run.

## Sources

- PostgreSQL 18, [Using EXPLAIN](https://www.postgresql.org/docs/18/using-explain.html). Supports tree interpretation, repeated loops, filter removals, and instrumentation caveats.
- PostgreSQL 18, [EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html). Defines costs, ANALYZE execution, output formats, buffers, and timing options.
- PostgreSQL 18, [Statistics Used by the Planner](https://www.postgresql.org/docs/18/planner-stats.html) and [Sequence Manipulation Functions](https://www.postgresql.org/docs/18/functions-sequence.html). Support estimation qualifications and why rollback is not a general undo of allocated identifiers. Observations came from the executed local fixture.

Verified on: 2026-12-12

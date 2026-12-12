<a id="topic-3-3-5"></a>

# 3.3.5 N+1 queries: causes, detection, and fixes

The document screen loads a page of documents, then renders each document's processing jobs. Every individual job lookup is indexed and fast. Nevertheless the page gets slower as its page size grows, because rendering one more document sends one more query.

This is a request-level problem, not necessarily a bad plan for any single SQL statement. We will count the trips, preserve the exact response shape, and change the loading strategy without losing empty documents or tenant boundaries.

**Scope:** [3.3.5](README.md#topic-3-3-5): repeated related-data loading, detection, batched loading, joined loading, parent pagination, response assembly, and trade-offs. Prerequisites are [3.1.3 Joins](QA-3.1.3-join-types-self-joins-and-anti-joins.md#topic-3-1-3), [3.1.4 CTEs](QA-3.1.4-subqueries-and-ctes-including-recursive-ctes.md#topic-3-1-4), and [3.3.4 Plans](QA-3.3.4-explain-analyze.md#topic-3-3-4). The executable example uses CPython 3.13.11 and SQLite 3.45.1 through the standard library. ORM behavior is documented separately against SQLAlchemy 2.0 and Django 5.2, not framework-executed here.

## 3.3.5.1 Count database trips while the response is built

The fixture's acme documents are Guide, Draft, and Notes. Guide has jobs 101 and 102, Draft has none, and Notes has 103. Another tenant also has document 1 and a private job. The expected response contains three document objects with child-list sizes `[2,0,1]`; a correct optimization must preserve that shape.

The understandable first version selects the document page once, then selects jobs inside the loop. For N documents it issues 1+N queries: one parent query followed by N related queries. That pattern is called N+1. The query count can appear in explicit Python, a serializer, a template, or an object-relational mapper's relationship access.

An ORM maps rows to objects. Lazy relationship loading postpones a related query until the attribute is accessed. That is useful when the relation is unused, but traversing it for every object can create repeated trips. Caches or already-loaded relationships can change the exact number, so measure actual executions rather than inferring every attribute access must query.

If each sequential trip has an illustrative fixed overhead of 5 milliseconds, 101 trips contribute roughly 505 milliseconds before their own query and serialization work. That is a hypothetical latency model, not a measured SQLite result. An index can reduce database work per trip without removing the trip overhead.

## 3.3.5.2 Find the repetition in the whole request

A good job-lookup plan does not reveal how many times Python invokes it. Count statements around the entire endpoint or rendering path, examine normalized query shapes, and repeat with different parent-page sizes. Growing the page from ten to fifty while related SELECT executions grow by forty is stronger evidence than seeing one query in a slow log.

Our Database wrapper increments calls whenever its query method executes SQL. Setup is excluded. It counts these explicit application queries, not network packets, transactions, hidden ORM activity, or internal plan loops. [3.3.4](QA-3.3.4-explain-analyze.md#topic-3-3-4) measured repeated work inside one SQL execution; this lesson measures repeated SQL executions from Python.

```text
one page SELECT
       |
       +--> document 1 --> jobs SELECT
       +--> document 2 --> jobs SELECT
       +--> document 3 --> jobs SELECT
```

Parallelizing those child queries can overlap waiting but leaves the N calls and can increase connection pressure. A cache can mask repetition until it misses. First ask whether the response can load the same needed rows with a bounded number of statements.

## 3.3.5.3 Collect identities, then load their children together

The parent page already tells us exactly which document IDs need jobs. Build an ordered result map keyed by those IDs, initializing every jobs list to empty. This remembers Draft even though the child query will return nothing for it.

The map is constructed before any children are loaded. This partial fragment belongs to batched:

```python
# Partial batched fragment; page contains (doc_id,title) pairs.
result={doc_id:{'doc_id':doc_id,'title':title,'jobs':[]} for doc_id,title in page}
```

The outer dictionary remembers one object per parent ID. Each new inner dictionary has its own empty jobs list; sharing one list among parents would mix unrelated jobs. Unpacking doc_id,title gives each pair's two values names before constructing that object.

Next construct one child query with an IN list for the page IDs. The placeholders are generated from the number of IDs; the actual tenant and IDs remain bound values. Joining raw user strings into the SQL would be a different and unsafe operation. Our page is capped at one hundred parents, keeping the parameter list bounded for this fixture.

Trace the assembly. The map starts with keys 1, 2, and 3, each holding an empty list. The first child row names document 1 and appends job 101; the next appends 102 to the same list. The final child row names document 3 and appends 103. Key 2 remains present with no children. Iterating the map's values preserves the parent query's insertion order, and child ORDER BY preserves each list's order.

The child loop makes the association explicit:

```python
# Partial batched fragment; children contains the selected job rows.
for doc_id,job_id,state in children:
    result[doc_id]['jobs'].append((job_id,state))
```

The child row's doc_id chooses an already initialized parent, and append adds one ordered pair to that parent's list. It does not create a new parent for every job. The query has already restricted children to page identities, which is why that map lookup has a matching entry.

Both statements retain the tenant predicate. An IN list containing local document 1 does not imply acme; another tenant can have the same local identity. If identities cross tenants in a different API, key the assembly map by the complete identity rather than document ID alone.

For a nonempty bounded page this strategy uses two queries. For an empty page it skips the child SELECT and uses one. For a much larger requested set, explicit batching can require `1+ceil(N/B)` queries with batch capacity B; "select-in" does not mean unlimited parameters or a universal count of exactly two.

## 3.3.5.4 Join once while preserving the parent page

A joined query can return the page and children together, but it changes the grain of the result. Guide appears twice, once for each job. A left join retains Draft with NULL child fields. Reconstruct one parent object per identity, and append a child only when job_id is not NULL.

Do not apply the parent-page LIMIT to that expanded result. The first three joined rows in our fixture are Guide/job101, Guide/job102, and Draft/no-job. That represents two documents, not the requested three. A page CTE selects three parents first; the outer query then joins all their jobs. The runnable joined method implements that order explicitly.

A join is not automatically the best fix for every relationship. Joining several independent collections can multiply rows by their combinations, repeating payload and increasing transfer/assembly work. Separate batched queries can keep those collections apart. If the response needs only a count, an aggregate can avoid shipping every child; if it needs only existence, EXISTS can answer a smaller question.

Compare equivalent responses, rows transferred, statement count, memory, and database work. The objective is bounded appropriate work, not winning a contest for the smallest possible SQL count.

## 3.3.5.5 Build and execute all three paths

The complete program creates an in-memory fixture, implements naive, batched, and joined loading, and checks equal results. parents validates the page bound before querying. batched returns early on an empty page. joined initializes each parent once and distinguishes a NULL join placeholder from a real job ID.

The tuple `(tenant,*(...))` expands page IDs into the remaining bound parameters after the tenant. The only generated SQL text is a sequence of placeholder marks. The example's tenants are fixture inputs; the application must authorize them before calling these functions.

Save nplusone.py and run it with Python 3.13. The connection is explicitly closed using closing; no server or third-party package is needed.

```python file=nplusone.py
import sqlite3
from contextlib import closing


class Database:
    def __init__(self, connection):
        self.connection=connection
        self.calls=0

    def query(self, statement, parameters=()):
        self.calls+=1
        return self.connection.execute(statement,parameters).fetchall()


def fixture():
    connection=sqlite3.connect(':memory:')
    connection.executescript('''PRAGMA foreign_keys=ON;
    CREATE TABLE documents (tenant text,doc_id integer,title text NOT NULL,
        PRIMARY KEY(tenant,doc_id));
    CREATE TABLE jobs (tenant text,job_id integer,doc_id integer NOT NULL,
        state text NOT NULL,PRIMARY KEY(tenant,job_id),
        FOREIGN KEY(tenant,doc_id) REFERENCES documents(tenant,doc_id));
    CREATE INDEX jobs_document ON jobs(tenant,doc_id,job_id);
    INSERT INTO documents VALUES ('acme',1,'Guide'),('acme',2,'Draft'),
        ('acme',3,'Notes'),('other',1,'Private');
    INSERT INTO jobs VALUES ('acme',101,1,'ready'),('acme',102,1,'failed'),
        ('acme',103,3,'ready'),('other',201,1,'failed');''')
    return connection


def parents(db,tenant,limit):
    if not 1<=limit<=100:
        raise ValueError('page limit must be between 1 and 100')
    return db.query('SELECT doc_id,title FROM documents WHERE tenant=? ORDER BY doc_id LIMIT ?',
                    (tenant,limit))


def naive(db,tenant,limit):
    result=[]
    for doc_id,title in parents(db,tenant,limit):
        jobs=db.query('SELECT job_id,state FROM jobs WHERE tenant=? AND doc_id=? ORDER BY job_id',
                       (tenant,doc_id))
        result.append({'doc_id':doc_id,'title':title,'jobs':jobs})
    return result


def batched(db,tenant,limit):
    page=parents(db,tenant,limit)
    result={doc_id:{'doc_id':doc_id,'title':title,'jobs':[]} for doc_id,title in page}
    if not page:
        return []
    placeholders=','.join('?' for _ in page)
    children=db.query('SELECT doc_id,job_id,state FROM jobs WHERE tenant=? AND doc_id IN ('
                      +placeholders+') ORDER BY doc_id,job_id',
                      (tenant,*(doc_id for doc_id,_ in page)))
    for doc_id,job_id,state in children:
        result[doc_id]['jobs'].append((job_id,state))
    return list(result.values())


def joined(db,tenant,limit):
    if not 1<=limit<=100:
        raise ValueError('page limit must be between 1 and 100')
    rows=db.query('''WITH page AS (
        SELECT tenant,doc_id,title FROM documents WHERE tenant=? ORDER BY doc_id LIMIT ?)
        SELECT p.doc_id,p.title,j.job_id,j.state FROM page p
        LEFT JOIN jobs j ON j.tenant=p.tenant AND j.doc_id=p.doc_id
        ORDER BY p.doc_id,j.job_id''',(tenant,limit))
    result={}
    for doc_id,title,job_id,state in rows:
        if doc_id not in result:
            result[doc_id]={'doc_id':doc_id,'title':title,'jobs':[]}
        if job_id is not None:
            result[doc_id]['jobs'].append((job_id,state))
    return list(result.values())


if __name__=='__main__':
    with closing(fixture()) as connection:
        results=[]
        for method in (naive,batched,joined):
            db=Database(connection)
            result=method(db,'acme',3)
            print(method.__name__, 'queries:',db.calls)
            results.append(result)
        assert results[0]==results[1]==results[2]
        assert [len(row['jobs']) for row in results[0]]==[2,0,1]
        for method in (naive,batched,joined):
            db=Database(connection)
            assert method(db,'missing',3)==[] and db.calls==1
            assert len(method(Database(connection),'acme',1))==1
        bad=connection.execute('''SELECT d.doc_id FROM documents d LEFT JOIN jobs j
            ON j.tenant=d.tenant AND j.doc_id=d.doc_id WHERE d.tenant='acme'
            ORDER BY d.doc_id,j.job_id LIMIT 3''').fetchall()
        assert len({row[0] for row in bad})==2
        assert batched(Database(connection),"acme' OR 1=1 --",3)==[]
        print('PASS: equal results, empty child, tenant scope, empty page, parent limit, bound values')
```

```bash
python3.13 nplusone.py
```

Observed query counts were naive 4, batched 2, and joined 1 for three parents. Assertions passed for equal child lists, an empty child collection, an empty parent page, a one-parent page, tenant isolation in this fixture, the joined-limit counterexample, and a bound string containing SQL-like text. These are correctness/query-count checks, not a network latency or concurrent-load benchmark.

The fixture does not change while loading. In a live service, separate statements can observe changes between parent and child reads; simply wrapping them in a PostgreSQL Read Committed transaction does not force one shared snapshot for every statement. Choose consistency semantics deliberately. Joined and multi-query loading have different statement boundaries even when their quiescent results agree.

## 3.3.5.6 Translate the mechanism to an ORM deliberately

SQLAlchemy 2.0 documents selectinload for related collections, joinedload for joined eager loading, and raiseload to reject unwanted lazy access. Django 5.2 documents select_related for appropriate single-valued relationships and prefetch_related for separate related loading. These are framework-specific mechanisms; the executable lesson implements their underlying loading choices with plain SQL rather than claiming to test those APIs.

Prefetch only what the response actually accesses, with the relevant scope and ordering. A later filtered relationship query can be different from the prefetched collection and perform another SQL statement. Verify the endpoint's final serialization path, not just the view function before it returns objects.

A useful regression check increases parent count while checking both response equivalence and a query budget appropriate to the chosen batch size. Include parents with no children, multiple children, colliding tenant-local IDs, and a path where the serializer touches the relationship. A budget detached from the result shape can conceal an incorrect "optimization" that simply omits data.

## 3.3.5.7 Try changing the required response

**Exercise 1.** The page now returns only job_count. Should you keep constructing every job tuple to maintain the same query count?

**Solution.** No. Return an aggregate per selected parent, preserving zero counts with the appropriate left join or assembly. Count real child identities rather than the outer join's placeholder row. Query count is one part of the cost; unnecessary child payload remains unnecessary work.

**Exercise 2.** Increase Guide to one hundred jobs and keep LIMIT 3 on an expanded join. What happens to the parent page?

**Solution.** It can contain only Guide, represented by three job rows. Page the parents before expansion, then assemble all required children or define a separate child-page contract. A parent-page bound does not bound the number of child rows.

**Exercise 3.** A batched implementation omits the tenant condition because parent IDs came from an authorized query. Why is that insufficient here?

**Solution.** Local ID 1 also belongs to another tenant. The child query must carry the full scope, and the association key must be complete. The parent's authorization does not automatically constrain a separately executed SQL statement.

## 3.3.5.8 Closing thought

N+1 hides repeated database work inside otherwise ordinary object traversal. Load the data at the grain of the response, and test both its meaning and the number of trips needed to build it.

## Sources

- SQLAlchemy 2.0, [Relationship Loading Techniques](https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html). Supports lazy loading, select-in/joined strategies, and raiseload; these APIs were researched, not framework-executed.
- Django 5.2, [QuerySet API reference](https://docs.djangoproject.com/en/5.2/ref/models/querysets/). Supports select_related/prefetch_related distinctions and qualifications when related access changes.
- Python 3.13, [sqlite3](https://docs.python.org/3.13/library/sqlite3.html), and PostgreSQL 18, [LIMIT and OFFSET](https://www.postgresql.org/docs/18/queries-limit.html) and [Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html). Support bound statements, result-grain limits, and statement snapshot qualifications. Query counts came from the executed original Python fixture.

Verified on: 2026-12-12

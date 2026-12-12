<a id="topic-3-3-6"></a>

# 3.3.6 Keyset vs offset pagination

The newest-documents screen is quick on its first page. An operator navigates much farther back and discovers that returning the same ten rows now takes more database work. While they browse, another document arrives, and a row from the previous page appears again.

The screen currently remembers how many rows to skip. We will instead let it remember the ordered boundary it already passed, while keeping clear which consistency problems that boundary can and cannot solve.

**Scope:** [3.3.6](README.md#topic-3-3-6): offset work, total ordering, composite cursor boundaries, ties, matching indexes, mutation behavior, reverse traversal, and API trade-offs. Prerequisites are [3.3.2 Composite indexes](QA-3.3.2-composite-indexes-and-leftmost-prefix-behavior.md#topic-3-3-2), [3.3.4 Plans](QA-3.3.4-explain-analyze.md#topic-3-3-4), and [3.3.5 Parent pagination](QA-3.3.5-n-plus-one-queries-causes-detection-and-fixes.md#topic-3-3-5). Fixtures are hypothetical and executed with PostgreSQL 18.1 and CPython 3.13.11; tenant authorization and a public cursor codec are not implemented.

## 3.3.6.1 Count what OFFSET asks the server to discard

OFFSET 90,000 LIMIT 10 means produce eligible ordered rows, skip the first 90,000, then return ten. An index can supply the order without a sort, but it does not turn this request into a direct lookup of ordinal row 90,001. Skipped rows still require work inside the server.

Our fixture gives each tenant 100,000 documents. created_seq is an integer creation-order surrogate, and two neighboring document IDs share each sequence value. The order is `created_seq DESC,doc_id DESC`. The ID breaks ties, making the complete order unique within the tenant.

The first three rows are `(100000,50000)`, `(99999,50000)`, and `(99998,49999)`, displayed as document ID then creation sequence. Ordering only by created_seq would leave equal-time documents without a stable tie order. Stable ordering is required for both offset and keyset navigation.

```text
newest:  (50000,100000)
         (50000, 99999)
         (49999, 99998) <- last displayed boundary
         (49999, 99997) <- next page starts here
older:   (49998, 99996)
```

The diagram writes the comparison key in time/ID order. The display columns can be arranged differently without changing that key's meaning.

## 3.3.6.2 Store a boundary rather than an ordinal position

Keyset pagination, also called seek pagination, asks for entries beyond the last displayed ordering key. For our descending order, the next keys are lexicographically smaller than `(49999,99998)`.

PostgreSQL row comparison expresses the boundary as `(created_seq,doc_id)<(49999,99998)`. Compare creation first: a smaller creation sequence is older. When it ties, require a smaller document ID. This includes document 99997, which shares the boundary's creation sequence but was not yet displayed.

Using only `created_seq<49999` skips that valid tied row. Using `<=` on the complete pair repeats the boundary row itself. Carry every component needed to make the order total, and use a strict comparison in the correct direction.

For this all-descending, non-NULL pair, tuple comparison matches the desired next-page relation. Mixed ascending/descending directions need the corresponding explicit Boolean comparison or another equivalent correctly indexed representation; blindly copying one `<` across arbitrary order directions is wrong. NULL ordering also needs deliberate design because row comparisons involving NULL can yield unknown rather than true. The fixture requires both keys NOT NULL.

The matching index begins with tenant_id, then the two ordering columns descending. Tenant equality narrows the group and the boundary locates the older suffix. This allows a short range scan when the planner chooses it, without rereading every earlier page. Residual filters, row visibility, and returned payload still contribute work; keyset is not a promise of constant end-to-end latency.

## 3.3.6.3 Derive the cursor from the displayed result

For a page of size K, the next cursor contains the last displayed row's creation sequence and ID. To determine whether more rows exist, an endpoint can request K+1 matches, return the first K, and use the extra row only as evidence of another page. Its next boundary still belongs to the last returned row, not the undisplayed extra row.

If the boundary document is later deleted, its saved values can still describe a position; the endpoint need not find that row again merely to use the comparison. Changing a document's ordering key is more difficult: it can move across an already-used boundary and cause omission or repetition. Prefer a stable sort key when the workflow requires predictable browsing, or explicitly define how edits affect the feed.

Treat the cursor as untrusted client data. Validate its shape, types, version, and association with the chosen filters and ordering, then reauthorize the current tenant independently. An opaque or signed encoding is not a substitute for tenant authorization. The SQL program uses fixed cursor literals to test boundary mechanics; a real driver should bind parsed values.

Keyset navigation does not naturally jump to an arbitrary page number without a known boundary. A direct "page 700" feature might retain offset, use stored anchors, or adopt a different product contract. Counting all matches is also separate from obtaining a short next page; an exact total can remain expensive even when navigation is cheap.

## 3.3.6.4 Insert a row and distinguish drift from snapshot consistency

Suppose page one displayed IDs 100000, 99999, and 99998. Insert a newer document 100001 before asking for page two. OFFSET 3 now skips the new row and only two of the old page's rows, so page two begins with 99998 again. The ordinal position shifted.

The saved keyset boundary still excludes everything at or newer than `(49999,99998)`, so page two begins with 99997 as before. This prevents that particular new-prefix insertion from shifting the next boundary. The checker reproduces the insertion and compares both paths inside a rolled-back fixture transaction.

This is not a historical snapshot of the whole browsing session. Older insertions can appear on later pages, deletions can remove unseen rows, and sort-key changes can cross boundaries. Separate requests under PostgreSQL Read Committed need not see one common database snapshot. A consistent export needs an explicit snapshot/export design, perhaps a fixed result set or suitable transaction strategy. Do not hold a borrowed connection open through arbitrary user think time just to avoid deciding that contract.

Backward navigation also follows order rather than page numbers. To return toward newer rows, compare keys greater than the current page's first key, scan in the opposite ordering with a bound, then reverse those rows for the normal display order. This is a reasoning extension, not an executed backward-page API in this fixture. Test ties and boundaries in both directions before exposing it.

## 3.3.6.5 Execute the tied-boundary and deep-page cases

Save page_setup.sql and load it once into an empty scratch schema in the disposable PostgreSQL container from [3.3.3](QA-3.3.3-partial-and-covering-indexes.md#topic-3-3-3). The included title is deliberately short; this chapter has already shown why coverage does not always mean zero heap visits.

```sql file=page_setup.sql
CREATE SCHEMA page_lesson;
CREATE TABLE page_lesson.documents (
    tenant_id integer NOT NULL,
    doc_id integer NOT NULL,
    created_seq integer NOT NULL,
    title text NOT NULL,
    PRIMARY KEY (tenant_id,doc_id)
);
INSERT INTO page_lesson.documents
SELECT t,n,(n+1)/2,'Document '||n
FROM generate_series(1,2) t CROSS JOIN generate_series(1,100000) n;
CREATE INDEX documents_page ON page_lesson.documents
    (tenant_id,created_seq DESC,doc_id DESC) INCLUDE (title);
VACUUM (ANALYZE) page_lesson.documents;
```

The complete checker includes four query contracts. FIRST establishes the initial order. SECOND uses its actual final boundary. OFFSET and SEEK name the same deep page: after 90,000 rows, the previous boundary is `(5001,10001)`, so the next row is document 10000.

The checker compares deep-page results before reading their plans. It prints each node's actual output count, catching the work hidden below Limit. It then proves that dropping the tie-breaker skips document 99997, introduces a new-prefix row to demonstrate ordinal drift, and checks an empty terminal page. All mutations roll back.

```python file=page_check.py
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

FIRST = """SELECT doc_id,created_seq FROM page_lesson.documents WHERE tenant_id=1
ORDER BY created_seq DESC,doc_id DESC LIMIT 3"""
SECOND = """SELECT doc_id,created_seq FROM page_lesson.documents WHERE tenant_id=1
AND (created_seq,doc_id)<(49999,99998)
ORDER BY created_seq DESC,doc_id DESC LIMIT 3"""
OFFSET = """SELECT doc_id,created_seq FROM page_lesson.documents WHERE tenant_id=1
ORDER BY created_seq DESC,doc_id DESC LIMIT 10 OFFSET 90000"""
SEEK = """SELECT doc_id,created_seq FROM page_lesson.documents WHERE tenant_id=1
AND (created_seq,doc_id)<(5001,10001)
ORDER BY created_seq DESC,doc_id DESC LIMIT 10"""

if __name__=='__main__':
    assert sql(FIRST).splitlines()==['100000|50000','99999|50000','99998|49999']
    assert sql(SECOND).splitlines()==['99997|49999','99996|49998','99995|49998']
    assert sql(OFFSET)==sql(SEEK)
    for label,query in (('offset',OFFSET),('seek',SEEK)):
        p=plan(query)
        print(label,[(n['Node Type'],n['Actual Rows']) for n in nodes(p)])
    bad=sql("SELECT doc_id FROM page_lesson.documents WHERE tenant_id=1 AND created_seq<49999 ORDER BY created_seq DESC,doc_id DESC LIMIT 1")
    assert bad=='99996'
    changed=sql("BEGIN; INSERT INTO page_lesson.documents VALUES (1,100001,50001,'New'); "
                "SELECT doc_id FROM page_lesson.documents WHERE tenant_id=1 ORDER BY created_seq DESC,doc_id DESC LIMIT 3 OFFSET 3; "
                +SECOND+"; ROLLBACK;")
    assert changed.splitlines()==['99998','99997','99996','99997|49999','99996|49998','99995|49998']
    empty=sql("SELECT doc_id FROM page_lesson.documents WHERE tenant_id=1 AND (created_seq,doc_id)<(1,1) ORDER BY created_seq DESC,doc_id DESC LIMIT 3")
    assert empty==''
    print('PASS: ties, boundary, deep-page equality, inserted-prefix drift, final page')
```

```bash
docker exec -i sde-chapter33 \
  psql -X -q -v ON_ERROR_STOP=1 -U postgres -d postgres < page_setup.sql
python3.13 page_check.py
```

The observed offset plan was Limit 10 over Index Only Scan 90,010. The seek plan was Limit 10 over Index Only Scan 10. Both returned identical rows. These are emitted rows at the scan nodes, not measured physical reads or a latency ratio. The controlled plans illustrate skipped-prefix work; optimizer choices can differ with another dataset, projection, or server configuration.

Boundary, tie, insertion-drift, and final-page checks all passed. The test changes a row between reads in a controlled sequence; it is not a concurrent-load test. Paginate parent documents before joining child collections, as 3.3.5 demonstrated, or the boundary can accidentally describe expanded join rows rather than the intended parent page.

## 3.3.6.6 Try changing what the cursor promises

**Exercise 1.** The last displayed row is time 50, ID 8, and the next row is time 50, ID 7. What does a time-only strict boundary do?

**Solution.** It skips ID 7 because time 50 is not less than 50. The complete descending pair boundary admits it because `(50,7)<(50,8)`. Total order and complete cursor state work together.

**Exercise 2.** Fetch eleven rows for a ten-row page. Which row supplies the next cursor, and why?

**Solution.** The tenth displayed row. Using the eleventh row as a strict next boundary discards it before the user ever sees it. The extra row only answers whether another page exists.

**Exercise 3.** A document's creation-order field can be edited to a newer value after it appeared on a later page. Does keyset pagination alone guarantee a once-only traversal?

**Solution.** No. Movement across boundaries changes the ordered set between requests. Choose stable keys or an explicit snapshot/result-set contract if once-only export semantics matter. Keyset avoids certain ordinal shifts, not every form of concurrent mutation.

## 3.3.6.7 Closing thought

Offset remembers how many results preceded a position; keyset remembers the position's ordering values. Choose the memory that matches the navigation contract, then make ties, filters, and mutation behavior explicit.

## Sources

- PostgreSQL 18, [LIMIT and OFFSET](https://www.postgresql.org/docs/18/queries-limit.html). Supports unique ordering requirements and work needed for skipped rows.
- PostgreSQL 18, [Row and Array Comparisons](https://www.postgresql.org/docs/18/functions-comparisons.html) and [Indexes and ORDER BY](https://www.postgresql.org/docs/18/indexes-ordering.html). Support lexicographic row comparisons, NULL qualifications, and indexed order traversal.
- PostgreSQL 18, [Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html). Supports statement-snapshot qualifications; keyset traversal is not itself a multi-request snapshot. All numerical node counts came from the executed local fixture.

Verified on: 2026-12-12

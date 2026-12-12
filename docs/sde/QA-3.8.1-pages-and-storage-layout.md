<a id="topic-3-8-1"></a>
# 3.8.1 Pages and storage layout

The document service stores two records: a small heading and a long extracted body. A colleague estimates storage by adding their text lengths and concludes that fetching a heading must read the whole body too. Then an UPDATE changes a row's physical address without changing its document ID. Our logical model is missing the machinery underneath it.

This hypothetical investigation follows a document from a table row into a heap page and, when its body grows, into separate storage. The goal is to explain the costs and observations behind SQL, not to memorize offsets or edit database files.

## 3.8.1.1 A table is not a packed list of Python objects

PostgreSQL's ordinary table storage is a heap: a collection of pages without a maintained key order. “Heap” here does not mean the priority-queue data structure. A page is a fixed-size unit holding storage metadata and row versions. This server uses 8,192-byte pages, checked with `SHOW block_size`; other compiled configurations can differ.

An index is a separate structure that helps locate candidates in those table pages. A relation is PostgreSQL's broader term for stored objects such as tables and indexes. The table's main storage, its indexes, and any overflow storage contribute separately to its footprint.

Within an ordinary heap page, a header records management information. An array of line pointers identifies stored items. Free space lies between that array and the tuple data, the stored row versions. A line pointer lets tuple bytes move within the page without changing their item number.

```text
page start
+--------------------------------------------------+
| header | line pointers -> ->                     |
|                  free space                      |
|                         <- tuple bytes <-        |
+--------------------------------------------------+
page end
```

The arrows show the two allocation regions growing toward each other. This is a schematic, not a byte-for-byte drawing. The page header's lower and upper offsets delimit currently unallocated space; free or reusable capacity can also exist elsewhere after tuple cleanup. Index pages can have access-method-specific special space, unlike ordinary heap pages.

## 3.8.1.2 Trace an address without mistaking it for identity

A heap tuple's physical address, exposed through `ctid`, is a pair `(block number,item number)`. In the measured fixture, document 1 begins at `(0,1)`: page zero, first line-pointer item. Document ID 1 is the stable logical key; ctid describes where this row version currently lives.

The script observes that locator with this query after setting its scratch schema as the search path:

```sql
SELECT ctid::text FROM documents WHERE id=1;
```

`::text` formats the physical pair for comparison in Python. The `before` variable remembers this first answer. After the UPDATE, `after` remembers the same query's new answer, letting us compare versions while keeping the logical predicate `id=1` fixed.

The fixture changes the heading, and ctid becomes `(0,3)`. The document still has ID 1, and the table still has two logical rows. PostgreSQL made a new tuple version for the update instead of promising to overwrite the original representation in place. [3.8.4](QA-3.8.4-mvcc-snapshots.md#topic-3-8-4) will explain which transactions can see each version.

Do not store ctid as a durable application reference. Updates and table rewrites can change it, and a released location can later be reused. A primary key expresses identity across such changes. A physical locator can help a carefully bounded diagnostic or maintenance statement, but its scope and lifetime must be explicit.

Tuple storage also includes metadata such as transaction identifiers, null information where needed, and alignment padding. Consequently, application-value byte lengths do not add directly to relation size. Two rows with similar text lengths can have different physical footprints, and a table's free space remains allocated even when it holds no current application value.

## 3.8.1.3 Follow a large value out of the heap page

The second document has a 128,000-byte text body, larger than a heap page. PostgreSQL's TOAST mechanism handles sufficiently large variable-length values through compression and/or out-of-line storage. TOAST stands for The Oversized-Attribute Storage Technique.

For the experiment, `SET STORAGE EXTERNAL` permits out-of-line storage while disabling compression for that column. This makes the overflow mechanism visible rather than allowing highly repetitive text to collapse into a tiny compressed value. The generated body concatenates many MD5 text strings; it is test data, not a security use of MD5.

The live heap tuple for the large document is only 58 bytes in this run. Its body is represented by a small external pointer. The associated TOAST table contains 65 chunks, and its own index supports finding them. Reading `octet_length(body)` confirms the application-visible text is still 128,000 bytes.

```text
document heap tuple -> external-value pointer
                                  |
                         TOAST chunk rows
                                  |
                      reconstructed text value
```

This indirection explains how a heading-only query can avoid reconstructing a body it never needs. It does not imply every SELECT avoids overflow access: requesting the body, applying a function that needs its contents, or serializing the whole row can require fetching and processing it. Keep frequently requested metadata separate in the query shape even when it shares a table with large content.

The exact tuple length and chunk count depend on types, encoding, storage settings, and server implementation. They are observations from this fixture, not design constants to use for every deployment. TOAST is also not unlimited storage or an object-store substitute for arbitrarily large uploaded artifacts.

## 3.8.1.4 Ask which bytes a size function includes

`pg_relation_size` reports a relation fork's size, defaulting to the main fork. A fork is one storage component associated with a relation. The free-space map helps find reusable space, and the visibility map records page-level visibility information used by maintenance and some scans. These are different from the actual row payload.

`pg_total_relation_size` includes the table's associated storage and indexes, including TOAST. The fixture reports 8,192 heap bytes and 204,800 total bytes. The heap alone would therefore badly understate this document set's storage. Neither number is the size of the entire PostgreSQL installation or its backups.

Database files are also not interchangeable with live logical tables. PostgreSQL maintains relation files, metadata, transaction state, and write-ahead log together. Copying one relation file out of a running server is not a valid general backup procedure. Use supported backup and recovery methods; this lesson inspects copies of pages through a supported diagnostic extension.

A shared-buffer hit means a requested block was found in PostgreSQL's cache. A read into that cache may still be served by the operating system rather than a physical storage device. Page count, buffer accesses, application rows, and disk I/O are related quantities, not synonyms. [3.3.4](QA-3.3.4-explain-analyze.md#topic-3-3-4) established those plan-reading distinctions.

## 3.8.1.5 Inspect the page through a disposable lab

Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. The `pageinspect` extension exposes low-level page observations and requires superuser access. Use only an isolated disposable server; the script replaces its `storage_pages` schema and installs that extension if absent. It does not change PostgreSQL files directly.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install 'psycopg[binary]==3.3.10'
mkdir -m 777 internals-socket
docker run --rm -d --network none --name internals-postgres \
  --label textbook.lesson=3.8 \
  --tmpfs /var/lib/postgresql \
  -v "$PWD/internals-socket:/var/run/postgresql" \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18
export LESSON_DSN="host=$PWD/internals-socket user=postgres dbname=postgres"
```

Wait for PostgreSQL's readiness message in its logs. No container network is enabled. Trust authentication and a writable socket directory are local teaching conveniences, and database storage is temporary. The image tag can resolve to a newer patch, so record the printed version. Stop it afterward with `docker stop internals-postgres`.

Save this helper as `internals_lab.py`. `connect` uses autocommit for individual observations; later experiments explicitly group transactions when needed. `scalar` retrieves one result value. The plan and lock-wait helpers support subsequent units: `plan` actually executes the supplied query through EXPLAIN ANALYZE, `nodes` walks its plan tree, and `wait_blocked` waits for a specific observed lock dependency rather than guessing a sleep duration.

```python file=internals_lab.py
import os
import time
import psycopg

def connect():
    return psycopg.connect(
        os.environ['LESSON_DSN'],autocommit=True,connect_timeout=3,
        options='-c statement_timeout=8000 -c lock_timeout=4000',
    )

def scalar(db, statement, parameters=()):
    return db.execute(statement,parameters).fetchone()[0]

def plan(db, query, parameters=()):
    return scalar(db,'EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) '+query,
                  parameters)[0]['Plan']

def nodes(root):
    yield root
    for child in root.get('Plans',[]):
        yield from nodes(child)

def wait_blocked(observer, waiter, blocker):
    deadline=time.monotonic()+3
    while time.monotonic()<deadline:
        if blocker in scalar(observer,'SELECT pg_blocking_pids(%s)',(waiter,)):
            return
        time.sleep(0.005)
    raise AssertionError('expected lock dependency was not observed')
```

Save the complete experiment as `pages_check.py` beside the helper and run `.venv/bin/python pages_check.py`. First read the storage setup, then the page and TOAST observations, and finally the update. `get_raw_page` returns a copy of one page; `page_header` and `heap_page_items` interpret its fields. `lp_flags=1` selects ordinary stored tuple items in this fixture.

```python file=pages_check.py
from internals_lab import connect, scalar
from psycopg import sql
import hashlib

with connect() as db:
    print('server',scalar(db,'SHOW server_version'),'block_size',scalar(db,'SHOW block_size'))
    db.execute('CREATE EXTENSION IF NOT EXISTS pageinspect')
    db.execute('DROP SCHEMA IF EXISTS storage_pages CASCADE')
    db.execute('CREATE SCHEMA storage_pages')
    db.execute('SET search_path TO storage_pages,public')
    db.execute('''CREATE TABLE documents(id integer PRIMARY KEY,title text NOT NULL,body text NOT NULL)
        WITH(fillfactor=70,autovacuum_enabled=false)''')
    db.execute('ALTER TABLE documents ALTER COLUMN body SET STORAGE EXTERNAL')
    db.execute("INSERT INTO documents VALUES(1,'Guide','short')")
    db.execute("""INSERT INTO documents
        SELECT 2,'Large guide',string_agg(md5(n::text),'') FROM generate_series(1,4000) g(n)""")
    before = scalar(db,'SELECT ctid::text FROM documents WHERE id=1')
    header = db.execute("SELECT lower,upper,special,pagesize FROM page_header(get_raw_page('storage_pages.documents',0))").fetchone()
    assert 24 <= header[0] < header[1] <= header[2] == header[3]
    slots = db.execute("SELECT lp,lp_len FROM heap_page_items(get_raw_page('storage_pages.documents',0)) WHERE lp_flags=1 ORDER BY lp").fetchall()
    assert len(slots) == 2 and max(length for _,length in slots)<1000
    assert scalar(db,'SELECT octet_length(body) FROM documents WHERE id=2') == 128000
    expected=''.join(hashlib.md5(str(n).encode()).hexdigest() for n in range(1,4001))
    assert scalar(db,'SELECT body FROM documents WHERE id=2') == expected
    toast = scalar(db,"SELECT reltoastrelid::regclass::text FROM pg_class WHERE oid='documents'::regclass")
    chunks = scalar(db,sql.SQL('SELECT count(*) FROM {}').format(sql.Identifier(*toast.split('.'))))
    assert chunks > 1
    heap_bytes = scalar(db,"SELECT pg_relation_size('documents')")
    total_bytes = scalar(db,"SELECT pg_total_relation_size('documents')")
    assert total_bytes > heap_bytes
    db.execute("UPDATE documents SET title='Revised' WHERE id=1")
    after = scalar(db,'SELECT ctid::text FROM documents WHERE id=1')
    assert before != after and scalar(db,'SELECT count(*) FROM documents') == 2
    print('header',header,'heap slots',slots,'TOAST chunks',chunks)
    print('sizes heap/total',heap_bytes,total_bytes,'ctid before/after',before,after)
    db.execute('DROP SCHEMA storage_pages CASCADE')
```

The executed run found header offsets `(32,8088,8192,8192)`, heap items of 40 and 58 bytes, 65 TOAST chunks, the sizes reported above, and the ctid transition `(0,1)` to `(0,3)`. Header assertions check relationships rather than treating those exact offsets as a universal guarantee. The row count remained two and the long body remained readable.

Autovacuum is disabled only for this short-lived fixture to reduce background changes during inspection; cleanup drops the schema. No production I/O cost, corruption handling, snapshot visibility rule, or persistence through machine failure is established by this inspection.

## 3.8.1.6 Try choosing a durable reference

A worker stores `(0,1)` in a queue so it can fetch document 1 later. Why is that unsafe even if no document is deleted today?

An UPDATE can move the current tuple version away from that locator. Later cleanup can also release and reuse storage. Queue the logical document identity and relevant version or scope instead; ask the database to resolve its current physical representation when the worker runs.

For a practical variation, query only `id,title` and then query `id,title,body` while inspecting plans and transferred result sizes. Predict which path may need overflow contents, and keep buffer observations separate from network payload. A tiny heap tuple does not make returning 128,000 bytes free.

A row is an application-level identity carried by changing physical representations. Pages, pointers, and overflow storage explain why the database can preserve that identity while its space usage and access costs evolve.

## Sources

- [PostgreSQL 18: Database Page Layout](https://www.postgresql.org/docs/18/storage-page-layout.html) — headers, line pointers, tuple regions, and physical addresses.
- [PostgreSQL 18: TOAST](https://www.postgresql.org/docs/18/storage-toast.html) — out-of-line values, chunks, compression, and storage choices.
- [PostgreSQL 18: Database File Layout](https://www.postgresql.org/docs/18/storage-file-layout.html) — relation files and forks.
- [PostgreSQL 18: pageinspect](https://www.postgresql.org/docs/18/pageinspect.html) — privileged inspection functions and page fields.
- [PostgreSQL 18: Database Object Size Functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-DBSIZE) — relation and total-size boundaries.

Verified on: 2026-12-12

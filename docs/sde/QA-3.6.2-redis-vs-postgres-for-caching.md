<a id="topic-3-6-2"></a>
# 3.6.2 Redis vs Postgres for caching

The document dashboard is slow. One proposal puts every response in Redis. Another adds a PostgreSQL table holding precomputed headings. A third says PostgreSQL already keeps data in memory, so a cache cannot help. Each proposal skips the question that decides whether it works: which work is repeated, and which component is doing it?

We will keep the document service from [3.6.1](QA-3.6.1-redis-types-ttl-caching-locks-and-pubsub.md#topic-3-6-1), but now its source records live in PostgreSQL. We want to avoid repeated computation without returning the wrong document version or making a cache outage overwhelm the source.

## 3.6.2.1 Identify what a hit actually saves

PostgreSQL's shared buffers hold database pages, blocks containing stored rows and indexes; the operating system can cache file data too. A repeated indexed query may therefore avoid physical storage reads. It still needs a connection, query execution, visibility checks, and result transfer. Warm pages are not a general application-result cache.

A precomputed table stores a derived answer, such as a dashboard projection assembled from several source records. Reading it can avoid repeating joins, aggregation, or transformations. A projection is a representation optimized for a particular read. It still uses PostgreSQL's connections, CPU, memory, storage, and concurrency machinery.

A Redis result cache can additionally move hits away from the PostgreSQL server. A cached serialized heading may save both query computation and source connection usage. That benefit adds another service, network exchange, client pool, serialization format, memory budget, invalidation mechanism, and failure path.

| Choice | Work a successful hit can avoid | Work or risk it adds |
|---|---|---|
| Indexed source query with warm pages | Repeated storage reads | Query execution remains |
| PostgreSQL projection table | Repeated derivation | Maintenance writes and source-server load |
| Materialized view | Re-executing its defining query per read | Explicit refresh work and stale intervals |
| Redis result cache | Source query and source connection on hits | Separate-service consistency and recovery |

Do not treat this as a universal speed ranking. If the source query is already cheap and the hit rate low, Redis may add work. If an expensive repeated aggregation dominates, a projection can help even on the same database. If source connection pressure is the bottleneck, offloading hits may matter more than saving a few query operations.

For capacity reasoning, suppose requests arrive at rate Q and the cache hit fraction is h. Under the simplifying assumptions of one source fetch per miss, no coalescing, and no background refresh, source reads are approximately `Q * (1-h)`. If a healthy cache with a hypothetical 90% hit fraction disappears, demand rises from `0.1 * Q` to `Q`: ten times the healthy source-read load. This is arithmetic under stated assumptions, not a measured result for these services.

## 3.6.2.2 A committed edit can still be followed by an old cache fill

Our source row starts at version 1. A reader misses Redis and fetches `Guide,1`, then pauses. A writer updates the source to `Revised,2`, commits, and deletes the Redis key. The reader resumes and puts its old answer into Redis.

```text
reader                     writer
  | load version 1           |
  |                          | commit version 2
  |                          | delete cache key
  | fill cache with v1       |
  |                          |
next reader gets v1, although source has v2
```

The ordering defeats a common claim: “Delete after commit and the cache is consistent.” Delete-after-commit avoids exposing an uncommitted new source value, but it does not prevent a late old reader from recreating stale state. The reference reproduces this interleaving deliberately, without threads or timing assumptions: each statement runs in the order drawn.

A TTL limits this particular fill's lifetime, but starts when the late fill occurs, not when version 2 committed. A stampede lease can reduce duplicated fills without making every edit coordinate with those readers. Notifications can be missed. A second deletion after a guessed delay still depends on an unproven bound on how long old readers can pause.

Choose a freshness policy explicitly. If a heading may be briefly stale, define a source-read/fill deadline and expiry policy that matches that tolerance, and keep authorization outside the stale representation. For reads requiring current committed state, query the authoritative database or use a protocol that verifies the current version. A key containing the source version prevents different versions from overwriting each other, but readers still need a trustworthy way to discover which version is current.

Reliable asynchronous propagation is another option when its lag is acceptable. An outbox is a table of change events written in the same source transaction as the edit. A separate worker delivers those events and records progress. It avoids losing the intent to notify between a database commit and a process crash, but delivery may repeat and arrive late, so consumers need idempotence and ordering rules. It does not create a transaction spanning PostgreSQL and Redis automatically.

## 3.6.2.3 Keep a small derived answer in the source transaction

Suppose the expensive heading representation is small enough to maintain synchronously. A PostgreSQL projection table can be updated in the same transaction as the source row. The fixture stores document ID, a JSON payload, and an expiry timestamp.

The core write first edits the source and returns the exact new values:

```python
row = db.execute("""UPDATE documents SET title=%s,version=version+1
    WHERE id=7 RETURNING title,version""", (title,)).fetchone()
```

Here `row` remembers the new title and incremented version, not an independently read snapshot. PostgreSQL's UPDATE locks that source row until transaction completion, so competing updates to it serialize. The next statement inserts or replaces the corresponding projection before releasing that transaction's lock. Every writer of this representation must use this protocol; an ad hoc source UPDATE can still leave the projection stale.

`INSERT ... ON CONFLICT(id) DO UPDATE` handles the first creation and later replacements. `EXCLUDED.payload` means the payload proposed by the conflicting insert. `jsonb_build_object` constructs the JSON representation inside PostgreSQL. The explicit parameter casts tell PostgreSQL the argument types for that variadic function; the parameter values are bound, not interpolated into SQL.

When both writes share one transaction, a failure rolls both back. Our test first reaches source/projection version 3, then attempts another edit inside an outer transaction and raises `Cancelled`. After rollback both remain at version 3. The nested transaction context is a savepoint inside that outer transaction; completing it does not commit the outer transaction. This uses the transaction reasoning developed in the preceding chapter.

This proves a property of this writer path, not automatic consistency for arbitrary derived data. A projection depending on several independently changing rows needs a protocol covering those dependencies. Separate source and projection queries can also observe different snapshots under Read Committed. Use one joined statement or the isolation level appropriate to the promised read behavior.

## 3.6.2.4 Expiry is a predicate until you build cleanup

A PostgreSQL timestamp does not make its row disappear automatically. The cache reader needs a condition such as:

```sql
SELECT payload FROM projections
WHERE id=7 AND expires_at>statement_timestamp();
```

`statement_timestamp()` is the start time of the current SQL statement. This avoids confusing a freshness comparison with `now()`, which stays at the transaction's start time in PostgreSQL. The fixture moves the deadline into the past, observes no eligible result, and then counts one still-stored row.

A separate cleanup job can delete expired rows in bounded batches. Frequently overwritten or deleted cache rows create old row versions that vacuum must reclaim, and logged writes add write-ahead-log and replication traffic. PostgreSQL is not a free memory cache merely because you call a table a cache.

An unlogged table can reduce write-ahead-log work, but its data is not crash-safe and is not replicated to standby servers. That can be appropriate for reconstructible data only after accounting for recovery and workload placement. It is not a shortcut for durable business state. The fixture uses ordinary logged tables and temporary database storage, so it does not test physical durability or an unlogged recovery event.

A materialized view is a different option. PostgreSQL stores the result of a remembered query and recomputes it on REFRESH. The test creates a heading view at version 3, edits the source to version 4, and still reads version 3 from the view. Refresh makes version 4 visible there.

`REFRESH MATERIALIZED VIEW CONCURRENTLY` permits concurrent reads of the view, but requires an already populated view and a suitable full unique index using columns rather than expressions. It is not incremental automatic maintenance, and only one refresh can run on that view at a time. Schedule and resource the refresh according to the allowed age of the answer.

## 3.6.2.5 Let a cache failure degrade the service deliberately

For a reconstructible heading, a Redis read timeout may be treated as a miss, provided the request has enough remaining time and the source has capacity. Use bounded cache timeouts, bounded source concurrency, and a total request deadline. A timeout does not justify unlimited retries across both services.

When many keys expire together, vary their deadlines within a documented range and consider coalescing concurrent fills. If old data is permitted, a soft deadline can trigger refresh while an outer hard deadline limits how long it may still be served. That policy must be part of the product's freshness promise. Do not apply it to revoked permissions merely because it works for cosmetic headings.

Measure hit and miss latency separately, including a high percentile such as p99, the latency at or below which 99% of sampled requests fall. Record payload sizes, serialization cost, hit fraction, source CPU and connection waits, memory pressure, evictions, refresh volume, and source load during cache loss. A high hit fraction alone can hide catastrophic misses or a hot key overwhelming one server.

Choose PostgreSQL alone when the query and source capacity already meet the target, or a same-transaction projection solves the expensive work with manageable maintenance. Add Redis when measured reuse and offloading justify its operational costs and the freshness model is clear. Keep each decision tied to the document service's actual workload rather than a general claim that one product is faster.

## 3.6.2.6 Reproduce the consistency differences

Executed with CPython 3.13.11, PostgreSQL 18.1, Psycopg 3.3.10, Redis 7.4.7, and redis-py 5.3.1. Reuse `redis_lab.py` and the Redis fixture from 3.6.1. Add a separate disposable PostgreSQL container and install the driver:

```bash
.venv/bin/python -m pip install 'psycopg[binary]==3.3.10'
mkdir -m 777 pg-socket
docker run --rm -d --network none --name cache-postgres \
  --tmpfs /var/lib/postgresql \
  -v "$PWD/pg-socket:/var/run/postgresql" \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18
export LESSON_DSN="host=$PWD/pg-socket user=postgres dbname=postgres"
```

Wait for PostgreSQL to become ready. The socket and trust authentication are isolated lab conveniences; never use this setup or fixture on a shared database. The script replaces only its `cache_compare` schema and known Redis key. Stop the container with `docker stop cache-postgres` when finished. Its database storage is temporary.

Save this small helper as `pg_lab.py`. As in the migration lessons, autocommit keeps individual observations out of accidental long transactions, while explicit `transaction()` contexts define atomic work.

```python file=pg_lab.py
import os
import psycopg

def connect():
    return psycopg.connect(
        os.environ['LESSON_DSN'], autocommit=True,
        connect_timeout=3,
        options='-c statement_timeout=6000 -c lock_timeout=4000',
    )

def scalar(connection, statement, parameters=()):
    return connection.execute(statement, parameters).fetchone()[0]
```

Save the following as `cache_compare.py`, beside both helpers, and run `.venv/bin/python cache_compare.py`. The first part reproduces stale resurrection, the second maintains a projection transactionally, and the last distinguishes logical expiration from materialized-view refresh.

```python file=cache_compare.py
import json
from pg_lab import connect
from redis_lab import connect as redis_connect

KEY = 'lesson:3.6.2:doc:1:10:7'
class Cancelled(Exception):
    pass

with connect() as db, redis_connect() as cache:
    print('PostgreSQL', db.execute('SHOW server_version').fetchone()[0])
    db.execute('DROP SCHEMA IF EXISTS cache_compare CASCADE')
    db.execute('CREATE SCHEMA cache_compare')
    db.execute('SET search_path TO cache_compare')
    db.execute('''CREATE TABLE documents(
        id integer PRIMARY KEY, title text NOT NULL,
        version integer NOT NULL CHECK(version>0))''')
    db.execute("INSERT INTO documents VALUES(7,'Guide',1)")
    db.execute('''CREATE TABLE projections(
        id integer PRIMARY KEY REFERENCES documents,
        payload jsonb NOT NULL, expires_at timestamptz NOT NULL)''')
    cache.delete(KEY)
    old = db.execute('SELECT title,version FROM documents WHERE id=7').fetchone()
    # Reader has loaded old data but has not yet filled Redis.
    db.execute("UPDATE documents SET title='Revised',version=2 WHERE id=7")
    cache.delete(KEY)  # Writer invalidates after committing.
    cache.set(KEY,json.dumps({'title':old[0],'version':old[1]}),ex=30)
    assert json.loads(cache.get(KEY))['version'] == 1
    assert db.execute('SELECT version FROM documents WHERE id=7').fetchone()[0] == 2
    print('late cache fill resurrected version 1 after version 2 committed')
    def update_title(title):
        with db.transaction():
            row = db.execute('''UPDATE documents SET title=%s,version=version+1
                WHERE id=7 RETURNING title,version''',(title,)).fetchone()
            db.execute('''INSERT INTO projections(id,payload,expires_at)
                VALUES(7,jsonb_build_object('title',%s::text,'version',%s::integer),
                       statement_timestamp()+interval '30 seconds')
                ON CONFLICT(id) DO UPDATE SET payload=EXCLUDED.payload,
                    expires_at=EXCLUDED.expires_at''',row)
    update_title('Current')
    current = db.execute('''SELECT d.version,p.payload->>'version'
        FROM documents d JOIN projections p USING(id)''').fetchone()
    assert current == (3,'3')
    try:
        with db.transaction():
            update_title('Cancelled edit')
            raise Cancelled
    except Cancelled:
        pass
    assert db.execute('SELECT title,version FROM documents').fetchone() == ('Current',3)
    assert db.execute("SELECT payload->>'title' FROM projections").fetchone()[0] == 'Current'
    db.execute("UPDATE projections SET expires_at=statement_timestamp()-interval '1 second'")
    assert db.execute('''SELECT payload FROM projections
        WHERE id=7 AND expires_at>statement_timestamp()''').fetchone() is None
    assert db.execute('SELECT count(*) FROM projections').fetchone()[0] == 1
    db.execute('CREATE MATERIALIZED VIEW headings AS SELECT id,title,version FROM documents')
    db.execute('CREATE UNIQUE INDEX headings_id ON headings(id)')
    db.execute("UPDATE documents SET title='Latest',version=4 WHERE id=7")
    assert db.execute('SELECT version FROM headings').fetchone()[0] == 3
    db.execute('REFRESH MATERIALIZED VIEW CONCURRENTLY headings')
    assert db.execute('SELECT version FROM headings').fetchone()[0] == 4
    cache.delete(KEY)
    print('same-transaction projection rolled back with source; expiry logical; materialized view stale until refresh')
```

The executed assertions observed version 1 resurrected in Redis after version 2 committed, a source/projection rollback retaining version 3, an expired but physically present projection row, and a materialized view moving from version 3 to version 4 only after refresh. No throughput or cross-product latency comparison was performed. The findings concern consistency mechanisms, not benchmark winners.

## 3.6.2.7 Try defining a fair comparison

A benchmark compares a Redis GET of a cached serialized response with a PostgreSQL query that joins five tables and builds the response. What conclusion is justified?

It compares those two complete read paths, including saved computation. It does not isolate the cost of a Redis lookup versus a PostgreSQL key lookup. Add an indexed PostgreSQL projection holding the same payload, use the same network placement and connection reuse, then test realistic hit/miss distributions and concurrent writes. Also verify that each path satisfies the same freshness and authorization requirements.

For a design variation, allow headings to be at most briefly stale but require a permission revocation to take effect on the next protected read. Explain why a single cached combined response is dangerous. One solution separates the allowed stale heading from an authoritative authorization decision; another uses a deliberately designed revocation/version protocol. In either case, the cache cannot silently weaken the stronger requirement.

The useful comparison is the work each design removes and the obligations it introduces. A cache earns its place when its freshness, failure, and maintenance costs are understood as clearly as its hit path.

## Sources

- [PostgreSQL 18: Resource Consumption](https://www.postgresql.org/docs/18/runtime-config-resource.html#GUC-SHARED-BUFFERS) — shared buffers and interaction with operating-system caching.
- [PostgreSQL 18: CREATE TABLE](https://www.postgresql.org/docs/18/sql-createtable.html) — unlogged-table crash and replication behavior.
- [PostgreSQL 18: REFRESH MATERIALIZED VIEW](https://www.postgresql.org/docs/18/sql-refreshmaterializedview.html) — explicit refresh, concurrent-reader support, and required unique index.
- [PostgreSQL 18: Date/Time Functions](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-CURRENT) — statement versus transaction timestamps.
- [Redis: Key Eviction](https://redis.io/docs/latest/develop/reference/eviction/) — memory limits and cache-loss policies.
- [PostgreSQL 18: Transactions](https://www.postgresql.org/docs/18/tutorial-transactions.html) — atomic work, rollback, and savepoints used by the projection experiment.

Verified on: 2026-12-12

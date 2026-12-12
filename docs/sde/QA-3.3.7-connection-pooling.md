<a id="topic-3-3-7"></a>

# 3.3.7 Connection pooling

The document screen's SQL is now bounded, but traffic arrives in bursts. Opening a fresh database connection for every request adds setup work. Keeping one global connection avoids that setup but makes unrelated requests share transaction and session state. Opening an unlimited number moves the overload into the database.

A pool offers a third arrangement: maintain a bounded set of reusable connections, lend each to a unit of work, and decide what happens when every connection is already borrowed. Reuse and admission control must be designed together.

**Scope:** [3.3.7](README.md#topic-3-3-7): leases, queueing, timeouts, lifecycle, transaction cleanup, session state, sizing, process/async boundaries, and external poolers. Prerequisites are [3.2.4 Tenant context](QA-3.2.4-multi-tenancy-tenant-id-schema-per-tenant-and-rls.md#topic-3-2-4) and [3.3.5 Query count](QA-3.3.5-n-plus-one-queries-causes-detection-and-fixes.md#topic-3-3-5). Executed checks use CPython 3.13.11, PostgreSQL 18.1, Psycopg 3.3.10, and psycopg-pool 3.3.4. Packages were installed only in a temporary virtual environment. The database is an isolated hypothetical fixture, not the application's production service.

## 3.3.7.1 Separate a connection's lifetime from one request's work

A connection is an established client/server session. A pool retains connections after a request finishes so a later request can borrow an existing one. The borrowed interval is a lease: the caller has access to that connection until it returns it.

The caller should borrow around the database unit of work, complete its transaction, then return the connection. A cursor reads results from an operation on a connection; returning a cursor after its connection lease ends is not a way to extend the lease safely. Fetch the required results within the owned scope or design an explicit streaming ownership contract.

With a one-connection pool, request A borrows the only connection and request B must wait. Once A returns it, B may use the same server session. Our test records PostgreSQL's backend process ID across successive leases and confirms that reuse in this controlled run. Replacement after a broken connection is possible; backend identity is not a permanent application guarantee.

```text
A borrows connection 1
B waits in the bounded queue
C arrives when queue is full -> reject
A finishes and returns connection 1
B receives connection 1
```

The pool does not make one transaction belong independently to several requests. Do not share one borrowed connection between unrelated request handlers, or retain a global borrowed connection merely because the pool itself is global within a process.

## 3.3.7.2 Bound waiting as well as open sessions

max_size bounds the pool's connections, not necessarily the requests queued behind them. In the tested psycopg-pool API, max_waiting=0 means no queue bound. Our example deliberately uses max_size=1 and max_waiting=1 so both resource limits are visible.

A second borrower can wait until a connection is available or its checkout timeout expires. When one borrower is already waiting, another request exceeds the queue bound and receives TooManyRequests. That is a Python library exception, not automatically an HTTP status. An API layer must decide how to communicate temporary overload and whether retry is appropriate.

The checker distinguishes two failures. Holding the only connection and requesting another with a short deadline produces PoolTimeout. In a separate controlled thread experiment, one worker is confirmed waiting before a third request is made; that third request gets TooManyRequests. Returning the held connection then lets the waiting worker proceed. The checks assert the outcomes, not an exact number of milliseconds of scheduler behavior.

A checkout timeout limits waiting for a lease. It is not a connection-establishment timeout, a SQL statement timeout, a lock-wait timeout, or an overall request deadline. Budget those phases together so a request cannot spend its whole deadline waiting and then begin an unbounded query. The fixture sets connect_timeout separately but does not implement an HTTP deadline or server-side query timeout policy.

Do not interpret an exhausted pool as proof that the pool should be larger. Slow queries, lock waits, leaked leases, long transactions, or unrelated work inside a lease can all keep connections occupied. Measure waiting and borrowing duration alongside database behavior.

## 3.3.7.3 Return a clean transaction, then examine session state

The tested pool.connection context commits successful work and rolls back work when an exception escapes. Exiting returns the connection to the pool rather than closing the server session. Our fixture inserts mark 1 successfully, then inserts mark 2 and raises an exception. A later lease sees only one mark.

The first successful unit is a small, executable piece of the complete program:

```python
# Partial main fragment; pool is already open and marks is initialized.
with pool.connection() as connection:
    first_pid=scalar(connection,'SELECT pg_backend_pid()')
    connection.execute('INSERT INTO pool_lesson.marks VALUES (1)')
```

pool.connection obtains the lease; connection names the borrowed database session inside the block. first_pid remembers which backend served it for the next-lease comparison. The INSERT belongs to the block's transaction, and normal exit commits before the connection is returned. Moving unrelated work into that same indentation would lengthen the lease even if it issued no SQL.

The exception must reach the owning context for that rollback path. Suppressing an application failure inside a transaction block and then exiting normally can change the outcome. Make the transaction owner and error propagation clear, especially when several helpers cooperate.

Transaction cleanup is not the same as clearing session settings. The program installs app.tenant_id transaction-locally, returns the connection, and observes an empty setting on the next lease. It then installs a persistent session value and observes other on the next borrower. The transaction committed correctly in both cases; the second value survives because that is its declared lifetime.

This is the tenant-state hazard developed in 3.2.4. Every tenant transaction needs authorized context and a clean expected baseline. A shared application role can assert a different custom setting, so this experiment is not a complete hostile-client isolation boundary.

A pool reset callback can enforce selected baseline conditions before reuse. Our second pool runs RESET ALL and commits the callback's own SQL so the connection is idle when the callback finishes. It verifies that a persistent custom setting is cleared before the next lease. The callback runs after return, and the pool does not lend that connection again until its reset work is complete.

The callback's two operations must cooperate. This partial body appears in reset_settings:

```python
# Partial reset_settings body; connection is idle on entry.
connection.execute('RESET ALL')
connection.commit()
```

Executing RESET on this non-autocommit connection opens a transaction. commit persists the setting reset and returns the connection to idle state; omitting it would leave callback work unfinished. This is separate from the earlier request's commit or rollback, which the pool has already completed.

RESET ALL is not a universal session sanitizer. This callback does not promise to clean arbitrary temporary objects, advisory locks, role changes, or every possible session feature. Establish which state the application may use and implement the relevant lifecycle contract. A callback that leaves a transaction open violates this library's idle-state requirement and can cause a connection to be discarded.

## 3.3.7.4 Keep leases short where the workflow permits

A GenAI request might read authorized document text, call a remote model, then store a result. Holding the connection throughout a long model call consumes database capacity while the database is idle. If the correctness contract permits it, complete the read transaction and release its lease before the external call, then borrow again for the later write.

That creates a consistency question: the document may change between reading and saving. Solve it with an explicit version or workflow decision, rather than holding a transaction open accidentally. Conversely, if several database changes genuinely require one transaction, keep their lease together. Pool optimization does not justify breaking atomicity.

The same reasoning applies to user think time, slow response streaming, CPU-heavy processing, and an N+1 loading loop. Fixing repeated queries can shorten a lease; increasing the number of pool connections cannot eliminate those repeated queries. Time spent waiting for a model is not database work just because it occurs inside a request that once used SQL.

## 3.3.7.5 Derive a capacity budget before choosing a number

Connection limits multiply across processes and replicas. Three replicas with four worker processes each and a maximum pool of eight can request 96 database connections, before background workers, migrations, and administration. That is arithmetic for a hypothetical deployment, not a recommended pool size. Budget aggregate demand against usable server capacity and reserve operational access.

For a steady-state intuition, if 100 requests per second each borrow twice for an average of 20 milliseconds, their average simultaneous borrowing is roughly `100 * 2 * 0.020 = 4` connections. This relates average arrival rate and average time held. It does not imply four connections are enough for bursts, slow requests, lock contention, or the latency objective. Distinguish an average from a safe maximum.

Track checkout wait, waiting-request count, in-use/available connections, lease duration, timeout/rejection count, creation failures, and database saturation. The sample polls requests_waiting only to synchronize its controlled queue test; production telemetry needs a stable collection design appropriate to the installed library version. A larger pool can increase database contention, so tune with representative load and query behavior rather than exhausting max_connections deliberately.

Create a pool in each worker's proper startup lifecycle, after process creation where applicable, and close it during shutdown after bounded draining. Do not inherit live pooled sockets across worker processes or create a new pool per request. For asynchronous request handlers, use an appropriate async pool/client or deliberate thread offloading; synchronous blocking checkout is not made nonblocking by putting it inside an async function. The executable code here is synchronous.

## 3.3.7.6 Distinguish an application pool from a server pooler

Psycopg's pool manages connections in the application's process. An external pooler such as PgBouncer can multiplex client connections onto PostgreSQL server sessions. With session pooling, a server session is assigned for the client's session; with transaction pooling, assignment lasts for a transaction.

Transaction pooling changes session-continuity assumptions. A client connection cannot simply assume every later transaction receives the same server backend. Check the exact pooler version, pooling mode, session-feature usage, and prepared-statement configuration rather than adopting a blanket claim that all session features work or none do. PgBouncer's feature map documents the distinctions; no PgBouncer deployment was executed in this lesson.

If both layers are present, there can be two queues and two sets of connection counts. Bound and observe each layer, and carry request deadlines across them. A successful health check is only evidence about that moment; a connection can fail during subsequent work. The pool can replace connections but cannot determine whether retrying an ambiguous business write is safe. Failure recovery and idempotency need their own design.

## 3.3.7.7 Build and run the lifecycle checks

The complete program creates one scratch table, then opens pools explicitly through context managers. open=False avoids connecting merely when the constructor runs; entering the context opens the pool, and wait checks startup readiness within a bound. scalar fetches one returned value before the lease ends. Bound tenant-setting values use Psycopg's `%s` parameter convention.

The first pool demonstrates normal reuse and intentionally has no reset callback so the persistent-setting leak is observable. It resets that test setting before the queue experiment. A ThreadPoolExecutor supplies one waiting borrower, and a short bounded poll waits for its queued state rather than relying on an arbitrary startup sleep. After the main borrower returns the connection, future.result checks that the worker completed successfully.

The second pool installs reset_settings and verifies its narrower cleanup contract. Both pool contexts close normally at the end. The fixture uses the administrative postgres login only inside the disposable database; production runtime permissions and RLS must be designed separately.

```python file=pool_check.py
import os
import time
from concurrent.futures import ThreadPoolExecutor
import psycopg
import psycopg_pool
from psycopg_pool import ConnectionPool, PoolTimeout, TooManyRequests

DSN=os.environ['LESSON_DSN']


def reset_settings(connection):
    # Only configuration settings: this is not a universal session sanitizer.
    connection.execute('RESET ALL')
    connection.commit()


def scalar(connection,statement,parameters=()):
    return connection.execute(statement,parameters).fetchone()[0]


def create_pool(reset=None):
    return ConnectionPool(DSN,min_size=1,max_size=1,max_waiting=1,
                          timeout=2,open=False,reset=reset,
                          kwargs={'connect_timeout':3})


if __name__=='__main__':
    print('versions:',psycopg.__version__,psycopg_pool.__version__)
    with psycopg.connect(DSN) as setup:
        setup.execute('CREATE SCHEMA IF NOT EXISTS pool_lesson')
        setup.execute('CREATE TABLE IF NOT EXISTS pool_lesson.marks (id integer PRIMARY KEY)')
        setup.execute('TRUNCATE pool_lesson.marks')
    with create_pool() as pool:
        pool.wait(timeout=3)
        with pool.connection() as connection:
            first_pid=scalar(connection,'SELECT pg_backend_pid()')
            connection.execute('INSERT INTO pool_lesson.marks VALUES (1)')
        with pool.connection() as connection:
            assert scalar(connection,'SELECT pg_backend_pid()')==first_pid
            assert scalar(connection,'SELECT count(*) FROM pool_lesson.marks')==1
        try:
            with pool.connection() as connection:
                connection.execute('INSERT INTO pool_lesson.marks VALUES (2)')
                raise ValueError('abort this unit of work')
        except ValueError:
            pass
        with pool.connection() as connection:
            assert scalar(connection,'SELECT count(*) FROM pool_lesson.marks')==1
            scalar(connection,"SELECT set_config('app.tenant_id',%s,true)",('acme',))
        with pool.connection() as connection:
            assert scalar(connection,"SELECT current_setting('app.tenant_id',true)") in (None,'')
            scalar(connection,"SELECT set_config('app.tenant_id',%s,false)",('other',))
        with pool.connection() as connection:
            assert scalar(connection,"SELECT current_setting('app.tenant_id',true)")=='other'
            connection.execute('RESET app.tenant_id')
        with pool.connection():
            try:
                with pool.connection(timeout=0.05):
                    raise AssertionError('a second lease should not exist')
            except PoolTimeout:
                print('checkout timeout observed')
        def waiter():
            with pool.connection(timeout=3) as connection:
                return scalar(connection,'SELECT pg_backend_pid()')
        with ThreadPoolExecutor(max_workers=1) as executor:
            with pool.connection():
                future=executor.submit(waiter)
                deadline=time.monotonic()+2
                while pool.get_stats().get('requests_waiting',0)!=1:
                    if time.monotonic()>deadline:
                        raise AssertionError('worker did not reach the queue')
                    time.sleep(0.001)
                try:
                    with pool.connection(timeout=0.1):
                        raise AssertionError('queue should reject a third request')
                except TooManyRequests:
                    print('bounded queue rejection observed')
            assert future.result(timeout=3)==first_pid
        print('reuse, commit, rollback, local reset, session leak, queued handoff: PASS')
    with create_pool(reset=reset_settings) as pool:
        pool.wait(timeout=3)
        with pool.connection() as connection:
            scalar(connection,"SELECT set_config('app.tenant_id',%s,false)",('other',))
        with pool.connection() as connection:
            assert scalar(connection,"SELECT current_setting('app.tenant_id',true)") in (None,'')
        print('explicit configuration reset: PASS')
```

Install the versions actually used in a local virtual environment:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install 'psycopg[binary]==3.3.10' 'psycopg-pool==3.3.4'
```

Unlike earlier psql-based checkers, this program connects from the host Python process. A disposable Unix socket mount permits that without publishing a TCP port. Use an unused container name and a fresh scratch directory:

```bash
pool_work=$(mktemp -d)
mkdir "$pool_work/socket"
chmod 777 "$pool_work/socket"
docker run --rm -d --network none --name sde-pool-lesson \
  --tmpfs /var/lib/postgresql \
  -v "$pool_work/socket:/var/run/postgresql" \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18
docker exec sde-pool-lesson pg_isready -U postgres
export LESSON_DSN="host=$pool_work/socket user=postgres dbname=postgres"
.venv/bin/python pool_check.py
```

Repeat readiness until it reports accepting connections before running Python. The permissive socket-directory mode and trust authentication are confined to this disposable local fixture. The checked server was PostgreSQL 18.1; a mutable container tag can resolve differently later. Do not point the checker at an existing service database: it intentionally truncates its own scratch marks table to establish the test state.

Observed output confirmed checkout timeout, bounded queue rejection, backend reuse, commit, rollback, transaction-local reset, persistent-setting leakage, queued handoff, and explicit configuration reset. The installed package versions were 3.3.10 and 3.3.4 respectively. These are controlled functional and two-thread coordination checks, not a throughput benchmark, outage simulation, or proof that the example's size and deadlines suit production.

After completing the experiment, stop its container to discard temporary database storage:

```bash
docker stop sde-pool-lesson
```

## 3.3.7.8 Try changing ownership and load

**Exercise 1.** A handler borrows a connection, starts a remote model call, and only returns it after streaming the answer. The database reports little CPU use but checkout wait rises. What evidence would distinguish pool sizing from unnecessarily long leases?

**Solution.** Compare lease duration with time actually executing SQL and identify where leases remain held. A long external/streaming interval can occupy the pool without using database CPU. Shorten the lease where the consistency contract permits, then evaluate remaining demand under representative load.

**Exercise 2.** The code catches every exception inside pool.connection and returns an error object without re-raising. Does the outer context necessarily roll back the intended unit of work?

**Solution.** No. If the context sees a normal exit, its successful-exit path applies; handling a business failure must preserve the intended transaction outcome explicitly. Do not confuse an application error response with an exception reaching the transaction owner.

**Exercise 3.** Twelve worker processes each have max_size ten. The database budget permits eighty application sessions. Can the per-process limit alone satisfy that budget?

**Solution.** No. Their aggregate possible demand is 120, before other clients. Allocate a coordinated budget or an appropriate external admission layer, account for startup minimums and failover, and verify behavior under load. The pool's local bound is not a deployment-wide bound.

## 3.3.7.9 Closing thought

A pool lends capacity as well as reusing a socket. Make the lease, transaction, session baseline, and waiting budget explicit so reuse does not quietly transfer one request's state or delay to the next.

## Sources

- Psycopg pool 3.3.4, [Connection pool documentation source](https://github.com/psycopg/psycopg/blob/pool-3.3.4/docs/advanced/pool.rst) and [pool implementation](https://github.com/psycopg/psycopg/blob/pool-3.3.4/psycopg_pool/psycopg_pool/pool.py). Version-pinned primary sources for context ownership, queue limits, callbacks, lifecycle, and the executed API.
- Psycopg 3.3.10, [Transaction management documentation source](https://github.com/psycopg/psycopg/blob/3.3.10/docs/basic/transactions.rst). Supports commit/rollback ownership and transaction lifetime. Its version-pinned [Concurrent operations documentation](https://github.com/psycopg/psycopg/blob/3.3.10/docs/advanced/async.rst) also supports process-boundary and async qualifications.
- PostgreSQL 18, [Connections and Authentication](https://www.postgresql.org/docs/18/runtime-config-connection.html) and [RESET](https://www.postgresql.org/docs/18/sql-reset.html). Support server connection-budget qualifications and configuration reset behavior. The reset example claims only settings cleanup.
- PgBouncer, [Features and pooling modes](https://www.pgbouncer.org/features.html). Supports session versus transaction assignment and version/configuration-sensitive feature compatibility; this component was researched but not deployed in the fixture.

Verified on: 2026-12-12

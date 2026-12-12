<a id="topic-3-10-5"></a>
# 3.10.5 Connection budgets across API and worker replicas

The document API scales from two replicas to three during a deployment. Its background workers replace a replica at the same time. Every process still has the same “small” connection pool, yet PostgreSQL begins refusing connections. No single pool exceeded its limit; the combined deployment exceeded the database's budget.

[3.3.7](QA-3.3.7-connection-pooling.md#topic-3-3-7) explained borrowing, cleanup, and local queueing. This hypothetical deployment now needs to count all pool owners, account for overlap, and decide where excess demand waits or fails.

## 3.10.5.1 Count processes, not just containers or requests

An application pool normally belongs to one process. Two API worker processes inside one replica each create their own pool. Two replicas multiply those owners again. A queue worker's pool is another owner even if it belongs to the same product.

For a service group, its configured maximum direct connections are:

```text
replicas * pool-owning processes per replica * pool max
```

Add groups that target the same database server. If a process maintains distinct pools for several databases or shards, count each relevant target separately. A cluster-wide total can hide that one database endpoint receives most of the pools.

Our illustrative API has two replicas, two processes per replica, and pool maximum three: `2*2*3=12`. Workers have two replicas, one process each, and pool maximum four: `2*1*4=8`. Their steady application maximum is 20.

This is a configured upper-bound calculation, not an observation that every process always opens its maximum. Minimum pool sizes and warmup can open sessions before traffic arrives; on-demand growth can later approach the maximum under load. Capacity planning must cover the allowed state, not only a quiet sample.

## 3.10.5.2 Subtract other needs before allocating the application

The fixture server allows 40 connections and reserves three for superusers. For the deployment model, we additionally keep five ordinary slots as operating margin and account for four other clients. That leaves an application budget of `40-3-5-4=28`.

These values are teaching inputs. A real budget must use the target server's settings, relevant reserved-role behavior, known clients, migration and maintenance needs, and measured resource limits. PostgreSQL sizes resources partly from max_connections; increasing that setting is not a free capacity increase.

| Deployment state | API maximum | Worker maximum | Application total |
|---|---|---|---|
| Steady: 2 API / 2 worker replicas | 12 | 8 | 20 |
| API rollout: 3 API / 2 worker replicas | 18 | 8 | 26 |
| Both rollouts: 3 API / 3 worker replicas | 18 | 12 | 30 |

One API surge replica fits the 28-slot allocation. Simultaneous API and worker surge exceeds it. The steady configuration being safe does not authorize the overlapping deployment automatically.

Consider maximum autoscaling, rolling replacements, old processes draining, scheduled jobs, and recovery/reconnect bursts. Reserve for the combinations the platform actually permits. A limit written only in each process's pool constructor is not a global admission controller.

## 3.10.5.3 Observe multiplication with actual processes

The experiment starts three Python processes using the spawn start method. Each constructs its own pool after process creation, opens it, and borrows two connections. The total is six PostgreSQL sessions, verified both by six distinct backend PIDs and by the parent's activity query.

The process-local pool configuration is:

```python
ConnectionPool(conninfo,min_size=1,max_size=2,max_waiting=1,
               open=True,kwargs={'autocommit':True})
```

This fragment is the pool constructor used in the complete script. `min_size=1` warms one session; the second nested checkout grows to two. `max_size=2` bounds that process's connections. `max_waiting=1` bounds its waiting borrowers; it does not coordinate with another process's queue.

Each process attempts a third checkout while holding both existing connections. It receives PoolTimeout after the short test checkout budget. The parent waits for these readiness reports before counting sessions, so the observation does not depend on guessing when startup completed.

```text
API process A -> pool max 2 -> two sessions
API process B -> pool max 2 -> two sessions
worker C      -> pool max 2 -> two sessions
                                  |
                           server total = six
```

Holding leases while waiting for the parent's signal is deliberate test instrumentation, not a recommended request pattern. Autocommit prevents these simple observations from retaining ordinary open transactions; borrowed idle sessions still consume connection slots.

The script passes only connection information and synchronization primitives to spawned children. It does not pass live database connections or a pool object between processes. Parent and child each own their session lifetime, and cleanup releases the held leases before pool shutdown.

## 3.10.5.4 Count connection occupancy without treating it as throughput

A connection slot, an active SQL query, a borrowed pool connection, and a waiting request are different populations. A pool can be exhausted by slow queries, lock waits, long transactions, or unrelated model work performed while holding a lease. More connections can increase contention without reducing the underlying work.

As an illustrative steady-flow calculation, 300 database units of work per second, each holding a connection for an average 0.04 seconds, consume 12 connection-seconds per second—about 12 average concurrent leases. That average is not a sufficient maximum: burstiness, tail hold times, uneven process traffic, and target utilization still matter.

A slow external model call inside the lease increases occupancy even when PostgreSQL is idle. Fetch or commit what is needed, return the lease, then perform external work when the business protocol permits. If atomicity requires another arrangement, budget that longer resource lifetime explicitly rather than hiding it inside the request handler.

Measure checkout wait, lease duration, active queries, lock waits, server load, and request deadlines together. A safe connection-count ceiling does not prove the database can execute every admitted query concurrently within the latency target.

## 3.10.5.5 Place bounded queues and poolers deliberately

When demand exceeds a local pool, bounded checkout waiting can absorb a small burst. An unbounded queue can instead accumulate requests whose deadlines have already become impossible. Define checkout time, statement time, lock time, and the total operation deadline, and propagate a useful retry/overload decision.

Autoscaling application workers can amplify the problem by adding pools exactly when the database is slow. The scaler and deployment system need capacity-aware limits or a shared admission strategy. Smaller per-process pools, workload isolation, fewer simultaneously live replicas, or query/lease reductions may be more effective than raising every maximum.

An external pooler such as PgBouncer can multiplex client sessions onto fewer server sessions, depending on its pooling mode. Then application client-connection counts and actual PostgreSQL server-connection budgets are different layers. Include every pooler instance, database/user pool, reserve behavior, and direct bypass client that reaches the same target.

Transaction pooling releases a server session between transactions and changes session-continuity assumptions. Check the exact pooler version, configuration, driver prepared-statement behavior, tenant context, and session features. Do not assume a server-side session setting persists for the next transaction or claim all prepared statements are categorically unsupported. This lesson documents those distinctions without running PgBouncer.

## 3.10.5.6 Verify the hard server boundary separately from the policy budget

After closing the three process-local pools, the fixture opens ordinary-role connections until PostgreSQL refuses another. With 40 total slots, three superuser-reserved slots, and one existing administrative connection, it accepts 36 ordinary connections in this controlled state.

An additional administrative connection still succeeds. That demonstrates reserved access, not an application sizing recommendation. The earlier application allocation of 28 deliberately stays below the hard boundary to cover other clients and operating margin.

Use ordinary application roles rather than superuser credentials in deployment. An application that consumes reserved access defeats the intended separation. Also keep enough independently usable operational access and observe who owns sessions; a reserve is useful only if the recovery path can actually use it.

## 3.10.5.7 Run the process and capacity checks

Use `scale_lab.py` and the pinned environment from 3.10.1. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and psycopg-pool 3.3.4. Save as `budget_check.py` and run `.venv/bin/python budget_check.py`.

The main guard prevents spawned processes from recursively creating new labs. Each child reports only after observing its two PIDs and expected third-checkout timeout. A release event coordinates shutdown, and the parent waits for pool sessions to disappear before testing the server ceiling.

The saturation phase is intentional and isolated inside this new fixture. It closes every ordinary test connection in a finally block. The role and database exist only until the lab container is removed. The arithmetic model, process multiplication, and reserved-slot observation are separate checks so one cannot be mistaken for another.

```python file=budget_check.py
from multiprocessing import get_context
import time
import psycopg
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool,PoolTimeout
from scale_lab import ScaleLab,scalar


def hold_pool(conninfo,index,reports,release):
    try:
        with ConnectionPool(conninfo,min_size=1,max_size=2,max_waiting=1,open=True,
                            kwargs={'autocommit':True}) as pool:
            pool.wait(timeout=5)
            with pool.connection(timeout=5) as first,pool.connection(timeout=5) as second:
                pids=(scalar(first,'SELECT pg_backend_pid()'),scalar(second,'SELECT pg_backend_pid()'))
                try:
                    with pool.connection(timeout=0.05):
                        raise AssertionError('third lease unexpectedly acquired')
                except PoolTimeout:
                    reports.put(('ready',index,pids))
                if not release.wait(timeout=15):
                    raise TimeoutError('parent did not release lab borrowers')
    except BaseException as error:
        reports.put(('error',index,repr(error)))
        raise


def planned_connections(api_surge=0,worker_surge=0):
    return (2+api_surge)*2*3+(2+worker_surge)*1*4


def main():
    with ScaleLab() as lab:
        admin=lab.db
        maximum=int(scalar(admin,'SHOW max_connections'))
        reserved=int(scalar(admin,'SHOW superuser_reserved_connections'))
        assert maximum==40 and reserved==3
        application_budget=maximum-reserved-5-4  # Operational margin and other clients.
        assert application_budget==28
        assert planned_connections()==20
        assert planned_connections(api_surge=1)==26<=application_budget
        assert planned_connections(api_surge=1,worker_surge=1)==30>application_budget
        context=get_context('spawn')
        reports=context.Queue()
        release=context.Event()
        workers=[context.Process(target=hold_pool,args=(
            lab.conninfo(application=f'scale_pool_{i}'),i,reports,release)) for i in range(3)]
        try:
            for worker in workers:
                worker.start()
            ready=[reports.get(timeout=20) for _ in workers]
            assert all(message[0]=='ready' for message in ready),ready
            assert len({pid for _,_,pids in ready for pid in pids})==6
            sessions=scalar(admin,"SELECT count(*) FROM pg_stat_activity WHERE application_name LIKE %s",('scale_pool_%',))
            assert sessions==6
            print('three process-local pools max2 -> observed sessions',sessions,'each third checkout timed out')
        finally:
            release.set()
            for worker in workers:
                if worker.pid is not None:
                    worker.join(timeout=10)
                    if worker.is_alive():
                        worker.terminate(); worker.join(timeout=2)
            reports.close()
        assert all(worker.exitcode==0 for worker in workers)
        deadline=time.monotonic()+3
        while scalar(admin,"SELECT count(*) FROM pg_stat_activity WHERE application_name LIKE %s",('scale_pool_%',)):
            assert time.monotonic()<deadline
            time.sleep(0.01)
        admin.execute('CREATE ROLE scale_client LOGIN')
        ordinary=[]
        try:
            conninfo=make_conninfo(lab.conninfo(),user='scale_client',application_name='budget_saturation')
            rejected=False
            for _ in range(maximum):
                try:
                    ordinary.append(psycopg.connect(conninfo,autocommit=True))
                except psycopg.OperationalError as error:
                    assert 'reserved' in str(error)
                    rejected=True
                    break
            assert rejected and len(ordinary)==36  # One administrative session already exists.
            emergency=lab.connect(application='budget_admin')
            assert scalar(emergency,'SELECT 1')==1
            print('ordinary connections accepted',len(ordinary),'then rejected; reserved administrative connection succeeded')
        finally:
            for db in ordinary:
                db.close()
        print('illustrative app budget28: steady20 / API surge26 / combined surges30 rejected by arithmetic')


if __name__=='__main__':
    main()
```

The executed assertions observed six sessions from three two-connection pools, a PoolTimeout for each third checkout, clean process shutdown, ordinary-role rejection after 36 accepted connections, and successful reserved administrative access. The illustrative budget allowed 20 steady connections and 26 during API surge, but the combined surge's 30 exceeded the allocation of 28.

No production traffic benchmark, Kubernetes rollout, external pooler deployment, asynchronous client integration, cross-server connection topology, or service-wide admission controller was tested. The process and server-boundary observations are real; the replica counts and operating allocation are explicit planning examples.

## 3.10.5.8 Try reviewing an autoscaling change

An API scales to five replicas with two pool-owning processes each and maximum three connections per pool. The worker group still permits eight connections. Does the 28-slot application allocation hold?

No. API maximum is `5*2*3=30`, plus eight worker connections gives 38. That exceeds the allocation before rollout overlap. Reduce or coordinate the allowed demand, or justify another database capacity and operating budget with evidence. Quiet current usage does not validate the new configured ceiling.

For an investigation variation, give every process a pool for each of four shard endpoints. Calculate the maximum per endpoint and across endpoints, then apply each server's own budget. Explain why one apparently acceptable aggregate number can still hide a hot shard receiving too many client pools.

Connection pools constrain their owners, while a database serves the sum of those owners. A scalable deployment makes that sum explicit through traffic, rollout, and failure states before asking the server to absorb it.

## Sources

- [PostgreSQL 18: Connection Settings](https://www.postgresql.org/docs/18/runtime-config-connection.html) — max_connections, reserved access, and resource implications.
- [psycopg-pool 3.3.4: Pool API documentation source](https://github.com/psycopg/psycopg/blob/pool-3.3.4/docs/api/pool.rst) — pinned pool sizing, waiting, checkout, and lifecycle API used by the experiment.
- [Psycopg: Connection Pools](https://www.psycopg.org/psycopg3/docs/advanced/pool.html) — pool ownership and borrowing concepts; runnable behavior checked on the pinned versions above.
- [PgBouncer: Configuration](https://www.pgbouncer.org/config.html) — client/server pool limits and pooling modes; documentation inspected, not deployed.
- [PgBouncer: Features](https://www.pgbouncer.org/features.html) — session-feature and prepared-statement distinctions by pooling mode.

Verified on: 2026-12-12

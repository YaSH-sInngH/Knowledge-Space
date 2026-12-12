<a id="topic-3-8-7"></a>
# 3.8.7 Inspect actual plans and transaction interleavings

A worker's UPDATE is slow, even though its plan uses a primary-key index and examines one candidate row. Rebuilding the index changes nothing. Another worker holds the row's transaction open, and the supposedly inefficient UPDATE is mostly waiting for permission to proceed.

This hypothetical incident brings the chapter together. The access path explains how candidates are found. The transaction schedule explains which state can be used and when the statement may continue. We need evidence from both rather than asking one plan tree to explain every kind of delay.

## 3.8.7.1 Establish the invariant before the investigation

Document 1 has ten processing credits. Each worker wants to consume seven, but a worker may proceed only if the remaining balance is at least seven. Two successful consumptions would overspend the initial budget.

The statement combines the condition and modification:

```sql
UPDATE inspect_lab.documents SET credits=credits-7
WHERE id=1 AND credits>=7 RETURNING credits;
```

It is executed only against this lesson's scratch table. RETURNING exposes the balance for rows actually updated; no returned rows means this attempt made no qualifying update. A CHECK constraint also prohibits negative stored credits, but the predicate is what lets a losing attempt return no update instead of proposing an invalid negative balance.

The fixture has 4,999 other documents at zero credits to give the point lookup a realistic choice of indexed access. It does not model authentication, job creation, retry deduplication, or external model calls. Those need their own correctness protocol beyond this atomic budget change.

## 3.8.7.2 Draw the order that produces the wait

Worker A begins, finds ten credits, changes them to three, and holds its transaction open. Worker B starts the same UPDATE before A commits. An ordinary observer still sees ten because A's new version is uncommitted.

```text
A: BEGIN -> update 10 to 3 -> hold transaction
B: BEGIN -> find candidate -> wait for A
O: inspect B's blocker and wait state; SELECT still sees 10
A: COMMIT
B: continue according to its isolation rules
```

O is a third database connection used only for observation. Its SELECT does not need to acquire the row's update lock, so it can read the earlier committed version. That is not a dirty read or evidence that A failed to update.

A fixed sleep would not prove B reached the desired point. The test waits until `pg_blocking_pids(B)` includes A. It then checks `pg_stat_activity`: B is active, its wait-event type is Lock, and the observed event is transactionid. Active means the backend is executing a command; it does not mean it is consuming CPU continuously.

This relation between backend PIDs is evidence about an actual lock dependency. A session merely open in another terminal is not necessarily a blocker. Inspect the dependency and its transaction age before deciding whether to end a transaction or change a query.

## 3.8.7.3 Read the plan together with the recheck

At Read Committed, B's UPDATE can encounter the old qualifying version while A remains uncommitted. It waits for A's outcome. After A commits, PostgreSQL re-evaluates the target condition against the changed row. Credits are now three, so `credits>=7` is false and B does not update it.

The completed measured plan has an Index Scan emitting one candidate and a ModifyTable node returning zero rows. ModifyTable is the execution node applying the write. Because this statement uses RETURNING, its zero output is meaningful evidence that no balance was returned by an updated row here.

| Observation | What it establishes in this fixture |
|---|---|
| Index Scan candidate count 1 | The indexed path produced one candidate |
| Observed blocker A | B waited on A's unresolved transaction |
| A commits balance 3 | The competing state changed before B continued |
| ModifyTable output 0 | The returning UPDATE emitted no updated row |
| Final balance 3 | Only A consumed credits |

These are compatible observations, not contradictory row counts. Candidate acquisition and final modification can see different relevant states under the documented Read Committed update rules. A filter-removal counter on a scan does not necessarily narrate every later concurrent-update recheck.

Do not generalize ModifyTable output zero to “no DML happened” for statements without RETURNING. A write node can have no output rows while changing data. Plan fields must be interpreted in the context of the exact statement, including whether a parent requests results.

## 3.8.7.4 Change the snapshot and expect another outcome

The second schedule uses Repeatable Read. B first reads the ten-credit value to establish its transaction snapshot while A remains uncommitted. Then B runs the UPDATE and waits on A just as before.

After A commits, B cannot update that row using its older snapshot. PostgreSQL raises serialization failure, SQLSTATE 40001. The test rolls B back, and the final balance is still three. This is the same snapshot conflict mechanism investigated in [3.8.4](QA-3.8.4-mvcc-snapshots.md#topic-3-8-4).

The failed EXPLAIN ANALYZE does not yield a completed successful plan document in this test. We therefore report the wait observation and structured failure, not invented actual-row metrics for a plan that never returned. Plain EXPLAIN could show an intended route separately, but it would not be execution evidence for the failed attempt.

Retry policy must distinguish these results. A Read Committed attempt returning no row may mean insufficient current credits and should not automatically retry as if a transient error occurred. A 40001 may justify restarting the complete transaction with fresh reads under a bounded retry policy. A network failure near COMMIT is another case, with an uncertain outcome rather than a known serialization abort.

## 3.8.7.5 Separate access work, waiting, and application time

[3.3.4](QA-3.3.4-explain-analyze.md#topic-3-3-4) taught estimated versus actual rows, loops, and inclusive plan fields. The new diagnostic task is to combine them with a timeline and live state.

An index scan doing little work can still sit behind a long transaction. A sequential scan can be busy reading many pages without any blocker. A Python request can also wait for a connection before PostgreSQL even receives its query. Changing database indexes cannot fix every one of those delays.

Capture the exact SQL shape, bound values, isolation, role, relevant settings, and source state. Compare estimates with actual per-loop rows; inspect repetition and discarded candidates; then inspect wait events and blocker chains while the delay exists. Use application measurements to account for connection acquisition, network transfer, decoding, and downstream work outside server execution.

A buffer hit means PostgreSQL found a block in its shared cache; a shared read can be served by the operating-system cache. Buffers do not count unique business rows or directly establish device latency. Likewise, TIMING OFF suppresses repeated node timing instrumentation but does not make the experiment a production latency measurement.

EXPLAIN ANALYZE executes its statement. Here that includes a real UPDATE. Do not use it casually on production-changing statements. A rollback can contain ordinary transactional data changes but does not reverse every possible external effect or sequence allocation. Design an isolated fixture or a carefully reviewed diagnostic boundary before running it.

## 3.8.7.6 Reproduce the wait without guessing a delay

Use `internals_lab.py` and the disposable PostgreSQL setup from 3.8.1. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Save as `interleaving_check.py` and run `.venv/bin/python interleaving_check.py`.

The setup connection resets the budget between schedules. A and B are the workers; observer records waits and visibility. A background thread runs B's blocking command so the main thread can inspect it and commit A. Only that thread uses B while its command is outstanding. A finally block releases A's transaction even if observing the intended wait fails, preventing the harness from deliberately leaving a lock held.

The helper's three-second observation budget and connection/statement timeouts are test guards. They are not recommended production timeouts or availability objectives. The schedule uses fixed isolation strings selected by the test, not untrusted SQL text.

```python file=interleaving_check.py
from concurrent.futures import ThreadPoolExecutor
from internals_lab import connect,scalar,plan,nodes,wait_blocked
from psycopg import errors

UPDATE = '''UPDATE inspect_lab.documents SET credits=credits-7
    WHERE id=1 AND credits>=7 RETURNING credits'''

with connect() as setup,connect() as a,connect() as b,connect() as observer:
    setup.execute('DROP SCHEMA IF EXISTS inspect_lab CASCADE')
    setup.execute('CREATE SCHEMA inspect_lab')
    setup.execute('''CREATE TABLE inspect_lab.documents(id integer PRIMARY KEY,
        credits integer NOT NULL CHECK(credits>=0))''')
    setup.execute('INSERT INTO inspect_lab.documents SELECT n,0 FROM generate_series(1,5000) g(n)')
    setup.execute('ANALYZE inspect_lab.documents')
    a_pid=scalar(a,'SELECT pg_backend_pid()')
    b_pid=scalar(b,'SELECT pg_backend_pid()')
    def schedule(isolation):
        setup.execute('UPDATE inspect_lab.documents SET credits=10 WHERE id=1')
        a.execute('BEGIN')
        a.execute(UPDATE)
        b.execute('BEGIN ISOLATION LEVEL '+isolation)  # Fixed test constants only.
        if isolation=='REPEATABLE READ':
            assert scalar(b,'SELECT credits FROM inspect_lab.documents WHERE id=1')==10
        with ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(plan,b,UPDATE)
            try:
                wait_blocked(observer,b_pid,a_pid)
                wait=observer.execute('''SELECT state,wait_event_type,wait_event
                    FROM pg_stat_activity WHERE pid=%s''',(b_pid,)).fetchone()
                assert wait[0]=='active' and wait[1]=='Lock'
                assert scalar(observer,'SELECT credits FROM inspect_lab.documents WHERE id=1')==10
            finally:
                a.execute('COMMIT')
            try:
                actual=future.result(timeout=10)
            except errors.SerializationFailure:
                b.execute('ROLLBACK')
                assert isolation=='REPEATABLE READ'
                actual=None
            else:
                b.execute('COMMIT')
        assert scalar(observer,'SELECT credits FROM inspect_lab.documents WHERE id=1')==3
        return wait,actual
    rc_wait,rc_plan=schedule('READ COMMITTED')
    assert rc_plan['Node Type']=='ModifyTable' and rc_plan['Actual Rows']==0
    scans=[n for n in nodes(rc_plan) if n['Node Type']=='Index Scan']
    assert len(scans)==1 and scans[0]['Actual Rows']==1
    rr_wait,rr_plan=schedule('REPEATABLE READ')
    assert rr_plan is None
    print('Read Committed wait',rc_wait,'scan/returned',scans[0]['Actual Rows'],rc_plan['Actual Rows'])
    print('Repeatable Read wait',rr_wait,'then 40001; no completed plan; final credits=3 in both schedules')
    setup.execute('DROP SCHEMA inspect_lab CASCADE')
```

The executed Read Committed schedule observed `active/Lock/transactionid`, one index candidate, zero returned updates, and final credits three. Repeatable Read observed the same kind of wait, then 40001 with no completed plan. The ordinary observer read ten while A's three remained uncommitted.

No stress workload, deadlock cycle, connection-pool queue, percentile latency, production cancellation, or distributed retry integration was tested. This controlled schedule proves the specific interleaving and outcome, not every timing behavior of a service under load.

## 3.8.7.7 Try choosing the next action from evidence

The request is slow, the scan emits one candidate, and `pg_blocking_pids` identifies a transaction open for several minutes. A teammate proposes another index on the same ID. What evidence would that index address?

It would not release the transaction's row conflict. Investigate why the blocker stays open, whether the application holds a transaction across external work, and which deadline or recovery action is appropriate. An index can reduce candidate-search work; it does not bypass the visibility and locking obligations of a conflicting write.

For an investigation variation, let A roll back instead of commit. Predict B's Read Committed outcome before executing: the original ten-credit row remains valid, so B can consume seven and return three. Then contrast that with changing A to commit a value of eight, which still satisfies B's condition and allows B to return one. The wait dependency stays similar while the committed state determines the next decision.

A useful database investigation explains both where execution went and what happened while it was there. Pair the plan with a reproducible schedule, and a fast-looking lookup that waits becomes a mechanism you can verify rather than a mystery you tune by habit.

## Sources

- [PostgreSQL 18: Using EXPLAIN](https://www.postgresql.org/docs/18/using-explain.html) — execution observations, row/loop interpretation, and write-plan caveats.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — Read Committed rechecks and Repeatable Read update conflicts.
- [PostgreSQL 18: Monitoring Database Activity](https://www.postgresql.org/docs/18/monitoring-stats.html) — pg_stat_activity states and wait-event fields.
- [PostgreSQL 18: System Information Functions](https://www.postgresql.org/docs/18/functions-info.html) — pg_blocking_pids and backend identity observations.
- [PostgreSQL 18: EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html) — ANALYZE execution, BUFFERS, JSON, and TIMING controls.

Verified on: 2026-12-12

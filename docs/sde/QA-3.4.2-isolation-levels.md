<a id="topic-3-4-2"></a>

# 3.4.2 Isolation levels

An operator reads the service's remaining processing capacity twice during one transaction. Another request commits between those reads, and the value changes. Wrapping the operator's SQL in BEGIN did not freeze the world.

The team asks for a stable view. That helps the report, but a second problem appears: two processing workers independently decide it is safe to disable themselves because another worker remains enabled. Both decisions can be based on a stable view and still leave nobody available. We need to distinguish visibility stability from globally compatible decisions.

**Scope:** [3.4.2 Isolation levels](README.md#topic-3-4-2): dirty/nonrepeatable/phantom reads, PostgreSQL snapshot behavior, write skew, Serializable, and full-transaction retries. Prerequisite: [3.4.1 ACID](QA-3.4.1-acid.md#topic-3-4-1), including its lab.py helper and disposable PostgreSQL setup. Executed fixtures use PostgreSQL 18.1, Psycopg 3.3.10, and CPython 3.13.11. Other engines' implementations are not inferred from these results.

## 3.4.2.1 Give each reader a view it can explain

A snapshot determines which committed row versions a query can see. PostgreSQL's default Read Committed level gives each ordinary statement a new snapshot at statement start. In our counter experiment, connection A reads ten, connection B commits eleven, and A's next statement reads eleven. That is a nonrepeatable read: the same row can have a changed committed value when read again.

This is different from a dirty read, which would expose another transaction's uncommitted change. The test leaves a writer's value 99 uncommitted and requests Read Uncommitted on the reader; it still sees ten. PostgreSQL implements that requested level with Read Committed behavior. Do not copy a standard's permitted anomaly table into a PostgreSQL guarantee without checking the implementation.

Repeatable Read keeps the transaction's snapshot from its first relevant statement. It is not established merely by the clock time at BEGIN. With the same interleaving, A reads ten both times while B commits eleven. A still sees its own changes, and the snapshot does not prevent B from committing unrelated work.

A phantom read concerns a changing set of rows matching a predicate, rather than only a changed field in an already found row. PostgreSQL Repeatable Read prevents that snapshot phenomenon too, even though the SQL standard's minimum Repeatable Read requirements permit phantoms. A stable result set, however, still does not imply every combination of committed decisions is valid.

## 3.4.2.2 Let two correct-looking decisions break the shared rule

The document-processing service needs at least one enabled worker. Alice and Bob are both enabled. Each transaction counts enabled workers and allows its own worker to turn off only when the count is greater than one. In the controlled schedule, both counts happen before either change commits.

```text
A reads enabled count = 2
B reads enabled count = 2
A disables Alice and commits
B disables Bob and commits
final enabled count = 0
```

Under PostgreSQL Repeatable Read, these updates change different rows. They need not collide as direct writes to one row. B's earlier count remains two in its snapshot, so both local decisions can succeed. This is write skew: transactions read overlapping facts, then write different facts whose combination violates the shared rule.

There is no serial order of these two conditional decisions that yields zero enabled workers. If A ran entirely first, B would count one and remain enabled; if B ran first, A would remain enabled. That reasoning identifies the anomaly more precisely than saying one query was simply "stale."

The test's UPDATE follows an asserted count of two rather than putting the branch in a general worker-management API. It is an exact reproduction of that conditional branch for this starting state. The rule itself is not encoded by the enabled Boolean's type or by separate primary keys.

## 3.4.2.3 Require a serial explanation for committed decisions

Serializable requires committed concurrent transactions to have an outcome consistent with some one-at-a-time execution of those transactions. PostgreSQL can allow overlap while tracking dangerous read/write dependencies and rejecting a transaction when necessary. It is not a promise that every transaction queues behind one global lock.

Running the same worker schedule at Serializable leaves one worker enabled. The second decision is rejected with SQLSTATE 40001, serialization_failure. SQLSTATE is the database's structured error code; the prose error message can vary. Detection can occur during an operation or at commit, so the try/rollback handling covers both.

The caller must retry the complete transaction, including the reads and the decisions derived from them, in a fresh attempt when retry is appropriate. Retrying only the final UPDATE while preserving count=2 would reuse the invalid premise. In this case a fresh attempt counts one and should decide not to disable the remaining worker. The fixture demonstrates the rejection; it does not implement that complete management/retry endpoint.

Use bounded retries and a request deadline, and keep external effects outside a transaction that may need replay. A known serialization abort differs from an unknown outcome after a network failure around COMMIT. Serializable does not automatically make repeated external model calls safe, and it cannot enforce a business rule whose relevant writers do not follow a compatible protocol.

## 3.4.2.4 Choose the level from the decision being made

| PostgreSQL level | Ordinary read view | Important remaining obligation |
| --- | --- | --- |
| Read Committed | New statement snapshot | Coordinate read/write decisions; successive reads can change |
| Repeatable Read | Stable transaction snapshot | Handle conflicts; stable reads still allow write skew |
| Serializable | Snapshot plus serialization checks | Retry whole aborted decisions and account for extra work |

These descriptions concern PostgreSQL behavior, including the requested Read Uncommitted mapping. They do not say every operation inside one level is interchangeable. Locking reads and writes have additional conflict semantics. [3.4.3](README.md#topic-3-4-3) develops targeted row locking, which can coordinate a known set of shared rows without choosing Serializable for every workflow.

Set the transaction level before its first query or data-modifying statement. Changing a session default on a pooled connection can affect its next borrower; per-transaction configuration has a clearer lifetime. Long-lived stable snapshots can also delay cleanup of old row versions, so report consistency has an operational cost. The small fixture is not a performance comparison between isolation levels.

## 3.4.2.5 Execute a schedule, not a timing guess

Save isolation_check.py beside lab.py from 3.4.1. repeat_read uses two real connections and orders the read, committed write, and reread explicitly. disable_workers opens two transactions, establishes both views, commits A, then attempts B. Their lifetimes overlap even though the Python calls are controlled sequentially; concurrency bugs require an interleaving, not necessarily simultaneous CPU instructions.

The level strings are fixed internal constants. They are not interpolated from a client's request. The finally behavior of closing discards any remaining uncommitted work if an unexpected assertion fails. The script resets its own named fixture tables before each experiment, then inspects final committed state.

```python file=isolation_check.py
from lab import connect,scalar,closing
from psycopg.errors import SerializationFailure


def repeat_read(level):
    with closing(connect()) as a,closing(connect()) as b:
        a.execute('UPDATE tx_isolation.counter SET value=10')
        a.execute('BEGIN ISOLATION LEVEL '+level)  # fixed constants from this program
        first=scalar(a,'SELECT value FROM tx_isolation.counter')
        b.execute('UPDATE tx_isolation.counter SET value=11')
        second=scalar(a,'SELECT value FROM tx_isolation.counter')
        a.execute('ROLLBACK')
        return first,second


def disable_workers(level):
    with closing(connect()) as a,closing(connect()) as b:
        a.execute('UPDATE tx_isolation.workers SET enabled=true')
        a.execute('BEGIN ISOLATION LEVEL '+level)
        b.execute('BEGIN ISOLATION LEVEL '+level)
        assert scalar(a,'SELECT count(*) FROM tx_isolation.workers WHERE enabled')==2
        assert scalar(b,'SELECT count(*) FROM tx_isolation.workers WHERE enabled')==2
        a.execute("UPDATE tx_isolation.workers SET enabled=false WHERE name='alice'")
        a.execute('COMMIT')
        outcome='committed'
        try:
            b.execute("UPDATE tx_isolation.workers SET enabled=false WHERE name='bob'")
            b.execute('COMMIT')
        except SerializationFailure:
            b.execute('ROLLBACK')
            outcome='40001'
        return scalar(a,'SELECT count(*) FROM tx_isolation.workers WHERE enabled'),outcome


if __name__=='__main__':
    with closing(connect()) as c:
        c.execute('CREATE SCHEMA IF NOT EXISTS tx_isolation')
        c.execute('CREATE TABLE IF NOT EXISTS tx_isolation.counter(value integer NOT NULL)')
        c.execute('CREATE TABLE IF NOT EXISTS tx_isolation.workers(name text PRIMARY KEY,enabled boolean NOT NULL)')
        c.execute('TRUNCATE tx_isolation.counter,tx_isolation.workers')
        c.execute('INSERT INTO tx_isolation.counter VALUES (10)')
        c.execute("INSERT INTO tx_isolation.workers VALUES ('alice',true),('bob',true)")
    rc=repeat_read('READ COMMITTED')
    rr=repeat_read('REPEATABLE READ')
    assert rc==(10,11) and rr==(10,10)
    print('reads:',rc,rr)
    skew=disable_workers('REPEATABLE READ')
    protected=disable_workers('SERIALIZABLE')
    assert skew==(0,'committed') and protected==(1,'40001')
    print('enabled workers:',skew,protected)
    with closing(connect()) as a,closing(connect()) as b:
        a.execute('UPDATE tx_isolation.counter SET value=10')
        b.execute('BEGIN')
        b.execute('UPDATE tx_isolation.counter SET value=99')
        a.execute('BEGIN ISOLATION LEVEL READ UNCOMMITTED')
        assert scalar(a,'SELECT value FROM tx_isolation.counter')==10
        a.execute('ROLLBACK')
        b.execute('ROLLBACK')
    print('PASS: statement snapshot, transaction snapshot, write skew, serialization rejection, no dirty read')
```

```bash
.venv/bin/python isolation_check.py
```

Use the exported LESSON_DSN and pinned environment from 3.4.1. Observed pairs were Read Committed `(10,11)` and Repeatable Read `(10,10)`. Worker outcomes were Repeatable Read `(0,'committed')` and Serializable `(1,'40001')`. The Read Uncommitted request did not expose the uncommitted 99. These controlled checks do not establish every allowed schedule, retry throughput, or behavior on another database engine.

## 3.4.2.6 Try reasoning from the shared predicate

**Exercise 1.** Give every worker a version column and compare only its own version when disabling it. Does that necessarily prevent the two-worker anomaly?

**Solution.** No. A and B modify different workers, so both own-row versions can remain current. The invariant depends on the shared enabled set. Protect that decision with a suitable shared locking/constraint strategy or Serializable protocol, not just independent row freshness.

**Exercise 2.** After a serialization failure, reuse the old count and issue only the UPDATE in a new transaction. Why is the retry incomplete?

**Solution.** The old count was part of the rejected decision. Re-read and recompute the whole operation; with one enabled worker, its conditional decision now differs. The server cannot reconstruct arbitrary application reasoning automatically.

**Exercise 3.** A report starts BEGIN, waits, then runs its first Repeatable Read SELECT. Which moment establishes its snapshot?

**Solution.** Its first relevant query or data-modification statement, not simply BEGIN. Distinguish transaction lifetime from snapshot acquisition when arranging reproducible experiments.

## 3.4.2.7 Closing thought

A stable view can make one reader coherent without making several writers' decisions compatible. Identify the shared rule, then choose and test the visibility and coordination protocol needed to preserve it.

## Sources

- PostgreSQL 18, [Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html). Supports PostgreSQL-specific snapshots, anomaly guarantees, Read Uncommitted mapping, and Serializable behavior.
- PostgreSQL 18, [Serialization Failure Handling](https://www.postgresql.org/docs/18/mvcc-serialization-failure-handling.html). Supports 40001 classification and retrying the entire decision rather than only its last statement.
- PostgreSQL 18, [SET TRANSACTION](https://www.postgresql.org/docs/18/sql-set-transaction.html). Supports configuration scope, snapshot acquisition, and when a transaction's isolation level may be chosen. Numerical outcomes are from the executed fixture.

Verified on: 2026-12-12

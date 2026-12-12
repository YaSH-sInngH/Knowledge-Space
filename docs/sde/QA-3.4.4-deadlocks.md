<a id="topic-3-4-4"></a>

# 3.4.4 Deadlocks

The service redistributes processing credits between two account buckets. One request moves a credit from account 1 to account 2; another moves a credit in the opposite direction. Both wrap the debit and credit in a transaction. Each touches its source first.

One transaction now owns account 1 and wants account 2. The other owns account 2 and wants account 1. Neither can finish by waiting patiently. We will construct the cycle, let PostgreSQL reject one participant, and then reconstruct the aborted business action from its beginning.

**Scope:** [3.4.4 Deadlocks](README.md#topic-3-4-4): wait cycles, detection, victim rollback, ordering, retry scope, and diagnostic limits. Prerequisites are [3.4.1 ACID](QA-3.4.1-acid.md#topic-3-4-1) and [3.4.3 Row locks](QA-3.4.3-row-locks-and-select-for-update.md#topic-3-4-3). Use lab.py and the disposable LESSON_DSN environment from 3.4.1. Checks were executed on PostgreSQL 18.1 with Psycopg 3.3.10 and CPython 3.13.11; this is a fixed processing-credit fixture, not a general transfer service.

## 3.4.4.1 Turn two reasonable waits into an impossible cycle

Accounts 1 and 2 start at ten credits each. A debits account 1 inside its transaction; B debits account 2 inside its own. Neither debit is committed. A then tries to credit account 2 and waits because B holds that row. If B now tries to credit account 1, it waits for A.

```text
A owns account 1; needs account 2
B owns account 2; needs account 1

A waits for B
^           |
|           v
+-----------+
```

The arrows are a wait-for cycle. A simple wait from 3.4.3 can end when an independent holder commits. Here neither holder can reach its commit without obtaining the other's row. That is the distinguishing failure, not merely a query exceeding a preferred response time.

The blocked resource can be less obvious than the row named in the application statement. Foreign-key checks, unique-key insertion, table locks, and lock upgrades can participate in broader dependency patterns. A missing explicit LOCK statement is not proof that the workload cannot deadlock: ordinary writes acquire locks too.

## 3.4.4.2 Let the database break the cycle, then inspect the transaction

PostgreSQL detects deadlocks and aborts a participating transaction with SQLSTATE 40P01, deadlock_detected. Do not assume the latest arrival or a particular account transfer is always chosen as the victim. The checker accepts either participant's rejection, provided exactly one commits and one is aborted.

The failed transaction is not available for arbitrary follow-up SQL until rollback. The test tries SELECT 1 immediately after the deadlock error and observes InFailedSqlTransaction before issuing ROLLBACK. Continuing with only the missing credit statement would be wrong even if a driver made it convenient: the original debit belonged to the rejected transaction and must not be treated as committed.

If A survives, balances are 9 and 11. If B survives, they are 11 and 9. The sum remains twenty; the losing debit has not leaked out as an independent committed change. This is atomicity doing useful work after a concurrency failure.

Deadlock detection is not the same as lock_timeout. A timeout can terminate a long wait without any cycle, while deadlock detection searches for the cycle itself. PostgreSQL's deadlock_timeout controls when checking is attempted; it is not a universal maximum lock-wait duration. The fixture leaves that setting at the server's default and gives its lock/statement deadlines enough room for detection. No detection-latency benchmark is claimed.

## 3.4.4.3 Choose a common resource order before changing business direction

Both business transfers have opposite directions, but they do not need opposite lock acquisition orders. Lock the involved accounts by ascending account_id first, then perform the requested debit and credit. Both transactions then try account 1 before account 2.

```sql
SELECT account_id FROM tx_deadlock.accounts
WHERE account_id IN (1,2) ORDER BY account_id FOR UPDATE;
```

Now a competitor that cannot acquire account 1 waits before owning account 2. For these two resources and cooperating paths, it cannot form the earlier "own one, need the other" cycle. The sort key is a stable primary key, not a mutable business field. The complete helper binds the two account IDs; its inputs are the two known existing fixture rows.

This is not proof that one ordered SELECT eliminates every possible application deadlock. All relevant paths must cooperate, and other tables or lock modes can introduce additional resources. Keep transactions short and avoid waiting for remote model work while holding rows. Consistent ordering reduces the opportunity for a cycle; bounded retry still belongs in the failure design.

## 3.4.4.4 Retry the rejected decision, not its last SQL fragment

The test knows exactly which transfer was aborted. It starts that transfer afresh using ordered acquisition, then performs both debit and credit in a new transaction. After both intended opposite transfers have completed once, balances return to ten and ten.

In a real application, the retry must include reads, validation, and all choices derived from them. Their premises may have changed while another transaction committed. Retry count, backoff, and an overall deadline should be bounded; retrying every error forever can turn contention into an overload loop. Classify structured database conditions rather than matching a localized error sentence.

A known deadlock abort is not the same as losing a connection around a successful COMMIT. For an unknown outcome, a repeated non-idempotent request might duplicate a committed action. [3.4.6](README.md#topic-3-4-6) develops request identity for that boundary. Remote calls or messages made by the failed attempt also do not magically roll back with its SQL, so keep external effects under an appropriate handoff/idempotency protocol.

## 3.4.4.5 Execute the cycle with an observed first wait

Save deadlock_check.py beside lab.py. A and B each acquire their first row before the worker thread attempts A's second write. The observer confirms A is blocked by B using pg_blocking_pids. Only then does the main thread issue B's second write to complete the cycle. The test therefore constructs a dependency schedule rather than hoping two uncoordinated threads collide.

finish covers both the second write and COMMIT, checks the failed transaction's state, and rolls back the victim. It returns a structured outcome to the caller. The main thread releases B if an earlier observation fails so the experiment cannot leave A waiting indefinitely. lab.py supplies finite lock and statement timeouts as an additional bound.

ordered_transfer is the complete, short transactional repair path for the two known accounts. It fetches the locking SELECT before performing the debit and credit. It is not a validator for arbitrary account existence, authorization, amount rules, or an external ledger. Those assumptions are fixed in this experiment.

```python file=deadlock_check.py
from concurrent.futures import ThreadPoolExecutor
from lab import connect,scalar,closing,wait_blocked
from psycopg.errors import DeadlockDetected,InFailedSqlTransaction


def finish(connection,target):
    try:
        connection.execute('UPDATE tx_deadlock.accounts SET credits=credits+1 WHERE account_id=%s',(target,))
        connection.execute('COMMIT')
        return 'committed'
    except DeadlockDetected as error:
        assert error.sqlstate=='40P01'
        try:
            connection.execute('SELECT 1')
        except InFailedSqlTransaction:
            pass
        else:
            raise AssertionError('failed transaction remained usable')
        connection.execute('ROLLBACK')
        return '40P01'


def ordered_transfer(connection,source,target):
    with connection.transaction():
        connection.execute('''SELECT account_id FROM tx_deadlock.accounts
            WHERE account_id IN (%s,%s) ORDER BY account_id FOR UPDATE''',
            (source,target)).fetchall()
        connection.execute('UPDATE tx_deadlock.accounts SET credits=credits-1 WHERE account_id=%s',(source,))
        connection.execute('UPDATE tx_deadlock.accounts SET credits=credits+1 WHERE account_id=%s',(target,))


if __name__=='__main__':
    with closing(connect()) as a,closing(connect()) as b,closing(connect()) as observer:
        a.execute('CREATE SCHEMA IF NOT EXISTS tx_deadlock')
        a.execute('CREATE TABLE IF NOT EXISTS tx_deadlock.accounts(account_id integer PRIMARY KEY,credits integer NOT NULL CHECK(credits>=0))')
        a.execute('TRUNCATE tx_deadlock.accounts')
        a.execute('INSERT INTO tx_deadlock.accounts VALUES (1,10),(2,10)')
        a.execute('BEGIN')
        b.execute('BEGIN')
        a.execute('UPDATE tx_deadlock.accounts SET credits=credits-1 WHERE account_id=1')
        b.execute('UPDATE tx_deadlock.accounts SET credits=credits-1 WHERE account_id=2')
        with ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(finish,a,2)
            try:
                wait_blocked(observer,a.info.backend_pid,b.info.backend_pid)
                outcome_b=finish(b,1)
            finally:
                b.execute('ROLLBACK')
            outcome_a=future.result(timeout=5)
        assert sorted((outcome_a,outcome_b))==['40P01','committed']
        assert scalar(observer,'SELECT sum(credits) FROM tx_deadlock.accounts')==20
        balances=observer.execute('SELECT credits FROM tx_deadlock.accounts ORDER BY account_id').fetchall()
        assert balances in ([(9,),(11,)],[(11,),(9,)])
        # A known aborted transfer is safe to re-run from its beginning.
        if outcome_a=='40P01':
            ordered_transfer(a,1,2)
        else:
            ordered_transfer(b,2,1)
        assert observer.execute('SELECT credits FROM tx_deadlock.accounts ORDER BY account_id').fetchall()==[(10,),(10,)]
        print('outcomes:',outcome_a,outcome_b)
        print('PASS: observed first wait, deadlock victim, aborted state, rollback, whole-transfer retry')
```

```bash
.venv/bin/python deadlock_check.py
```

The executed schedule produced one committed transaction and one 40P01 victim. The failed-state check, balance conservation, and whole-transfer retry all passed. Which participant is chosen is intentionally not asserted. This is a controlled two-transaction reproduction, not a statistical measurement of deadlock frequency or production retry throughput.

To investigate a real occurrence, capture the server's deadlock report and correlate transaction boundaries and statement phases with the resources each path owns and requests. A query that appears innocuous in isolation can be the second edge of a larger cycle. An ordinary waiting-backend snapshot is useful evidence but can miss a cycle that detection has already broken.

## 3.4.4.6 Try removing an edge rather than guessing a sleep

**Exercise 1.** Add a random sleep between each transaction's first and second update. Has that removed the deadlock possibility?

**Solution.** No. It changes scheduling and may reduce or increase the chance of overlap, but both transactions can still hold one resource while requesting the other. Remove the conflicting acquisition order or change the coordination protocol; treat retry delay as contention management, not a correctness proof.

**Exercise 2.** The victim retries only its final credit. Why can balances become wrong?

**Solution.** Its earlier debit was part of the aborted transaction. Replaying only the credit would create a credit without its matching debit. The retry boundary must match the original business transaction.

**Exercise 3.** A lock timeout fires before the detector examines a wait. Is the timeout evidence of a cycle?

**Solution.** No. The holder could simply be slow. Distinguish timeout and deadlock conditions, inspect the wait relationships, and classify the actual database error instead of treating every busy row as a deadlock.

## 3.4.4.7 Closing thought

A deadlock is a cycle in resource ownership, not a verdict that one SQL statement was intrinsically bad. Make acquisition order deliberate, and make the whole aborted decision the unit of recovery.

## Sources

- PostgreSQL 18, [Explicit Locking](https://www.postgresql.org/docs/18/explicit-locking.html). Supports deadlock cycles, detection, consistent ordering, and transaction-level recovery.
- PostgreSQL 18, [Lock Management](https://www.postgresql.org/docs/18/runtime-config-locks.html). Defines deadlock_timeout, its default and purpose, separately from an overall wait limit.
- PostgreSQL 18, [Serialization Failure Handling](https://www.postgresql.org/docs/18/mvcc-serialization-failure-handling.html) and [Error Codes](https://www.postgresql.org/docs/18/errcodes-appendix.html). Support structured 40P01 classification, failed-state interpretation, and whole-transaction retry qualifications. The schedule and balances were executed locally.

Verified on: 2026-12-12

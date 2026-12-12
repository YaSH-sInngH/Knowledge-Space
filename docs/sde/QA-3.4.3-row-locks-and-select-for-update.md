<a id="topic-3-4-3"></a>

# 3.4.3 Row locks and SELECT FOR UPDATE

Two processing requests each want seven of an account's ten credits. A normal read can tell both that ten are available. The service needs a point where one writer waits, then makes its decision using the state left by the first.

A row lock coordinates access to an existing row. We will hold one deliberately, observe a real blocked backend, then watch the waiting writer discover that only three credits remain. A queue variation will expose the different meanings of waiting, failing immediately, and skipping busy work.

**Scope:** [3.4.3](README.md#topic-3-4-3): locking reads, transaction scope, automatic write locks, NOWAIT, SKIP LOCKED, observation, and limits. Prerequisites are [3.4.1](QA-3.4.1-acid.md#topic-3-4-1) and [3.4.2](QA-3.4.2-isolation-levels.md#topic-3-4-2). Save their lab.py helper beside this script and retain the disposable LESSON_DSN setup. Executed checks use PostgreSQL 18.1, Psycopg 3.3.10, and CPython 3.13.11.

## 3.4.3.1 Put the decision inside the lock's lifetime

SELECT FOR UPDATE reads selected rows and takes row locks that conflict with other writers and conflicting locking reads. Keep the transaction open while deriving and applying the protected change. If a locking SELECT runs alone in autocommit and its transaction ends before the next statement, the later calculation has no continuing protection from that lock.

The fixture's A transaction selects account 1 FOR UPDATE and sees ten. B's conditional debit then tries to update that row. UPDATE already takes an appropriate row lock; it must wait for A's conflicting lock even though B did not first issue SELECT FOR UPDATE.

```text
A: BEGIN; lock account 1; read 10
B: attempt conditional debit -> waits for A
A: debit 7; COMMIT
B: recheck available credits = 3 -> no match
```

The recheck matters. Under Read Committed, after a competing updater commits, PostgreSQL can reevaluate the waiting UPDATE's predicate against the updated row. B's `credits>=7` is false, so RETURNING supplies no row and B spends nothing. The final balance is three, not negative.

For this single conditional debit, an extra locking SELECT is unnecessary: the UPDATE predicate itself is the concise mechanism developed in 3.4.1. We use A's explicit lock to make waiting visible and to teach the building block needed when a decision genuinely spans a protected read and later writes. Do not add locking reads to every endpoint merely because they sound safer.

## 3.4.3.2 Distinguish blocking a writer from blocking an ordinary reader

An observer's ordinary SELECT reads ten while A holds its lock and again while A's debit is uncommitted. It does not wait for this row lock; PostgreSQL can read the older committed version. After A commits, a new observer statement reads three.

This does not mean SELECT can never wait: table-level locks, I/O, and other operations can still matter. It means a row's FOR UPDATE lock is not a universal ban on reading its earlier committed contents. Isolation controls the visible version; row-lock conflicts control particular competing operations.

FOR UPDATE is a strong row-lock mode. PostgreSQL also provides FOR NO KEY UPDATE, FOR SHARE, and FOR KEY SHARE with different conflict sets. Ordinary writes choose suitable modes automatically; non-key updates need not always demand the strongest locking read. Use the documented conflict matrix when foreign-key references or shared reads are part of the design rather than guessing from a mode's name.

Locks normally remain until transaction end. Rollback releases the transaction's locks as well as discarding its changes. Keep that lifetime bounded; a connection left idle in an open transaction can keep other work waiting even while it uses little CPU. The pool's checkout timeout is not the same thing as the database's lock wait timeout.

## 3.4.3.3 Choose what a busy row means to the caller

| Locking choice | Behavior for a conflicting locked row | Suitable interpretation |
| --- | --- | --- |
| Ordinary FOR UPDATE | Waits, subject to deadlines | Need this row and can wait briefly |
| FOR UPDATE NOWAIT | Raises a lock-unavailable error | Report busy instead of waiting for this row |
| FOR UPDATE SKIP LOCKED | Omits the busy row | Choose another eligible work item |

In the test, NOWAIT raises 55P03, lock_not_available, while A owns the row. This is a structured database error, not automatically an HTTP response. If it occurs inside an explicit transaction, the caller must recover its transaction state before continuing; a fresh autocommit statement in the observer avoids leaving an aborted explicit transaction in this demonstration.

SKIP LOCKED intentionally gives an incomplete view. The queue contains jobs 1 and 2, both queued. A locks job 1. B asks for the first queued job with SKIP LOCKED and receives job 2. It changes that job to running before committing, so another cooperating claimant no longer finds it under the queued predicate.

```sql
SELECT job_id FROM tx_locks.jobs
WHERE state='queued' ORDER BY job_id LIMIT 1
FOR UPDATE SKIP LOCKED;
```

That is useful for competing queue consumers, not for a report claiming to list every queued job. A persistently locked item can be passed over repeatedly. Once the claim transaction commits, its lock is gone: executing a long model call afterward needs a separate running/lease/recovery protocol if crashed workers must be reclaimed. Row locking alone does not provide exactly-once processing.

## 3.4.3.4 Do not lock a row that does not exist

A locking SELECT that finds no account or job locks no matching row. It does not generally reserve the missing identity or prevent another transaction from inserting a matching row. [3.4.6](README.md#topic-3-4-6) uses unique constraints for that creation race.

Likewise, locking a few existing rows does not automatically protect an arbitrary aggregate or changing set against every new member. Identify the exact shared facts the rule depends on. The two-worker predicate in 3.4.2 needs a complete coordination protocol, not a casual FOR UPDATE attached to a count. Tenant scoping and authorization also remain required; locks coordinate the rows the statement actually targets.

When several rows must be locked, choose a consistent order and keep the transaction short. Acquiring one resource while waiting for another can form a cycle. [3.4.4](README.md#topic-3-4-4) develops that failure as a deadlock rather than treating every wait as the same condition.

## 3.4.3.5 Execute and observe the wait

Save locks_check.py. It creates separate scratch account and job tables. The single worker thread owns connection B while attempting its debit; the main thread uses A, and an observer polls pg_blocking_pids through lab.wait_blocked. That polling has a deadline and confirms that B is actually waiting for A's backend before the main thread changes the balance. A fixed sleep alone would not establish that ordering.

attempt_charge wraps the conditional UPDATE in its own transaction and fetches its returned row. After A commits, the future returns None, proving that the condition rejected the updated balance. The cleanup path rolls back A if an observation fails, preventing the example from leaving B blocked indefinitely. The lab helper also applies statement and lock timeouts.

The second experiment holds job 1, claims job 2 through the exact queue SELECT above, updates its state inside the same transaction, and verifies the committed states. It does not claim a production-ready queue implementation.

```python file=locks_check.py
from concurrent.futures import ThreadPoolExecutor
from lab import connect,scalar,closing,wait_blocked
from psycopg.errors import LockNotAvailable


def attempt_charge(connection):
    with connection.transaction():
        return connection.execute('''UPDATE tx_locks.accounts SET credits=credits-7
            WHERE account_id=1 AND credits>=7 RETURNING credits''').fetchone()


if __name__=='__main__':
    with closing(connect()) as a,closing(connect()) as b,closing(connect()) as observer:
        a.execute('CREATE SCHEMA IF NOT EXISTS tx_locks')
        a.execute('CREATE TABLE IF NOT EXISTS tx_locks.accounts(account_id integer PRIMARY KEY,credits integer NOT NULL CHECK(credits>=0))')
        a.execute('CREATE TABLE IF NOT EXISTS tx_locks.jobs(job_id integer PRIMARY KEY,state text NOT NULL)')
        a.execute('TRUNCATE tx_locks.accounts,tx_locks.jobs')
        a.execute('INSERT INTO tx_locks.accounts VALUES (1,10)')
        a.execute("INSERT INTO tx_locks.jobs VALUES (1,'queued'),(2,'queued')")
        a.execute('BEGIN')
        assert scalar(a,'SELECT credits FROM tx_locks.accounts WHERE account_id=1 FOR UPDATE')==10
        assert scalar(observer,'SELECT credits FROM tx_locks.accounts WHERE account_id=1')==10
        try:
            observer.execute('SELECT credits FROM tx_locks.accounts WHERE account_id=1 FOR UPDATE NOWAIT')
        except LockNotAvailable as error:
            assert error.sqlstate=='55P03'
        else:
            raise AssertionError('NOWAIT acquired the held row')
        with ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(attempt_charge,b)
            try:
                wait_blocked(observer,b.info.backend_pid,a.info.backend_pid)
                a.execute('UPDATE tx_locks.accounts SET credits=credits-7 WHERE account_id=1')
                assert scalar(observer,'SELECT credits FROM tx_locks.accounts WHERE account_id=1')==10
                a.execute('COMMIT')
            finally:
                a.execute('ROLLBACK')  # harmless if commit already finished
            assert future.result(timeout=5) is None
        assert scalar(observer,'SELECT credits FROM tx_locks.accounts WHERE account_id=1')==3
        a.execute('BEGIN')
        assert scalar(a,"SELECT job_id FROM tx_locks.jobs WHERE state='queued' ORDER BY job_id LIMIT 1 FOR UPDATE")==1
        with b.transaction():
            claimed=scalar(b,"SELECT job_id FROM tx_locks.jobs WHERE state='queued' ORDER BY job_id LIMIT 1 FOR UPDATE SKIP LOCKED")
            assert claimed==2
            b.execute("UPDATE tx_locks.jobs SET state='running' WHERE job_id=%s",(claimed,))
        a.execute('ROLLBACK')
        assert scalar(observer,"SELECT state FROM tx_locks.jobs WHERE job_id=1")=='queued'
        assert scalar(observer,"SELECT state FROM tx_locks.jobs WHERE job_id=2")=='running'
        print('PASS: normal read, NOWAIT, observed blocking, updated-predicate recheck, SKIP LOCKED claim')
```

```bash
.venv/bin/python locks_check.py
```

Using the exported LESSON_DSN from 3.4.1, checks passed for ordinary-reader behavior, NOWAIT, observed blocking, Read Committed predicate rechecking, final balance three, and the SKIP LOCKED claim. These are controlled two-connection schedules plus an observer, not a load test or a claim about another isolation level. Repeatable Read and Serializable can reject conflicting changes rather than behave like this Read Committed schedule.

## 3.4.3.6 Try changing the protected operation

**Exercise 1.** Remove `credits>=7` from B's UPDATE but keep the transaction. Does the row lock itself enforce sufficient credit?

**Solution.** No. B waits, then can attempt to subtract seven from three. The nonnegative CHECK rejects that invalid write, but the application has lost its intended conditional "not enough credit" path. Locking and business predicates supply different properties.

**Exercise 2.** Use SKIP LOCKED for an account-balance report. Why can an empty result be misleading?

**Solution.** The account can exist but be temporarily omitted because it is locked. An empty report is then not proof of absence or zero balance. Choose skip semantics only when omitting busy rows is part of the contract.

**Exercise 3.** Commit after the locking SELECT and call the model before updating the account. What protects the later update from intervening writers?

**Solution.** Nothing from that earlier row lock remains. Redesign the workflow with a short reservation transaction, a later validation/version step, or another explicit protocol. Holding a transaction through a slow remote call is not a free alternative either.

## 3.4.3.7 Closing thought

A row lock protects a particular resource for a particular transaction lifetime. Make the resource, the decision, and the busy-row policy explicit, then verify the wait rather than assuming it occurred.

## Sources

- PostgreSQL 18, [Explicit Locking](https://www.postgresql.org/docs/18/explicit-locking.html). Supports conflict modes, row-versus-table distinctions, lock lifetime, and deadlock considerations.
- PostgreSQL 18, [SELECT](https://www.postgresql.org/docs/18/sql-select.html) and [Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html). Support NOWAIT/SKIP LOCKED semantics and Read Committed updated-row predicate rechecks.
- PostgreSQL 18, [System Information Functions](https://www.postgresql.org/docs/18/functions-info.html). Supports backend identity and pg_blocking_pids used to verify the controlled schedule. Observed outcomes came from the executed fixture.

Verified on: 2026-12-12

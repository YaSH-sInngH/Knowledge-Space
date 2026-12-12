<a id="topic-3-11-2"></a>
# 3.11.2 Compare isolation and locking fixes

The wallet incident now has a reproducible cause. A proposed patch adds `FOR UPDATE`; another raises the transaction isolation level; a third changes the UPDATE expression. You are responsible for choosing a repair and explaining what callers experience when two purchases collide.

Continue [3.11.1's wallet drill](QA-3.11.1-reproduce-a-lost-update-or-write-skew-case.md#topic-3-11-1), keeping its reconciliation rule: balance equals 20 minus committed job costs. This page covers [3.11.2](README.md#topic-3-11-2), with [3.4.3 row locks](QA-3.4.3-row-locks-and-select-for-update.md#topic-3-4-3) as a prerequisite. The scenario is hypothetical; the concurrency outcomes below were measured in the disposable fixture.

## 3.11.2.1 Make the acceptance test harder

First attempt the comparison yourself. Preserve both purchases when costs are 7 and 5. When costs are 17 and 5, admit only one: a nonnegative balance alone is insufficient if a job can commit without its deduction. For each repair, identify the transaction boundary, the point at which a decision becomes valid, and whether the loser waits, retries, or receives an affordability rejection.

A useful control is the failed implementation from 3.11.1. Keep it unchanged and run the same reconciliation query against the repaired versions. Otherwise a patch can appear correct because its test no longer expresses the original requirement.

We will distinguish an affordability rejection from a concurrency conflict. The former says the current account cannot pay. The latter says a decision must be reconsidered because its evidence changed. Retrying a concurrency conflict may reveal sufficient funds; retrying an unaffordable purchase without a deposit does not create funds.

## 3.11.2.2 Move subtraction beside the current balance

For one wallet row, the simplest repair is to express the operation rather than the stale result:

```sql
UPDATE wallet SET balance=balance-5
WHERE id=1 AND balance>=5
RETURNING balance;
```

The expression subtracts from the row that PostgreSQL actually updates. The condition combines the affordability check with that update. After A deducts 17, B must evaluate affordability against 3 rather than its earlier expectation of 20. Under Read Committed, a conflicting updater waits and rechecks its search condition against the updated row. With 3 less than 5, B receives no returned row.

The Python decision becomes this partial fragment:

```python
row = db.execute(
    'UPDATE wallet SET balance=balance-%s '
    'WHERE id=1 AND balance>=%s RETURNING balance',
    (cost, cost),
).fetchone()
if row is None:
    return False
```

`fetchone()` returns `None` when there is no matching result row. Only after obtaining a row should the transaction insert the job. Keeping both writes in one transaction ensures an insertion error rolls back the deduction. This does not by itself deduplicate a purchase submitted again after a client loses a commit response; request identity and a uniqueness rule remain separate requirements.

For a more elaborate calculation, lock the row before reading it. `SELECT ... FOR UPDATE` reserves the selected row against conflicting writers until the transaction ends. A holds the lock while calculating; B waits before obtaining the balance on which it will decide. Computing first and locking afterward would leave the stale calculation intact.

```text
Step   A                          B
1      lock; read 20
2                                 request lock; wait
3      deduct 17; insert job 1    still waiting
4      COMMIT; release lock
5                                 lock granted; read 3
6                                 reject; end transaction
```

In this diagram the lock governs one database row. It does not protect an unrelated row, an external API, or an unrepresented business condition. Consistent lock ordering is still needed when transactions touch several wallets to avoid deadlocks.

## 3.11.2.3 Detect a stale decision when holding a lock is unsuitable

Suppose a decision includes expensive work that should not hold a database transaction open. Store a version counter beside the balance. Both callers read `(20,0)`. A stores 13 and advances the version to 1, conditional on version 0 still matching. B's attempt using version 0 changes zero rows, so B discards its calculated 15.

The conditional write is the next construction fragment:

```python
row = db.execute(
    'UPDATE wallet SET balance=%s,version=version+1 '
    'WHERE id=1 AND version=%s RETURNING balance',
    (balance-cost, expected_version),
).fetchone()
```

`expected_version` remembers the version read with `balance`. The assignment advances the version only if that remembered value still matches. At most one competing update using version zero can succeed. Do not insert the second job when `row` is `None`; abandon that attempt before reconsidering it.

A fresh transaction reads `(13,1)`, computes 8, and attempts a conditional update against version 1. The retry repeats the read, affordability check, update, and job insertion. A new snapshot with an old Python result would repeat the mistake. This protocol requires every writer of the protected state to advance its version; an administrative writer that bypasses it can defeat the premise.

Stronger isolation offers a different signal. PostgreSQL Repeatable Read rejects this particular conflicting update, as does Serializable, with SQLSTATE `40001`, the code for a serialization failure. Roll back the failed transaction before using the connection again. The application must retry the entire decision using fresh reads. Serializable additionally addresses nonserializable patterns involving different rows; Repeatable Read rejecting our same-row conflict does not establish that it prevents write skew.

| Mechanism | Where the decision is protected | Collision in this drill |
|---|---|---|
| Conditional arithmetic | Predicate and expression in UPDATE | Wait, then update or reject |
| Read with row lock | Lock acquired before reading | Wait before deciding |
| Version predicate | Expected version in UPDATE | Zero rows; reconsider |
| Stronger isolation | Database transaction conflict checks | `40001`; roll back and reconsider |

None of these automatically authorizes external side effects to be repeated. A real retry loop also needs bounded attempts, a deadline, and a plan for exhausted retries. The reference deliberately injects one conflict and performs one fresh retry so its outcome stays inspectable. The checker now runs costs 7 and 5, then 17 and 5, for every mechanism. Each run checks exact job identities and costs as well as the reconciled balance. In the second case, a retry must reach an ordinary affordability rejection; another concurrency signal is not a completed business decision.

## 3.11.2.4 Execute the comparison and inspect the wait

Use the exact `scale_lab.py` from [3.11.1](QA-3.11.1-reproduce-a-lost-update-or-write-skew-case.md#topic-3-11-1) beside this file. Setup and tested versions are the same: local Docker, PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10. Run `python fixes.py`.

The fresh optimistic attempt uses three outcomes: `True` for an accepted purchase, `False` for insufficient funds, and `None` if its version became stale again. These outcomes are distinct even though both `False` and `None` test as false in an ordinary `if`. The checker uses `is` to verify which outcome occurred. A caller receiving `None` would need another bounded attempt or an explicit conflict response.

The affordability branch comes before another deduction:

```python
balance, version = db.execute(
    'SELECT balance,version FROM wallet WHERE id=1'
).fetchone()
if balance < cost:
    return False
```

This construction fragment begins `version_charge`'s transaction. After a first cost of 7 it reads `(13,1)` and proceeds toward 8. After a first cost of 17 it reads `(3,1)` and returns False without changing the wallet or inserting job 2. The version predicate still checks for another change between this read and the subsequent UPDATE.

For an isolation-based retry, `snapshot_charge` starts a new transaction and sets the same isolation level before its first data read. It repeats the affordability decision and both writes. A further `40001` propagates rather than being mislabeled as insufficient funds. The controlled schedule causes exactly one such conflict; a service needs the bounded retry policy discussed above.

The helper `charge` returns success only after both deduction and job insertion are inside its transaction. In the waiting experiment A already has an explicit transaction open. Psycopg's nested transaction block therefore uses a savepoint, a rollback boundary within the outer transaction, and A retains its lock until the outer COMMIT.

A worker thread runs B while the main thread observes it through a third connection. `pg_blocking_pids` reports sessions blocking B; the assertion checks that A's backend process is one of them. The short polling sleep merely yields between observations. The actual blocking relationship supplies the evidence. A deadline prevents an unexpected schedule from hanging the lesson.

```python file=fixes.py
from concurrent.futures import ThreadPoolExecutor
import time
import psycopg
from scale_lab import ScaleLab, scalar


def reset(db):
    db.execute('DROP TABLE IF EXISTS jobs,wallet')
    db.execute('CREATE TABLE wallet(id integer PRIMARY KEY,balance integer NOT NULL CHECK(balance>=0),version integer NOT NULL)')
    db.execute('CREATE TABLE jobs(id integer PRIMARY KEY,cost integer NOT NULL)')
    db.execute('INSERT INTO wallet VALUES(1,20,0)')


def charge(db,job,cost,locked=False):
    with db.transaction():
        if locked:
            balance = scalar(db,'SELECT balance FROM wallet WHERE id=1 FOR UPDATE')
            if balance < cost:
                return False
            row = db.execute('UPDATE wallet SET balance=%s WHERE id=1 RETURNING balance', (balance-cost,)).fetchone()
        else:
            row = db.execute('UPDATE wallet SET balance=balance-%s WHERE id=1 AND balance>=%s RETURNING balance', (cost,cost)).fetchone()
        if row is None:
            return False
        db.execute('INSERT INTO jobs VALUES(%s,%s)', (job,cost))
        return True


def verify(db,expected):
    balance = scalar(db,'SELECT balance FROM wallet')
    spent = scalar(db,'SELECT coalesce(sum(cost),0) FROM jobs')
    assert balance == 20-spent == expected


def version_charge(db,job,cost):
    with db.transaction():
        balance,version = db.execute('SELECT balance,version FROM wallet WHERE id=1').fetchone()
        if balance < cost:
            return False
        row = db.execute('UPDATE wallet SET balance=%s,version=version+1 WHERE id=1 AND version=%s RETURNING balance', (balance-cost,version)).fetchone()
        if row is None:
            return None  # Conflict: caller must reconsider, not report success.
        db.execute('INSERT INTO jobs VALUES(%s,%s)', (job,cost))
        return True


def snapshot_charge(db,job,cost,isolation):
    # Only the two fixed isolation strings below are passed by this fixture.
    with db.transaction():
        db.execute('SET TRANSACTION ISOLATION LEVEL '+isolation)
        balance = scalar(db,'SELECT balance FROM wallet WHERE id=1')
        if balance < cost:
            return False
        db.execute('UPDATE wallet SET balance=%s WHERE id=1', (balance-cost,))
        db.execute('INSERT INTO jobs VALUES(%s,%s)', (job,cost))
        return True


def verify_jobs(db,first_cost,accepted):
    expected = [(1,first_cost)] + ([(2,5)] if accepted else [])
    assert db.execute('SELECT id,cost FROM jobs ORDER BY id').fetchall() == expected
    verify(db,20-first_cost-(5 if accepted else 0))


with ScaleLab() as lab:
    db,a,b = lab.db,lab.connect(),lab.connect()
    for locked in (False,True):
        for first_cost in (7,17):
            reset(db)
            a.execute('BEGIN')
            # A's charge uses a savepoint until its outer COMMIT.
            assert charge(a,1,first_cost,locked)
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(charge,b,2,5,locked)
                deadline = time.monotonic()+1.5
                while not scalar(db,'SELECT %s=ANY(pg_blocking_pids(%s))', (a.info.backend_pid,b.info.backend_pid)):
                    if future.done():
                        future.result()
                        raise AssertionError('second charge did not wait')
                    assert time.monotonic()<deadline, 'lock wait not observed'
                    time.sleep(0.01)
                a.execute('COMMIT')
                accepted = future.result(timeout=3)
            assert accepted is (first_cost==7)
            verify_jobs(db,first_cost,accepted)
            print('row lock' if locked else 'conditional arithmetic',first_cost,'+5: observed wait; accepted:',accepted)

    for first_cost in (7,17):
        reset(db)
        a.execute('BEGIN'); b.execute('BEGIN')
        old_a = a.execute('SELECT balance,version FROM wallet').fetchone()
        old_b = b.execute('SELECT balance,version FROM wallet').fetchone()
        assert old_a[0]>=first_cost and old_b[0]>=5
        a.execute('UPDATE wallet SET balance=%s,version=version+1 WHERE id=1 AND version=%s', (old_a[0]-first_cost,old_a[1]))
        a.execute('INSERT INTO jobs VALUES(1,%s)', (first_cost,)); a.execute('COMMIT')
        stale = b.execute('UPDATE wallet SET balance=%s,version=version+1 WHERE id=1 AND version=%s RETURNING balance', (old_b[0]-5,old_b[1])).fetchone()
        assert stale is None
        b.execute('ROLLBACK')
        # Retry the whole decision with fresh balance and version.
        accepted = version_charge(b,2,5)
        assert accepted is (first_cost==7)
        verify_jobs(db,first_cost,accepted)
        print('version predicate',first_cost,'+5: stale write rejected; fresh decision:',accepted)

    for isolation in ('REPEATABLE READ','SERIALIZABLE'):
        for first_cost in (7,17):
            reset(db)
            a.execute('BEGIN ISOLATION LEVEL '+isolation)
            b.execute('BEGIN ISOLATION LEVEL '+isolation)
            seen_a = scalar(a,'SELECT balance FROM wallet')
            seen_b = scalar(b,'SELECT balance FROM wallet')
            assert seen_a>=first_cost and seen_b>=5
            a.execute('UPDATE wallet SET balance=%s', (seen_a-first_cost,))
            a.execute('INSERT INTO jobs VALUES(1,%s)', (first_cost,)); a.execute('COMMIT')
            try:
                b.execute('UPDATE wallet SET balance=%s', (seen_b-5,))
                b.execute('INSERT INTO jobs VALUES(2,5)'); b.execute('COMMIT')
            except psycopg.errors.SerializationFailure as error:
                assert error.sqlstate == '40001'
                b.execute('ROLLBACK')
            else:
                raise AssertionError('expected conflicting update to abort')
            accepted = snapshot_charge(b,2,5,isolation)
            assert accepted is (first_cost==7)
            verify_jobs(db,first_cost,accepted)
            print(isolation,first_cost,'+5: 40001; same-isolation retry:',accepted)
```

The executed comparison covered ten cases: two input pairs for each of conditional arithmetic, explicit row locking, version checking, Repeatable Read, and Serializable. Both locking paths observed a real wait for each input pair. The version paths detected a stale token; both isolation paths raised `40001`. Every fresh decision for costs 7 and 5 accepted both jobs and left 8. Every fresh decision for costs 17 and 5 rejected job 2 and left 3, with only job 1 stored.

The isolation retries preserve their original isolation levels. The version retry preserves its version predicate. Thus the comparison checks each repair's reconsideration behavior as well as its initial conflict signal. It does not exercise repeated collisions, client disconnects, or external effects.

## 3.11.2.5 Find where the chosen repair stops helping

Before reading the answer, change the requirement: at least one of two reviewer rows must remain active. Each transaction reads both rows and disables its own row. Would adding a version predicate only to the row being disabled protect the shared rule?

**Explanation:** both versions can still match because the transactions change different rows. Neither predicate records that the other reviewer must remain active. A shared guard row locked before checking both reviewers can serialize the decisions, provided every writer follows that protocol. Serializable transactions with full retry handling offer another approach. Merely naming an implementation “optimistic” or “locked” does not identify which business condition it protects.

As a substantial variation, adapt the checker to transfer credits between two wallets. Order row locks by wallet identity, reconcile the total, and roll back if the destination update fails. Explain why independent successful debits and credits would not satisfy the transfer contract.

**Solution reasoning:** start wallets 1 and 2 at 20 and 10. A transfer of 7 should end at 13 and 17, with the sum still 30. In one transaction, acquire both wallet locks in ascending ID order regardless of transfer direction. Only after both locks are held, read the source balance, reject an unaffordable amount, and perform the debit and credit. Reverse-direction transfers must follow the same lock order; ordering by “source first” would let them lock opposite rows and wait on each other.

Inject an exception after the debit but before the credit and allow it to escape the transaction block. Both balances must return to 20 and 10. Then test a successful transfer and an unaffordable transfer, checking each balance and the unchanged sum. Two separately committed writes can leave the sum at 23 when crediting fails; reconciliation detects the loss but does not make that split transaction acceptable. For the variation's scope, require distinct existing wallets and a positive amount; reject invalid inputs before changing either balance.


A repair earns trust when its protection matches the decision's scope. The useful comparison is not which mechanism sounds strongest, but what another transaction can change between the evidence you read and the action you commit.

## Sources

- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — Read Committed rechecking, Repeatable Read update conflicts, Serializable behavior, and whole-transaction retries.
- [PostgreSQL 18: Explicit Locking](https://www.postgresql.org/docs/18/explicit-locking.html) — row locks, lock lifetime, and deadlock considerations.
- [Psycopg 3: Transactions management](https://www.psycopg.org/psycopg3/docs/basic/transactions.html) — explicit transaction contexts, nested savepoints, and autocommit connections; exercised here with 3.3.10.
- [PostgreSQL 18: System Information Functions](https://www.postgresql.org/docs/18/functions-info.html) — `pg_blocking_pids` used to observe the blocker rather than infer waiting from timing.

Verified on: 2026-12-12

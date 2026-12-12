<a id="topic-3-4-1"></a>

# 3.4.1 ACID

The document service charges seven processing credits when it creates a job. Its first implementation commits the credit deduction, then inserts the job. A duplicate job ID makes the second statement fail. The customer has lost credits without receiving another job.

Both statements were valid SQL. The mistake was choosing a unit of commitment smaller than the business action. We will build that unit, then distinguish the promises it can make about failure, constraints, concurrent readers, and recovery.

**Scope:** [3.4.1 ACID](README.md#topic-3-4-1): atomicity, consistency, isolation, durability, explicit transaction ownership, and boundaries beyond the database. Prerequisites are [3.2.1 Constraints](QA-3.2.1-keys-and-constraints.md#topic-3-2-1) and [3.3.7 Connection pooling](QA-3.3.7-connection-pooling.md#topic-3-3-7). The hypothetical credit/job experiments use PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. They omit authentication, tenant routing, external processing, and production durability testing.

## 3.4.1.1 Choose the change that must succeed as a whole

The account starts with ten credits. A successful reservation costs seven and leaves three, with one recorded job. A failed reservation should leave neither a deduction nor a new job. A transaction groups those database changes into one commit decision. COMMIT accepts the unit; ROLLBACK discards its transactional changes.

Atomicity is the all-or-nothing property of that unit. It does not mean merely that each individual UPDATE executes atomically. If the application commits the deduction separately, a later job failure cannot roll that earlier commit back.

```text
BEGIN
  deduct credits: 10 -> 3
  insert job
        |
        +-- success -> COMMIT both
        |
        +-- failure -> ROLLBACK deduction and job
```

The job failure is useful evidence precisely because it happens after the deduction. A test that fails before any write would not demonstrate rollback of earlier work.

Our complete function owns its transaction and expects an idle connection. In the test client, autocommit=True keeps unrelated statements out of implicit transactions; entering connection.transaction() explicitly creates the business transaction. Calling the same helper inside an existing transaction can instead establish a nested savepoint, a rollback boundary within that outer transaction, rather than an independent commit. Do not silently change ownership when composing helpers.

## 3.4.1.2 Make the balance decision part of the write

The first statement does not merely read ten and calculate three in Python. It asks PostgreSQL to subtract cost only while sufficient credits remain:

```sql
UPDATE tx_acid.accounts SET credits=credits-7
WHERE account_id=1 AND credits>=7 RETURNING credits;
```

The predicate states the spending condition at the point of mutation. RETURNING supplies the new balance if a row qualified. In the Python function the bound cost appears twice: once as the amount subtracted, once as the minimum required balance. A missing returned row becomes an insufficient-credit error and escapes the transaction context.

In the helper, fetchone returns a row tuple or None. A successful seven-credit deduction produces remaining=(3,), whose first element is the balance the function will eventually return. The no-row branch stops before inserting a job:

```python
# Partial reserve body; remaining is the UPDATE result.
if remaining is None:
    raise ValueError('insufficient credits')
connection.execute('INSERT INTO tx_acid.jobs VALUES (%s,1,%s)',(job_id,cost))
```

The exception leaves the owning context; the insert is reached only after a qualifying debit. Both operations still belong to that same transaction.

The next statement inserts the job and its positive cost. If that insert fails because the job ID already exists, the exception leaves the owning context and the earlier subtraction rolls back. The function returns its remembered new balance only after the context has exited successfully. Returning from before the transaction's final outcome would give the caller the wrong point at which to announce success.

## 3.4.1.3 Distinguish valid data from valid business behavior

Consistency means preserving the rules defining a valid database state across committed transactions. The database can enforce rules it knows: credits are NOT NULL and nonnegative, a job cost is positive, the account reference exists, and job identity is unique. An invalid UPDATE is rejected even if a programmer forgot to validate it first.

The database does not infer every business rule from the word transaction. It does not know the correct quoted cost, whether a user may spend this account's credits, or whether the model call should have been free. A program can consistently execute the wrong policy. Constraints, authorization, and correct transactional logic cooperate; ACID does not supply omitted requirements.

The test resets the starting balance between independent experiments to provoke specific failures. Those fixture resets are not part of the reservation API or evidence that the whole test transcript maintains a conserved accounting ledger. Each reservation's change is the unit under investigation.

## 3.4.1.4 Observe a commit from another connection

Isolation governs how concurrent transactions interact. In PostgreSQL's default Read Committed mode, an ordinary SELECT does not see another connection's uncommitted deduction. Our writer changes ten to nine inside an open transaction: it sees its own nine, while a second connection still reads ten. After commit, that observer's next SELECT reads nine.

This does not promise that all statements in the observer's transaction see one frozen view. Read Committed selects a snapshot, a view of committed row versions, for each ordinary statement. Another transaction can commit between statements. [3.4.2](README.md#topic-3-4-2) develops the resulting anomalies and stronger levels.

Isolation also does not mean all requests run one at a time. The database permits useful overlap while applying its configured visibility, locking, and conflict rules. Choosing a transaction without considering isolation can leave a multi-row business rule vulnerable even when each transaction is individually atomic.

## 3.4.1.5 Ask what an acknowledged commit survives

Durability concerns committed changes surviving the failures covered by the system's storage and configuration contract. PostgreSQL uses write-ahead logging, WAL: WAL records describing changes are persisted before the corresponding changed data pages are written, allowing recovery to redo committed changes not yet reflected in table files. Commit need not flush every changed table page individually.

With normal synchronous commit behavior, acknowledgment waits for the required WAL persistence. synchronous_commit=off changes that promise: a recent acknowledged transaction can be lost in a crash before its WAL is flushed. fsync and the storage system's honoring of persistence requests also matter. An acknowledgment does not automatically imply remote-replica durability, survival of loss of the only disk, or recoverable backups.

The script observes fsync=on and synchronous_commit=on, but its container stores the database on temporary memory-backed storage. It therefore cannot establish power-loss durability. No crash, filesystem, replica, or backup-recovery experiment is claimed. Settings inspection is not a substitute for testing the failure boundary a real deployment promises.

A network failure around COMMIT creates a separate client problem: the caller may not know whether the transaction committed. It is not sound to assume every connection error means rollback and repeat a charge blindly. [3.4.6](README.md#topic-3-4-6) develops stable request identity and conflict handling.

## 3.4.1.6 Build the runnable reservation and failure checks

Save this shared lab.py helper beside the scripts in 3.4. It connects only through the explicitly supplied LESSON_DSN, uses autocommit outside explicit transaction blocks, and bounds connection, statement, and lock waits. scalar reads the single result value. wait_blocked will be used in later units to observe an actual lock wait rather than assume a thread has reached it.

```python file=lab.py
import os
import time
from contextlib import closing
import psycopg


def connect():
    return psycopg.connect(os.environ['LESSON_DSN'],autocommit=True,
        connect_timeout=3,options='-c statement_timeout=6000 -c lock_timeout=4000')


def scalar(connection,statement,parameters=()):
    return connection.execute(statement,parameters).fetchone()[0]


def wait_blocked(observer,waiter_pid,blocker_pid,timeout=2):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        blockers=scalar(observer,'SELECT pg_blocking_pids(%s)',(waiter_pid,))
        if blocker_pid in blockers:
            return
        time.sleep(0.005)
    raise AssertionError('expected lock wait was not observed')
```

The reservation program below progressively implements the two decisions already derived: conditional debit, then job insertion. Its focused checks cover success, overspend rejection, a second-step duplicate failure, a direct negative-balance constraint failure, and another connection's before/after visibility. Unexpected successes cause an assertion instead of being silently accepted. Save acid_check.py:

```python file=acid_check.py
from lab import connect,scalar,closing
from psycopg.errors import CheckViolation,UniqueViolation


def reserve(connection,job_id,cost):
    # Caller supplies an idle connection; this function owns the transaction.
    with connection.transaction():
        remaining=connection.execute('''UPDATE tx_acid.accounts SET credits=credits-%s
            WHERE account_id=1 AND credits>=%s RETURNING credits''',(cost,cost)).fetchone()
        if remaining is None:
            raise ValueError('insufficient credits')
        connection.execute('INSERT INTO tx_acid.jobs VALUES (%s,1,%s)',(job_id,cost))
    return remaining[0]


if __name__=='__main__':
    with closing(connect()) as c:
        c.execute('CREATE SCHEMA IF NOT EXISTS tx_acid')
        c.execute('''CREATE TABLE IF NOT EXISTS tx_acid.accounts (
            account_id integer PRIMARY KEY,credits integer NOT NULL CHECK(credits>=0))''')
        c.execute('''CREATE TABLE IF NOT EXISTS tx_acid.jobs (
            job_id integer PRIMARY KEY,account_id integer NOT NULL REFERENCES tx_acid.accounts,
            cost integer NOT NULL CHECK(cost>0))''')
        c.execute('TRUNCATE tx_acid.jobs,tx_acid.accounts')
        c.execute('INSERT INTO tx_acid.accounts VALUES (1,10)')
        assert reserve(c,1,7)==3
        try:
            reserve(c,2,4)
        except ValueError:
            pass
        else:
            raise AssertionError('overspending accepted')
        c.execute('UPDATE tx_acid.accounts SET credits=10 WHERE account_id=1')
        try:
            reserve(c,1,7)
        except UniqueViolation:
            pass
        else:
            raise AssertionError('duplicate job accepted')
        assert scalar(c,'SELECT credits FROM tx_acid.accounts WHERE account_id=1')==10
        assert scalar(c,'SELECT count(*) FROM tx_acid.jobs')==1
        try:
            with c.transaction():
                c.execute('UPDATE tx_acid.accounts SET credits=-1 WHERE account_id=1')
        except CheckViolation:
            pass
        else:
            raise AssertionError('negative balance accepted')
        with closing(connect()) as observer:
            with c.transaction():
                c.execute('UPDATE tx_acid.accounts SET credits=9 WHERE account_id=1')
                assert scalar(c,'SELECT credits FROM tx_acid.accounts WHERE account_id=1')==9
                assert scalar(observer,'SELECT credits FROM tx_acid.accounts WHERE account_id=1')==10
            assert scalar(observer,'SELECT credits FROM tx_acid.accounts WHERE account_id=1')==9
        print('PASS: reserve, overspend, second-step rollback, CHECK, committed visibility')
        print('settings:',scalar(c,'SHOW fsync'),scalar(c,'SHOW synchronous_commit'))
```

For this and subsequent 3.4 experiments, create a local virtual environment and an empty disposable PostgreSQL container with a shared Unix socket:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install 'psycopg[binary]==3.3.10'
transaction_work=$(mktemp -d)
mkdir "$transaction_work/socket"
chmod 777 "$transaction_work/socket"
docker run --rm -d --network none --name sde-chapter34 \
  --tmpfs /var/lib/postgresql \
  -v "$transaction_work/socket:/var/run/postgresql" \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18
docker exec sde-chapter34 pg_isready -U postgres
export LESSON_DSN="host=$transaction_work/socket user=postgres dbname=postgres"
.venv/bin/python acid_check.py
```

Repeat readiness until it reports accepting connections before running Python. The permissive socket mode and trust authentication are confined to this local temporary fixture; no TCP port is published. The local image ran PostgreSQL 18.1, while the mutable tag can change. Scripts create and reset their own named scratch tables, so do not point them at a service database. The administrator fixture login does not establish application authorization or RLS behavior.

All focused checks passed, and the observed settings were on/on. The complete function uses bound parameters; the literal SQL above is its seven-credit walkthrough and was exercised by the function. The Psycopg transaction context handles rollback before the surrounding exception handler inspects state. Do not suppress the error inside the transaction block merely to turn it into a success response.

## 3.4.1.7 Keep external effects outside an invented guarantee

A committed job row is not a completed model request. Calling a remote model or publishing a queue message inside a SQL transaction does not make that remote action roll back when SQL fails. Committing first and crashing before publication creates another gap. A durable handoff pattern such as [4.8.1 Transactional outbox](README.md#topic-4-8-1) addresses that different boundary; it does not arise automatically from BEGIN.

**Exercise 1.** The job insert fails after a debit, but the handler catches the exception inside the transaction context and exits normally. What part of the reasoning has been lost?

**Solution.** The transaction owner must observe failure or receive an explicit rollback decision. PostgreSQL SQL errors can leave a transaction aborted, but an application exception does not universally imply that server state. Preserve the intended failure boundary rather than relying on accidental error behavior.

**Exercise 2.** A developer sees on/on settings and calls the temporary fixture durable against machine power loss. What evidence is missing?

**Solution.** The database is memory-backed, and the experiment never exercises the relevant storage failure or recovery. Durability is a deployment contract, not a conclusion from a setting's name. Verify storage, persistence configuration, and the required recovery scenario.

## 3.4.1.8 Closing thought

A transaction makes a chosen database action one decision; it does not choose the business action for you. Draw that boundary first, then state precisely what failure, concurrency, and recovery properties it must preserve.

## Sources

- PostgreSQL 18, [Transactions tutorial](https://www.postgresql.org/docs/18/tutorial-transactions.html), [Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html), and [Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html). Support transaction grouping, enforced validity rules, and visibility qualifications.
- PostgreSQL 18, [Write-Ahead Logging](https://www.postgresql.org/docs/18/wal-intro.html), [Asynchronous Commit](https://www.postgresql.org/docs/18/wal-async-commit.html), and [WAL settings](https://www.postgresql.org/docs/18/runtime-config-wal.html). Support durability mechanisms and configuration-dependent acknowledgment boundaries, not a claim that the temporary fixture was crash-tested.
- Psycopg 3.3.10, [Transaction management documentation](https://github.com/psycopg/psycopg/blob/3.3.10/docs/basic/transactions.rst). Supports explicit contexts, autocommit, nested savepoints, and exception-driven transaction outcomes used by the executed code.

Verified on: 2026-12-12

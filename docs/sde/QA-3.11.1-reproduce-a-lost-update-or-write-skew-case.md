<a id="topic-3-11-1"></a>
# 3.11.1 Reproduce a lost-update or write-skew case

Two document-processing jobs complete successfully. Their account started with 20 credits; the jobs cost 7 and 5. The account now shows 15. No transaction failed, no balance became negative, and both job records exist. Five plus seven credits were purchased with a deduction of only five.

This hypothetical incident is your first drill: produce the discrepancy deliberately, preserve enough evidence to explain it, and distinguish a concurrency failure from an arithmetic mistake. The scope is [3.11.1](README.md#topic-3-11-1). Review [3.4.2 isolation](QA-3.4.2-isolation-levels.md#topic-3-4-2) and [3.4.5 optimistic locking](QA-3.4.5-optimistic-locking.md#topic-3-4-5) if transaction snapshots or stale versions are unfamiliar.

## 3.11.1.1 Set the investigation before running the code

Try this first: write down an ordering of two transactions that leaves both jobs committed but the balance wrong. Each transaction must read the balance, check affordability, write its calculated balance, and insert its job in the same transaction. Do not remove transaction boundaries to manufacture a different bug.

The business rule supplies an independent answer. With no refunds or other activity, final balance must equal initial balance minus the sum of committed job costs. The job table remembers what was bought; the wallet remembers what remains. Comparing them detects a failure that a nonnegative-balance constraint cannot see.

A lost update occurs when a write replaces a change made by another transaction because its calculation used an earlier value. A different anomaly, write skew, involves decisions based on a shared condition followed by changes to different rows. This drill chooses the lost-update branch of the roadmap's “or”; it does not claim to reproduce write skew.

## 3.11.1.2 Arrange the decisions, not the clock

Let A and B both read 20 before either writes. A computes 20 minus 7, obtaining 13. B computes 20 minus 5, obtaining 15. These are local Python values. Committing A changes the database to 13; it cannot reach back into B's variables and change B's remembered 20.

```text
Step   A                           B
1      BEGIN; read 20
2                                  BEGIN; read 20
3      write 13; insert job 1
4      COMMIT
5                                  write 15; insert job 2
6                                  COMMIT
Final: wallet 15; job costs 7+5; expected wallet 8
```

Read the steps from top to bottom; they specify an interleaving rather than measured elapsed time. B's read happens before A's write, while B's write happens after A's commit. Two open database connections are sufficient; threads and arbitrary sleeps would add scheduling uncertainty without improving this demonstration.

Under PostgreSQL Read Committed, each statement obtains its own view of committed data. Nevertheless, `SET balance=15` asks to store a supplied constant. It does not ask PostgreSQL to subtract five from the latest balance. A transaction boundary groups the wallet change and job insertion together; that grouping alone does not validate the premise used to calculate 15.

The decisive partial fragment is:

```python
seen_b = scalar(b, 'SELECT balance FROM wallet WHERE id=1')
# A commits its change here; seen_b still equals 20.
b.execute('UPDATE wallet SET balance=%s WHERE id=1', (seen_b-5,))
```

`scalar` returns the first column of the first result row. `%s` is a Psycopg value placeholder, and the one-element tuple supplies 15 without constructing SQL text. The trailing comma makes a tuple rather than an ordinary parenthesized expression. Bound parameters prevent SQL text from being confused with input, but they cannot repair an obsolete decision.

## 3.11.1.3 Run the smallest counterexample

Use Docker with its local `postgres:18` image, CPython 3.13.11, and Psycopg 3.3.10. These were the tested versions; the server reported PostgreSQL 18.1. The image tag can change, so retain the printed version with your own evidence. This helper creates and destroys a disposable container, exposes only a temporary Unix-domain socket, and uses trust authentication solely inside that local fixture. Do not point it at a service database.

Save both named blocks in one directory. Install the tested binary distribution in a virtual environment with `python -m pip install "psycopg[binary]==3.3.10"`, then run `python lost_update.py`. The binary distribution bundles the PostgreSQL client library, `libpq`, used by the host Python process to connect to the database. If you instead install plain `psycopg==3.3.10`, install a compatible host `libpq` separately, such as Debian's `libpq5`; the library inside the Docker container cannot satisfy the host process's dependency. The binary package must have a wheel available for your Python version and platform. Docker must already be usable by your account. The helper's `connect()` uses autocommit, so individual setup statements commit immediately; explicit `BEGIN` and `COMMIT` delimit the two experiments' transactions.

```python file=scale_lab.py
import secrets
import subprocess
import tempfile
from pathlib import Path
import time
import psycopg
from psycopg.conninfo import make_conninfo


def scalar(db,query,values=()):
    return db.execute(query,values).fetchone()[0]


def plan(db,query,values=()):
    return scalar(db,'EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,FORMAT JSON) '+query,
                  values)[0]['Plan']


def nodes(root):
    yield root
    for child in root.get('Plans',[]):
        yield from nodes(child)


class ScaleLab:
    def __enter__(self):
        self.name='sde-scale-'+secrets.token_hex(5)
        self.directory=tempfile.TemporaryDirectory(prefix='pg-scale-')
        self.socket=Path(self.directory.name)
        self.socket.chmod(0o777)
        self.connections=[]
        try:
            self.docker('run','--rm','-d','--network','none',
                '--label','textbook.lesson=3.11','--name',self.name,
                '--tmpfs','/tmp',
                '-v',f'{self.socket}:/var/run/postgresql',
                '--entrypoint','sleep','postgres:18','infinity')
            self.docker('exec',self.name,'install','-d','-o','postgres','-g','postgres','/tmp/lesson-primary')
            self.docker('exec','-u','postgres',self.name,'initdb','-D','/tmp/lesson-primary',
                '-A','trust','--no-locale','-E','UTF8')
            self.docker('exec','-u','postgres',self.name,'pg_ctl','-D','/tmp/lesson-primary',
                '-l','/tmp/lesson-primary.log','-w','-t','15','-o',
                '-k /var/run/postgresql -c max_connections=40 -c max_prepared_transactions=10','start')
            deadline=time.monotonic()+15
            while True:
                try:
                    self.db=self.connect()
                    break
                except psycopg.OperationalError:
                    if time.monotonic()>=deadline:
                        raise
                    time.sleep(0.05)
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def docker(self,*args):
        result=subprocess.run(['docker',*args],text=True,capture_output=True,timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr[-2000:])
        return result.stdout.strip()

    def conninfo(self,database='postgres',application='scale_lesson'):
        return make_conninfo(host=str(self.socket),user='postgres',dbname=database,
            application_name=application,connect_timeout=3,
            options='-c statement_timeout=5000 -c lock_timeout=2000')

    def connect(self,database='postgres',application='scale_lesson'):
        db=psycopg.connect(self.conninfo(database,application),autocommit=True)
        self.connections.append(db)
        return db

    def __exit__(self,*unused):
        for db in self.connections:
            db.close()
        try:
            self.docker('rm','-f',self.name)
        finally:
            self.directory.cleanup()
```

The complete experiment below keeps `seen_a` and `seen_b` separately so that an accidental second read cannot hide the stale decision. In the first loop, A commits before B writes, even though both decisions were already made. A second, sequential control moves each read after the previous commit. The control uses `with db.transaction()` to commit the block together, rolling it back if an exception leaves the block.

```python file=lost_update.py
from scale_lab import ScaleLab, scalar

with ScaleLab() as lab:
    db = lab.db
    db.execute('CREATE TABLE wallet(id integer PRIMARY KEY, balance integer NOT NULL CHECK(balance>=0))')
    db.execute('CREATE TABLE jobs(id integer PRIMARY KEY, cost integer NOT NULL CHECK(cost>0))')
    db.execute('INSERT INTO wallet VALUES (1,20)')
    a, b = lab.connect(), lab.connect()
    a.execute('BEGIN ISOLATION LEVEL READ COMMITTED')
    b.execute('BEGIN ISOLATION LEVEL READ COMMITTED')
    seen_a = scalar(a, 'SELECT balance FROM wallet WHERE id=1')
    seen_b = scalar(b, 'SELECT balance FROM wallet WHERE id=1')
    assert (seen_a, seen_b) == (20,20)
    for connection, seen, job, cost in [(a,seen_a,1,7),(b,seen_b,2,5)]:
        assert seen >= cost
        connection.execute('UPDATE wallet SET balance=%s WHERE id=1', (seen-cost,))
        connection.execute('INSERT INTO jobs VALUES (%s,%s)', (job,cost))
        connection.execute('COMMIT')
    balance = scalar(db, 'SELECT balance FROM wallet WHERE id=1')
    spent = scalar(db, 'SELECT sum(cost) FROM jobs')
    assert (balance,spent,20-spent) == (15,12,8)
    print('read:', seen_a, seen_b, 'stored:', balance, 'expected:', 20-spent)
    # Sequential control: each decision reads after its predecessor commits.
    db.execute('UPDATE wallet SET balance=20')
    db.execute('TRUNCATE jobs')
    for job,cost in [(1,7),(2,5)]:
        with db.transaction():
            seen = scalar(db, 'SELECT balance FROM wallet WHERE id=1')
            db.execute('UPDATE wallet SET balance=%s WHERE id=1', (seen-cost,))
            db.execute('INSERT INTO jobs VALUES (%s,%s)', (job,cost))
    assert scalar(db, 'SELECT balance FROM wallet') == 8
    print('sequential control: 8')
    print('server:', scalar(db, 'SHOW server_version'))
```

The executed run printed reads `20 20`, stored balance `15`, expected balance `8`, and sequential control `8`. The assertions check the discrepancy as an intended experimental outcome; they do not approve it as correct application behavior. A test that checked only “both calls succeeded” would miss the incident.

## 3.11.1.4 Change the schedule and defend the result

Before changing code, predict the result if B writes and commits first. Then reverse the loop's two entries without changing which transaction read first. What if both costs are 7? Explain why equal input values make the bug less visually obvious.

**Explanation:** A's stale write would leave 13 if it were last, while the correct result remains 8. With two costs of 7, both writes store 13 and the correct balance is 6. Checking only whether the last writer stored its requested value still passes. Reconciliation against both jobs exposes the missing deduction.

For an independent variation, make A cost 17 and B cost 5. Both original reads approve spending even though the combined cost is 22. A correct implementation must reject one purchase or apply a documented alternative policy. Report the initial rows, statement ordering, final rows, violated business rule, and sequential control before proposing a fix. Do not use a sleep duration as proof that two decisions overlapped.

The fixture establishes one reproducible database anomaly, not the behavior of an ORM, API retry loop, or production payment integration. External actions such as charging a card need their own duplicate-prevention protocol; a database rollback cannot undo them.

A successful commit proves that the database accepted the statements you sent. Reproducing this incident teaches the harder question: did those statements still express a valid decision when they took effect?

## Sources

- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — statement snapshots and concurrent-update behavior under Read Committed; distinction from stronger isolation.
- [PostgreSQL 18: UPDATE](https://www.postgresql.org/docs/18/sql-update.html) — assignment expressions, conditions, and returned rows.
- [Psycopg 3: Passing parameters to SQL queries](https://www.psycopg.org/psycopg3/docs/basic/params.html) — value placeholders and parameter sequences used by the experiment.

- [Psycopg 3: Installation](https://www.psycopg.org/psycopg3/docs/basic/install.html#binary-installation) — bundled client libraries versus the host `libpq` requirement of the pure-Python package; the binary distribution was exercised with 3.3.10.

Verified on: 2026-12-12

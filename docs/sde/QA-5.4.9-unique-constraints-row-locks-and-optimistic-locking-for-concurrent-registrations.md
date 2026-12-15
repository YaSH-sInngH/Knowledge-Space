<a id="topic-5-4-9"></a>
# 5.4.9 Unique constraints, row locks, and optimistic locking for concurrent registrations

Acme has one remaining import-registration allowance. Two application instances both read “one available,” and each registers a different import. Separately, two retries of the same request can create duplicate registrations even when capacity is plentiful. These are different races: one concerns request identity, the other a shared capacity decision. Choosing one database feature by habit will not automatically solve both.

## 5.4.9.1 Put each invariant beside its authority

An **invariant** is a condition every accepted state must preserve. Here one caller intent must have one retained registration identity, and accepted registrations must not consume more than the available allowance. The database must arbitrate these conditions where state changes commit; application prechecks do not reserve absent identities or future capacity.

[3.4.6](QA-3.4.6-unique-constraints-for-race-prevention.md#topic-3-4-6) demonstrated uniqueness waits, [3.4.3](QA-3.4.3-row-locks-and-select-for-update.md#topic-3-4-3) row locks, and [3.4.5](QA-3.4.5-optimistic-locking.md#topic-3-4-5) version comparisons. This lesson connects the choice to one registration design and runs the three mechanisms against an actual PostgreSQL server.

| Mechanism | Decision it protects | What it does not infer |
|---|---|---|
| Unique key | Does this identity already exist? | Whether request meanings agree |
| Row lock | Who may inspect and mutate this existing row now? | Ownership of an absent row |
| Version condition | Is the state still the version I used? | Whether blind retry is appropriate |

## 5.4.9.2 Let uniqueness arbitrate repeated intent

Declare `(tenant, key)` as a primary key with the request's meaning stored alongside it. Both API instances can truthfully precheck and see no row; only a database-enforced identity rule decides which insert can become a new registration.

The partial SQL in the first experiment is:

```sql
INSERT INTO requests VALUES ('Acme','k7',7)
ON CONFLICT(tenant,key) DO NOTHING
RETURNING 'created';
```

Only the successful insertion returns `created`. A conflicting attempt does not create a second row. In a full API, read the accepted identity and compare meaning as in [5.4.1](QA-5.4.1-idempotent-consumers-and-idempotency-keys.md#topic-5-4-1); no returned row is not itself proof of equivalent intent. A different document under `k7` must not silently replay document 7.

A `SELECT ... FOR UPDATE` that finds no matching request row cannot lock a nonexistent row into existence under this ordinary PostgreSQL pattern. Use uniqueness for creation identity. Predicate-level isolation or other designs can support broader rules, but their conflict and retry semantics must be explicit rather than inferred from row-lock syntax.

## 5.4.9.3 Lock the existing allowance before reasoning from it

The `seats` table contains Acme's existing allowance row with `remaining=1`. A **row lock** coordinates conflicting operations on that row until the transaction ends. The second experiment acquires it before reading the available amount:

```sql
SELECT remaining INTO available
FROM seats WHERE tenant='Acme' FOR UPDATE;
```

This partial statement is inside an anonymous PL/pgSQL block. PL/pgSQL is PostgreSQL's procedural language; `INTO available` stores the selected integer in a local variable. If `available > 0`, the transaction decrements using that inspected value and inserts its registration.

```text
A: lock allowance 1 -> decrement to 0 -> register -> commit
B: request same lock -------- waits -----------> reads 0
```

B cannot simultaneously make its decision from the same locked value. At the lab's Read Committed isolation, a waiter proceeds against the updated row after the conflicting transaction completes. B finds zero and inserts nothing. The decrement and registration must commit together; otherwise a failed insertion could consume allowance without creating the promised registration.

The fixture places a short `pg_sleep` after the locked read to make the contested interval visible to concurrently submitted sessions. The sleep is artificial test work, not a recommendation to hold locks across provider calls. Keep real transactions short and acquire multiple locks in a consistent order to reduce deadlocks. A deadlock or serialization failure needs rollback and a bounded whole-transaction retry under the operation's identity.

## 5.4.9.4 Compare the version instead of holding an earlier read lock

An **optimistic concurrency** policy allows a read without reserving ownership, then conditions the write on the version that informed the decision. Both contenders in the final experiment use expected version 0:

```sql
UPDATE seats SET remaining=remaining-1, version=version+1
WHERE tenant='Acme' AND version=0 AND remaining>0
RETURNING tenant;
```

The winning update moves `(remaining=1, version=0)` to `(0,1)`. The other attempt no longer satisfies the predicate. PostgreSQL still uses locks internally; optimistic does not mean lock-free. It means the application detects stale expectations through a condition instead of assuming its earlier read stays current.

A common table expression, the named `won` result in the complete script, passes only the updated row to the registration insert. If the update returns nothing, the insert has no input rows. Both statements form one statement-level transaction in this lab. An insertion failure rolls back that update too.

Zero updated rows can mean capacity is exhausted, the version changed, or the tenant row is absent. Re-read under authorization and apply a defined response policy rather than calling every zero-row result a transient failure. If several writers fail repeatedly on one hot row, optimistic retries can waste work; locking may make the contention easier to manage.

## 5.4.9.5 Run three isolated races in PostgreSQL

Requirements are Python 3.13, a working local Docker daemon, and an already downloaded `postgres:18` image. The script refuses to pull implicitly, creates a uniquely named disposable container with no published ports and networking disabled, uses `docker exec` for local SQL, and removes that container and its anonymous data volumes in `finally`. Its trust authentication is confined to this disposable isolated lab; it is not a production database setup.

The helper launches `psql` with `ON_ERROR_STOP=1` so SQL errors fail the process rather than letting later assertions inspect partial setup unknowingly. Startup waits for image initialization to finish before checking the final server: the temporary initialization server can also answer a readiness probe. A thread barrier releases each pair of independent SQL sessions together. Fixture keys inserted into SQL text are fixed internal strings; a service implementation must bind untrusted values through its database client.

Runnable file: [registration_races.py](code/5.4.9/registration_races.py). From `docs/sde`, run `python code/5.4.9/registration_races.py`. The complete file is reproduced below.

```python file=registration_races.py
"""Disposable PostgreSQL lab. Requires Docker and a local postgres:18 image."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
from threading import Barrier
import time
from uuid import uuid4


def command(args, *, timeout=20, check=True):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=check)


def main():
    image = 'postgres:18'
    command(['docker', 'image', 'inspect', image])  # never pull implicitly
    name = 'sde-549-'+uuid4().hex[:12]
    command(['docker', 'run', '--detach', '--name', name, '--network', 'none',
             '--env', 'POSTGRES_HOST_AUTH_METHOD=trust', image])
    def sql(text):
        result = command(['docker', 'exec', name, 'psql', '-XqAt',
                          '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-c', text])
        return result.stdout.strip().splitlines()
    def pair(queries):
        barrier = Barrier(2)
        def execute(query):
            barrier.wait(timeout=5)
            return sql(query)
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(execute, queries))
    try:
        ready_by = time.monotonic()+20
        while True:
            logs = command(['docker', 'logs', name], check=False)
            initialized = 'PostgreSQL init process complete' in logs.stdout + logs.stderr
            if initialized:
                ready = command(['docker', 'exec', name, 'pg_isready', '-U', 'postgres'], check=False)
                if ready.returncode == 0:
                    break
            if time.monotonic() >= ready_by:
                raise RuntimeError('PostgreSQL startup exceeded test bound')
            time.sleep(0.1)
        print(sql('SHOW server_version;')[0])
        sql('''
        CREATE TABLE requests(tenant TEXT NOT NULL,key TEXT NOT NULL,document INTEGER NOT NULL,
                              PRIMARY KEY(tenant,key));
        CREATE TABLE seats(tenant TEXT PRIMARY KEY,remaining INTEGER NOT NULL CHECK(remaining>=0),
                           version INTEGER NOT NULL);
        INSERT INTO seats VALUES ('Acme',1,0);
        CREATE TABLE registrations(tenant TEXT NOT NULL,key TEXT NOT NULL,document INTEGER NOT NULL,
                                   PRIMARY KEY(tenant,key));
        ''')
        query = "INSERT INTO requests VALUES ('Acme','k7',7) ON CONFLICT(tenant,key) DO NOTHING RETURNING 'created';"
        outcomes = pair([query, query])
        assert sum(row.count('created') for row in outcomes) == 1
        assert sql('SELECT count(*) FROM requests;') == ['1']
        def locked(key):
            # key is a fixed fixture constant, never caller-provided SQL.
            return f"""DO $block$
            DECLARE available INTEGER;
            BEGIN
              SELECT remaining INTO available FROM seats WHERE tenant='Acme' FOR UPDATE;
              IF available>0 THEN
                PERFORM pg_sleep(0.05);
                UPDATE seats SET remaining=available-1 WHERE tenant='Acme';
                INSERT INTO registrations VALUES ('Acme','{key}',7);
              END IF;
            END $block$;"""
        pair([locked('lock-a'), locked('lock-b')])
        assert sql('SELECT remaining FROM seats;') == ['0']
        assert sql('SELECT count(*) FROM registrations;') == ['1']
        sql("TRUNCATE registrations; UPDATE seats SET remaining=1,version=0;")
        def optimistic(key):
            return f"""WITH won AS (
              UPDATE seats SET remaining=remaining-1,version=version+1
              WHERE tenant='Acme' AND version=0 AND remaining>0 RETURNING tenant
            ) INSERT INTO registrations SELECT tenant,'{key}',7 FROM won RETURNING 'created';"""
        outcomes = pair([optimistic('cas-a'), optimistic('cas-b')])
        assert sum(row.count('created') for row in outcomes) == 1
        assert sql("SELECT remaining||':'||version FROM seats;") == ['0:1']
        assert sql('SELECT count(*) FROM registrations;') == ['1']
        print('unique identity, row-locked capacity, and version-guarded registration passed')
    finally:
        command(['docker', 'rm', '--force', '--volumes', name], check=False)


if __name__ == '__main__':
    main()
```


The file was executed with CPython 3.13.11 and PostgreSQL 18.1, Debian image build `18.1-1.pgdg13+2`. The unique case returns one `created` and one retained request. The row-lock case leaves allowance zero and one registration. After reset, the version case returns one `created`, leaves `(0,1)`, and creates one registration.

These are real separate PostgreSQL sessions, not SQLite's database-wide write serialization. The assertions check accepted state under concurrently submitted calls. They do not record every scheduling interleaving, directly observe the lock wait, benchmark contention, or test failover. For deterministic observation of blockers and commit-versus-rollback schedules, use the deeper Chapter 3 labs linked above.

## 5.4.9.6 Compose the rules rather than choosing one winner

The lab separates cases so each mechanism's effect is observable. A production registration combines request identity, current authorization, capacity, registration, receipt, and outbox intent under one reasoned acceptance transaction. If identity replay is discovered, it must not consume allowance again. If capacity is refused, the transaction must not leave a false accepted receipt.

A unique constraint does not stop two different keys consuming the last unit. A row lock does not supply a retained response for a duplicated caller intent. A version condition does not establish tenant permission. Each component earns one part of the promise; the transaction ties the relevant local changes together.

## 5.4.9.7 Try removing the lock but keeping the variable

Both transactions read `available=1` without locking. Each later assigns `remaining=available-1` and inserts a different registration. Can `CHECK(remaining>=0)` detect the overbooking?

No. Both assignments can write zero while two registrations exist. The row check sees a nonnegative value, not the cross-operation history. Lock before the decision, or use an atomic conditional update whose successful row controls registration.

For another exercise, keep the optimistic update but insert a registration unconditionally even when it returns no row. The losing attempt now creates work without acquiring allowance. Make the effect depend on the successful conditional transition, not merely on having attempted it.

Concurrency control is choosing where a decision becomes authoritative. Unique identity, locked state, and version comparison solve different races; a reliable registration combines the ones its actual invariants require.

## Sources

- [PostgreSQL 18 constraints](https://www.postgresql.org/docs/18/ddl-constraints.html#DDL-CONSTRAINTS-UNIQUE-CONSTRAINTS) — Unique, primary-key, and row-level check semantics.
- [PostgreSQL 18 explicit locking](https://www.postgresql.org/docs/18/explicit-locking.html) — Row-lock conflict behavior and deadlock considerations.
- [PostgreSQL 18 transaction isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — Read Committed handling of concurrent updates and conditions.
- [PostgreSQL 18 DO](https://www.postgresql.org/docs/18/sql-do.html) — Anonymous procedural blocks used for the local locked decision.
- [PostgreSQL 18 INSERT](https://www.postgresql.org/docs/18/sql-insert.html) — Targeted conflict handling, RETURNING, and inserts from query results.

Verified on: 2026-12-15

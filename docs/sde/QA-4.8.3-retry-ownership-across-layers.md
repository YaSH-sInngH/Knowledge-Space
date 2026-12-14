<a id="topic-4-8-3"></a>
# 4.8.3 Retry ownership across layers

Acme's processing dependency slows down. Its SDK makes three attempts, the worker makes four task attempts, and a surrounding recovery job resubmits twice. One logical job can now initiate 3 x 4 x 2 = 24 dependency attempts. The recovery mechanisms amplify the load precisely when the dependency has less capacity to spare.

This hypothetical overload develops [4.8.3](README.md#topic-4-8-3). Those counts are illustrative configured totals, not documented defaults for any SDK. [4.4.1](QA-4.4.1-celery-tasks-retries-and-idempotency.md#topic-4-4-1) explains Celery retry versus redelivery; [2.3.3](QA-2.3.3-timeouts-and-cancellation.md#topic-2-3-3) explains waiting boundaries. Here we allocate responsibility and retain a business-level budget that new deliveries cannot reset.

## 4.8.3.1 Assign a distinct owner to each interrupted handoff

Several retries can be legitimate without all owning the same action. The API client retries acceptance using its original request key. The outbox relay retries publishing one retained event. The transport redelivers an outstanding delivery. The consumer retries a transient computation or dependency call. These mechanisms repair different handoffs.

```text
client retry -> acceptance identity
relay retry  -> original event identity
redelivery   -> consumer's retained obligation
worker retry -> shared business attempt budget
```

The dangerous multiplication occurs when several layers independently repeat the same expensive side effect. Choose an owner for that retry and configure lower-level behavior accordingly. For example, a worker may own dependency attempts while the client library makes one attempt per call. If the SDK must retry internally, include those actual attempts in the overall allowance or deliberately budget the multiplication. A per-invocation Celery counter cannot bound every broker redelivery or fresh task submission by itself.

## 4.8.3.2 Classify uncertainty before spending another attempt

Invalid input is a permanent rejection under the current contract; resending it unchanged wastes resources. A known pre-execution transient failure may be retryable. An ambiguous outcome means the call may already have taken effect even though its response is missing. Retrying that outcome needs provider idempotency or reconciliation, not just a smaller backoff.

The reference accepts four trusted outcome classifications: success, transient, permanent, and ambiguous. They are supplied by an adapter that understands the actual operation. It does not classify every timeout as transient. For a read-only or independently idempotent operation, a timeout may be safely retryable; for an unprotected purchase it may be ambiguous.

A job record remembers attempts, maximum attempts, deadline, next eligible time, and state. Maximum three means three starts in total. The reference increments the count before handing out permission to call. If the process stops after the increment but before the call, an allowance is spent without useful work. This conservative accounting bounds starts; it does not guarantee that all allocated attempts reach the provider.

## 4.8.3.3 Claim from shared storage instead of a process-local counter

Inside a SQLite write transaction, load Guide's retained budget and the trusted server clock. A terminal or already-running job cannot be claimed. Check the deadline and allowance, then the next eligible time:

```python
if state != 'waiting':
    return None
if now >= deadline or attempts >= limit:
    state = 'expired' if now >= deadline else 'exhausted'
    db.execute('UPDATE jobs SET state=? WHERE id=?', (state, job))
    return None
if now < due:
    return None
```

This partial branch is from `claim`. With attempts zero, limit three, deadline 1000, due 100, and now 100, it falls through. The next statement increments attempts to one and changes state to running in the same transaction. Only after commit does it return attempt token 1. Two connections cannot both claim the waiting row in this local model because BEGIN IMMEDIATE serializes their read/change decisions.

Each later function call opens a new connection, so process-local state is not the counter's authority. A restarted worker must return to this record instead of creating a fresh allowance. Identity lookup is deliberately simplified to server-controlled job strings in the lab; a multi-tenant service must scope its job identity and permissions as in [4.7.1](QA-4.7.1-explicit-business-invariants.md#topic-4-7-1).

## 4.8.3.4 Schedule another chance without synchronizing every worker

On a transient outcome, compute a maximum delay from the attempt number, cap it, and sample a delay uniformly between zero and that maximum:

```python
due = now + rng.uniform(0, min(8, 2 ** (attempt - 1)))
```

This partial expression uses seconds as illustrative logical time units. Attempt 1 has an upper bound of one, attempt 2 two, and later attempts grow until the cap of eight. `uniform` chooses a floating-point value within the interval. This full-jitter policy spreads retry eligibility; it does not promise the worker runs exactly at due. Persist due rather than occupying a worker with a long sleep.

`finish` first verifies both running state and the issued attempt token. A mismatched or repeated completion cannot reschedule the current attempt. Success becomes done; permanent failure becomes failed; ambiguity becomes uncertain. A transient failure becomes waiting only if both its allowance and deadline still permit another attempt. Otherwise it becomes exhausted or expired. Terminal states are retained, so a later backward clock reading cannot reopen them.

For a concrete trace, suppose the random draws are 0.25 then 0.75, with deadline 110 and a three-start allowance. Claiming at 100 commits attempts=1/state=running. A transient finish at 100 uses the first bound of one and records due=100.25/state=waiting. Polling at 100.1 changes nothing. Claiming at 100.25 commits attempts=2/state=running; another transient finish uses the bound of two and records due=101/state=waiting. These draws are illustrative inputs, not the seeded experiment's measured values. A third transient attempt exhausts the allowance; its computed due no longer authorizes another start because state is terminal.

The deadline bounds admission of new attempts in this script. It does not terminate an in-flight network call, and successful completion after the admission deadline is accepted by this chosen policy. Production calls need their own bounded connect/read/operation timeouts constrained by remaining time. An HTTP status suggesting retry also does not grant an unlimited deadline or override business safety.

A worker that stops while running leaves a retained unresolved claim here. The lab deliberately provides no automatic lease takeover. Production recovery needs an ownership policy and generation checks; an old worker can continue remote work even if its local ownership is revoked. Fencing a local completion does not cancel a provider purchase. Keep that distinction when extending the model.

## 4.8.3.5 Execute budget and scheduling decisions without sleeping

Save `retry_budget.py` and run `python retry_budget.py`. Executed with CPython 3.13.11 and SQLite 3.45.1, using only the standard library. The injected clock and seeded random generator make due-time decisions reproducible. No real dependency, SDK retry mechanism, Celery worker, or broker is started. The adapter must honor each granted attempt as one dependency attempt for this bound to apply.

```python file=retry_budget.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import random
import sqlite3
import tempfile


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute('''CREATE TABLE jobs(id TEXT PRIMARY KEY NOT NULL,attempts INTEGER NOT NULL,
            max_attempts INTEGER NOT NULL,deadline REAL NOT NULL,due REAL NOT NULL,state TEXT NOT NULL)''')


def seed(path, job, deadline=1000, limit=3):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO jobs VALUES (?,0,?,?,100,?)', (job, limit, deadline, 'waiting'))


def claim(path, job, clock):
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            attempts, limit, deadline, due, state = db.execute(
                'SELECT attempts,max_attempts,deadline,due,state FROM jobs WHERE id=?', (job,)).fetchone()
            now = clock()
            if state != 'waiting':
                return None
            if now >= deadline or attempts >= limit:
                state = 'expired' if now >= deadline else 'exhausted'
                db.execute('UPDATE jobs SET state=? WHERE id=?', (state, job))
                return None
            if now < due:
                return None
            db.execute("UPDATE jobs SET attempts=attempts+1,state='running' WHERE id=?", (job,))
        return attempts + 1


def finish(path, job, attempt, outcome, clock, rng):
    if outcome not in {'success', 'transient', 'permanent', 'ambiguous'}:
        raise ValueError('unknown outcome')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            current, limit, deadline, due, state = db.execute(
                'SELECT attempts,max_attempts,deadline,due,state FROM jobs WHERE id=?', (job,)).fetchone()
            if state != 'running' or current != attempt:
                return False
            now = clock()
            state = {'success': 'done', 'permanent': 'failed', 'ambiguous': 'uncertain'}.get(outcome)
            if outcome == 'transient':
                due = now + rng.uniform(0, min(8, 2 ** (attempt - 1)))
                state = 'expired' if now >= deadline or due >= deadline else (
                    'exhausted' if current >= limit else 'waiting')
            db.execute('UPDATE jobs SET state=?,due=? WHERE id=?', (state, due, job))
        return True


def inspect(path, job):
    with closing(sqlite3.connect(path)) as db:
        return db.execute('SELECT attempts,due,state FROM jobs WHERE id=?', (job,)).fetchone()


def main():
    rng = random.Random(7)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'budgets.db'
        setup(path); seed(path, 'guide')
        now = 100
        for expected in (1, 2, 3):
            token = claim(path, 'guide', lambda: now)
            assert token == expected
            assert finish(path, 'guide', token, 'transient', lambda: now, rng)
            attempts, due, state = inspect(path, 'guide')
            if expected < 3:
                assert state == 'waiting' and due >= now
                assert claim(path, 'guide', lambda: due - 0.01) is None
                now = due
        assert inspect(path, 'guide')[2] == 'exhausted'
        assert claim(path, 'guide', lambda: 500) is None
        seed(path, 'uncertain')
        token = claim(path, 'uncertain', lambda: 100)
        assert finish(path, 'uncertain', token, 'ambiguous', lambda: 101, rng)
        assert claim(path, 'uncertain', lambda: 102) is None
        seed(path, 'deadline', deadline=110)
        token = claim(path, 'deadline', lambda: 100)
        assert finish(path, 'deadline', token, 'transient', lambda: 110, rng)
        assert claim(path, 'deadline', lambda: 109) is None  # terminal expiry does not reverse
        seed(path, 'race')
        with ThreadPoolExecutor(max_workers=2) as pool:
            pair = list(pool.map(lambda _: claim(path, 'race', lambda: 100), range(2)))
        assert sum(item is not None for item in pair) == 1
        assert not finish(path, 'race', 0, 'success', lambda: 101, rng)
        assert finish(path, 'race', 1, 'success', lambda: 101, rng)
    print('PASS: retained attempt budget, due times, terminal deadline, ambiguity hold, competing claims')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: retained attempt budget, due times, terminal deadline, ambiguity hold, competing claims`. Three transient attempts exhaust the retained allowance; polling before due does not spend another attempt. Ambiguity enters an unresolved hold. Reaching the deadline produces terminal expiry even if a later clock value moves backward. Competing claimers get one attempt token, and a stale completion token is refused.

The experiment verifies admission and state accounting, not enforced wall-clock cancellation, global fleet load, fair scheduling, lease recovery, or the actual behavior of an SDK. AWS's first-party retry guidance discusses amplification and jitter, but the numerical allowance and scheduling policy here are our own teaching choices. Monitor attempted dependency calls, retry causes, deadline exhaustion, and oldest unresolved claims so hidden retries can be compared with the intended policy.

## 4.8.3.6 Try resetting the counter through redelivery

**Exercise:** A broker returns Guide after worker loss. The new process creates a fresh in-memory counter with three attempts. Does the original three-attempt business bound survive?

**Solution:** No. Redelivery changes transport ownership, not the logical operation's allowance. Read and recover the retained job record. Determine whether the interrupted attempt can safely be retried and how ownership transfers; merely starting a new process must not renew the budget.

**Implementation variation:** A worker grants three application attempts while its SDK makes four HTTP attempts inside every call. Set a bound of six dependency attempts.

**Worked solution:** One straightforward policy gives the worker sole retry ownership and sets the SDK to one attempt, then admits at most six retained starts. Another could deliberately allocate two application starts of at most three SDK attempts, but timeout classification, actual SDK settings, and hidden redirects/retries must match that accounting. Test observed dependency-call counts, not only task invocation counts. Retain the same operation identity on safe retries; a larger allowance does not make ambiguous side effects safe.

A retry budget belongs to the logical work, not the newest process trying to finish it. Assigning ownership and remembering what has been spent turns recovery from multiplication into a controlled decision.

## Sources

- [AWS Builders' Library: Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/), Marc Brooker, December 5, 2019 — retry amplification, timeout choices, backoff, and jitter; does not prescribe this fixture's numeric policy.
- [AWS Builders' Library: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — logical operation identity and retry semantics when outcomes are uncertain.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) and [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — the executed retained-budget transaction and separate connection behavior.

Verified on: 2026-12-13

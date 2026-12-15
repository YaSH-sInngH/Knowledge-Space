<a id="topic-5-5-5"></a>
# 5.5.5 Tier 1 (first): job scheduler/task queue

Acme asks Guide to refresh a report every morning. One scheduler process is unavailable at the scheduled time; its replacement later emits the occurrence twice. A worker then pauses long enough for another worker to reclaim the task. We need to remember that the occurrence exists, decide who may work on it, and reject obsolete completion without pretending the external computation happened only once.

## 5.5.5.1 Separate the calendar from execution

A **schedule** describes when work should become due. An **occurrence** is one intended firing of that schedule. An **attempt** is one effort to execute an occurrence. A task queue transports ready work to workers. Giving each attempt a new occurrence identity creates duplicate business work; giving every day's report one identity suppresses legitimate future work.

Use `(schedule ID, nominal occurrence time)` as a stable occurrence identity, with tenant ownership inherited from an authorized schedule definition. The stored payload or payload generation must have a defined update policy. Changing tomorrow's report options need not mutate yesterday's retained occurrence.

```text
schedule definition -> durable due occurrence -> dispatch
                              |                   |
                              +--- recovery <--- worker claim
                                                  |
                                      finish + ack
```

The clock that makes an occurrence due is a server/database authority. Calendar interpretation also needs a time zone and daylight-saving policy. If 02:30 occurs twice or not at all on a local clock, choose skip, one firing, or another documented rule. This fixture uses already resolved integer due times and implements no cron parser or time-zone conversion.

## 5.5.5.2 Make downtime behavior a product decision

A missed occurrence is sometimes called a **misfire**. After downtime, should the scheduler run every missed report, run only the latest, or skip old occurrences? A weekly financial export and a once-per-minute cache refresh can reasonably choose different policies. Overlap is separate: another occurrence can become due while the previous one is still running.

Assume a hypothetical 10,000 daily schedules. Average occurrence creation is only about 0.116 per second, yet if all tenants choose 09:00 in one zone, the boundary can produce 10,000 due jobs together. Staggering allowed schedules or spreading dispatch can reduce the burst, but must preserve the meaning of promised timing. A queue hides waiting; it does not eliminate it.

Store the occurrence and its dispatch obligation atomically. Two scheduler instances can race, but a unique occurrence key retains one accepted row. If the broker loses a message after its retention window, the job ledger should still expose uncompleted due work for reconciliation. The broker is not the only evidence that the scheduled promise exists.

## 5.5.5.3 Claim work briefly, then perform it outside the transaction

Workers need an atomic ownership decision. A local database dispatcher can select due work and record owner, lease expiry, and generation in one short transaction. PostgreSQL's `FOR UPDATE SKIP LOCKED` can help workers avoid waiting on already claimed rows in a queue-like use; its inconsistent view is not a general-purpose correctness shortcut for every query.

A **lease** limits how long ownership is valid. The generation increases on every claim of that occurrence. A completion must match owner, generation, running state, and our chosen unexpired interval. Work itself happens outside the database transaction so slow external calls do not keep row locks open.

The partial completion predicate is:

```sql
AND generation=? AND owner=?
AND state='running' AND until_time>?
```

The final parameter is the trusted current time. Equality at expiry is refused under this policy. The generation prevents A's delayed completion from overwriting B's newer claim. It does not stop A from executing instructions or contacting an external service; that service needs its own protected operation identity or fencing capability.

## 5.5.5.4 Trace the expired worker and its replacement

Occurrence `(Acme-refresh, 10)` initially has generation 0 and queued state. At time 9 no claim is allowed. At 10, A becomes generation 1 until time 15. B cannot claim at 14. At 15, B becomes generation 2 until 20. A's completion at 16 is refused; B's completion is accepted.

The second occurrence is repeatedly abandoned. After three permitted claims, the reaper moves it to `dead` once the last lease expires. This makes exhausted work visible rather than leaving an expired running row that no query will ever select. “Dead” means automatic attempts stopped; it is not proof that a prior external effect never occurred.

Runnable file: [scheduler_claims.py](code/5.5.5/scheduler_claims.py). From `docs/sde`, run `python code/5.5.5/scheduler_claims.py`. The complete file is reproduced below.

```python file=scheduler_claims.py
"""Persistent occurrence and lease-generation fixture with logical seconds."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute('''CREATE TABLE jobs(schedule TEXT NOT NULL,occurrence INTEGER NOT NULL,payload TEXT,
          state TEXT DEFAULT 'queued',generation INTEGER DEFAULT 0,owner TEXT,until_time INTEGER,
          PRIMARY KEY(schedule,occurrence))''')
        db.commit()


def enqueue(path, schedule, occurrence, payload):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO jobs(schedule,occurrence,payload) VALUES (?,?,?) '
                       'ON CONFLICT DO NOTHING', (schedule, occurrence, payload))
            row = db.execute('SELECT payload FROM jobs WHERE schedule=? AND occurrence=?',
                             (schedule, occurrence)).fetchone()
            if row != (payload,):
                raise ValueError('occurrence meaning conflict')


def claim(path, owner, now):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("UPDATE jobs SET state='dead' WHERE state='running' AND until_time<=? "
                       'AND generation>=3', (now,))
            row = db.execute("SELECT schedule,occurrence,generation FROM jobs WHERE occurrence<=? "
                "AND (state='queued' OR (state='running' AND until_time<=? AND generation<3)) "
                'ORDER BY occurrence,schedule LIMIT 1', (now, now)).fetchone()
            if row is None:
                return None
            schedule, occurrence, generation = row
            db.execute("UPDATE jobs SET state='running',generation=?,owner=?,until_time=? "
                       'WHERE schedule=? AND occurrence=?', (generation+1, owner, now+5, schedule, occurrence))
            return schedule, occurrence, generation+1


def complete(path, token, owner, now):
    schedule, occurrence, generation = token
    with closing(sqlite3.connect(path)) as db:
        with db:
            changed = db.execute("UPDATE jobs SET state='succeeded' WHERE schedule=? AND occurrence=? "
                "AND generation=? AND owner=? AND state='running' AND until_time>?",
                (schedule, occurrence, generation, owner, now)).rowcount
    return changed == 1


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'scheduler.db'; setup(path)
        enqueue(path, 'Acme-refresh', 10, 'revision 2')
        enqueue(path, 'Acme-refresh', 10, 'revision 2')
        assert claim(path, 'A', 9) is None
        first = claim(path, 'A', 10)
        assert first == ('Acme-refresh', 10, 1)
        assert claim(path, 'B', 14) is None
        second = claim(path, 'B', 15)
        assert second == ('Acme-refresh', 10, 2)
        assert not complete(path, first, 'A', 16)
        assert complete(path, second, 'B', 16)
        assert claim(path, 'C', 19) is None
        enqueue(path, 'Acme-refresh', 20, 'revision 3')
        for now in (20, 25, 30):
            assert claim(path, 'C', now) is not None
        assert claim(path, 'D', 35) is None
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT state FROM jobs ORDER BY occurrence').fetchall() == [
                ('succeeded',), ('dead',)]
    print('occurrence dedupe, due boundary, lease takeover, stale completion, attempt cap passed')


if __name__ == '__main__':
    main()
```


Execution used CPython 3.13.11 and SQLite 3.45.1. The file tests real retained rows and atomic local transitions under an injected clock. It does not implement network workers, PostgreSQL row-level claims, broker acknowledgements, cron parsing, heartbeats, or power-loss recovery. The payload is fixed text; accepted request authorization belongs to the schedule API outside this fixture.

Duplicate enqueue checks stored meaning rather than silently overwriting it. Production code should also version schedule definitions and define cancellation: deleting a schedule should stop future occurrence creation without necessarily erasing an already running occurrence. A paused worker must recheck any cancellation/eligibility condition required before publication.

## 5.5.5.5 Choose the queue and worker boundaries deliberately

Keep long-running extraction and short reporting tasks in appropriate pools so prefetch or large tasks do not starve other work. A **prefetch limit** bounds deliveries a worker reserves ahead of processing; excessive reservation can make a queue appear drained while many tasks wait inside one worker.

Celery's task documentation describes acknowledgement and worker-loss settings, including qualifications to late acknowledgement. Those details must be checked for the chosen Celery version and pool; setting one flag is not a universal “retry every crash safely” guarantee. Its periodic-task documentation separately discusses scheduler duplication and time zones. The fixture is not a Celery implementation.

Retries preserve occurrence identity while allocating new attempt generations. Apply bounded backoff, deadlines, and per-tenant budgets. If an occurrence is no longer useful, mark an explicit expired/skipped outcome instead of spending worker capacity indefinitely. Use [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4) for the local-success/transport-ack gap.

Monitor due-to-start delay, oldest pending age, active lease age, takeovers, exhausted occurrences, and completion latency. A healthy scheduler heartbeat says it is running, not that due work is finishing. Test restoring the schedule and occurrence ledger, because losing future intent differs from losing an expendable queue cache.

## 5.5.5.6 Try conflating the identities

Use only `schedule ID` as the job's unique key. What happens to the next morning's legitimate report?

It collides with the previous occurrence and can be incorrectly suppressed. Include the resolved occurrence identity and retain attempt generations beneath it.

For another exercise, let A's completion match only the job ID. After B reclaims it, A can declare success using obsolete authority. Condition the transition on the current claim, and separately protect any external effects that happened before the transition.

A scheduler preserves the promise that a particular occurrence should happen. A reliable queue-worker design then treats every attempt as replaceable while keeping occurrence identity, ownership, and the final outcome recoverable.

## Sources

- [PostgreSQL 18 SELECT locking clauses](https://www.postgresql.org/docs/18/sql-select.html#SQL-FOR-UPDATE-SHARE) — Queue-oriented SKIP LOCKED behavior and its visibility qualification; no PostgreSQL claim lab executed here.
- [Celery task guide](https://docs.celeryq.dev/en/stable/userguide/tasks.html) — Acknowledgement, worker-loss, and task execution caveats; stable documentation consulted on the verification date.
- [Celery 5.5 periodic tasks](https://docs.celeryq.dev/en/v5.5.0/userguide/periodic-tasks.html) — Separate scheduling, duplicate schedulers, and time-zone considerations; version-specific conceptual reference.

Verified on: 2026-12-15

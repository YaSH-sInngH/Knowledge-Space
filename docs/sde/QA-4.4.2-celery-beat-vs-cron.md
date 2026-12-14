<a id="topic-4-4-2"></a>
# 4.4.2 Celery beat vs cron

Acme needs an hourly report of document-processing usage. A developer installs the same hourly command on two API machines for availability. At ten o'clock both create a report. During the next deployment neither machine runs at eleven. “Run every hour” has not yet defined who owns the trigger, what identifies one report, or how a missed hour is recovered.

This page covers [4.4.2](README.md#topic-4-4-2). Build on [4.4.1](QA-4.4.1-celery-tasks-retries-and-idempotency.md#topic-4-4-1): task delivery and business identity are separate. Celery beat is a scheduler that publishes due task messages for workers. Cron is a family of time-based operating-system schedulers that launch commands. The cron details here refer to Cronie's documented user-crontab format, not every scheduler called cron.

## 4.4.2.1 Separate the clock from the work

A scheduler decides that something is due. An executor performs it. Beat normally fills the first role and Celery workers the second. Cron launches a command, but that command can either do the work locally or publish into the very same Celery system. Comparing “cron or Celery” without separating those roles hides a useful option.

```text
beat -> task broker -> worker -> report store
cron -> command -> task broker -> worker -> report store
cron -> local command -----------------> report store
```

For Acme, existing Celery workers already have controlled report-processing capacity and dependency access. Beat is convenient because schedules name registered tasks and use their routing and argument conventions. A small host-maintenance command may fit cron better because its natural executor is that host and no task broker is otherwise needed.

A configuration fragment for an existing Celery application is:

```python
app.conf.timezone = 'UTC'
app.conf.beat_schedule = {
    'reconcile-acme-hours': {
        'task': 'lesson.reconcile_hourly',
        'schedule': crontab(minute=0, hour='*'),
        'args': ('acme',),
    },
}
```

This is a deployment sketch, not a complete application: it requires `app`, the crontab import, and a separately registered reconciliation task. Beat publishes the task name; it does not execute that function itself. A worker that never registered the name cannot perform the obligation merely because the schedule entry exists.

For Cronie, an illustrative user crontab could contain:

```text
CRON_TZ=UTC
0 * * * * /opt/acme/.venv/bin/python -m acme.jobs reconcile
```

The five fields select minute, hour, day of month, month, and day of week. Zero then wildcards means at minute zero of every hour. The command and absolute paths are illustrative deployment values, not a module supplied by this page. A system crontab additionally has a user field; pasting that format into a user's crontab changes the command. Cron runs with its configured environment and working-directory behavior, so an interactive shell's imports, PATH, and credentials should not be assumed.

## 4.4.2.2 Watch two correct schedulers agree

At 09:59, the hourly schedule is not due after a last-run time of 09:00. At 10:00, it is due. Ask again using that same stale last-run time, and it is still due. The clock calculation is correct in both cases; two scheduler instances with separate progress can both publish.

Celery documents that one scheduler should own a schedule at a time. Its default persistent scheduler stores scheduling state in a local schedule file. A database-backed scheduler can centralize editable entries, but sharing storage does not automatically establish safe single ownership. If using leadership failover, define lease expiration, old-owner behavior, and retained publication state. A scheduler that resumes after losing ownership can still publish unless the design prevents it.

Cron installed on two machines has the analogous duplicate-trigger problem. A local file lock can suppress overlap on one host; it does not coordinate independent hosts. Running one scheduler reduces duplicates, while duplicate-safe business processing still protects against retries and uncertain publication. These layers answer different failure cases.

Schedules also do not prevent overlap. If a report takes seventy minutes and the next trigger comes after sixty, two runs can coexist. Choose whether to queue them, coalesce them, reject the later run, or process distinct periods concurrently. A concurrency guard must cover the intended shared scope and survive the failures relevant to that policy.

## 4.4.2.3 Give ten o'clock a stable meaning

Acme defines a slot as the UTC hour boundary closing a report interval. Slot 10:00 reports the interval from 09:00 up to 10:00. Its identity is `(tenant, report-kind, slot)`. Include an additional policy or report revision if changed report semantics must produce a new artifact; otherwise reusing the same slot can hide an intentional recomputation.

A worker must not derive the slot only from the time it finally starts. A ten-o'clock message delayed until eleven could otherwise impersonate the next period and leave the original gap. Either publish the explicit intended slot or make the scheduled task reconcile missing slots from durable state. Our example uses the latter reasoning: the trigger is a reminder to inspect obligations, not the identity of one report.

The decisive storage fragment is:

```python
result = db.execute('''INSERT INTO reports VALUES (?,?,?,?)
    ON CONFLICT(tenant,kind,slot) DO NOTHING''',
    (tenant, 'hourly', slot.isoformat(), 'report for previous hour'))
```

The primary key makes two attempts for the same slot converge on one local artifact. `isoformat()` produces an explicit UTC-offset timestamp. `rowcount` distinguishes the new insert from the duplicate no-op. In this reference, the report artifact is the database row itself; it is not an email or remote report-service call. A duplicate insert constraint cannot unsend two emails.

## 4.4.2.4 Recover missed periods deliberately

Suppose the last durable completed boundary is 08:00 and the scheduler resumes at 10:20. The complete periods close at 09:00 and 10:00; the partial hour ending at 11:00 is not ready. The model floors the current UTC instant to its hour boundary and enumerates only those two missing slots.

```python
end = boundary(now)
count = (end - checkpoint) // timedelta(hours=1)
return [checkpoint + timedelta(hours=i) for i in range(1, count + 1)]
```

This construction fragment omits the validation and catch-up bound shown in the reference. Floor division computes a whole number of hourly periods. Starting `i` at one avoids re-creating the checkpoint itself; ending at `count` includes the latest complete period. A maximum range prevents a long outage from suddenly publishing years of expensive work. Exceeding it requires deliberate recovery rather than silently skipping history.

A durable dispatcher must atomically retain each job or publication intent before advancing its dispatch checkpoint. A completion checkpoint has a different meaning: it must advance only across a contiguous sequence of actually completed periods. If 10:00 finishes before 09:00, setting “last completed” to 10:00 would conceal the gap. Our inline model completes both rows before considering the later checkpoint; it does not implement a durable distributed dispatcher. Use explicit per-slot states or a correctly maintained contiguous watermark for that extension.

Catch-up behavior is a business policy, not a universal scheduler feature. Some work should be skipped when stale; usage reports may require every period; a cache refresh may need only the latest run. Specify that choice and the freshness deadline instead of assuming beat or cron reconstructs every missed obligation.

## 4.4.2.5 Keep calendar time distinct from elapsed duration

UTC, Coordinated Universal Time, avoids daylight-saving clock changes in this hourly example. A local-time daily report can have twenty-three or twenty-five elapsed hours around a daylight-saving transition. Decide whether the business means “every twenty-four elapsed hours” or “each local calendar day.” Those are different schedules and identities.

Check the actual scheduler's timezone and daylight-saving handling. Cron implementations and schedule types differ; do not copy one daemon's behavior into a general guarantee. When both day-of-month and day-of-week are restricted, Cronie's user-crontab rules allow either day field to match, while Celery's crontab requires the specified day/month conditions together. For an expression selecting midnight on day 1 and Monday, Tuesday December 1, 2026 matches the restricted Cronie day-of-month condition but does not match Celery's combined conditions. The reference checks the Celery denial with that concrete date; the Cronie side is documented behavior, not an executed daemon test. Review translated expressions with concrete dates instead of treating identical-looking fields as proof of identical schedules.

Monitor last successful report period, oldest missing period, scheduler ownership, publication failures, and worker delay. A healthy beat process or cron daemon only tells you a trigger mechanism is alive. It does not prove the latest required report exists.

## 4.4.2.6 Run due calculations and duplicate slots

Save as `schedules.py`; install `celery==5.7.0 kombu==5.7.0` and run `python schedules.py`. Tested with CPython 3.13.11 and SQLite 3.45.1. This uses Celery's real crontab due calculation with an injected UTC clock, then two separate SQLite connections competing for one slot. It does not launch beat, cron, a broker, or a distributed report worker.

```python file=schedules.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile

from celery import Celery
from celery.schedules import crontab


UTC = timezone.utc


def boundary(value):
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError('explicit UTC required')
    return value.replace(minute=0, second=0, microsecond=0)


def missing_slots(checkpoint, now, limit=24):
    if checkpoint != boundary(checkpoint):
        raise ValueError('checkpoint must be an hour boundary')
    end = boundary(now)
    count = (end - checkpoint) // timedelta(hours=1)
    if count < 0 or count > limit:
        raise ValueError('invalid or excessive catch-up range')
    return [checkpoint + timedelta(hours=i) for i in range(1, count + 1)]


def record_report(path, tenant, slot):
    if slot != boundary(slot):
        raise ValueError('slot must close an exact UTC hour')
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            result = db.execute('''INSERT INTO reports VALUES (?,?,?,?)
                ON CONFLICT(tenant,kind,slot) DO NOTHING''',
                (tenant, 'hourly', slot.isoformat(), 'report for previous hour'))
            return result.rowcount == 1


def main():
    app = Celery('schedule-model')
    app.conf.update(timezone='UTC', enable_utc=True)
    clock = [datetime(2026, 12, 13, 9, 59, tzinfo=UTC)]
    schedule = crontab(minute=0, hour='*', nowfun=lambda: clock[0], app=app)
    last = datetime(2026, 12, 13, 9, tzinfo=UTC)
    assert not schedule.is_due(last).is_due
    clock[0] = datetime(2026, 12, 13, 10, tzinfo=UTC)
    assert schedule.is_due(last).is_due
    assert schedule.is_due(last).is_due  # another stale scheduler agrees
    assert not schedule.is_due(clock[0]).is_due
    first_of_month = datetime(2026, 12, 1, tzinfo=UTC)  # Tuesday
    intersection = crontab(minute=0, hour=0, day_of_month='1', day_of_week='mon',
                           nowfun=lambda: first_of_month, app=app)
    assert not intersection.is_due(datetime(2026, 11, 30, tzinfo=UTC)).is_due
    checkpoint = datetime(2026, 12, 13, 8, tzinfo=UTC)
    slots = missing_slots(checkpoint, clock[0] + timedelta(minutes=20))
    assert [slot.hour for slot in slots] == [9, 10]
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'reports.db'
        with closing(sqlite3.connect(path)) as db:
            db.execute('''CREATE TABLE reports (
                tenant TEXT,kind TEXT,slot TEXT,output TEXT,
                PRIMARY KEY(tenant,kind,slot))''')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: record_report(path, 'acme', slots[0]), range(2)))
        assert sorted(results) == [False, True]
        for slot in slots:
            record_report(path, 'acme', slot)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM reports').fetchone()[0] == 2
        assert missing_slots(slots[-1], clock[0] + timedelta(minutes=20)) == []
        try:
            missing_slots(checkpoint, checkpoint + timedelta(hours=25))
        except ValueError:
            pass
        else:
            raise AssertionError('unbounded catch-up accepted')
    print('Celery due checks; duplicate slot suppression; two missing hours; catch-up bound passed')


if __name__ == '__main__':
    main()
```

Executed output: `Celery due checks; duplicate slot suppression; two missing hours; catch-up bound passed`. Two concurrent inserts produce one new artifact and one duplicate no-op. Reconciliation produces exactly the two complete missing periods, and an excessive catch-up range is rejected. UTC-aware input validation prevents an unlabelled local time from silently becoming a slot.

No daemon restart, timezone transition, leadership handover, or broker-publication crash was tested. Those are integration-test requirements for a chosen deployment, not properties established by this calculation model.

## 4.4.2.7 Try moving the checkpoint too soon

**Exercise:** A dispatcher advances its checkpoint to 10:00, then crashes before publishing the 09:00 report. On restart it enumerates periods after 10:00. What happened, and what must commit together?

**Explanation:** The checkpoint records progress that was never retained as recoverable work, so the 09:00 obligation disappears from future enumeration. Store each slot's job and outbox intent in the same transaction as dispatch progress, or derive pending work from retained per-slot rows. Publishing first still permits duplicates after a crash, which is why the result's slot identity remains necessary.

**Design variation:** Change Acme to local-calendar daily reports for two customer timezones. Define each period's local date and UTC start/end instants, including both daylight-saving transitions. Explain how report revision, duplicate triggers, delayed execution, and a missed day affect identity. A correct solution can have different elapsed durations while producing one artifact per intended business day.

The scheduler's clock tells the system when to look for work. A retained period identity and recovery policy tell it which work must still exist after duplicate triggers, downtime, and delayed execution.

## Sources

- [Celery 5.7.0: Periodic Tasks](https://docs.celeryq.dev/en/stable/userguide/periodic-tasks.html) — page identified as 5.7.0 when checked; beat ownership, timezone, persistent scheduling state, and overlapping tasks.
- [Celery 5.7.0: celery.schedules](https://docs.celeryq.dev/en/v5.7.0/reference/celery.schedules.html) — crontab fields, matching, injected clock, and due calculations used in the executed model.
- [Cronie upstream crontab(5)](https://raw.githubusercontent.com/cronie-crond/cronie/master/man/crontab.5) and [cron(8)](https://raw.githubusercontent.com/cronie-crond/cronie/master/man/cron.8) — upstream manual text checked on the verification date; command format, environment, timezone, calendar matching, and daemon-specific time handling. No installed Cronie version was tested.

Verified on: 2026-12-13

<a id="topic-4-4-1"></a>
# 4.4.1 Celery tasks, retries, and idempotency

Guide needs a summary. Acme's worker calls the upstream service, gets a temporary connection failure, and marks the job failed. A developer adds a retry. The next failure happens after the result was stored but before completion was acknowledged, and the job runs again. Recovery has introduced a second question: what may happen twice?

This hypothetical document-processing incident carries [4.4.1](README.md#topic-4-4-1). [4.2.4](QA-4.2.4-fastapi-background-tasks-vs-celery.md#topic-4-2-4) established why a separate worker needs retained obligations; [4.1.2](QA-4.1.2-http-idempotency.md#topic-4-1-2) established business operation identity. Here we develop task invocation, bounded retry, failure classification, and duplicate-safe result storage. A Celery task is a named operation workers know how to execute from a serialized message.

## 4.4.1.1 Name an obligation the worker can reconstruct

The message contains `('acme',7,1)`: authorized tenant Acme, immutable job 7, expected input revision 1. A worker opens its own database connection and reloads that job. It does not receive a live request session or trust an arbitrary caller-supplied filesystem path. Authorization before submission and the execution-time authority policy from [4.3.5](QA-4.3.5-multi-tenant-authorization.md#topic-4-3-5) remain necessary; knowing how to publish a message must not become permission to read every tenant.

The API calls `summarize.delay('acme',7,1)` to publish an invocation. Directly calling `summarize('acme',7,1)` runs locally and does not exercise the broker path. `apply_async` additionally accepts execution options such as queue selection and countdown. A countdown is a requested delay before eligibility, not a guarantee that work begins at that instant: available worker capacity still matters.

A Celery task ID identifies an invocation. Job 7 identifies our business obligation. A user retry can create another task ID for the same job, while Celery's explicit task retry preserves the task ID across attempts. Neither task ID behavior replaces a unique business identity in the result store. If a caller changes input under the same job identity, the worker must reject the mismatch or create a new job, rather than silently reusing a result from different input.

The lookup therefore checks stored revision before returning a previous result. Revision 2 requested for immutable revision-1 job 7 is a permanent error in this model. It must fail even though job 7 already has a completed summary.

## 4.4.1.2 Retry the failure that might change

A temporary network outage may resolve. A missing job or invalid revision will not become valid because the worker repeats it rapidly. Catch a defined transient exception around the uncertain operation, while allowing permanent validation and programming errors to surface as failures.

The construction fragment is:

```python
except TransientFailure as exc:
    raise self.retry(exc=exc, countdown=0)
```

A bound task receives its task instance as `self`, giving it access to retry behavior and request metadata. `self.request.retries` starts at zero. With `max_retries=2`, attempts carry retry counts zero, one, and two: at most three attempts, not two. `retry` schedules another attempt and ordinarily raises Celery's Retry control exception; the surrounding task must not continue into the success path. Once the retry allowance is exhausted, the supplied exception becomes the failure reported by this example.

Zero countdown is only for the quick deterministic experiment. Production retries usually need increasing delay and jitter, a randomized spread that prevents many workers from retrying together. With an illustrative base of one second and exponential growth, delays might have upper bounds one, two, four, and eight seconds, each additionally subject to a cap and randomness. Set an overall job deadline too: a bound on attempt count alone does not bound elapsed time when each call can block.

Celery's automatic-retry options can express selected exception classes, backoff, caps, and jitter. They are a convenience around the same policy choice. Do not automatically retry every Exception: a malformed message or deterministic parser bug can waste the attempt budget and crowd out recoverable work. Give upstream calls their own connection and operation timeouts; forcibly terminating a task is a last-resort resource control, not proof the remote side effect was canceled.

## 4.4.1.3 Put repeat protection around the stored effect

On attempt zero and one, the fixture raises TransientFailure. On attempt two, `Guide.upper()` produces `GUIDE`. That deterministic transformation stands in for computation and performs no external call. Result insertion uses `(tenant,job)` as its primary key.

```python
with db:
    db.execute('BEGIN IMMEDIATE')
    old = db.execute('SELECT output FROM completed WHERE tenant=? AND job=?',
                     (tenant, job)).fetchone()
    if old is not None:
        return old[0]
    db.execute('INSERT INTO completed VALUES (?,?,?)', (tenant, job, output))
```

This fragment is the body of `commit_result` after connection acquisition. SQLite's immediate write transaction serializes competing writers before the check. The context manager commits on normal exit and rolls back on exceptions. The completion check and insert share that transaction, so two workers cannot both create a result for the same key. The outer `closing` context in the reference closes the connection; SQLite's transaction context alone does not close it.

The earlier lookup is only an optimization to skip already completed computation. The final transactional check supplies correctness when two deliveries both pass the initial lookup. Computation happens outside the write transaction so slow work does not hold SQLite's write lock. This can duplicate computation under concurrency; it suppresses duplicate committed results, not duplicate CPU work or provider charges.

```text
receive job -> validate immutable input -> already done?
                         |                    |
                         v                   reuse
                   compute or retry
                         |
                         v
           transaction: reuse or insert result
                         |
                    return success
```

A real model call can succeed while its response is lost. Retrying may call and bill it again. Use a provider-supported operation key where its semantics fit, or persist an external operation reference and reconcile uncertain outcomes. A database uniqueness constraint cannot make an independent remote service participate in the same local transaction.

## 4.4.1.4 Separate retry from redelivery and publication

An explicit retry is a new scheduled attempt chosen by the task. Redelivery is a broker returning an unacknowledged message after a delivery was not completed under the broker's protocol. Acknowledgement tells the broker it can retire a delivery; a result-backend SUCCESS record is a separate piece of state.

The task requests late acknowledgement, `acks_late=True`, to acknowledge after normal execution. Celery still documents worker-child termination cases acknowledged even with this flag. `task_reject_on_worker_lost` changes some of that behavior and can produce repeated failure loops. Pool, broker, transport, timeout, and worker-loss settings must be evaluated together; this lesson's threaded solo worker does not test child-process death.

An ordinary task exception also does not imply automatic broker redelivery. Celery 5.7.0 enables `task_acks_on_failure_or_timeout` by default, so a failed late-acknowledged task can still have its delivery acknowledged. The manual rejection/DLQ example in 4.4.3 is not a claim that a Celery ValueError automatically reaches a dead-letter queue. Define terminal job state and the selected failure policy explicitly.

`max_retries` bounds explicit Celery retry attempts for that invocation, not all possible broker redeliveries, new submissions, or worker-loss loops. If the business needs a global attempt or elapsed-time budget, retain that policy with the job and enforce it across those paths.

Publication can also fail before any worker sees the task. Committing a job then publishing creates the dual-write gap examined in 4.2.4. Retain an outbox intent with the job transaction, relay it with retry, and accept that a crash after publication but before marking the intent can publish twice. Our duplicate-safe result boundary is useful precisely because reliable publication still permits repeats.

For production work, expose authoritative job state such as pending, running, completed, and failed, with attempt history and a bounded recovery policy. Keep task arguments and logs free of raw credentials and unnecessary document content. Route long model jobs separately from short notifications where their execution and capacity requirements differ. Prefetch, the number of deliveries a worker reserves ahead, affects fairness but does not create additional processing capacity.

## 4.4.1.5 Run actual retry attempts through a worker

Save as `celery_retries.py`. Install `celery==5.7.0 kombu==5.7.0` and run `python celery_retries.py`. Executed with CPython 3.13.11 and SQLite 3.45.1. The worker uses a solo pool in a thread, an in-memory broker, and an in-memory result backend. These exercise Celery dispatch and retry rather than eager-mode emulation, but all messaging and results disappear with this process. The temporary SQLite file is not a durable deployment.

```python file=celery_retries.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile

from celery import Celery
from celery.contrib.testing.worker import start_worker


app = Celery('chapter44', broker='memory://', backend='cache+memory://')
app.conf.update(task_serializer='json', result_serializer='json',
                accept_content=['json'], worker_prefetch_multiplier=1,
                broker_transport_options={'polling_interval': 0.05})
attempts = []


class TransientFailure(Exception):
    pass


def lookup(tenant, job, revision):
    with closing(sqlite3.connect(app.conf.lesson_db)) as db:
        row = db.execute('SELECT revision,title FROM jobs WHERE tenant=? AND id=?',
                         (tenant, job)).fetchone()
        if row is None or row[0] != revision:
            raise ValueError('missing job or mismatched revision')
        done = db.execute('SELECT output FROM completed WHERE tenant=? AND job=?',
                          (tenant, job)).fetchone()
        return row[1], None if done is None else done[0]


def commit_result(tenant, job, output):
    with closing(sqlite3.connect(app.conf.lesson_db, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT output FROM completed WHERE tenant=? AND job=?',
                             (tenant, job)).fetchone()
            if old is not None:
                return old[0]
            db.execute('INSERT INTO completed VALUES (?,?,?)', (tenant, job, output))
            return output


@app.task(bind=True, name='lesson.summarize', max_retries=2, acks_late=True)
def summarize(self, tenant, job, revision):
    attempts.append((tenant, job, self.request.id, self.request.retries))
    title, previous = lookup(tenant, job, revision)
    if previous is not None:
        return previous
    try:
        if self.request.retries < app.conf.failure_budget.get((tenant, job), 0):
            raise TransientFailure('fixture upstream unavailable')
        output = title.upper()  # deterministic stand-in, no external provider
    except TransientFailure as exc:
        raise self.retry(exc=exc, countdown=0)
    return commit_result(tenant, job, output)


def main():
    with tempfile.TemporaryDirectory() as directory:
        app.conf.lesson_db = str(Path(directory) / 'jobs.db')
        app.conf.failure_budget = {('acme', 7): 2, ('acme', 8): 99}
        with closing(sqlite3.connect(app.conf.lesson_db)) as db:
            db.executescript('''
                CREATE TABLE jobs(tenant TEXT,id INTEGER,revision INTEGER,title TEXT,
                                  PRIMARY KEY(tenant,id));
                CREATE TABLE completed(tenant TEXT,job INTEGER,output TEXT,
                                       PRIMARY KEY(tenant,job));
                INSERT INTO jobs VALUES ('acme',7,1,'Guide'),('acme',8,1,'Draft');
            ''')
        with start_worker(app, pool='solo', concurrency=1, perform_ping_check=False,
                          shutdown_timeout=10, loglevel='CRITICAL'):
            first = summarize.delay('acme', 7, 1)
            assert first.get(timeout=10, interval=0.05) == 'GUIDE'
            duplicate = summarize.delay('acme', 7, 1)
            assert duplicate.get(timeout=10, interval=0.05) == 'GUIDE'
            bad = summarize.delay('acme', 7, 2)
            assert isinstance(bad.get(timeout=10, interval=0.05, propagate=False), ValueError)
            failed = summarize.delay('acme', 8, 1)
            assert isinstance(failed.get(timeout=10, interval=0.05, propagate=False), TransientFailure)
        assert [a[3] for a in attempts if a[2] == first.id] == [0, 1, 2]
        assert len([a for a in attempts if a[2] == duplicate.id]) == 1
        assert len([a for a in attempts if a[2] == bad.id]) == 1
        assert [a[3] for a in attempts if a[2] == failed.id] == [0, 1, 2]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: commit_result('acme', 9, 'EXTRA'), range(2)))
        assert results == ['EXTRA', 'EXTRA']
        with closing(sqlite3.connect(app.conf.lesson_db)) as db:
            assert db.execute('SELECT * FROM completed ORDER BY job').fetchall() == [
                ('acme', 7, 'GUIDE'), ('acme', 9, 'EXTRA')]
    print('retry attempts 0/1/2; stable retry ID; duplicate reused; permanent/exhausted failures passed')


if __name__ == '__main__':
    main()
```

Executed output: `retry attempts 0/1/2; stable retry ID; duplicate reused; permanent/exhausted failures passed`. The assertions verify two transient failures followed by success, one invocation identity across retry attempts, a separate duplicate invocation that reuses the stored result, revision mismatch without retry, and an exhausted job with no completed result. After the solo worker exits, two threads with separate database connections also contend to store one result for fixture key `(acme,9)`; both receive EXTRA and only one row exists. That direct storage test bypasses job lookup intentionally to isolate the conditional result transition. The global attempts list and failure budget are test instrumentation confined to the solo worker; they are not a distributed attempt counter.

These checks do not establish broker durability, process-crash redelivery, provider idempotency, concurrent Celery task execution, or correctness of an actual authorization adapter. [4.4.3](README.md#topic-4-4-3) will exercise a real RabbitMQ delivery boundary.

## 4.4.1.6 Try finding the effect that still happens twice

**Exercise:** Two workers both finish the same expensive model call before either inserts the result. The completion table contains one row. How many calls might Acme have paid for, and did the result transaction fail?

**Explanation:** It may have paid for two calls. The result transaction did its stated job: one committed business result. It did not serialize or deduplicate remote computation. Add provider-level request identity or an explicit reservation/reconciliation design if duplicate external cost is unacceptable. Holding a database lock during a remote call introduces long lock lifetimes and still cannot atomically roll back an already completed provider effect.

**Implementation variation:** Inject a crash after storing the result but before acknowledgement, then run another delivery against the same database in a separate worker process and real broker. Expect reuse of the stored result. Also inject a lost remote response and state whether the outcome is unknown, retryable, or discoverable through provider lookup. Keep those two failure windows separate in the explanation.

Retry restores an opportunity to finish; idempotency controls the consequences of using that opportunity more than once. A reliable task design names both the recoverable obligation and the precise effect its repeat protection covers.

## Sources

- [Celery 5.7.0: Tasks](https://docs.celeryq.dev/en/v5.7.0/userguide/tasks.html) — bound tasks, retry identity and counts, automatic backoff, acknowledgement, and worker-loss qualifications.
- [Celery 5.7.0: Acknowledgement configuration](https://docs.celeryq.dev/en/v5.7.0/userguide/configuration.html#task-acks-on-failure-or-timeout) — failure acknowledgement behavior, distinct from explicit retry and worker-loss policy.
- [Celery 5.7.0: Calling Tasks](https://docs.celeryq.dev/en/v5.7.0/userguide/calling.html) — publication versus local calls, execution options, and publication retry.
- [Celery 5.7.0: Testing](https://docs.celeryq.dev/en/v5.7.0/userguide/testing.html) — worker-based testing and limitations of eager mode.
- [AWS Prescriptive Guidance: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — retained publication intent and duplicate delivery at the database/broker boundary.

Verified on: 2026-12-13

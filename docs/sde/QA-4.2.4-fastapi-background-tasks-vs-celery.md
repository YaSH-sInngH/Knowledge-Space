<a id="topic-4-2-4"></a>
# 4.2.4 FastAPI background tasks vs Celery

The API returns “job accepted” and begins processing Guide after sending the response. A deployment restarts that process before the work finishes. The customer has a receipt but no result. Moving work after response delivery shortened one waiting path; it did not establish who would remember and recover the obligation.

This hypothetical incident motivates [4.2.4](README.md#topic-4-2-4). Build on [4.2.3's lifetimes](QA-4.2.3-fastapi-lifespan-and-middleware.md#topic-4-2-3) and [4.1.2's operation identity](QA-4.1.2-http-idempotency.md#topic-4-1-2). FastAPI BackgroundTasks schedules work in the web application's process. Celery provides task messaging and workers with separately configurable execution and delivery behavior. The choice changes an ownership boundary, not just an import.

## 4.2.4.1 Observe what “after the response” means

Start with a small notification. The handler attaches a callable to its response rather than sending an email before it can return. FastAPI's BackgroundTasks integrates Starlette's in-process response background mechanism. Ordinary functions run through thread execution; async functions are awaited. An async task containing blocking I/O or expensive computation can still block the event loop unless that work is handled appropriately.

The construction fragment is:

```python
tasks.add_task(notify, 7)
return {'job': 7}
```

Pass the callable and its arguments, not `notify(7)`, which would execute immediately while constructing the call. Job 7 is an identifier the task can use to reload what it needs. Passing an open request-owned session or response iterator would couple deferred work to a resource whose owner may already have ended.

A wrapper records the final response-body event before notify runs. In the tested ordinary JSON response, the sequence is handler, body finished, notify. That is a framework send boundary, not proof that a remote browser rendered the body before notification began. TestClient also waits for application/background completion before returning control to the test, so its call duration is not evidence of how soon a network client would see the response.

Multiple attached background tasks execute in order in this mechanism. If one raises, later tasks do not get their turn. Our deliberately broken route attaches a failing task followed by a notification; the body has already finished when failure occurs, so its HTTP 202 cannot be rewritten as a new error response. HTTP 202 means accepted for processing, not completed successfully. Expose durable job state if callers need to distinguish later success, failure, and unknown outcome.

## 4.2.4.2 Decide who remembers the obligation

In-process tasks are useful when short, bounded work can share the web process and its best-effort loss policy is acceptable. They do not supply a durable broker, cross-process task ownership, admission control, or automatic recovery after process death. An externally important notification may still require stronger delivery even if sending it is quick.

A Celery producer publishes a task message to a broker, the messaging intermediary. A worker receives the message and invokes a registered task. A result backend can retain execution results/status under its configured policies; that is distinct from the application's authoritative job record and the broker's pending messages.

```text
API -> broker -> worker -> business result store
         |         |
      delivery   execution + acknowledgement
```

The task name selects the registered operation; serialized arguments should carry stable IDs and bounded values rather than live Python sessions or arbitrary executable objects. The worker opens its own resources under its own process lifetime. The fixture accepts JSON task messages only; serializer choice and broker permissions belong to the deployment's trust boundary.

`process.delay(7)` submits a message and returns an AsyncResult handle, whereas directly calling `process(7)` invokes the task locally. A message's task ID identifies that invocation; business job 7 can be delivered through several invocations. A web handler that immediately calls `.get()` on the result puts its waiting dependency back into the request. We wait only in the test to verify completion.

## 4.2.4.3 Make repeated delivery harmless at the effect boundary

Acknowledgement tells the broker that the worker has accepted completion of a delivery under the selected policy. Early acknowledgement can lose recoverability for work that starts and then dies. Late acknowledgement can allow repeat delivery after some failures, so the task must tolerate repeats. Neither setting creates an exactly-once business transaction.

The fixture declares acks_late=True, but the test does not crash a worker or prove redelivery. Celery documents cases where a terminated child is acknowledged even with late acknowledgement; options such as task_reject_on_worker_lost alter that behavior and can introduce failure loops. Select broker, acknowledgement, retry, visibility, and timeout policies together, and test the actual failure model rather than copy one flag as a reliability guarantee.

Our task creates one completed result for job 7 under a unique job key. BEGIN IMMEDIATE serializes the SQLite writer while it checks prior completion and inserts the result. First delivery reads Guide, computes GUIDE, and inserts it. A second delivery sees the completed row and returns its existing output without creating a second effect.

```python
prior = db.execute(
    'SELECT output FROM completed WHERE job=?', (job,)
).fetchone()
if prior:
    return {'new': False, 'output': prior[0]}
```

This partial branch belongs inside the transaction in the complete program. A free-standing precheck would not coordinate concurrent writers. The unique completed-job key also supplies an authoritative database identity. This protects the local result record; it does not atomically call or bill an external model provider. An external effect needs its own request identity or reconciliation protocol.

A retry is also a policy decision. Retry transient connection failures with bounded attempts/deadlines and appropriate backoff, not every validation error or permanently invalid document. Isolate expensive CPU/model work from the web process when its execution and capacity needs justify it, but remember that worker counts multiply memory and connection use. A queue can accumulate unbounded delay if producers exceed sustainable service capacity.

## 4.2.4.4 Execute both mechanisms without disguising the broker

Save `background_lab.py`, install `fastapi==0.121.0 starlette==0.49.3 pydantic==2.12.4 httpx==0.28.1 celery==5.5.3`, and run `python background_lab.py` in a virtual environment. The executed environment used CPython 3.13.11 and SQLite 3.45.1.

The Celery test starts a real worker in a thread with a solo execution pool, an in-memory broker transport, and an in-memory result backend. It exercises message publication, worker dispatch, serialization, result retrieval, and duplicate business-effect suppression. Those transports are confined to this process and lose their data when it exits. This is intentionally not evidence of a durable distributed broker or process-crash recovery. It avoids eager mode, which executes an emulation locally rather than exercising the same worker/message path.

The SQLite file is temporary, and its path is trusted worker configuration, not a caller-supplied message field. Each task opens and closes a new database connection. The two tasks receive the same business ID but distinct task invocations. The wrapper passes lifespan events through so TestClient's application lifecycle can run normally.

```python file=background_lab.py
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from celery import Celery
from celery.contrib.testing.worker import start_worker
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

app = FastAPI()
events = []


def notify(job):
    events.append('notify:'+str(job))


def fail():
    events.append('failed-task')
    raise RuntimeError('fixture task failure')


@app.post('/jobs',status_code=202)
def submit(tasks:BackgroundTasks):
    events.append('handler')
    tasks.add_task(notify,7)
    return {'job':7}


@app.post('/broken',status_code=202)
def broken(tasks:BackgroundTasks):
    tasks.add_task(fail)
    tasks.add_task(notify,8)
    return {'job':8}


async def observed(scope,receive,send):
    async def record(message):
        await send(message)
        if message['type']=='http.response.body' and not message.get('more_body',False):
            events.append('body-finished')
    await app(scope,receive,record)


queue = Celery('lesson',broker='memory://',backend='cache+memory://')
queue.conf.update(task_serializer='json',accept_content=['json'],result_serializer='json')


@queue.task(name='lesson.process',acks_late=True)
def process(job):
    with closing(sqlite3.connect(queue.conf.fixture_db,timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT output FROM completed WHERE job=?',(job,)).fetchone()
            if prior:
                return {'new':False,'output':prior[0]}
            title = db.execute('SELECT title FROM jobs WHERE id=?',(job,)).fetchone()[0]
            output = title.upper()
            db.execute('INSERT INTO completed VALUES(?,?)',(job,output))
            return {'new':True,'output':output}


if __name__ == '__main__':
    with TestClient(observed,raise_server_exceptions=False) as client:
        assert client.post('/jobs').status_code==202
        assert events==['handler','body-finished','notify:7']
        events.clear()
        assert client.post('/broken').status_code==202
        assert events==['body-finished','failed-task']
    with tempfile.TemporaryDirectory() as directory:
        queue.conf.fixture_db = str(Path(directory)/'jobs.sqlite3')
        with closing(sqlite3.connect(queue.conf.fixture_db)) as db:
            db.executescript('CREATE TABLE jobs(id INTEGER PRIMARY KEY,title TEXT); INSERT INTO jobs VALUES(7,\'Guide\'); CREATE TABLE completed(job INTEGER PRIMARY KEY,output TEXT NOT NULL);')
        with start_worker(queue,pool='solo',concurrency=1,perform_ping_check=False,shutdown_timeout=10):
            first = process.delay(7).get(timeout=8)
            second = process.delay(7).get(timeout=8)
        assert first=={'new':True,'output':'GUIDE'}
        assert second=={'new':False,'output':'GUIDE'}
        with closing(sqlite3.connect(queue.conf.fixture_db)) as db:
            assert db.execute('SELECT count(*) FROM completed').fetchone()==(1,)
    print('response-before-task; task failure preserves 202 and stops later task; real memory-transport worker; duplicate effect suppressed')
```

The executed FastAPI path recorded response completion before notification. The failure path retained 202 and did not run its later notification. The real Celery worker produced a new GUIDE result on the first delivery and reused it on the second; the completion table contained one row. None of these observations establishes what survives loss of this process or host.

## 4.2.4.5 Close the database-to-broker gap

Suppose the API commits a job row, then crashes before publishing its Celery message. Publishing before commit has the inverse risk: the worker may run before the row exists, or a later transaction rollback may leave an unwanted message. A framework task helper cannot make two independent systems share one local database transaction.

A transactional outbox records the job and an intent-to-publish row in the same database transaction. A relay later publishes retained intents and marks progress. Failure after publish but before marking can produce another delivery, which is why the worker's business identity still matters. This design is an extension, not implemented by the memory-transport fixture.

For an exercise, a team proposes using a database on-commit callback to publish and calls the gap solved. **Explanation:** the callback prevents publication before a successful commit, but the process can still die between that commit and callback completion. An outbox retains the intent for another owner to find; an ordinary callback alone does not.

For a substantial variation, sketch an outbox with unique event identity, business job identity, serialized versioned payload, and delivery progress. **Solution reasoning:** create job and intent atomically, let a retrying relay publish using the stable event identity, and make the consumer's effect conditional on a retained business identity. Inject failures before commit, after commit/before publish, and after publish/before marking. Expect no job or intent in the first case, recoverable intent in the second, and possible duplicate delivery with one effect in the third. Use a real broker and separate worker process before claiming those operational recovery properties were tested.

Work deferred past a response still needs an owner, memory of its obligation, and a rule for repeated execution. Choose the mechanism by those requirements rather than by how quickly the handler can say accepted.

## Sources

- [FastAPI: Background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/) — attachment/injection of in-process tasks and the distinction from heavier distributed task execution.
- [Starlette 0.49.3: Background tasks](https://raw.githubusercontent.com/encode/starlette/0.49.3/docs/background.md) — response-send ordering and stopping later tasks after an exception.
- [Celery 5.5.3: Tasks](https://docs.celeryq.dev/en/v5.5.3/userguide/tasks.html) and [Calling tasks](https://docs.celeryq.dev/en/v5.5.3/userguide/calling.html) — task execution, message submission, acknowledgement qualifications, retries, and task invocation APIs.
- [Celery 5.5.3: Testing](https://docs.celeryq.dev/en/v5.5.3/userguide/testing.html) — worker-based testing and eager-mode limitations.
- [AWS Prescriptive Guidance: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — first-party explanation of the database/message dual-write gap, retained intent, and duplicate-delivery considerations.

Verified on: 2026-12-13

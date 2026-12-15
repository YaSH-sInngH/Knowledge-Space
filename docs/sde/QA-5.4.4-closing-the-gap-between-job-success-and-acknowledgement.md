<a id="topic-5-4-4"></a>
# 5.4.4 Closing the gap between job success and acknowledgement

Guide's worker has a model answer and commits job 7 as succeeded. Before acknowledging the queue delivery, its process disappears. The queue correctly redelivers the job. Running the provider call again would waste money and might generate a different answer; acknowledging every repeated delivery immediately could instead lose work whose first attempt never committed. The next attempt must consult retained state, not infer completion from the delivery count.

## 5.4.4.1 Name three completion boundaries

Provider completion means the external service performed its operation under its own contract. Job completion means Guide durably recorded its accepted result. Delivery acknowledgement means the transport may retire that delivery under its configured rules. None is automatically the same event.

```text
retain intent -> provider effect -> local success -> acknowledge
                         ^               ^
                         |               |
                  interruption A   interruption B
```

At interruption B, a later attempt can find local success and avoid redoing the work. At interruption A, Guide may still see pending even though the provider completed. That distinction makes a stored success marker valuable but insufficient for every crash window.

The outbox in [5.4.3](QA-5.4.3-outbox-pattern-and-enqueue-before-commit-race.md#topic-5-4-3) preserves dispatch intent. The [5.4.1 inbox](QA-5.4.1-idempotent-consumers-and-idempotency-keys.md#topic-5-4-1) coordinates local effects with incoming identity. Here we examine an external operation that cannot join the local transaction.

## 5.4.4.2 Let a completed job answer redelivery

The worker first reads persisted job state. This partial branch from `worker` is deliberately before the provider call:

```python
if status == 'succeeded':
    return
```

A successful return lets the caller proceed toward acknowledgement. It does not mean “every delivery of a known ID is safe”; it means this job already has a retained completed outcome. If the row is still pending, work or recovery remains necessary.

Store the answer reference and success state together. Otherwise a worker can observe “succeeded” with no usable result, or the answer can exist without a discoverable success decision. If large output lives in blob storage, apply the publication lifecycle from [5.3.13](QA-5.3.13-blob-storage.md#topic-5-3-13) before claiming the result is retained.

Acknowledging before that durable transition creates a loss window. A crash afterward can leave pending work with no transport redelivery. Keeping the delivery outstanding until success favors repeated attempts; retained state makes those attempts safe within the protected scope.

## 5.4.4.3 Recover the earlier external gap using stable intent

For interruption A, the operation may exist only at the provider. Retain a stable provider request identity before making the call. On retry, reuse that identity and the same meaning. A provider with a suitable idempotency/retrieval contract can return the existing operation result rather than execute a new operation.

Our synthetic provider has its own SQLite file. It records `(key, meaning, result)` atomically and returns the retained result for matching repeats. It separately counts attempts, allowing us to distinguish two calls from two completed provider operations. A request-key conflict raises an error rather than silently replaying a different request.

This is a declared provider model, not an assumed feature of every model API. A provider might deduplicate for a limited interval, return only operation identity, or leave failed requests ambiguous. Verify those details for the selected version. Without an enforceable identity or authoritative query path, automatically repeating an ambiguous external side effect may be unsafe; reconciliation or human handling can be the correct next state.

## 5.4.4.4 Terminate a real process at each boundary

The complete example uses `multiprocessing` with the `spawn` method: each worker is a separate interpreter process. `os._exit(31)` ends that process without normal Python cleanup at a controlled point after the relevant database commit. Parent tests inspect files through newly opened connections, then start a new worker.

Save and run with Python 3.13. The `if __name__ == '__main__'` guard prevents a spawned interpreter from recursively launching the test when it imports the module. All data lives in temporary directories; no external provider or broker is contacted.

Runnable file: [completion_crash.py](code/5.4.4/completion_crash.py). From `docs/sde`, run `python code/5.4.4/completion_crash.py`. The complete file is reproduced below.

```python file=completion_crash.py
"""Real child-process exits; local durable provider and acknowledgement models."""
from contextlib import closing
import multiprocessing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(local, provider):
    with closing(sqlite3.connect(local)) as db:
        db.executescript('''
        CREATE TABLE jobs(id INTEGER PRIMARY KEY,request_key TEXT UNIQUE,
                          meaning TEXT,status TEXT,result TEXT);
        INSERT INTO jobs VALUES (7,'Acme:job7:model','Acme/doc7/r2','pending',NULL);
        ''')
    with closing(sqlite3.connect(provider)) as db:
        db.executescript('''
        CREATE TABLE operations(key TEXT PRIMARY KEY,meaning TEXT,result TEXT);
        CREATE TABLE attempts(key TEXT);
        ''')


def provider_call(provider, key, meaning):
    with closing(sqlite3.connect(provider)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO attempts VALUES (?)', (key,))
            row = db.execute('SELECT meaning,result FROM operations WHERE key=?', (key,)).fetchone()
            if row:
                if row[0] != meaning:
                    raise ValueError('provider key conflict')
                return row[1]
            result = 'retained answer for '+meaning
            db.execute('INSERT INTO operations VALUES (?,?,?)', (key, meaning, result))
        return result


def worker(local, provider, interruption):
    with closing(sqlite3.connect(local)) as db:
        key, meaning, status = db.execute(
            'SELECT request_key,meaning,status FROM jobs WHERE id=7').fetchone()
    if status == 'succeeded':
        return
    answer = provider_call(provider, key, meaning)
    if interruption == 'after_provider':
        os._exit(31)
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute("UPDATE jobs SET status='succeeded',result=? WHERE id=7", (answer,))
    if interruption == 'after_completion':
        os._exit(31)


def run_process(local, provider, interruption):
    child = multiprocessing.get_context('spawn').Process(
        target=worker, args=(local, provider, interruption))
    child.start()
    child.join(15)
    if child.is_alive():
        child.terminate()
        child.join()
        raise RuntimeError('child did not finish within test bound')
    assert child.exitcode == (0 if interruption == 'none' else 31), child.exitcode


def main():
    for phase, expected_attempts in [('after_provider', 2), ('after_completion', 1)]:
        with TemporaryDirectory() as directory:
            local, provider = [Path(directory)/name for name in ('jobs.db', 'provider.db')]
            setup(local, provider)
            acknowledged = False
            run_process(local, provider, phase)
            assert not acknowledged  # delivery is offered again in this model
            with closing(sqlite3.connect(local)) as db:
                expected = 'pending' if phase == 'after_provider' else 'succeeded'
                assert db.execute('SELECT status FROM jobs').fetchone() == (expected,)
            run_process(local, provider, 'none')
            acknowledged = True
            with closing(sqlite3.connect(local)) as db:
                assert db.execute('SELECT status,result FROM jobs').fetchone() == (
                    'succeeded', 'retained answer for Acme/doc7/r2')
            with closing(sqlite3.connect(provider)) as db:
                assert db.execute('SELECT count(*) FROM operations').fetchone() == (1,)
                assert db.execute('SELECT count(*) FROM attempts').fetchone() == (expected_attempts,)
            assert acknowledged
    print('process exits after provider and completion recovered; one retained provider operation')


if __name__ == '__main__':
    main()
```


For `after_provider`, the first worker exits after the provider transaction commits. Local job state is still pending. The restarted worker calls the provider again with the retained key, obtains the same answer, and commits success. The provider has two attempts but one operation.

For `after_completion`, the first worker exits after local success. The restarted worker returns at the success branch and never contacts the provider. There is one provider attempt and one operation. In both cases, the parent marks the modeled acknowledgement only after a successful worker exit.

The file was executed with CPython 3.13.11 and SQLite 3.45.1. Unlike a raised exception, the injected exit actually removes the child process. It still does not simulate an operating-system crash, disk loss, replicated broker recovery, or an actual HTTP timeout. The acknowledgement flag is explicitly a delivery model, while database reopening and process termination are real local operations.

## 5.4.4.5 Keep ownership and retries from undoing completion

Concurrent workers can still race before either commits success. This fixture's main test intentionally uses successive workers; it makes no multi-worker single-execution claim. A real implementation should have conditional state transitions, claim generations when needed, and retained external identity. A stale worker must not overwrite a newer authorized result merely because it once held a lease. Fencing and revision checks protect different parts of that problem.

A delivery acknowledgement is also transport-specific. RabbitMQ delivery tags are channel-scoped; acknowledging on a replacement channel is not a valid replay strategy. SQS uses receive/delete lifecycle and receipt handles. Let the broker adapter handle the current delivery while the job ledger handles the durable logical operation.

Retained success needs a lifetime compatible with redelivery and result replay. If a cleanup task deletes completed jobs while old deliveries remain possible, consumers need a tombstone, another durable business identity, or an explicit policy for an unknown historical delivery. “Not found” does not reveal whether work never existed or was completed and forgotten.

## 5.4.4.6 Try interpreting the two counts

The provider attempts table contains two rows while its operations table contains one. Has the idempotency mechanism failed?

No. It suppresses repeated protected operations, not repeated requests. The second request recovered the first result. This distinction matters when interpreting retry metrics and provider charges under the provider's actual contract.

For a second exercise, generate a fresh provider key after interruption A. The model will create a second operation. The stable intent was the only fact connecting the repeated call to the earlier completed effect.

A missing acknowledgement says the transport needs another answer, not that the business work never happened. Retained completion and stable external intent let the next attempt discover which answer is justified.

## Sources

- [RabbitMQ: Acknowledgements and publisher confirms](https://www.rabbitmq.com/docs/confirms) — Consumer acknowledgement and channel-scoped delivery identifiers; documentation version 4.4.
- [AWS: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — Stable caller identity and recovering ambiguous outcomes within a defined retention contract.
- [Python 3.13 multiprocessing](https://docs.python.org/3.13/library/multiprocessing.html) — Spawned process lifecycle and main-module guard used in the executed interruption test.
- [Python 3.13 os._exit](https://docs.python.org/3.13/library/os.html#os._exit) — Immediate child termination without normal cleanup.

Verified on: 2026-12-15

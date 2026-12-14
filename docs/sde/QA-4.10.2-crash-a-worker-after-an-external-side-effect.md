<a id="topic-4-10-2"></a>
# 4.10.2 Crash a worker after an external side effect

Acme's order now exists once. The worker buys the promised Guide processing credit from a provider, receives a confirmation, and dies before saving that confirmation. The database still says unfinished. Should its replacement buy again?

This drill continues [4.10.1](QA-4.10.1-concurrently-retry-an-order-request.md#topic-4-10-1) and turns the uncertainty from [4.8.6](QA-4.8.6-why-a-queue-guarantee-does-not-make-an-external-side-effect-exactly-once.md#topic-4-8-6) into an actual process termination. The provider is a synthetic local HTTP service with a separate database. No money is spent and no real provider is contacted.

## 4.10.2.1 Stop between two durable facts

The order transaction retained delivery `(1, NULL)`. Here `NULL` means that the application has not recorded a provider reference. It does not mean that the provider has done nothing. The two databases cannot inspect each other's uncommitted work, and no shared transaction joins them.

```text
app: order 1, delivery unfinished
              |
              v
provider: commit purchase, return provider-1
              |
              v
worker: announce checkpoint, then get terminated
              |
              v
app: order 1, delivery still unfinished
```

Recording completion before calling the provider merely moves the problem: a crash between those steps would make unperformed work appear complete. We keep the unfinished record and arrange for the provider to recognize a repeated business operation.

Our fixture provider retains `guide-order:1`, the request's meaning, and `provider-1` together. Repeating that key with quantity one returns the same reference. Repeating it with quantity two conflicts. This is an explicit property of our synthetic provider; it is not a guarantee that every inference or payment API offers. A deployment must establish provider key scope, retention, conflict behavior, and reconciliation support before using this recovery strategy.

## 4.10.2.2 Give the replacement the same operation identity

Save the following file as `crash_drill.py` beside `order_drill.py`. Python 3.13's standard library is sufficient. The imported functions are exactly the saved implementation in 4.10.1, including the real HTTP client and server context manager.

The worker selects the first unfinished delivery and its order quantity, then closes that read connection before making HTTP requests. This drill has one worker and one unfinished order. It deliberately omits leases and concurrent worker selection; those are separate concerns from what the provider remembers about a repeated operation.

The consequential call is this partial fragment:

```python
status, response = request(provider, '/purchase', {'quantity':quantity},
                           key=f'guide-order:{order}')
```

For order 1, the formatted string becomes `guide-order:1` on both attempts. An attempt UUID would change after restart and defeat the provider's lookup. In a real deployment, include the durable application's namespace and environment when order numbers are not globally unique, and never recycle the business identity while an old operation may be replayed.

The provider's handler begins a write transaction, looks up that key, compares the meaning if present, and otherwise inserts one effect. It commits before returning its HTTP 200 response, meaning the request succeeded. In this fixture, a row in `effects` represents the completed synthetic purchase. It is evidence we can inspect independently of the worker's memory.

After receiving that response, the deliberately doomed worker calls `checkpoint.set()`. This cross-process event tells the parent that it reached the chosen boundary. It then waits without holding a database transaction. The parent terminates that specific child process and joins it, requiring a nonzero exit code. We do not substitute a caught exception for death and then accidentally let cleanup code record completion.

Build that coordination in two pieces. This partial worker fragment comes after the provider response succeeds:

```python
if checkpoint is not None:
    checkpoint.set()
    Event().wait(60)
    raise RuntimeError('parent did not terminate this worker')
```

`checkpoint` is a cross-process event created by the parent. Its state changes from unset to set only after the provider has committed and returned. `Event()` here is instead a new, private thread event that nobody sets; waiting on it parks the doomed worker before its local update. The 60-second limit is a failure guard, not a timed guess about when the provider finishes. Recovery calls `worker` without a checkpoint and therefore skips this deliberately fatal path.

In the parent's partial controller, `child` is the spawned process and `checkpoint` is that shared event:

```python
if not checkpoint.wait(timeout=15):
    raise RuntimeError('worker never reached committed-provider boundary')
child.terminate()
child.join(timeout=10)
assert not child.is_alive() and child.exitcode != 0
```

The parent first knows only that the child started. A successful wait establishes that the child reached the checkpoint; it does not write any local completion record. Termination then stops that process, and `join` waits for its exit. The final condition requires both that it stopped and that it did not exit normally. At this point the provider retains `provider-1`, while the application still retains `(1, NULL)`. The complete controller below adds cleanup for failed waits or termination so an unsuccessful test does not abandon its child.

`spawn` starts a fresh interpreter rather than inheriting the parent's HTTP threads. Worker functions live at module scope so the child can import them. The `if __name__ == '__main__'` guard prevents imports from starting another test recursively. Timeouts make a missing checkpoint or failed termination visible instead of hanging indefinitely.

Python warns that terminating a process can leave shared queues or locks unusable. We do not recover through a queue or acquire the checkpoint event again after termination. The checkpoint is reached after the database connection is closed; the child then waits on its own private thread event. Forced termination is the experiment's fault injection, not a recommended routine worker shutdown procedure.

## 4.10.2.3 Recover and inspect both sides

Immediately after the kill, assert that the provider contains exactly `('guide-order:1', '{"quantity": 1}', 'provider-1')`, while the application's delivery remains `(1, NULL)`. Those two assertions establish the uncertainty window rather than inferring it from a log message.

Calling `worker` again performs recovery. It finds the unfinished delivery, repeats the same provider key and quantity, receives `provider-1`, and stores that reference locally. The effect count remains one. A third worker call finds no unfinished row and makes no purchase. The worker's local progress and the provider's deduplication cooperate; neither fact alone explains the result.

Finally, the test deliberately sends quantity one under `attempt-2`. The provider now contains two effects. This negative control demonstrates that our count assertion can observe duplication and that a stable key matters. It is an intentionally separate purchase in the fixture, not evidence that production retry policies are safe with arbitrary new keys.

```python file=crash_drill.py
"""Separate provider database, real HTTP, actual child termination."""
from contextlib import closing
import json
import multiprocessing as mp
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from order_drill import (Handler, connect, initialize, request, serve, snapshot)


class Provider(Handler):
    def do_POST(self):
        if self.path != '/purchase':
            return self.reply(404, {'error':'missing'})
        body = json.loads(self.raw())
        key = self.headers['Idempotency-Key']
        meaning = json.dumps(body, sort_keys=True)
        with closing(connect(self.server.path)) as db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT meaning,ref FROM effects WHERE key=?',
                               (key,)).fetchone()
            if prior:
                db.commit()
                if prior[0] != meaning:
                    return self.reply(409, {'error':'key_conflict'})
                return self.reply(200, {'ref':prior[1]})
            ref = 'provider-' + str(db.execute('SELECT count(*)+1 FROM effects').fetchone()[0])
            db.execute('INSERT INTO effects VALUES (?,?,?)', (key,meaning,ref))
            db.commit()
        self.reply(200, {'ref':ref})


def initialize_provider(path):
    with closing(connect(path)) as db:
        db.execute('CREATE TABLE effects(key TEXT PRIMARY KEY, meaning TEXT, ref TEXT)')


def worker(app, provider, checkpoint=None):
    # One worker and one unfinished order in this focused fixture.
    with closing(connect(app)) as db:
        row = db.execute('SELECT d.order_id,o.quantity FROM delivery d '
                         'JOIN orders o ON o.id=d.order_id '
                         'WHERE d.provider_ref IS NULL ORDER BY d.order_id LIMIT 1').fetchone()
    if row is None:
        return
    order, quantity = row
    # Stable across worker attempts, unlike a delivery-attempt UUID.
    status, response = request(provider, '/purchase', {'quantity':quantity},
                               key=f'guide-order:{order}')
    if status != 200:
        raise RuntimeError((status,response))
    if checkpoint is not None:
        checkpoint.set()
        # No database connection or transaction is held at the kill boundary.
        Event().wait(60)
        raise RuntimeError('parent did not terminate this worker')
    with closing(connect(app)) as db:
        db.execute('UPDATE delivery SET provider_ref=? WHERE order_id=?',
                   (response['ref'],order))


def crash_after_effect(app, provider):
    context = mp.get_context('spawn')
    checkpoint = context.Event()
    child = context.Process(target=worker, args=(str(app),provider,checkpoint))
    child.start()
    try:
        if not checkpoint.wait(timeout=15):
            raise RuntimeError('worker never reached committed-provider boundary')
        child.terminate()
        child.join(timeout=10)
        assert not child.is_alive() and child.exitcode != 0
    finally:
        if child.is_alive():
            child.kill()
            child.join(timeout=10)
        child.close()


def effects(path):
    with closing(connect(path)) as db:
        return db.execute('SELECT * FROM effects ORDER BY key').fetchall()


def main():
    with TemporaryDirectory() as directory:
        app = Path(directory)/'app.db'
        provider_db = Path(directory)/'provider.db'
        initialize(app)
        initialize_provider(provider_db)
        with serve(app) as base, serve(provider_db, Provider) as provider:
            assert request(base,'/orders',{'sku':'guide','quantity':1}) == (201,{'order':1,'quantity':1})
            crash_after_effect(app,provider)
            assert effects(provider_db) == [('guide-order:1','{"quantity": 1}','provider-1')]
            assert snapshot(app)['delivery'] == [(1,None)]
            worker(app,provider)
            assert snapshot(app)['delivery'] == [(1,'provider-1')]
            assert len(effects(provider_db)) == 1
            worker(app,provider)
            assert len(effects(provider_db)) == 1
            assert request(provider,'/purchase',{'quantity':2},key='guide-order:1')[0] == 409
            # A new attempt key defeats provider deduplication.
            assert request(provider,'/purchase',{'quantity':1},key='attempt-2')[0] == 200
            assert len(effects(provider_db)) == 2
    print('crash drill passed: worker killed, one recovered effect')


if __name__ == '__main__':
    main()
```

Run `python crash_drill.py`. The saved script was executed successfully on Python 3.13.11 with SQLite 3.45.1, producing:

```text
crash drill passed: worker killed, one recovered effect
```

The experiment kills an application worker, not the provider or database process. It does not test power loss, disk durability under hardware failure, broker acknowledgments, production failover, or recovery-time targets. It tests the narrower and consequential claim that this retained operation identity survives a worker crash after a separately committed synthetic effect.

## 4.10.2.4 Try removing the provider's memory

Predict the result if recovery occurs after the provider deletes its `guide-order:1` row. Modify a disposable copy of the fixture to delete that row between the crash and recovery, then inspect the operation count with an additional append-only audit table. Why is simply counting the remaining `effects` rows insufficient?

The replacement submits the original key, but the provider no longer remembers it. Another purchase can occur. Deleting the only effect row also deletes the evidence of the first purchase, so a final count of one would be misleading. An audit that retains both occurrences distinguishes duplicate prevention from forgetting previous effects.

Without a provider-supported safe retry or authoritative lookup, unfinished local work may need an explicit uncertain state and reconciliation. Blindly declaring success loses work; blindly declaring failure and resubmitting can spend twice.

A crash does not erase a remote decision. Recovery becomes safe only when the replacement can reconnect its unfinished local obligation to the provider's retained business identity.

## Sources

- [Python 3.13: multiprocessing](https://docs.python.org/3.13/library/multiprocessing.html) — spawn, process events, termination, joining, and the risks of terminating processes holding shared resources.
- [AWS Builders' Library: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — caller-provided request identities, semantic equivalence, and retention considerations; not a contract for our hypothetical provider.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — the separate transaction boundaries used by the two fixture databases.

Verified on: 2026-12-13

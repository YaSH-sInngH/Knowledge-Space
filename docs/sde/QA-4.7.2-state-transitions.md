<a id="topic-4-7-2"></a>
# 4.7.2 State transitions

Acme cancels a document-processing job. The dashboard shows cancelled, but a worker finishes milliseconds later and overwrites the row with succeeded. Both handlers wrote recognized status strings. The failure was the movement between them: neither checked whether its decision was still permitted.

This hypothetical continuation develops [4.7.2](README.md#topic-4-7-2). Use [4.7.1](QA-4.7.1-explicit-business-invariants.md#topic-4-7-1) for committed-state rules and [2.3.3](QA-2.3.3-timeouts-and-cancellation.md#topic-2-3-3) for why stopping a wait does not reverse an effect. We will define a small state machine, a model whose named states and allowed transitions describe the job's lifecycle, then make the database enforce the chosen transition at the moment it changes state.

## 4.7.2.1 Give each state an observable meaning

A queued job has been accepted but has not been claimed by a worker. Running means a worker has claimed it; that claim alone does not prove successful output. Succeeded means this model's processing result has been committed. Failed means processing reached a terminal failure under the chosen policy. Neither says that unrelated notifications have finished.

Cancellation needs two meanings. A queued job can move directly to cancelled because this model has not started its work. A running job first moves to cancel_requested: the service has accepted the request to stop, but the worker still needs to stop safely and acknowledge it. Only that acknowledgement makes it cancelled. Here cancelled means no successful processing result will be accepted for that execution, not that every external request or billable model computation has been undone.

```text
queued -> running -> succeeded
  |          |
  |          +----> failed
  |          |
  |          +----> cancel_requested -> cancelled
  |
  +----------------------------------> cancelled
```

The arrows are the policy, not a platform default. Our small model gives the first committed completion/cancel-request transition precedence. Once cancel_requested wins, a late success is rejected. If success commits first, cancellation cannot retroactively succeed. A different product might accept completed output after cancellation and charge only for completed work; that requires a different declared policy and accounting consequences.

## 4.7.2.2 A valid word is not a valid move

A CHECK constraint listing all six words prevents `succeeeded` from being stored. It does not distinguish queued-to-succeeded from running-to-succeeded. The first skips the claim boundary; the second is a permitted finish. Define the allowed pairs explicitly in application code, then ensure every writer uses that policy or enforce it through a suitable database boundary.

The complete example's `EDGES` set stores tuples such as `('running', 'succeeded')`. Testing membership rejects unsupported pairs before touching the database. This validates the requested kind of transition, but it cannot establish the current state: another writer may already have advanced the job.

The modifying statement supplies that second check:

```python
changed = db.execute('UPDATE jobs SET state=? WHERE tenant=? AND id=? AND state=?',
                     (new, tenant, job, old)).rowcount
if changed == 0:
    return False
```

This partial fragment from `move` asks the database to change exactly the authorized tenant's job **if it is still in the expected old state**. Affected-row count one means this transaction made that transition; zero means its premise did not match. Zero deliberately does not reveal whether a foreign, absent, or differently staged job exists. A real HTTP adapter must authenticate and authorize before this core; passing a tenant parameter alone is not authentication.

## 4.7.2.3 Trace the cancellation race through the predicate

Start job 7 at queued. Calling `move(..., 'queued', 'running')` changes one row. A cancellation uses `(new, tenant, job, old) = ('cancel_requested', 'acme', 7, 'running')`, so it also changes one row. Now a delayed worker's success statement still requires running. The stored row is cancel_requested, so the predicate matches nothing and the worker gets `False`.

```text
stored state          action                  changed rows
queued                claim                   1
running               request cancellation    1
cancel_requested      late success            0
cancel_requested      acknowledge stop        1
cancelled             repeat acknowledgement  0
```

A repeated acknowledgement is a no-op here, not another lifecycle event. The HTTP adapter may recognize an already achieved target as a successful repeat according to its operation contract; the internal boolean means only whether this call changed the row. Do not present zero as “cancellation failed” without inspecting the authorized lifecycle and deciding the intended response semantics.

Checking the state with SELECT and then doing an unconditional UPDATE would reopen the race. The condition belongs in the UPDATE. SQLite serializes competing writes in this experiment; PostgreSQL's isolation-dependent waiting, predicate rechecking, and possible serialization failures are taught in [3.4.5](QA-3.4.5-optimistic-locking.md#topic-3-4-5). Do not assume every production conflict is returned as zero rows at every isolation level.

## 4.7.2.4 Remember the move without splitting its commit

The dashboard needs an explanation for a changed status. After a successful update, insert an audit row containing tenant, job ID, old state, and new state:

```python
db.execute('INSERT INTO changes(tenant,job,old_state,new_state) VALUES (?,?,?,?)',
           (tenant, job, old, new))
```

This partial fragment is in the same transaction as the update. If the insert fails, the state update rolls back too. Otherwise an observer could see cancelled with no retained record explaining the transition. The example's audit is local history, not an immutable security ledger or a queue publication mechanism. Restricted write permissions and retention are separate requirements.

A worker crash while running creates a different problem: no one has acknowledged stop or completed work. This model has no lease or automatic takeover, so it can remain running indefinitely. Adding recovery needs execution-attempt identity and a way to reject an old worker after reassignment. Reusing running without distinguishing attempts permits a stale worker from an earlier attempt to satisfy the state predicate. State names alone are insufficient fencing.

## 4.7.2.5 Execute transitions and competing decisions

Save `transitions.py` and run `python transitions.py`. The self-contained standard-library script was executed with CPython 3.13.11 and SQLite 3.45.1. Its database is temporary, and separate connections perform competing updates. The helper exposes the core, not an HTTP endpoint or background runner.

```python file=transitions.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile


EDGES = {('queued', 'running'), ('queued', 'cancelled'),
         ('running', 'succeeded'), ('running', 'failed'),
         ('running', 'cancel_requested'), ('cancel_requested', 'cancelled')}


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
            CREATE TABLE jobs(tenant TEXT NOT NULL,id INTEGER NOT NULL,
              state TEXT NOT NULL CHECK(state IN
              ('queued','running','succeeded','failed','cancel_requested','cancelled')),
              PRIMARY KEY(tenant,id));
            CREATE TABLE changes(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,
              job INTEGER NOT NULL,old_state TEXT NOT NULL,new_state TEXT NOT NULL);
            INSERT INTO jobs VALUES ('acme',7,'queued'),('acme',9,'queued');
        ''')


def move(path, tenant, job, old, new, fail=False):
    if (old, new) not in EDGES:
        raise ValueError('unsupported transition')
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            changed = db.execute('UPDATE jobs SET state=? WHERE tenant=? AND id=? AND state=?',
                                 (new, tenant, job, old)).rowcount
            if changed == 0:
                return False
            db.execute('INSERT INTO changes(tenant,job,old_state,new_state) VALUES (?,?,?,?)',
                       (tenant, job, old, new))
            if fail:
                raise RuntimeError('injected before commit')
        return True


def state(path, job):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT state FROM jobs WHERE tenant='acme' AND id=?", (job,)).fetchone()[0]


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'states.db'
        setup(path)
        assert not move(path, 'beta', 7, 'queued', 'running')
        try:
            move(path, 'acme', 7, 'queued', 'succeeded')
        except ValueError:
            pass
        else:
            raise AssertionError('edge accepted')
        try:
            move(path, 'acme', 7, 'queued', 'running', fail=True)
        except RuntimeError:
            pass
        assert state(path, 7) == 'queued'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM changes').fetchone() == (0,)
        assert move(path, 'acme', 7, 'queued', 'running')
        assert move(path, 'acme', 7, 'running', 'cancel_requested')
        assert not move(path, 'acme', 7, 'running', 'succeeded')
        assert move(path, 'acme', 7, 'cancel_requested', 'cancelled')
        assert not move(path, 'acme', 7, 'cancel_requested', 'cancelled')
        assert state(path, 7) == 'cancelled'
        assert move(path, 'acme', 9, 'queued', 'running')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda target: move(path, 'acme', 9, 'running', target),
                                    ('succeeded', 'cancel_requested')))
        assert sum(results) == 1
        final = state(path, 9)
        assert final in {'succeeded', 'cancel_requested'}
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM changes WHERE job=9').fetchone() == (2,)
            assert db.execute('SELECT new_state FROM changes WHERE job=9 ORDER BY id DESC LIMIT 1').fetchone() == (final,)
    print('PASS: allowed edges, scope, cancellation race, audit rollback')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: allowed edges, scope, cancellation race, audit rollback`. The deterministic job-7 sequence proves rejection of late success after cancellation intent. Job 9 uses competing connections: either success or cancellation intent wins, exactly one transition changes the row, and the retained audit agrees with that winning state. The test intentionally accepts either winner; scheduling does not supply business precedence.

The rollback check injects an exception after writing state and audit but before commit. Both remain absent from committed history. This is a transaction failure experiment, not a process-kill or hardware-recovery test. No model cancellation, lease takeover, refunds, external side effects, or production finalizer has been tested.

## 4.7.2.6 Try changing the winner's meaning

**Exercise:** Cancellation intent wins the database race, but the model provider already accepted a paid inference request. Can the API promise that cancellation costs nothing?

**Solution:** No. The state transition controls acceptance of this job's result. It does not undo the provider's accepted work or charging policy. Record the provider operation, attempt cancellation if supported, and reconcile uncertain completion. Billing and refund rules must explicitly account for work already performed.

**Implementation variation:** Permit an operator to retry failed jobs. Why is simply adding `('failed', 'queued')` insufficient?

**Worked solution:** An old execution may still report a delayed result. Introduce an execution generation that advances when ownership changes, and require every worker completion to match both job state and its retained generation. If attempt 1 failed, attempt 2 starts running, and attempt 1 reports success late, a state-only predicate would accept it; a generation-1 predicate against stored generation 2 changes zero rows. Keep retry history and any charging/reconciliation policy connected to the correct attempt. Test this exact interleaving, then test that attempt 2 can still finish. This is a design extension, not a capability of the script above.

State words tell us where a job is; transition predicates tell us who may move it next. Giving cancellation intent and completed cancellation different meanings keeps the dashboard's promise aligned with what the system can actually know.

## Sources

- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — write coordination and commit/rollback boundaries for the executed local state machine.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — bound updates, affected-row counts, and transaction context behavior.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — production comparison for update conflicts and isolation-dependent outcomes; no PostgreSQL execution is claimed here.
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — row-value checks and why a list of valid status values does not itself encode transition history.

Verified on: 2026-12-13

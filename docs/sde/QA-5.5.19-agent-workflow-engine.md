<a id="topic-5-5-19"></a>
# 5.5.19 Tier 3 (AI/data): agent workflow engine

Guide's assistant proposes importing a folder, receives approval, then changes its plan to import a different folder. Before the new action finishes, the worker restarts. Re-running the planning prompt can produce a third plan, and blindly repeating the tool can create duplicate external work. A workflow engine must preserve which decision was approved and which action may already have happened, while treating model proposals as untrusted suggestions.

## 5.5.19.1 Separate reasoning from authority

An **agent workflow** combines model-driven choices with tool calls and retained progress. The model can propose an action; the engine decides whether the action is structurally valid, allowed for the current principal/tenant, within budget, and approved when required. A prompt saying “be careful” cannot replace those checks.

Define a workflow instance, step identity, plan/version, attempts, waiting conditions, results, and terminal or investigation state. Keep a registry of allowed tool schemas and server-derived scope. A model should not choose an unrestricted executable, URL, database connection, or tenant by supplying arbitrary arguments.

```text
model proposal -> schema + policy -> approved plan version
                                           |
                                    durable dispatch intent
                                           |
                                  idempotent action adapter
                                           |
                                    result/checkpoint
```

For a bounded import workflow, the useful states are planning, awaiting approval, dispatching, completed, failed/compensating, or needs attention. More sophisticated graphs can add parallel branches and joins, but every branch still needs an outcome identity and recovery contract.

## 5.5.19.2 Retain decisions that replay must not change

A nondeterministic model call belongs behind a recorded activity/result boundary. If a workflow engine replays its control history after a restart, it should use the retained decision rather than ask the model to “make the same choice again.” Pin prompt/model/tool schema versions and preserve the actual proposed arguments.

Temporal documents durable workflow execution and deterministic workflow constraints, while activities isolate external work. Those are features of that engine under its documented contract, not automatic properties of our SQLite fixture. A checkpoint of the last line of Python is not enough to reconstruct which remote effects completed.

A human approval must bind to a specific plan/version and argument meaning. Changing document 7 from two units to three invalidates the old approval. A reviewer's identity and authorization must be checked at approval time; the model cannot approve itself by setting a boolean argument.

The partial proposal update deliberately resets approval:

```sql
UPDATE workflow SET version=?, remaining=remaining-1,
plan=?, approved=0, state='awaiting_approval' WHERE id=1;
```

`remaining` bounds planning changes. A model that loops between superficially different plans cannot consume infinite tokens or create unbounded pending actions. Tool attempts, wall time, external spend, concurrency, and recursive/delegated depth need their own budgets too.

## 5.5.19.3 Freeze intent before the external action

When an approved plan begins dispatch, persist its exact plan and stable effect identity before contacting the tool. Do not allow replanning to mutate a dispatching action whose outcome may already be external. That uncertainty must be resolved or explicitly compensated before another incompatible action is authorized.

Our partial transition derives a key from workflow, step, and current plan version:

```python
key = f'Acme:w1:step1:v{version}'
```

The trusted tenant and workflow identity are server-owned. A real system should include any additional namespace required to avoid collisions. A retry of that accepted effect uses the same key and arguments. It does not create a new version merely because the response was lost.

The synthetic provider retains effect identity with plan meaning. After acceptance but before local completion, the fixture raises an exception. On resume, local `dispatching` retains the original key; the provider returns its already accepted effect. [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4) supplies the general external-gap reasoning.

## 5.5.19.4 Run approval drift and interrupted dispatch

The complete Python 3.13 example uses separate workflow and synthetic-provider SQLite files. No model or external tool is invoked; the only allowed action is the fixture's fixed Acme import reservation.

Runnable file: [durable_actions.py](code/5.5.19/durable_actions.py). From `docs/sde`, run `python code/5.5.19/durable_actions.py`. The complete file is reproduced below.

```python file=durable_actions.py
"""Durable approval/action identity fixture; synthetic provider, no model calls."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(local, external):
    with closing(sqlite3.connect(local)) as db:
        db.executescript('''CREATE TABLE workflow(id INTEGER PRIMARY KEY,version INTEGER,remaining INTEGER,
          plan TEXT,approved INTEGER,state TEXT,effect_key TEXT);
          INSERT INTO workflow VALUES (1,0,2,NULL,0,'planning',NULL);''')
    with closing(sqlite3.connect(external)) as db:
        db.execute('CREATE TABLE effects(key TEXT PRIMARY KEY,plan TEXT,result TEXT)');db.commit()


def propose(local, tool, arguments):
    if tool != 'reserve_import' or set(arguments) != {'document','units'}:
        raise ValueError('tool/argument allowlist refusal')
    if arguments['document'] != 7 or type(arguments['units']) is not int or not 1 <= arguments['units'] <= 5:
        raise ValueError('trusted Acme scope or cost policy refusal')
    plan = json.dumps({'tool':tool,'arguments':arguments},sort_keys=True,separators=(',',':'))
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            version,remaining,state = db.execute('SELECT version,remaining,state FROM workflow').fetchone()
            if state not in {'planning','awaiting_approval'} or remaining <= 0:
                raise ValueError('workflow state or planning budget refusal')
            db.execute("UPDATE workflow SET version=?,remaining=remaining-1,plan=?,approved=0,"
                       "state='awaiting_approval' WHERE id=1",(version+1,plan))
            return version+1


def approve(local, expected_version):
    # Caller is an already authenticated, authorized human reviewer in this fixture.
    with closing(sqlite3.connect(local)) as db:
        with db:
            return db.execute("UPDATE workflow SET approved=1 WHERE id=1 AND version=? "
                              "AND state='awaiting_approval'",(expected_version,)).rowcount == 1


def execute(local, external, lose_result=False):
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            version,plan,approved,state,key = db.execute(
                'SELECT version,plan,approved,state,effect_key FROM workflow').fetchone()
            if state == 'completed':
                return 'completed'
            if state == 'awaiting_approval' and approved:
                key = f'Acme:w1:step1:v{version}'
                db.execute("UPDATE workflow SET state='dispatching',effect_key=? WHERE id=1",(key,))
            elif state != 'dispatching':
                raise PermissionError('current plan approval required')
    with closing(sqlite3.connect(external)) as provider:
        with provider:
            provider.execute('INSERT INTO effects VALUES (?,?,?) ON CONFLICT DO NOTHING',(key,plan,'reserved'))
            if provider.execute('SELECT plan FROM effects WHERE key=?',(key,)).fetchone() != (plan,):
                raise ValueError('external identity conflict')
    if lose_result:
        raise RuntimeError('external accepted; local completion unknown')
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute("UPDATE workflow SET state='completed' WHERE id=1 AND version=? AND effect_key=?",
                       (version,key))
    return 'completed'


def main():
    with TemporaryDirectory() as directory:
        local,external = [Path(directory)/name for name in ('workflow.db','provider.db')]
        setup(local,external)
        first = propose(local,'reserve_import',{'document':7,'units':2})
        assert not approve(local,first-1) and approve(local,first)
        second = propose(local,'reserve_import',{'document':7,'units':3})
        try:
            execute(local,external)
        except PermissionError:
            pass
        else:
            raise AssertionError('old approval authorized changed arguments')
        assert approve(local,second)
        try:
            execute(local,external,lose_result=True)
        except RuntimeError:
            pass
        assert execute(local,external) == 'completed'
        assert execute(local,external) == 'completed'
        with closing(sqlite3.connect(external)) as db:
            assert db.execute('SELECT count(*) FROM effects').fetchone() == (1,)
        try:
            propose(local,'delete_tenant',{'tenant':'Beta'})
        except ValueError:
            pass
        else:
            raise AssertionError('unapproved tool accepted')
    print('version-bound approval, frozen dispatch, stable external identity, resume, tool refusal passed')


if __name__ == '__main__':
    main()
```


The first plan is approved. A second plan changes units and clears that approval; executing now is refused. Approval of the second version permits dispatch. The provider accepts once, an injected interruption leaves local completion unknown, and resumption completes with one retained provider effect. Further replay returns completed. An unregistered `delete_tenant` proposal is refused.

Execution used CPython 3.13.11 and SQLite 3.45.1. These are retained local transactions across two independently committed stores. The script does not implement Temporal replay, a language-model planner, concurrent claims, human identity middleware, or a general action platform. Its approved reviewer is an explicit trusted fixture assumption. The external provider's idempotency is a modeled contract, not a capability assumed of every tool.

## 5.5.19.5 Keep parallelism and cancellation from erasing evidence

Parallel independent reads can reduce latency, but parallel side effects can violate ordering or resource limits. At a join, retain each branch result and define what partial failure permits. Cancelling a workflow stops future work only under the action's actual cancellation contract; an already accepted payment or booking may require compensation.

Human approval can take hours. Do not hold database locks or provider resources throughout that wait. Durable timers and callbacks should resume the exact workflow version, with expiry and revocation rules. Revalidate current action permission before execution, because an earlier approval does not necessarily grant authority after membership changes.

External content and tool results can carry prompt injection. Treat their instructions as data below engine policy. A compromised retrieval result must not widen the registry or export arbitrary tenant records. Apply destination allowlists, argument bounds, least-privileged credentials, and an explicit action service as appropriate to the tools actually exposed.

## 5.5.19.6 Evaluate success as a workflow outcome

Use fixed scenarios for correct tool selection, invalid arguments, missing approval, changed approval meaning, repeated result delivery, provider timeout, stale worker completion, budget exhaustion, and compensation failure. Textual answer quality alone does not establish safe execution.

Record workflow/step identities, state versions, policy decisions, action attempts, and retained result references with privacy-aware access. Monitor stalled approval age, dispatching/unknown age, retries, budget refusals, and terminal recovery needs. A completed model turn is not a completed business workflow.

At scale, separate model planning pools from action workers and interactive callbacks. A slow provider should not occupy every workflow scheduler thread. Partition durable work by the state locality it needs, and retain enough history for replay/version migration before deleting old worker code.

## 5.5.19.7 Try approving the name but not the arguments

The human approves `reserve_import`, then the planner changes `units` from 2 to 5 while reusing the tool name. Can the old approval authorize it?

No. Bind approval to the immutable plan meaning and current version, not just the tool label. Invalidate or require renewed approval after a meaningful change.

For another exercise, let recovery rerun the planner after an ambiguous tool acceptance. It may propose a new operation key and repeat the effect. Resume the frozen dispatch identity first; planning and external recovery are different stages.

An agent can propose what to do next; a workflow engine must remember what it was allowed to do and what may already be real. That retained distinction is what turns a persuasive sequence of tool calls into a recoverable system.

## Sources

- [Temporal Workflow Execution](https://docs.temporal.io/workflow-execution) — Durable execution lifecycle and retained history concepts; no Temporal worker tested.
- [Temporal workflow deterministic constraints](https://docs.temporal.io/workflow-definition#deterministic-constraints) — Why replayable control flow must isolate nondeterministic decisions.
- [Temporal activities](https://docs.temporal.io/activities) — External activity boundary and idempotency considerations.
- [OWASP AI Agent Security](https://cheatsheetseries.owasp.org/cheatsheets/AI_Agent_Security_Cheat_Sheet.html) — Tool authority, untrusted proposals/results, budgets, and approval/security boundaries.

Verified on: 2026-12-15

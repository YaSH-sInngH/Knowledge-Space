<a id="topic-3-10-3"></a>
# 3.10.3 Cross-shard operations

The document service moves a customer's document jobs to a second database, but its credit balance stays on the first. A request debits seven credits and then fails before creating the job. Each database behaved correctly; the combined business operation did not.

[3.10.2](QA-3.10.2-hot-partitions-and-shard-key-choice.md#topic-3-10-2) showed why spreading documents can relieve a hot tenant. This hypothetical continuation follows the operations that now cross the placement boundary. We will distinguish distributed reads, coordinated commit decisions, and workflows that intentionally expose intermediate states.

## 3.10.3.1 A local transaction ends at its resource boundary

Initially account 1 has ten credits. The required operation consumes seven and creates job `req1` for document 7. Its intended completed outcome is credits three and one job, or no debit and no job if the operation aborts.

With both tables in one PostgreSQL database, one transaction could update the account and insert the job. With separate databases and connections, wrapping Python code in a context does not create that common transaction automatically. Committing A then committing B leaves an interruption point between them.

```text
shard A: debit 10 -> 3, COMMIT
                         |
                 process stops here
                         |
shard B: job never created
```

The fixture reproduces this by stopping the application sequence after A's autocommit statement. It observes credits three and zero jobs. The comment marks a deliberately interrupted schedule; no server crash is required to demonstrate the missing common boundary.

A retry also needs a stable business identity and payload checks. Repeating an unconditional debit with a new request ID can charge twice. Local uniqueness or a foreign key on one database does not enforce an arbitrary relationship across independently managed databases.

Colocating the credit authority and job can avoid this distributed operation when the workload permits. If the account must serve jobs across many shards, changing placement has made the shared invariant a design problem rather than merely a connection-string change.

## 3.10.3.2 Distributed reads need an explicit combination rule

A cross-shard read sends work to multiple placements and combines their results. Per-shard counts can be added for disjoint populations at a compatible observation boundary. Averages need sum and count, not an unweighted average of averages.

For example, shard A's sum 100/count 2 gives mean 50; shard B's sum 20/count 1 gives mean 20. The combined mean is `120/3=40`, not `(50+20)/2=35`. Those illustrative numbers explain why the coordinator must request the right sufficient intermediate results.

Joins can be local when related rows share a placement key. Otherwise execution may need broadcasting a small input, moving/repartitioning data by a join key, or gathering work at a coordinator. That can add transfer cost and a new bottleneck even when each local index is effective.

Partial failure also changes response semantics. If one required shard times out, returning the other shards' count as the complete total is wrong. Define whether the operation fails, returns a labelled partial result, or uses an explicitly stale/approximate projection. A collection of individually valid snapshots is not automatically one global snapshot.

A global top-N or pagination contract similarly needs compatible ordering, stable identities, and a policy for concurrent changes or migration duplicates. The lesson's transaction experiment does not implement a distributed query engine. Citus's documented partial aggregation is a concrete example of a system providing some of these execution mechanisms rather than asking applications to infer them from separate SELECTs.

## 3.10.3.3 Ask participants to prepare before deciding

Two-phase commit, abbreviated 2PC, separates the ability to commit from the final decision. A coordinator asks participating resources to prepare their local transactions. If the protocol can choose commit, it records that decision durably and tells every prepared participant to finish accordingly.

The fixture's first participant debits credits and records operation `req1` locally. The second inserts its uniquely identified job. Each then prepares:

```sql
PREPARE TRANSACTION 'lesson_req1_a';
```

This statement runs on A after its local BEGIN and writes; B uses a different globally unique fixture identifier. PREPARE TRANSACTION is not ordinary SQL PREPARE for a reusable query plan. It detaches prepared transactional state from the client session so that another session can later resolve it.

After both prepare, closing their connections does not roll them back. New readers still see credits ten and no job because neither prepared change is committed. PostgreSQL retains the prepared state and relevant locks. The `pg_prepared_xacts` view exposes those outstanding transactions.

```text
A: debit + operation record -> PREPARED --+
                                        |
B: job insert              -> PREPARED --+-> durable decision
                                                   |
                                         finish participants
```

Prepared participants cannot safely turn an uncertain global outcome into an independent timeout rollback after a commit decision may exist. An unavailable coordinator or decision store can therefore leave work waiting and locks held. This is an operating consequence of the protocol, not a reason to guess that an old prepared transaction is abandoned.

## 3.10.3.4 Recover the decision instead of guessing from a missing session

The coordinator records `req1,commit` in a third fixture database before committing either participant. A commits with:

```sql
COMMIT PREPARED 'lesson_req1_a';
```

The script then disconnects the coordinator before B completes. A's credit change is now visible while B's job remains prepared. Independent ordinary readers can observe that intermediate combination. These PostgreSQL primitives alone do not create simultaneous global read visibility; a distributed database's isolation/read protocol must provide any stronger promise.

Recovery reconnects to the decision store and reads the recorded commit. It finishes B and does not debit A again. A's local `operations` row proves `req1` already applied with amount seven; B's job row proves the expected document payload.

The proof matters because a missing `pg_prepared_xacts` entry could mean that a transaction committed, rolled back, or never prepared. Absence alone is not a committed outcome. The fixture's `finish_commit` checks prepared state and verifies the expected participant result after resolution. Running it twice leaves credits three and one job.

A production coordinator needs durable participant registration, decision recording, recovery authority, idempotent completion, observability, and handling for failures at every transition. PostgreSQL documents PREPARE TRANSACTION for external transaction managers. This bounded script exposes the primitive and one recovery path; it is not such a production manager.

## 3.10.3.5 Abort before a commit decision, or choose another workflow contract

The final fixture attempt prepares a new debit but B's job insertion fails uniqueness validation. The coordinator records abort and rolls back A's prepared transaction. Credits stay three, the second operation record disappears, and no prepared transactions remain.

That abort is legitimate because this attempt did not already acquire a durable commit decision. Reversing a recorded commit because one completion request times out would violate the intended protocol. Recovery must finish the chosen outcome or escalate unresolved infrastructure failure.

Some workflows intentionally use a saga instead: a sequence of committed local steps with retries and compensating business actions. For the document service, reserving credits and requesting a job could be followed by releasing the reservation if job creation cannot complete. A compensation is another business transaction, not an erasure of history or a guaranteed reversal of every external effect.

A saga needs idempotent steps, durable progress, retry/compensation policy, and visibility rules for intermediate states. It does not automatically supply global isolation. An outbox can atomically record a local change and an event-delivery intent, but downstream delivery and application still need an outcome protocol.

Choose between locality, supported distributed transactions, and an explicitly staged workflow based on the invariant. Merely renaming a partial commit “eventually consistent” does not specify how it will be repaired.

## 3.10.3.6 Execute partial commit, prepared recovery, and abort

Use `scale_lab.py` from 3.10.1 and its pinned environment. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. The fixture enables ten prepared transactions solely for this short-lived demonstration and resolves all of them before cleanup.

Save as `cross_shard_check.py` and run `.venv/bin/python cross_shard_check.py`. A and B are separate databases with independent transaction boundaries on one PostgreSQL server; the third database records coordinator decisions. This models resource boundaries, not independent machines or a network partition.

The initial reset restores the known fixture state after demonstrating the naive failure. The prepared run uses fixed identifiers. Recovery composes the COMMIT PREPARED identifier with `sql.Literal`, while the existence check binds its value. Neither operation accepts arbitrary untrusted command text.

```python file=cross_shard_check.py
from psycopg import errors,sql
from scale_lab import ScaleLab,scalar

with ScaleLab() as lab:
    coordinator=lab.db
    coordinator.execute('CREATE DATABASE shard_a')
    coordinator.execute('CREATE DATABASE shard_b')
    a,b=lab.connect('shard_a'),lab.connect('shard_b')
    a.execute('CREATE TABLE accounts(id integer PRIMARY KEY,credits integer NOT NULL CHECK(credits>=0))')
    a.execute('CREATE TABLE operations(request_id text PRIMARY KEY,amount integer NOT NULL)')
    a.execute('INSERT INTO accounts VALUES(1,10)')
    b.execute('CREATE TABLE jobs(request_id text PRIMARY KEY,document_id integer NOT NULL)')
    coordinator.execute('''CREATE TABLE decisions(request_id text PRIMARY KEY,
        outcome text NOT NULL CHECK(outcome IN ('commit','abort')))''')
    a.execute('UPDATE accounts SET credits=credits-7 WHERE id=1')
    # Stop before contacting B: A's autocommit transaction is already committed.
    assert scalar(a,'SELECT credits FROM accounts')==3 and scalar(b,'SELECT count(*) FROM jobs')==0
    print('naive interruption: credits3/jobs0')
    a.execute('UPDATE accounts SET credits=10 WHERE id=1')  # Reset fixture only.
    a.execute('BEGIN')
    assert a.execute('UPDATE accounts SET credits=credits-7 WHERE id=1 AND credits>=7').rowcount==1
    a.execute("INSERT INTO operations VALUES('req1',7)")
    b.execute('BEGIN')
    b.execute("INSERT INTO jobs VALUES('req1',7)")
    a.execute("PREPARE TRANSACTION 'lesson_req1_a'")
    b.execute("PREPARE TRANSACTION 'lesson_req1_b'")
    a.close(); b.close()  # Prepared state is detached from those sessions.
    a,b=lab.connect('shard_a'),lab.connect('shard_b')
    assert scalar(coordinator,'SELECT count(*) FROM pg_prepared_xacts')==2
    assert scalar(a,'SELECT credits FROM accounts')==10
    assert scalar(b,'SELECT count(*) FROM jobs')==0
    coordinator.execute("INSERT INTO decisions VALUES('req1','commit')")
    a.execute("COMMIT PREPARED 'lesson_req1_a'")
    # Simulate coordinator interruption after only one participant completes.
    coordinator.close()
    assert scalar(a,'SELECT credits FROM accounts')==3
    assert scalar(b,'SELECT count(*) FROM jobs')==0
    recovered=lab.connect()
    assert scalar(recovered,"SELECT outcome FROM decisions WHERE request_id='req1'")=='commit'
    def finish_commit():
        for db,gid,proof in [
            (a,'lesson_req1_a',"SELECT amount=7 FROM operations WHERE request_id='req1'"),
            (b,'lesson_req1_b',"SELECT document_id=7 FROM jobs WHERE request_id='req1'"),
        ]:
            prepared=scalar(db,'SELECT count(*) FROM pg_prepared_xacts WHERE gid=%s AND database=current_database()',(gid,))
            if prepared:
                db.execute(sql.SQL('COMMIT PREPARED {}').format(sql.Literal(gid)))
            assert scalar(db,proof) is True  # Absence of prepared state alone is not proof.
    finish_commit()
    finish_commit()  # Idempotent recovery with participant outcome evidence.
    assert scalar(a,'SELECT credits FROM accounts')==3 and scalar(b,'SELECT count(*) FROM jobs')==1
    a.execute('BEGIN')
    a.execute('UPDATE accounts SET credits=credits-3 WHERE id=1')
    a.execute("INSERT INTO operations VALUES('req2',3)")
    a.execute("PREPARE TRANSACTION 'lesson_req2_a'")
    b.execute('BEGIN')
    try:
        b.execute("INSERT INTO jobs VALUES('req1',99)")
    except errors.UniqueViolation:
        b.execute('ROLLBACK')
    else:
        raise AssertionError('duplicate request accepted')
    recovered.execute("INSERT INTO decisions VALUES('req2','abort')")
    a.execute("ROLLBACK PREPARED 'lesson_req2_a'")
    assert scalar(a,'SELECT credits FROM accounts')==3
    assert scalar(a,"SELECT count(*) FROM operations WHERE request_id='req2'")==0
    assert scalar(recovered,'SELECT count(*) FROM pg_prepared_xacts')==0
    print('prepared state survived disconnect; durable decision completed missing participant; rerun did not debit twice; failed participant caused abort')
```

The executed assertions observed the naive partial outcome, two prepared transactions surviving client disconnects, local precommit invisibility, recovery after only A completed, idempotent re-completion with participant evidence, and rollback after a failed participant. The final prepared-transaction count was zero.

No coordinator/server crash durability test, independent shard loss, network partition, global snapshot protocol, saga implementation, or distributed query benchmark was performed. The example intentionally exposes intermediate visibility instead of claiming the primitive provides a complete globally isolated database.

## 3.10.3.7 Try reading an uncertain outcome

A recovery worker cannot find participant A's prepared transaction. Can it safely issue the debit again?

No. A may already have committed. Inspect the coordinator decision and participant's operation identity/payload evidence under the recovery protocol. Repeating the business action is different from finishing an existing prepared transaction.

For an investigation variation, interrupt the schedule before the coordinator's decision becomes durable. Identify which parties know only “prepared,” and explain why an unavailable decision store does not authorize them to invent independent final outcomes. Design the recovery authority before adding automatic cleanup of old prepared transactions.

Cross-shard work crosses both an access boundary and an outcome boundary. A defensible design states how results combine, how decisions become durable, and what every participant does when the next message never arrives.

## Sources

- [PostgreSQL 18: PREPARE TRANSACTION](https://www.postgresql.org/docs/18/sql-prepare-transaction.html) — prepared state, session independence, retained resources, and transaction-manager scope.
- [PostgreSQL 18: COMMIT PREPARED](https://www.postgresql.org/docs/18/sql-commit-prepared.html) — resolving prepared commits outside a transaction block.
- [PostgreSQL 18: ROLLBACK PREPARED](https://www.postgresql.org/docs/18/sql-rollback-prepared.html) — explicit prepared rollback.
- [Citus 13.0: Querying Distributed Tables](https://docs.citusdata.com/en/stable/develop/reference_sql.html) — worker/coordinator execution and sum/count combination for averages; documentation only.
- [AWS Prescriptive Guidance: Saga Orchestration](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/saga-orchestration.html) — compensating steps, idempotency, and intermediate-state/isolation considerations.

Verified on: 2026-12-12

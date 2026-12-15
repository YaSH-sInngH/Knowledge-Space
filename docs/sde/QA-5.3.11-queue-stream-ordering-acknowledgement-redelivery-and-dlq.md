<a id="topic-5-3-11"></a>
# 5.3.11 Queue/stream ordering, acknowledgement, redelivery, and DLQ

Guide's worker finishes ingestion for revision 2, commits the result, and dies before confirming delivery. The broker offers the task again. Meanwhile another worker finishes revision 3. If the repeated revision-2 task blindly writes “current revision = 2,” the system moves backward despite having delivered every message. Reliable transport and correct state transitions are different problems.

## 5.3.11.1 Separate the orders people call ordered

Publication order is the order producers send records. Broker order is the order the broker stores or delivers them within its documented scope. Completion order is when handlers finish their effects. Two consumers can receive revision 2 before revision 3 and still finish revision 3 first.

An ordinary Kafka partition provides an ordered log, not a global order across partitions or a promise that concurrent application work completes in offset order. RabbitMQ queue delivery order is affected by consumer concurrency, priorities, and requeueing. SQS FIFO ordering is scoped to message groups. State the entity and the stage requiring order before selecting a mechanism.

For Guide, a monotonically advancing revision projection can reject older state even when completion is out of order. A bank-transfer workflow may instead require every operation in sequence; skipping an intermediate debit would change the result. A version guard is appropriate only when the later state really supersedes the earlier state.

```text
receive revision 2 -> slow work ---------> finish 2
receive revision 3 -> fast work -> finish 3
                                  |
                                  v
                            preserve revision 3
```

## 5.3.11.2 Place the acknowledgement after protected completion

An **acknowledgement** tells a delivery mechanism that a defined stage succeeded. RabbitMQ publisher confirms concern broker acceptance; consumer acknowledgements concern deliveries. In SQS, receiving temporarily hides a message and deleting it records delivery completion. A visibility timeout is not a lock that stops a paused worker from resuming.

Acknowledge before the database effect, then crash: work can disappear. Commit the effect before acknowledging, then crash: work can repeat. The second order supports recovery if the repeated effect is safe. An **idempotent** effect produces the same protected outcome when the same logical operation is retried.

An **inbox** records a consumed event identity in the same database transaction as its effect. The [4.8.1 lesson](QA-4.8.1-transactional-outbox-and-inbox.md#topic-4-8-1) established this boundary. Here the key includes consumer name because ingestion and analytics must each process the same event independently.

The first meaningful step is to attempt the identity insert:

```python
inserted = db.execute(
    'INSERT INTO inbox VALUES (?,?) ON CONFLICT DO NOTHING',
    ('ingestion', event)).rowcount
if not inserted:
    return 'duplicate'
```

The primary key makes a repeated logical event fail to create a second inbox row. The effect occurs only on the insertion path. The insert and effect must commit together; recording identity first in a separate transaction could suppress an effect that never happened.

Next apply only a newer revision:

```sql
UPDATE documents SET revision=?
WHERE tenant=? AND document=? AND revision<?;
```

If the current value is 3 and the incoming value is 2, the predicate is false and the row remains 3. Deduplication alone would not stop a different event ID carrying old state; the version condition handles that separate problem.

## 5.3.11.3 Execute both crash windows

Save this complete Python 3.13 example as `redelivery.py`. SQLite provides a real local transaction, while broker delivery and lost acknowledgement are explicitly simulated.

Runnable file: [redelivery.py](code/5.3.11/redelivery.py). Run from `docs/sde` with `python code/5.3.11/redelivery.py`. The complete file is reproduced below.

```python file=redelivery.py
import sqlite3

with sqlite3.connect(':memory:') as db:
    db.executescript('''
    CREATE TABLE inbox (consumer TEXT, event TEXT, PRIMARY KEY(consumer,event));
    CREATE TABLE documents (tenant TEXT, document INTEGER, revision INTEGER,
                            PRIMARY KEY(tenant,document));
    INSERT INTO documents VALUES ('Acme',7,1);
    ''')
    def process(event, revision, fail=False):
        with db:
            inserted = db.execute('INSERT INTO inbox VALUES (?,?) ON CONFLICT DO NOTHING',
                                  ('ingestion', event)).rowcount
            if not inserted:
                return 'duplicate'
            db.execute('UPDATE documents SET revision=? '
                       'WHERE tenant=? AND document=? AND revision<?',
                       (revision, 'Acme', 7, revision))
            if fail:
                raise RuntimeError('failure before commit')
        return 'committed'

    try:
        process('e2', 2, fail=True)
    except RuntimeError:
        pass
    assert db.execute('SELECT revision FROM documents').fetchone() == (1,)
    assert db.execute('SELECT count(*) FROM inbox').fetchone() == (0,)
    assert process('e2', 2) == 'committed'
    # Simulate losing the acknowledgement after commit.
    assert process('e2', 2) == 'duplicate'
    assert process('e3', 3) == 'committed'
    assert process('late-e2', 2) == 'committed'
    assert db.execute('SELECT revision FROM documents').fetchone() == (3,)
print('rollback, committed redelivery, and older-revision guard passed')
```


The connection context commits on normal exit and rolls back on an exception. In the first attempt, revision 2 and its inbox row both roll back. The next attempt commits. A simulated redelivery then finds the identity and skips the effect. After revision 3, a differently identified old event reaches the handler but cannot move the version backward.

All assertions were executed with Python 3.13.11 and SQLite 3.45.1. This is not a broker integration or multi-process concurrency test. The table models a monotonic projection, not the complete ingestion workflow or its authoritative eligibility decisions. A remote model call cannot be rolled back by SQLite; external effects require their own retained request identity, provider support, or reconciliation policy.

For stream consumers, committing progress too far is another loss window. If offsets 10 and 12 finish while 11 remains unfinished, advancing the committed next position to 13 can skip 11 after restart. Track a contiguous completed prefix, or preserve unfinished work durably before advancing. “Largest offset seen” and “everything before this is complete” are different facts.

## 5.3.11.4 Give repeated failure somewhere useful to go

A **dead-letter queue**, or DLQ, isolates deliveries that cannot be processed under a configured retry policy. It does not repair the data or prove the business operation failed cleanly. A handler may already have performed part of an external effect before every retry.

Distinguish a temporary dependency failure from a deterministic invalid payload. Retry temporary failures with bounded attempts, increasing delays, and random variation so workers do not all retry together. Preserve the original event identity, reason, and enough nonsecret diagnostic context for investigation. Alert on dead-letter arrivals and age; silently moving work elsewhere is not recovery.

Removing a poison event from an ordered workflow may allow later events to overtake it. AWS explicitly cautions that DLQ use can break required FIFO operation order. Decide whether that entity should pause, accept a compensating action, or continue under documented supersession semantics. Replaying corrected messages needs current authorization and idempotency checks too.

## 5.3.11.5 Try locating the missing transaction

Move the inbox insert outside `with db` and commit it immediately. Then inject failure before the revision update commits. What does redelivery do?

It sees the retained inbox identity and skips the missing effect. The very mechanism meant to suppress duplicates now suppresses recovery. The identity must be atomic with the state it protects.

For a second exercise, remove the version predicate but retain the inbox. The distinct `late-e2` event can overwrite revision 3 with 2. Event uniqueness and state ordering protect different properties, so both are necessary in this projection.

Acknowledgements let delivery move forward; durable identities and state rules let the application survive that movement being repeated. Correct processing comes from aligning those boundaries, not from hoping the handler runs once.

## Sources

- [RabbitMQ acknowledgements and confirms](https://www.rabbitmq.com/docs/confirms) — Separate publisher and consumer acknowledgement boundaries; version 4.4.
- [RabbitMQ queue ordering](https://www.rabbitmq.com/docs/queues#message-ordering) — Delivery-order qualifications under consumers and requeueing.
- [SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html) — Visibility, deletion, and repeat delivery lifecycle.
- [SQS dead-letter queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html) — Redrive policy and the explicit FIFO ordering warning.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Connection transaction context behavior used in the executed example.

Verified on: 2026-12-15

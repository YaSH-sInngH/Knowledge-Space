<a id="topic-4-8-2"></a>
# 4.8.2 Consumer deduplication

Acme's relay publishes Guide's accepted event twice. Two workers both check whether job 7 has a result, find nothing, and start processing. Adding a “seen” record seems promising until one worker records seen and then stops before storing the result. Redelivery now skips unfinished work. Moving the marker to the other side introduces another interruption window unless it shares the effect's commit.

This hypothetical failure develops [4.8.2](README.md#topic-4-8-2). [4.8.1](QA-4.8.1-transactional-outbox-and-inbox.md#topic-4-8-1) retained the incoming obligation. Now we decide how repeated processing affects business state. Use [4.7.4](QA-4.7.4-request-fingerprints.md#topic-4-7-4) for semantic comparison and [3.4.6](QA-3.4.6-unique-constraints-for-race-prevention.md#topic-3-4-6) for database-enforced uniqueness.

## 4.8.2.1 Separate an event occurrence from the effect it requests

One identity names the event, accepted-7. Another names a consumer, summaries, which owns its interpretation. A third names the business effect: `(acme, job 7, revision 1, summary:v1)`. These answer different questions. Has this consumer completed this event? Does the requested summary already exist?

A processed-event key of `(consumer,event)` prevents the same consumer from treating a repeated delivery as new. Two legitimate events may still request the same summary, so results also need the business key. Conversely, two independent consumers may each need to process one event; a single global seen bit can suppress legitimate work by the other consumer.

```text
accepted-7 --------+
                  +-> acme / 7 / revision 1 / summary:v1
another-event ----+
```

The converging arrows mean both events can be completed without creating two results. They do not mean different event IDs are inherently duplicates. The consumer's business interpretation supplies that relationship. A deliberate new model/policy generation may require a new effect identity, authorization, and price decision rather than silently replacing summary:v1.

## 4.8.2.2 Check for a completed interpretation inside the write boundary

The reference obtains a SQLite write transaction, then reads the processed-event marker:

```python
prior = db.execute('SELECT meaning FROM seen WHERE consumer=? AND event=?',
                   (consumer, message['event'])).fetchone()
```

This partial fragment returns None for a new interpretation. An existing marker must carry equivalent immutable event meaning; changing its tenant or revision under the same event identity is a conflict. An exact match returns without a new result. Consumer identity is trusted service configuration, not a caller-selected shortcut around deduplication.

The example stores deterministic JSON for a fixed event schema. Different key order produces the same representation, but a changed field does not. Input validation rejects booleans where integer job/revision values are required. Production adapters additionally need bounded raw parsing, authenticated producer scope, schema/version policy, and resource authorization. The decoded fixture message is not evidence that an arbitrary publisher may nominate another tenant.

An initial “already done?” read outside this transaction can avoid expensive computation, but cannot decide correctness. Two workers can both pass it. The final write boundary must compare and enforce the relevant unique keys again.

## 4.8.2.3 Construct the effect and completion marker together

For a new event, reload the authoritative tenant-scoped job. It contains revision 1 and Guide. Revision 2 in an event does not authorize substituting whatever content happens to exist now. This model keeps input revisions immutable and retains the source record; if those assumptions change, result identity and recovery must change with them.

The partial result construction is:

```python
key = (message['tenant'], message['job'], message['revision'], 'summary:v1')
output = source[1].upper()
```

`source[1]` is Guide, so output becomes GUIDE. Uppercasing is a cheap deterministic stand-in for processing, not a model call. The key includes the operation version because two summary algorithms need not promise equivalent output. The stored result is then read under all four key columns. If it exists and disagrees with this expected result, stop for reconciliation rather than hiding an inconsistent effect with unconditional conflict suppression.

For no existing result, insert it. For an equivalent result, reuse it. Only then insert the processed-event marker, still in the same transaction:

```python
db.execute('INSERT INTO results VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING', (*key, output))
db.execute('INSERT INTO seen VALUES (?,?,?)', (consumer, message['event'], meaning))
```

The star expands the four-element key tuple into four SQL arguments, followed by output. The result primary key handles competing creation; the transaction ensures result and completion marker commit together. Injecting failure between them rolls both back. A committed marker therefore means this local effect was created or verified equivalent, not merely that the message was received.

For a pending inbox from 4.8.1, an equivalent implementation updates its processing state to done in this same effect transaction. That pending acceptance record may exist earlier; the **completed** marker may not. The self-contained lab below uses a separate seen table to isolate completion semantics rather than importing the preceding page's transport model.

## 4.8.2.4 Walk through three kinds of repetition

| Input and retained state | Result action | Processed-event action |
|---|---|---|
| First accepted-7, nothing retained | Store GUIDE | Store summaries/accepted-7 |
| Same event after success | No new result | Existing equivalent marker |
| another-event, same business key | Reuse GUIDE | Store summaries/another-event |
| Replacement consumer, same effect contract | Reuse GUIDE | Store its own marker |
| Same event ID, changed tenant/revision | Reject conflict | Do not overwrite original |

The replacement consumer row illustrates two protections cooperating. Its event-history namespace is new, but it still cannot create a second summary:v1 business result. Deleting old markers is not a safe way to request a new external purchase. Business identity and retention remain independent of the deployment name.

In this toy computation it is acceptable to hold the write transaction briefly while uppercasing Guide. Real parsing, model calls, and network I/O should not occupy a database write lock for their full duration. Compute outside the transaction where appropriate, then revalidate immutable inputs and compare/store under the final transaction. This may duplicate computation. The local unique result does not suppress provider work or charges that already happened elsewhere.

## 4.8.2.5 Run competing deliveries against retained storage

Save `consumer_dedup.py` and run `python consumer_dedup.py`. Executed with CPython 3.13.11 and SQLite 3.45.1, using only the standard library. Separate calls use separate database connections; all state is in a temporary file. The function's boolean reports whether it created a new business result, not whether it inserted a new event marker or what HTTP response to send.

```python file=consumer_dedup.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
          CREATE TABLE jobs(tenant TEXT NOT NULL,id INTEGER NOT NULL,revision INTEGER NOT NULL,
            content TEXT NOT NULL,PRIMARY KEY(tenant,id));
          CREATE TABLE seen(consumer TEXT NOT NULL,event TEXT NOT NULL,meaning TEXT NOT NULL,
            PRIMARY KEY(consumer,event));
          CREATE TABLE results(tenant TEXT NOT NULL,job INTEGER NOT NULL,revision INTEGER NOT NULL,
            kind TEXT NOT NULL,output TEXT NOT NULL,PRIMARY KEY(tenant,job,revision,kind));
          INSERT INTO jobs VALUES ('acme',7,1,'Guide'),('beta',7,1,'Private');
        ''')


def consume(path, consumer, message, fail=False):
    # Only a trusted producer may supply this already-decoded fixed event schema.
    if (type(message) is not dict or set(message) != {'event', 'schema', 'tenant', 'job', 'revision'}
            or type(message['schema']) is not int or message['schema'] != 1
            or type(message['event']) is not str or not message['event']
            or type(message['tenant']) is not str or not message['tenant']
            or type(message['job']) is not int or type(message['revision']) is not int):
        raise ValueError('invalid event')
    meaning = json.dumps(message, sort_keys=True, separators=(',', ':'))
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT meaning FROM seen WHERE consumer=? AND event=?',
                               (consumer, message['event'])).fetchone()
            if prior is not None:
                if prior != (meaning,):
                    raise ValueError('event identity conflict')
                return False
            source = db.execute('SELECT revision,content FROM jobs WHERE tenant=? AND id=?',
                                (message['tenant'], message['job'])).fetchone()
            if source is None or source[0] != message['revision']:
                raise ValueError('unknown job or immutable revision mismatch')
            key = (message['tenant'], message['job'], message['revision'], 'summary:v1')
            output = source[1].upper()  # deterministic local stand-in for processing
            existing = db.execute('SELECT output FROM results WHERE tenant=? AND job=? AND revision=? AND kind=?',
                                  key).fetchone()
            if existing is not None and existing != (output,):
                raise ValueError('stored result disagrees; reconcile')
            db.execute('INSERT INTO results VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING', (*key, output))
            if fail:
                raise RuntimeError('after result, before dedup marker')
            db.execute('INSERT INTO seen VALUES (?,?,?)', (consumer, message['event'], meaning))
        return existing is None


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'consumer.db'
        setup(path)
        message = {'schema': 1, 'event': 'accepted-7', 'tenant': 'acme', 'job': 7, 'revision': 1}
        try:
            consume(path, 'summaries', message, fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM results').fetchone() == (0,)
            assert db.execute('SELECT count(*) FROM seen').fetchone() == (0,)
        with ThreadPoolExecutor(max_workers=2) as pool:
            values = list(pool.map(lambda _: consume(path, 'summaries', message), range(2)))
        assert sorted(values) == [False, True]
        assert not consume(path, 'summaries', message)
        assert not consume(path, 'summaries', dict(message, event='another-event'))
        assert not consume(path, 'summaries-replacement', message)
        for changed in (dict(message, revision=2), dict(message, tenant='beta')):
            try:
                consume(path, 'summaries', changed)
            except ValueError:
                pass
            else:
                raise AssertionError('changed event identity accepted')
        try:
            consume(path, 'summaries', dict(message, event='bad-revision', revision=2))
        except ValueError:
            pass
        else:
            raise AssertionError('revision mismatch accepted')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT * FROM results').fetchall() == [('acme', 7, 1, 'summary:v1', 'GUIDE')]
            assert db.execute('SELECT count(*) FROM seen').fetchone() == (3,)
    print('PASS: competing deliveries, effect/marker rollback, business identity, scope conflicts')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: competing deliveries, effect/marker rollback, business identity, scope conflicts`. Two competing deliveries create one GUIDE result. Failure after result insertion leaves neither result nor marker. A second event and a replacement consumer add their own completion evidence while reusing the business result. Changed identity meaning and an unsupported source revision are rejected. Beta's same-numbered private job is not processed through a changed Acme event identity.

The experiment establishes local duplicate-safe database effects, not duplicate-free CPU work, a real broker acknowledgement, arbitrary publisher authorization, or external-provider idempotency. Keep processed-event and business-effect evidence through the supported resend/replay horizon. If it disappears while old deliveries remain admissible, the protection changes just as request-key expiry did in [4.7.3](QA-4.7.3-idempotency-key-scope-and-expiry.md#topic-4-7-3).

## 4.8.2.6 Try moving the marker first

**Exercise:** A developer commits seen before computing GUIDE, intending to prevent two workers from running the same computation. The process then stops. What does the next delivery conclude?

**Solution:** It finds a completion marker and skips, even though no result exists. If the system needs an in-progress claim, give that claim a distinct state, recoverable ownership policy, and attempt identity. Do not reuse completed evidence to represent a temporary lock. Only the final effect transaction can declare this interpretation complete.

**Implementation variation:** Two events request the same result, but one changes revision to 2 under a new event ID.

**Worked solution:** A new event ID alone does not make the new revision valid. Reload the authoritative job and verify that revision 2 is an accepted immutable input. This fixture stores only revision 1, so it rejects the request without a marker. A design supporting multiple revisions must store and authorize those versions, then key results by revision and operation contract. Test both a legitimate new version and a forged one; do not silently read latest content for either.

Deduplication is completed work remembered under the right identities. Keeping that memory in the same transaction as the local effect makes repeated delivery useful for recovery instead of a reason to guess what happened.

## 4.8.2.7 Check the shared envelope across lessons

The outbox, consumer, and poison-message decoder use one envelope: event, schema, tenant, job, and revision. Schema 1 is validated before execution; adapters must not silently remove an unrecognized version. The following integration check reads the producer's actual retained publication rather than constructing another lookalike fixture. Save it as `handoff_integration.py` beside `handoffs.py`, `consumer_dedup.py`, and `poison_messages.py` from 4.8.1, this page, and 4.8.4. Run it after saving those three reference implementations. The later decoder dependency is explicit; the preceding standalone consumer experiment does not require it.

```python file=handoff_integration.py
import tempfile,sqlite3
from pathlib import Path
import handoffs,consumer_dedup,poison_messages
with tempfile.TemporaryDirectory() as d:
 p=Path(d);a,b,c=[p/n for n in ('a','b','c')]
 handoffs.setup(a,b,c);handoffs.accept(a);handoffs.relay(a,b)
 with sqlite3.connect(b) as db: raw=db.execute('SELECT payload FROM deliveries').fetchone()[0].encode()
 decoded=poison_messages.decode(raw)
 target=p/'consumer';consumer_dedup.setup(target)
 assert consumer_dedup.consume(target,'summaries',decoded)
 assert not consumer_dedup.consume(target,'summaries',decoded)
 print('PASS: actual outbox payload -> strict decoder -> duplicate-safe consumer')
```

Executed output: `PASS: actual outbox payload -> strict decoder -> duplicate-safe consumer`. This verifies envelope continuity and repeated processing in the local models; it does not establish a live broker pipeline. The consumer fixture supplies its own authoritative job data, so production input retrieval remains a separate authorized boundary.

## Sources

- [AWS Prescriptive Guidance: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — duplicate publication and idempotent-consumer considerations behind this local completion boundary.
- [RabbitMQ 4.4: Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms) — repeated/unacknowledged deliveries and the application responsibilities they leave intact.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) and [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — the executed write transaction, rollback, and bound persistence operations.

Verified on: 2026-12-13

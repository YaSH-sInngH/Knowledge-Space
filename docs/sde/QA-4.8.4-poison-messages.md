<a id="topic-4-8-4"></a>
# 4.8.4 Poison messages

Acme's worker keeps receiving a Guide message that cannot be decoded. It fails in the same place every time, is immediately requeued, and returns before healthy jobs get much attention. A second message fails because the dependency is temporarily unavailable. Treating both failures identically either wastes capacity on the first or abandons recoverable work in the second.

This hypothetical queue develops [4.8.4](README.md#topic-4-8-4). [4.4.3](QA-4.4.3-rabbitmq-acknowledgements-redelivery-and-dead-letter-queues.md#topic-4-4-3) introduces dead-letter exchanges and queues. Here we construct the application's classification, retained evidence, and ownership decision. Use [4.8.3](QA-4.8.3-retry-ownership-across-layers.md#topic-4-8-3) for bounded transient retries.

## 4.8.4.1 Diagnose why repetition cannot help

A poison message is one that repeatedly cannot be processed under the applicable consumer contract, often because its structure or semantics are invalid. Malformed JSON and a deterministically invalid revision can justify immediate quarantine. Unsupported schema version 2 is different: it may become processable after deploying the appropriate consumer. Repeating it rapidly on this version-1 handler still cannot help.

A high receive count does not prove malformed content. A dependency outage, insufficient visibility timeout, or worker crash can repeatedly expose a valid message. Preserve the reason and distinguish message defects, unsupported versions, transient failures, and unclassified handler faults. A programming error should not be relabeled “bad customer input” merely because the message triggered it.

Quarantine means transferring the message into restricted investigation ownership instead of automatically trying it again. It is not successful completion of the user's job. The application should expose pending investigation or an appropriate failure state, alert an owner, and retain enough context for authorized recovery. The lab below records held evidence; it does not update a production job dashboard.

## 4.8.4.2 Reject an invalid interpretation before executing it

The decoder accepts exactly event, schema, tenant, job, and revision. Schema must be integer 1; job and revision must be positive integers; tenant is a bounded nonempty string from a trusted producer. Raw JSON duplicate names and nonstandard numeric constants are rejected before a dictionary becomes executable input.

For an unsupported version, the decisive partial branch is:

```python
if type(data['schema']) is not int or data['schema'] != 1:
    raise BadMessage('unsupported_schema')
```

This preserves a stable reason code without reflecting arbitrary input in a log message. A message with schema true must not pass just because Python compares True equal to 1. Strict decoding is still not authorization: the surrounding adapter must authenticate the producer and bind it to allowed tenants and operations. Knowing a queue address must not grant access to every document.

The fixture's 4096-byte limit is an application admission choice. It is checked after bytes have reached the function, so the real broker/client/server path still needs bounded delivery sizes, memory use, and processing capacity. An over-limit body is rejected from execution and retained only as a size, digest, and bounded preview; it cannot be losslessly replayed from that preview.

## 4.8.4.3 Retain evidence before retiring delivery

Use `(source, publication)` as the evidence identity. Source identifies a trusted producer namespace; publication is a stable original message identity supplied by the trusted envelope. Neither is a channel-local delivery tag. Invalid JSON may contain no usable event ID, so the envelope must still identify the publication consistently across redelivery.

The quarantine row retains a SHA-256 digest, original size, at most 128 preview bytes, a controlled reason, and held state. For bodies within 4096 bytes, it also retains the complete raw payload. The digest is a compact consistency check, not encryption or authorization. For an oversized body, full payload is omitted deliberately; correction requires a valid resubmission or access to the producer's separately retained original.

Inside a write transaction, an existing identity must match the retained digest and size. A repeated delivery reuses its evidence. Different content under that identity conflicts and must not silently replace the first record. New evidence is inserted, then the transaction commits. Only after this boundary may the transport be told to retire that delivery.

```text
unusable delivery -> restricted quarantine commit -> ack
                              |
                              v
                      assigned investigation
```

If the evidence commit fails, propagate the failure and leave the transport obligation outstanding. If commit succeeds and acknowledgement is lost, the same identity finds the retained evidence on redelivery. The example does not claim a database transaction also acknowledges a real broker atomically.

## 4.8.4.4 Keep retry and investigation as different dispositions

Before decoding or invoking processing, route looks up the trusted publication identity in quarantine. An equivalent held record returns an acknowledgement decision without executing the handler. Different bytes conflict. The lab has no release operation: recovery must use an explicitly authorized, audited workflow rather than deleting evidence or changing held state casually. The hold must be committed before the original attempt returns ack; this protects subsequent redelivery after a lost acknowledgement. Concurrent initial deliveries still require the duplicate-safe effect boundary described earlier.

The handler's partial exception branches are:

```python
except BadMessage as exc:
    quarantine(path, source, publication, raw, str(exc), fail)
except TransientFailure:
    return 'retry_under_budget'
except Exception:
    quarantine(path, source, publication, raw, 'handler_error', fail)
return 'ack'
```

BadMessage validates its reason against a fixed catalog; an unknown reason raises an ordinary handler error rather than becoming diagnostic text. An expected transient failure delegates to the retained retry policy; it does not consume an unlimited immediate-requeue loop. An unexpected handler fault retains full bounded input for investigation under handler_error, without copying its private exception text into public diagnostics.

A handler might fail after a local or external effect. Quarantining it does not prove that effect was absent. Investigation must consult processed-event evidence and business/provider state before replaying it. The injected process callback is required to commit its duplicate-safe effect before returning normally; the decoder/quarantine wrapper cannot supply that property for it.

The returned strings are decisions for a transport adapter, not actual AMQP calls. A real implementation must connect ack, bounded retry, and retention failure to the exact broker's protocol. RabbitMQ dead-lettering is another publication boundary: its documented default path can lose messages if the destination cannot accept them, while quorum queues support configured at-least-once dead-lettering. Do not equate “has a DLQ” with verified durable evidence transfer. SQS redrive thresholds likewise measure receives, not a proof that the payload is defective.

## 4.8.4.5 Run classification and evidence failures

Save `poison_messages.py` and run `python poison_messages.py`. Executed with CPython 3.13.11 and SQLite 3.45.1, using only the standard library. All payloads and private-message strings are synthetic. The SQLite table is an application quarantine model, not an actual RabbitMQ/SQS dead-letter queue, and process is an injected callback rather than a complete consumer.

```python file=poison_messages.py
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile


class BadMessage(Exception):
    CODES = {'duplicate_fields', 'invalid_number', 'body_too_large', 'invalid_json',
             'invalid_shape', 'unsupported_schema', 'invalid_fields'}

    def __init__(self, code):
        if code not in self.CODES:
            raise ValueError('unknown message reason')
        super().__init__(code)


class TransientFailure(Exception):
    pass


def pairs_hook(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BadMessage('duplicate_fields')
        result[key] = value
    return result


def reject_constant(value):
    raise BadMessage('invalid_number')


def decode(raw):
    if len(raw) > 4096:
        raise BadMessage('body_too_large')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs_hook,
                          parse_constant=reject_constant)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise BadMessage('invalid_json') from exc
    if type(data) is not dict or set(data) != {'event', 'schema', 'tenant', 'job', 'revision'}:
        raise BadMessage('invalid_shape')
    if type(data['schema']) is not int or data['schema'] != 1:
        raise BadMessage('unsupported_schema')
    if (type(data['event']) is not str or not 1 <= len(data['event']) <= 128
            or type(data['tenant']) is not str or not 1 <= len(data['tenant']) <= 64
            or type(data['job']) is not int or data['job'] <= 0
            or type(data['revision']) is not int or data['revision'] <= 0):
        raise BadMessage('invalid_fields')
    return data


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute('''CREATE TABLE quarantine(source TEXT NOT NULL,publication TEXT NOT NULL,
            digest TEXT NOT NULL,size INTEGER NOT NULL,prefix BLOB NOT NULL,payload BLOB,reason TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'held',PRIMARY KEY(source,publication))''')


def quarantine(path, source, publication, raw, reason, fail=False):
    digest = hashlib.sha256(raw).hexdigest()
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT digest,size FROM quarantine WHERE source=? AND publication=?',
                             (source, publication)).fetchone()
            if old is not None:
                if old != (digest, len(raw)):
                    raise ValueError('publication identity conflict')
                return
            db.execute('INSERT INTO quarantine(source,publication,digest,size,prefix,payload,reason) VALUES (?,?,?,?,?,?,?)',
                       (source, publication, digest, len(raw), raw[:128], raw if len(raw) <= 4096 else None, reason))
            if fail:
                raise RuntimeError('before quarantine commit')


def route(path, source, publication, raw, process, fail=False):
    # source/publication are stable trusted envelope identities, not delivery tags.
    with closing(sqlite3.connect(path)) as db:
        held = db.execute('SELECT digest,size,state FROM quarantine WHERE source=? AND publication=?',
                          (source, publication)).fetchone()
    if held is not None:
        if held[:2] != (hashlib.sha256(raw).hexdigest(), len(raw)):
            raise ValueError('publication identity conflict')
        if held[2] != 'held':
            raise ValueError('unsupported recovery state')
        return 'ack'  # preserve investigation ownership; do not invoke processing
    try:
        data = decode(raw)
        process(data)  # must commit its own duplicate-safe effect before returning
    except BadMessage as exc:
        quarantine(path, source, publication, raw, str(exc), fail)
    except TransientFailure:
        return 'retry_under_budget'
    except Exception:
        quarantine(path, source, publication, raw, 'handler_error', fail)
    return 'ack'  # effect committed or restricted investigation evidence committed


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'quarantine.db'
        setup(path)
        raw = b'{"event":"accepted-7","schema":1,"tenant":"acme","job":7,"revision":1}'
        def good(data):
            assert data['job'] == 7
        try:
            route(path, 'producer', 'm1', b'broken', good, fail=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError('failed retention produced an acknowledgement')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM quarantine').fetchone() == (0,)
        assert route(path, 'producer', 'm1', b'broken', good) == 'ack'
        assert route(path, 'producer', 'm1', b'broken', good) == 'ack'
        assert route(path, 'producer', 'healthy', raw, good) == 'ack'
        newer = dict(json.loads(raw), schema=2)
        assert route(path, 'producer', 'm2', json.dumps(newer).encode(), good) == 'ack'
        def temporary(data):
            raise TransientFailure()
        assert route(path, 'producer', 'transient', raw, temporary) == 'retry_under_budget'
        def broken(data):
            raise RuntimeError('fixture-private-token')
        assert route(path, 'producer', 'm3', raw, broken) == 'ack'
        def forbidden(data):
            raise AssertionError('held publication executed again')
        assert route(path, 'producer', 'm3', raw, forbidden) == 'ack'
        try:
            BadMessage('fixture-private-token')
        except ValueError:
            pass
        else:
            raise AssertionError('unknown reason accepted')
        assert route(path, 'producer', 'm4', b'x' * 4097, good) == 'ack'
        try:
            route(path, 'producer', 'm1', b'changed', good)
        except ValueError:
            pass
        else:
            raise AssertionError('changed publication accepted')
        for invalid in (b'\xff', b'{"schema":1,"schema":1}',
                        json.dumps(dict(json.loads(raw), revision=True)).encode()):
            try:
                decode(invalid)
            except BadMessage:
                pass
            else:
                raise AssertionError('invalid message accepted')
        with closing(sqlite3.connect(path)) as db:
            rows = db.execute('SELECT publication,reason,length(prefix),state FROM quarantine ORDER BY publication').fetchall()
            assert db.execute("SELECT payload FROM quarantine WHERE publication='m3'").fetchone() == (raw,)
            assert db.execute("SELECT payload FROM quarantine WHERE publication='m4'").fetchone() == (None,)
            assert rows == [('m1','invalid_json',6,'held'),('m2','unsupported_schema',79,'held'),
                            ('m3','handler_error',70,'held'),('m4','body_too_large',128,'held')]
    print('PASS: retained quarantine before acknowledgement, duplicate evidence, transient separation, bounded diagnostics')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: retained quarantine before acknowledgement, duplicate evidence, transient separation, bounded diagnostics`. Failure before quarantine commit produces no acknowledgement decision and no row. Retrying the malformed publication creates one evidence record; repeating it does not add another. Healthy work proceeds, unsupported schemas are held, transients return to the budget owner, and unknown handler errors are held without retaining their exception text. Oversized input keeps a bounded preview but no full body; ordinary held input keeps its original bytes.

These checks do not establish broker redrive configuration, network acknowledgement behavior, automated replay, encrypted storage, retention enforcement, or an on-call response. Full retained payloads may contain private documents or identifiers: restrict access, define deletion/archival policy, and avoid copying them into public logs. Counts, age of oldest held work, failure reason, source version, and assigned owner are more useful operational signals than an unreviewed pile of DLQ messages.

## 4.8.4.6 Try releasing everything after a deployment

**Exercise:** A schema-2 handler is deployed. Should every held message be automatically republished, including handler_error and oversized records?

**Solution:** No. Select records whose reason and original contract the fix addresses. Validate bounded originals under the repaired decoder and consult effect history before a retry. An oversized record has no complete body in this quarantine and needs its producer's original or a corrected submission. An unknown handler fault may have partially completed an effect and requires outcome investigation.

**Implementation variation:** Quarantine storage is unavailable while the broker offers malformed work.

**Worked solution:** Do not acknowledge based on an uncommitted diagnostic. Pause or reduce affected consumption, retain transport ownership under its timeout/recovery contract, and alert on retention failure. Bound retries and concurrency so the outage does not become a hot loop. Test failure before evidence commit and after it but before acknowledgement; the latter should reuse the original evidence identity. Define a storage-capacity policy too, because endless retained evidence without capacity planning eventually recreates this outage.

A poison-message policy decides who owns work that automatic repetition cannot repair. Retained evidence, bounded retries, and an investigation path let the system stop wasting attempts without silently discarding the obligation.

## Sources

- [RabbitMQ 4.4: Dead Letter Exchanges](https://www.rabbitmq.com/docs/dlx) — rejection/redirection, dead-letter publication safety, default failure risks, and quorum at-least-once support; no broker configuration was executed here.
- [Amazon SQS: Using dead-letter queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html) — receive-count redrive, investigation, and retention considerations; documented comparison, not an SQS experiment.
- [Python 3.13: json](https://docs.python.org/3.13/library/json.html) — duplicate-name hooks, decoding failures, and numeric-extension handling used by the decoder.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — retained quarantine transaction, unique identity, and rollback behavior.

Verified on: 2026-12-13

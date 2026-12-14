<a id="topic-4-8-6"></a>
# 4.8.6 Why a queue guarantee does not make an external side effect exactly once

Guide's worker asks a provider to run a paid inference. The provider accepts the seven-unit operation, but its response never reaches the worker. The queue still holds the delivery, and the local completion row is absent. Retrying may buy a second inference; acknowledging without investigation may leave a customer-facing job unresolved. The queue cannot inspect the provider's private transaction to choose correctly.

This hypothetical paid-operation incident develops [4.8.6](README.md#topic-4-8-6). Use [4.8.1](QA-4.8.1-transactional-outbox-and-inbox.md#topic-4-8-1) for retained intent, [4.8.2](QA-4.8.2-consumer-deduplication.md#topic-4-8-2) for local effects, and [4.8.5](QA-4.8.5-replay-and-reconciliation.md#topic-4-8-5) for recovery evidence. We will follow the provider commit separately from the worker's progress and show which additional cooperation changes the outcome.

## 4.8.6.1 Draw the transaction that does not include the provider

The application can atomically store its intent, result, and processed-event marker when those facts share a database. It cannot place an arbitrary HTTP provider call inside that same local commit merely by invoking it while a SQL transaction is open.

```text
application intent -> provider request -> provider COMMIT
                                              |
                                        response lost
                                              |
application completion still absent <---------+
```

Moving the local marker earlier is unsafe too. If the worker records done before sending, then stops before the provider accepts, recovery can skip an operation that never happened. Recording done afterward leaves the uncertain window shown above. Neither ordering supplies an atomic decision spanning the two systems.

Even a single queue delivery can contain multiple provider attempts through client-library retries. A transport deduplicating publications does not deduplicate those calls. A consumer refusing every redelivery might avoid a duplicate attempt while also abandoning legitimate unfinished work. “Exactly once” must identify the effect, its enforcing component, and the failure/retention conditions; the phrase alone does not settle the business outcome.

## 4.8.6.2 Give the provider the same business identity on every safe retry

Suppose the selected provider supports an operation-key contract: within its declared scope and retention, the same key and same accepted parameters return the original operation; changed parameters conflict. Our synthetic provider implements that contract by committing a charge and its key/reference in one provider-owned transaction.

```python
old = db.execute('SELECT units,reference FROM requests WHERE key=?', (key,)).fetchone()
```

This partial lookup is inside the provider's write transaction. For a new seven-unit request, insert one charge and remember its reference, say 1. If the reply is lost, a later request with the same key finds `(7,1)` and returns 1 without another charge. A request for eight units under that key conflicts instead of pretending the original charge answers a different request.

The protection belongs to the provider transaction, not the client's choice of a UUID or a unique local row. If a real provider ignores an Idempotency-Key header, sending one changes nothing. Verify the exact product, endpoint, account scope, request comparison, retention, and error semantics. This lesson does not assert that arbitrary model, email, telephony, or payment APIs share a universal key contract.

Our application retains operation `acme:7:1:inference:v1`, approved units 7, and provider key `fixture-account:inference:acme:7:1:v1` before dispatch. The key includes the fixed fixture account, operation, tenant, job, input revision, and processing version. It remains unchanged across delivery IDs and worker attempts. A new legitimate purchase needs a new business identity; a replayed dashboard namespace is not permission to generate a new provider key.

## 4.8.6.3 Keep uncertainty visible when the provider cannot deduplicate

The application dispatcher first claims its retained intent as sending. Another dispatcher observing sending returns in_flight instead of starting a concurrent local call. On a synthetic lost provider reply, it records uncertain. The next decision depends on the configured, verified provider policy:

```python
if state == 'uncertain' and policy == 'manual':
    return 'needs_reconciliation'
```

This partial branch refuses automatic repetition when no suitable provider idempotency contract is available. A timeout is not recorded as failed-with-no-effect. Reconciliation may use a retained provider reference, a documented lookup by business key, provider reports, or an operator-supported investigation. Matching only amount and time can be ambiguous when several legitimate operations look alike; do not invent certainty from that resemblance.

For the keyed policy, a controlled retry reuses the stored key. In the lab it resolves the lost response to reference 1 and marks the intent done. Subsequent deliveries find done and do not call the provider again. Retry allowance and deadlines from [4.8.3](QA-4.8.3-retry-ownership-across-layers.md#topic-4-8-3) still apply in a real scheduler; this small dispatcher does not implement them.

A different failure occurs after receiving the provider reference but before storing it locally. The injected exception leaves sending, so the next dispatch returns in_flight. The reference deliberately has no automatic takeover: recovery needs evidence about the old owner and the provider outcome. A production lease/generation design can reject stale local completions, but revoking local ownership does not stop an already accepted provider operation.

## 4.8.6.4 Test the provider's memory horizon too

Provider-side keys also have a retention boundary. If the provider forgets its key/reference record while the application still permits retry, the same text can identify a new operation. Our final test deliberately deletes the synthetic provider's key evidence while retaining its first charge, then retries the uncertain intent. A second charge appears. This is a modeled violation of the required shared recovery horizon, not a measured behavior of any named provider.

The application must fit retry and reconciliation into the actual provider contract or refuse an unsafe old retry. A local tombstone can prevent the application from starting again; it cannot restore evidence the provider deleted. Keep immutable intent parameters, safe lookup references, and the relevant dates/policy version for investigation. Disabling retries entirely may sacrifice completion; repeating without identity may sacrifice uniqueness. Some systems must explicitly expose unresolved outcomes when the remote contract cannot remove that ambiguity.

Compensation, such as a refund, is another business operation that needs its own identity and recovery. It does not make the original effect never have happened. An email cannot reliably be unsent, and a paid computation may already have consumed resources. Describe guarantees in terms of what the particular destination can enforce.

## 4.8.6.5 Compare the queue's scope with the destination's scope

| Component/mechanism | What it can protect here | What remains outside it |
|---|---|---|
| Retained outbox | Local obligation to publish | A unique provider action |
| Consumer effect/marker transaction | One committed local result | An earlier remote purchase |
| Provider key transaction | One accepted remote operation per supported identity/horizon | Unsupported endpoints or forgotten identities |
| Reconciliation | Evidence-based resolution of uncertain local state | Certainty the remote system cannot supply |

Kafka 4.1 documents how transactions can coordinate output topics and consumed offsets, with the appropriate transactional producer and consumer isolation. Its design discussion separately requires cooperation for external destinations. That qualification is the same boundary exposed by our two databases. RabbitMQ acknowledgements also govern delivery retirement, not the atomicity of a provider's action. Neither platform's documented guarantee should be silently extended to an unrelated external API.

## 4.8.6.6 Run the independent-provider experiment

Save `external_effects.py` and run `python external_effects.py`. Executed with CPython 3.13.11 and SQLite 3.45.1; only the standard library is required. Separate local/provider files represent independent transactions. Charges are synthetic rows, no money is spent, and no HTTP, model API, email, or broker is contacted. Source identity, approval, and policy configuration are trusted fixture inputs.

```python file=external_effects.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile


class Ambiguous(Exception):
    pass


def setup(local, provider):
    with closing(sqlite3.connect(local)) as db:
        db.execute('''CREATE TABLE intents(op TEXT PRIMARY KEY NOT NULL,units INTEGER NOT NULL,
            provider_key TEXT NOT NULL,policy TEXT NOT NULL,state TEXT NOT NULL,reference INTEGER)''')
    with closing(sqlite3.connect(provider)) as db:
        db.executescript('''
            CREATE TABLE charges(id INTEGER PRIMARY KEY,units INTEGER NOT NULL);
            CREATE TABLE requests(key TEXT PRIMARY KEY NOT NULL,units INTEGER NOT NULL,reference INTEGER NOT NULL);
        ''')


def seed(local, policy='keyed'):
    if policy not in {'keyed', 'manual'}:
        raise ValueError('invalid policy')
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute('INSERT INTO intents VALUES (?,?,?,?,?,NULL)',
                       ('acme:7:1:inference:v1', 7, 'fixture-account:inference:acme:7:1:v1', policy, 'pending'))


def provider_call(path, units, key=None, lose_reply=False):
    # Independent synthetic service: its transaction owns the charge and key.
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = None if key is None else db.execute('SELECT units,reference FROM requests WHERE key=?', (key,)).fetchone()
            if old is not None:
                if old[0] != units:
                    raise ValueError('provider key meaning conflict')
                reference = old[1]
            else:
                reference = db.execute('INSERT INTO charges(units) VALUES (?)', (units,)).lastrowid
                if key is not None:
                    db.execute('INSERT INTO requests VALUES (?,?,?)', (key, units, reference))
    if lose_reply:
        raise Ambiguous('provider committed but its response was lost')
    return reference


def dispatch(local, provider, lose_reply=False, lose_local_progress=False):
    op = 'acme:7:1:inference:v1'
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            units, key, policy, state = db.execute(
                'SELECT units,provider_key,policy,state FROM intents WHERE op=?', (op,)).fetchone()
            if state == 'done':
                return 'done'
            if state == 'sending':
                return 'in_flight'
            if state == 'uncertain' and policy == 'manual':
                return 'needs_reconciliation'
            db.execute("UPDATE intents SET state='sending' WHERE op=?", (op,))
    try:
        reference = provider_call(provider, units, key if policy == 'keyed' else None, lose_reply)
    except Ambiguous:
        with closing(sqlite3.connect(local)) as db:
            with db:
                db.execute("UPDATE intents SET state='uncertain' WHERE op=?", (op,))
        return 'uncertain'
    if lose_local_progress:
        raise RuntimeError('after provider reply, before local completion')
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute("UPDATE intents SET state='done',reference=? WHERE op=?", (reference, op))
    return 'done'


def charge_count(provider):
    with closing(sqlite3.connect(provider)) as db:
        return db.execute('SELECT count(*) FROM charges').fetchone()[0]


def main():
    with tempfile.TemporaryDirectory() as directory:
        def stores(name):
            local, provider = [Path(directory) / (name + suffix) for suffix in ('-app.db', '-provider.db')]
            setup(local, provider)
            return local, provider
        _, provider = stores('broken')
        try:
            provider_call(provider, 7, lose_reply=True)
        except Ambiguous:
            pass
        provider_call(provider, 7)
        assert charge_count(provider) == 2
        local, provider = stores('keyed'); seed(local)
        assert dispatch(local, provider, lose_reply=True) == 'uncertain'
        assert charge_count(provider) == 1
        assert dispatch(local, provider) == dispatch(local, provider) == 'done'
        assert charge_count(provider) == 1
        try:
            provider_call(provider, 8, 'fixture-account:inference:acme:7:1:v1')
        except ValueError:
            pass
        else:
            raise AssertionError('changed provider key meaning accepted')
        with ThreadPoolExecutor(max_workers=2) as pool:
            references = list(pool.map(lambda _: provider_call(provider, 3, 'separate-concurrent-operation'), range(2)))
        assert references[0] == references[1] and charge_count(provider) == 2
        local, provider = stores('manual'); seed(local, 'manual')
        assert dispatch(local, provider, lose_reply=True) == 'uncertain'
        assert dispatch(local, provider) == 'needs_reconciliation'
        assert charge_count(provider) == 1
        local, provider = stores('lost-progress'); seed(local)
        try:
            dispatch(local, provider, lose_local_progress=True)
        except RuntimeError:
            pass
        assert dispatch(local, provider) == 'in_flight' and charge_count(provider) == 1
        local, provider = stores('expired-provider-key'); seed(local)
        assert dispatch(local, provider, lose_reply=True) == 'uncertain'
        with closing(sqlite3.connect(provider)) as db:
            with db:
                db.execute('DELETE FROM requests')  # deliberately forget provider dedup evidence
        assert dispatch(local, provider) == 'done'
        assert charge_count(provider) == 2  # retry exceeded this modeled provider's memory contract
    print('PASS: lost replies, keyed reuse, manual uncertainty hold, lost progress, retention limit')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: lost replies, keyed reuse, manual uncertainty hold, lost progress, retention limit`. An unkeyed lost response followed by repetition creates two charges. Keyed repetition returns one original charge, rejects changed units, and also handles competing requests for another shared key. The manual policy holds uncertainty without another charge. Lost local progress stays sending rather than silently retrying. Deliberately forgotten provider keys demonstrate why the protection depends on retained destination evidence.

These tests establish the synthetic service's contract and the local decision model, not real provider acceptance, billing, idempotency support, network failures, queue semantics, lease recovery, or production storage durability. The injected lost reply occurs after an actual SQLite provider commit; it models uncertainty without claiming a network fault was generated. An unexpected provider error can also leave sending and requires investigation under the surrounding recovery policy.

## 4.8.6.7 Try assigning the same key to two legitimate purchases

**Exercise:** Acme deliberately buys two inferences for the same document revision. The client uses the document ID alone as both provider keys. Does one retained charge prove correct behavior?

**Solution:** No. It may have collapsed two intended purchases into one operation. The key must name the logical purchase, not merely its input document. Retain distinct authorized purchase identities, then reuse each only for its own retries. Preventing duplicates and preserving legitimate repeated work are both parts of the contract.

**Implementation variation:** A provider offers no operation key but returns a reference when it succeeds. Its response is lost before the application learns that reference.

**Worked solution:** A local NULL reference does not prove no action occurred. Determine whether the provider has a documented lookup using a reference known before dispatch, or an authoritative reconciliation/reporting path that can identify the operation unambiguously. If it does, retain that evidence and conditionally resolve local state. If it does not, stop automatic repetition and expose an investigation outcome under the product's recovery policy. A random retry key the provider ignores, another queue, or an earlier local done marker cannot supply the missing fact.

A queue can preserve a message without deciding what an independent destination already did. End-to-end correctness comes from carrying business identity to the effect's owner and retaining an honest uncertainty state wherever that owner cannot answer.

## Sources

- [Apache Kafka 4.1: Design](https://kafka.apache.org/41/design/design/) — topic/offset transaction semantics and the need for external-destination cooperation; no Kafka cluster was executed here.
- [AWS Builders' Library: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — caller intent, retained request identifiers, changed parameters, and semantic retry results; the synthetic provider's policy is explicitly its own.
- [RabbitMQ 4.4: Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms) — the delivery/publication boundaries that do not include an external business transaction.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — independent provider/application commits, concurrency, and retained result references in the executed model.

Verified on: 2026-12-13

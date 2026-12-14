<a id="topic-4-10-3"></a>
# 4.10.3 Replay a signed webhook

Guide has accepted Acme's order. A payment notification arrives, the service records its receipt, and the sender retries because the acknowledgment was lost. The retry has a valid signature. If valid means “apply again,” an authentic notification can produce a duplicate business effect.

This hypothetical drill extends [4.9.8](QA-4.9.8-webhook-replay.md#topic-4-9-8) through the local HTTP harness built in [4.10.1](QA-4.10.1-concurrently-retry-an-order-request.md#topic-4-10-1). We use Stripe's actual Python signature verifier with synthetic snapshot events and a fixture-only signing secret. No Stripe API call occurs. The payment fixture is separate from 4.10.2's synthetic processing provider; both concern order 1, but their event and operation identities are different.

## 4.10.3.1 Ask what the signature establishes

A webhook is an HTTP notification sent by another system. Its signature lets our receiver check that the supplied bytes were signed using the endpoint's shared secret and were not modified afterward. It does not establish that the business event has never been processed, that events arrived in order, or that the referenced payment belongs to this order.

Stripe's snapshot verifier accepts the raw body and `Stripe-Signature` header. The header contains a timestamp and a keyed digest of that timestamp joined to the body. The digest uses HMAC, a construction for authenticating a message using a shared secret; SHA-256 is its hash function here. Our `signature` helper reproduces this format solely to make controlled test inputs. The receiver uses `stripe.WebhookSignature.verify_header`, not our helper, to verify them. We use the SDK's signature-only method so we can validate the JSON envelope explicitly before relying on its structure.

Verification must precede parsing for business decisions. Even appending a space changes the signed bytes, although a JSON parser would regard it as equivalent whitespace. Parsing and reserializing before verification would therefore check a different message. Start the receiver with this partial fragment:

```python
stripe.WebhookSignature.verify_header(raw, header, SECRET, tolerance=300)
value = json.loads(raw)
if (not isinstance(value,dict) or value.get('object') != 'event'
        or not isinstance(value.get('data'),dict)
        or not isinstance(value['data'].get('object'),dict)):
    raise ValueError('envelope')
```

`raw` still contains the received bytes and `header` contains the signature header. Only after the verifier accepts those bytes does `json.loads` decode them. Valid JSON can be an array, a string, or `null`, so successful parsing alone does not establish an event. The conditions require an event object, a nested `data` object, and a nested payment object before later indexing. Python's `or` stops at the first true condition: a top-level array is rejected before we try to read its fields. An invalid shape raises the handled `ValueError` and becomes HTTP 400 without touching the database.

We pass a 300-second age tolerance to the SDK. In stripe-python 17.1.0 the age check rejects sufficiently old signed timestamps; our application adds a separate symmetric bound to reject timestamps more than 300 seconds into the future too. That future check is our chosen policy, not a claim about the SDK's default. The fixture signer can generate both cases without moving the machine clock.

## 4.10.3.2 Keep two kinds of memory

Start with six concurrent copies of `evt_1`, all describing payment `pi_guide1`. One retained event row should suffice. Next send `evt_1` with a fresh timestamp and signature: it remains the same event. Finally send `evt_2` describing the same successful payment. Event deduplication alone sees something new, but the order must not acquire another receipt.

```text
six deliveries of evt_1 -> one inbox event
fresh signature evt_1  -> same inbox event
new evt_2, same payment -> second event, same receipt
```

The inbox records notification identities `(account, environment, event)`. The receipts table records the business identity `(account, environment, payment)`, with an additional uniqueness constraint on the order. An environment distinguishes test and live activity. This drill accepts only account `acct_fixture` and `livemode=False`, represented as zero in SQL; an arbitrary signed account does not gain access to Acme's order.

The `expected` table is a trusted reconciliation fixture: `pi_guide1` belongs to order 1, for 700 cents in US dollars. It is provisioned by our test setup, not by a caller field. In a real payment flow, authoritative server-side payment creation or reconciliation would establish that mapping. Here one balance unit represents one dollar for this order, so the seven-unit price corresponds to 700 cents. The processing-provider reference from 4.10.2 is not a payment identifier.

The transaction first checks payment identity, amount, and currency against that mapping. A correctly signed notification with amount one fails. It then checks whether the same event ID was previously associated with a different payment and rejects that conflict. There is another collision to consider: two different payments might both be mapped to order 1. The receipt's unique order constraint must not silently turn the second payment into a harmless replay.

Load the retained receipt in both directions. `receipt` remembers which order belongs to the incoming `(account, environment, payment)` identity. `owner` remembers which payment identity already owns the intended order's receipt. After those lookups, this partial branch decides whether the incoming relationship agrees:

```python
if ((receipt is not None and receipt[0] != expected[0])
        or (owner is not None and owner != payment_key)):
    db.rollback()
    return self.reply(409, {'error':'receipt_conflict'})
```

For the first `pi_guide1` notification, both lookups are empty, so the receiver inserts one receipt for order 1. Repeating that payment finds `receipt=(1,)` and `owner=('acct_fixture', 0, 'pi_guide1')`, both consistent with the trusted mapping. A new `pi_other` mapped to order 1 instead finds an owner belonging to `pi_guide1`; the branch rolls back and returns a conflict. The new event is not retained as successfully processed. A real receiver needs an operational reconciliation path for this condition; repeatedly submitting the unchanged conflicting relationship cannot resolve it. This drill chooses an explicit 409 rather than implementing that operational workflow.

Only after all relationships agree do we retain a new event and, if necessary, its receipt:

```python
if prior is None:
    db.execute('INSERT INTO inbox VALUES (?,?,?,?)',
               (*identity,payment['id']))
if receipt is None:
    db.execute('INSERT INTO receipts VALUES (?,?,?,?)',
               (*payment_key,expected[0]))
```

`identity` holds the three event-key components. The starred expression expands them into positional values, followed by the payment ID. `payment_key` similarly holds the three business-key components. `BEGIN IMMEDIATE` keeps another SQLite writer from changing these relationships between the lookups and inserts. Ordinary inserts retain the schema's constraint failures instead of suppressing them indiscriminately with `OR IGNORE`.

The inbox row and receipt commit together. A crash before commit leaves neither new fact; a replay after commit reads the retained relationships and performs no second receipt insertion. This small receipt model handles only successful payment confirmation; refunds, disputes, partial payments, and arbitrary event-order state transitions need different rules.

## 4.10.3.3 Drive the receiver through HTTP

Use Python 3.13 and install the pinned verifier into a scratch virtual environment:

```sh
python -m venv .venv
.venv/bin/python -m pip install stripe==17.1.0
.venv/bin/python webhook_drill.py
```

Save the following complete file as `webhook_drill.py` beside `order_drill.py`. The `Webhooks` handler delegates non-webhook POSTs to the original order handler. The test first creates order 1 through HTTP, then delivers the synthetic notifications to the same application database. Bearer authentication is unnecessary on this route because the verified endpoint secret and the subsequent account and payment checks supply its separate trust boundary.

`replay` releases six clients through a barrier. Each receives HTTP 200 with `accepted: true`, whether its delivery inserted the retained event or found it already present. This is an acknowledgment after durable acceptance, not an assertion that every downstream action in a real service has finished. Invalid signatures, stale timestamps, far-future timestamps, and mismatched payment amounts receive HTTP 400 and leave the counts unchanged.

The assertions deliberately require `(1, 1)` after concurrent copies and `(2, 1)` after the second event: two event identities, one business receipt. Merely checking that every response is successful would not distinguish these outcomes. A positive control creates order 2, provisions its separate trusted payment mapping, and accepts its notification. Requiring receipts for orders 1 and 2 catches reconciliation code accidentally hard-coded to the first example.

The final checks submit another payment mapped to the already receipted order 1, reuse `evt_1` for a different mapped payment, and send correctly signed JSON with invalid envelope shapes. The conflicts must return 409; malformed envelopes must return 400. `webhook_state` compares the complete inbox and receipt rows before and after, so unchanged counts cannot conceal a rewritten identity.

```python file=webhook_drill.py
"""Synthetic Stripe snapshot events; no Stripe API requests."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import hmac
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import time
import stripe
from order_drill import Handler, connect, initialize, request, serve

SECRET = 'whsec_fixture_only'


def initialize_webhooks(path):
    with closing(connect(path)) as db:
        db.executescript('''
        CREATE TABLE expected(payment TEXT PRIMARY KEY, order_id INTEGER,
                              amount INTEGER, currency TEXT);
        INSERT INTO expected VALUES ('pi_guide1',1,700,'usd');
        CREATE TABLE inbox(account TEXT, live INTEGER, event TEXT,
                           payment TEXT, PRIMARY KEY(account,live,event));
        CREATE TABLE receipts(account TEXT, live INTEGER, payment TEXT,
                              order_id INTEGER UNIQUE,
                              PRIMARY KEY(account,live,payment));
        ''')


def event(event_id='evt_1'):
    return {'object':'event', 'id':event_id, 'type':'payment_intent.succeeded',
            'account':'acct_fixture', 'livemode':False,
            'data':{'object':{'id':'pi_guide1','object':'payment_intent',
                              'amount_received':700,'currency':'usd'}}}


def encode(value):
    return json.dumps(value, separators=(',',':')).encode()


def signature(raw, timestamp=None):
    timestamp = int(time.time()) if timestamp is None else timestamp
    signed = str(timestamp).encode()+b'.'+raw
    digest = hmac.new(SECRET.encode(), signed, hashlib.sha256).hexdigest()
    return f't={timestamp},v1={digest}'


class Webhooks(Handler):
    def do_POST(self):
        if self.path != '/webhooks':
            return super().do_POST()
        try:
            raw = self.raw()
            header = self.headers.get('Stripe-Signature', '')
            stripe.WebhookSignature.verify_header(raw, header, SECRET, tolerance=300)
            value = json.loads(raw)
            if (not isinstance(value,dict) or value.get('object') != 'event'
                    or not isinstance(value.get('data'),dict)
                    or not isinstance(value['data'].get('object'),dict)):
                raise ValueError('envelope')
            # Additional application policy: reject far-future timestamps too.
            timestamps = [part[2:] for part in header.split(',') if part.startswith('t=')]
            if len(timestamps) != 1 or abs(time.time()-int(timestamps[0])) > 300:
                raise ValueError('timestamp')
            if (value['type'] != 'payment_intent.succeeded'
                    or value['account'] != 'acct_fixture'
                    or value['livemode'] is not False):
                raise ValueError('event scope')
            payment = value['data']['object']
            if (not isinstance(value['id'],str) or not value['id']
                    or not isinstance(payment['id'],str)
                    or payment['object'] != 'payment_intent'
                    or type(payment['amount_received']) is not int
                    or not isinstance(payment['currency'],str)):
                raise ValueError('schema')
            identity = (value['account'],0,value['id'])
            with closing(connect(self.server.path)) as db:
                db.execute('BEGIN IMMEDIATE')
                expected = db.execute('SELECT order_id,amount,currency FROM expected '
                                      'WHERE payment=?', (payment['id'],)).fetchone()
                if expected is None or expected[1:] != (
                        payment['amount_received'],payment['currency']):
                    db.rollback()
                    return self.reply(400, {'error':'unexpected_payment'})
                prior = db.execute('SELECT payment FROM inbox WHERE account=? '
                                   'AND live=? AND event=?', identity).fetchone()
                if prior and prior[0] != payment['id']:
                    db.rollback()
                    return self.reply(409, {'error':'event_conflict'})
                payment_key = (value['account'],0,payment['id'])
                receipt = db.execute('SELECT order_id FROM receipts WHERE account=? '
                                     'AND live=? AND payment=?', payment_key).fetchone()
                owner = db.execute('SELECT account,live,payment FROM receipts '
                                   'WHERE order_id=?', (expected[0],)).fetchone()
                if ((receipt is not None and receipt[0] != expected[0])
                        or (owner is not None and owner != payment_key)):
                    db.rollback()
                    return self.reply(409, {'error':'receipt_conflict'})
                if prior is None:
                    db.execute('INSERT INTO inbox VALUES (?,?,?,?)',
                               (*identity,payment['id']))
                if receipt is None:
                    db.execute('INSERT INTO receipts VALUES (?,?,?,?)',
                               (*payment_key,expected[0]))
                db.commit()
        except (ValueError, KeyError, TypeError, stripe.SignatureVerificationError):
            return self.reply(400, {'error':'invalid_webhook'})
        self.reply(200, {'accepted':True})


def counts(path):
    with closing(connect(path)) as db:
        return tuple(db.execute('SELECT count(*) FROM '+table).fetchone()[0]
                     for table in ('inbox','receipts'))



def webhook_state(path):
    with closing(connect(path)) as db:
        return (
            db.execute('SELECT * FROM inbox ORDER BY account,live,event').fetchall(),
            db.execute('SELECT * FROM receipts ORDER BY account,live,payment').fetchall(),
        )


def replay(base, raw, count=6):
    header = signature(raw)
    barrier = Barrier(count)
    def send(_):
        barrier.wait(timeout=10)
        return request(base,'/webhooks',raw=raw,token=None,
                       extra={'Stripe-Signature':header})
    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(send,range(count)))


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'app.db'
        initialize(path)
        initialize_webhooks(path)
        with serve(path,Webhooks) as base:
            assert request(base,'/orders',{'sku':'guide','quantity':1})[0] == 201
            raw = encode(event())
            assert replay(base,raw) == [(200,{'accepted':True})]*6
            assert counts(path) == (1,1)
            def send(raw, header):
                return request(base,'/webhooks',raw=raw,token=None,
                               extra={'Stripe-Signature':header})[0]
            # Fresh timestamp/signature, same event: still one business effect.
            assert send(raw,signature(raw,int(time.time())+1)) == 200
            second = encode(event('evt_2'))
            assert send(second,signature(second)) == 200
            assert counts(path) == (2,1)
            assert send(raw+b' ',signature(raw)) == 400
            assert send(raw,signature(raw,int(time.time())-1000)) == 400
            assert send(raw,signature(raw,int(time.time())+1000)) == 400
            wrong = event('evt_wrong')
            wrong['data']['object']['amount_received'] = 1
            altered = encode(wrong)
            assert send(altered,signature(altered)) == 400
            assert counts(path) == (2,1)
            # A second authorized mapping must not assume every order is 1.
            assert request(base,'/orders',{'sku':'guide','quantity':1},key='k8')[0] == 201
            with closing(connect(path)) as db:
                db.execute("INSERT INTO expected VALUES ('pi_guide2',2,700,'usd')")
            next_event = event('evt_3')
            next_event['data']['object']['id'] = 'pi_guide2'
            next_raw = encode(next_event)
            assert send(next_raw,signature(next_raw)) == 200
            assert counts(path) == (3,2)
            with closing(connect(path)) as db:
                assert db.execute('SELECT payment,order_id FROM receipts '
                                  'ORDER BY order_id').fetchall() == [
                                      ('pi_guide1',1),('pi_guide2',2)]
            before = webhook_state(path)
            with closing(connect(path)) as db:
                db.execute("INSERT INTO expected VALUES ('pi_other',1,700,'usd')")
            conflicting = event('evt_conflict')
            conflicting['data']['object']['id'] = 'pi_other'
            conflict_raw = encode(conflicting)
            assert send(conflict_raw,signature(conflict_raw)) == 409
            reused_event = event('evt_1')
            reused_event['data']['object']['id'] = 'pi_guide2'
            reused_raw = encode(reused_event)
            assert send(reused_raw,signature(reused_raw)) == 409
            for malformed in ([], None, 'event', {'object':'event','data':[]},
                              {'object':'event','data':{'object':[]}}):
                malformed_raw = encode(malformed)
                assert send(malformed_raw,signature(malformed_raw)) == 400
            assert webhook_state(path) == before
    print('webhook drill passed: raw signature, time, two dedup layers')


if __name__ == '__main__':
    main()
```

The saved implementation was executed with Python 3.13.11, SQLite 3.45.1, and stripe-python 17.1.0. Expected output:

```text
webhook drill passed: raw signature, time, two dedup layers
```

This verifies the pinned SDK against locally generated signed inputs and actual loopback HTTP requests. It does not verify a deployed Stripe endpoint, real account configuration, TLS termination, secret rotation, Stripe delivery scheduling, or payment creation. Those require separate provider-facing tests. Retained identities are never pruned in this fixture, so it makes no claim about safety after retention expires.

## 4.10.3.4 Try a new signature and an old business event

Predict what happens if the service deduplicates by the signature header instead of the event ID. Add a second valid header with a different current timestamp, then repeat the original event. Which assertion should expose the flaw?

The header changes even though `evt_1` and `pi_guide1` do not. Deduplicating headers would admit another delivery as new. Require one inbox event and one receipt after both deliveries. The business receipt constraint is a second defense, but allowing duplicate inbox identities would still break the event ledger's intended meaning.

For a harder variation, add a second expected payment mapped to a second order. Reuse `evt_1` for that payment and require a conflict, with neither a new receipt nor a rewritten event association. This tests identity collision handling rather than ordinary redelivery.

Authenticity answers who could have signed the notification. Retained event and business identities answer whether its consequence has already been accepted; a reliable receiver needs both kinds of evidence.

## Sources

- [Stripe: Receive events in your webhook endpoint](https://docs.stripe.com/webhooks) — raw-body verification, duplicate event handling, acknowledgment, timestamp checks, and delivery considerations.
- [stripe-python 17.1.0: webhook implementation](https://raw.githubusercontent.com/stripe/stripe-python/v17.1.0/stripe/_webhook.py) — the exact signature verifier, HMAC input, and timestamp behavior used by this drill; version 17.1.0.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — atomic retention of the inbox entry and receipt in the local fixture.

- [SQLite: The ON CONFLICT Clause](https://www.sqlite.org/lang_conflict.html) — why indiscriminate `OR IGNORE` can hide a different uniqueness conflict instead of identifying a replay.

Verified on: 2026-12-13

<a id="topic-4-9-8"></a>
# 4.9.8 Webhook replay

Acme receives a correctly signed payment event twice. Rejecting every repeat would frustrate legitimate provider recovery; accepting every valid signature as new would credit the same payment repeatedly. The signature answers who authenticated the bytes, not whether the business effect already happened.

This hypothetical payment receiver develops [4.9.8](README.md#topic-4-9-8). [4.6.1](QA-4.6.1-webhooks-retries-signatures-and-duplicate-handling.md#topic-4-6-1) constructed provider-specific verification and durable acceptance. Here we focus on captured-request replay, fresh legitimate redelivery, and the two identities that prevent a repeated local effect.

## 4.9.8.1 Separate freshness from novelty

A captured valid request may be resent while its timestamp remains acceptable. A signed delivery timestamp limits the window in which a copied delivery can be reused; it is not a permanent “never seen before” proof. A provider can also retry an old event with a new signed timestamp. Comparing the business event's creation time with the delivery tolerance would incorrectly reject that recovery.

The fixture verifies Stripe snapshot events with stripe-python 17.1.0. It additionally requires exactly one ASCII decimal delivery timestamp and a symmetric five-minute window. The symmetric future bound is an application policy; the pinned SDK's old-age check is not a claim that it automatically supplies that same future bound. Clock skew and time authority must be appropriate to the configured tolerance.

## 4.9.8.2 Authenticate raw bytes before acting on their claims

Pass the original body and Stripe-Signature header to the official verifier. Parsing and reserializing first can change signed bytes even when JSON meaning stays the same. The test signs one body, appends whitespace, and verifies that the signature no longer authenticates the received bytes. The HMAC code in sign exists only to generate synthetic sender fixtures; production verification uses the official SDK.

A valid message must still belong to the configured account/environment and supported event profile. This teaching endpoint accepts only a test-mode Acme account, USD payment-success snapshots, and bounded IDs/amount shape. Its signature is not authority to nominate an arbitrary local tenant. Other Stripe products, thin events, currencies, and live environments require their matching contracts; this is not a complete payment service.

## 4.9.8.3 Retain both event identity and business identity

Event ID evt_7 identifies the provider's logical event. Payment pi_7 identifies the payment effect. An event ledger keyed by event ID prevents the same event from creating new processing, while a receipt key `(tenant,payment)` protects against different event IDs describing that same payment.

The stored comparison includes account, event type, and immutable snapshot data rather than unrelated delivery bookkeeping. Equivalent signed redelivery returns 204 without another effect; changed meaning under the same event identity conflicts. The current model has one configured provider/account namespace. A broader receiver must scope IDs to the provider's documented uniqueness boundaries.

```python
old = db.execute('SELECT meaning FROM seen WHERE event=?',(event['id'],)).fetchone()
if old is not None:
    return 204 if old==(meaning,) else 409
```

This partial branch runs inside a write transaction. The receipt comparison and insert follow, and event completion is inserted in that same transaction. Failure after receipt insertion rolls both changes back. A competing delivery waits or encounters database failure; it does not independently pass an unprotected in-memory set. Real database errors must produce a retryable acceptance failure under the adapter's HTTP policy, not a false success.

## 4.9.8.4 Keep recovery possible without renewing authority

Retain event and effect evidence for the supported resend/recovery horizon. Deleting it because a signing key rotated does not erase the original business obligation or prevent an old event being resent under a new signature. Likewise, a queued accepted event should not need to pass a five-minute delivery window again hours later: verify at ingress, then process the retained trusted record.

HTTP 204 acknowledges safe local completion in this synchronous fixture, 400 rejects the selected invalid profile, and 409 flags conflicting retained meaning. A real asynchronous receiver can acknowledge after durable inbox acceptance instead; [4.8.1](QA-4.8.1-transactional-outbox-and-inbox.md#topic-4-8-1) explains the separate processing obligation. Uniqueness here does not make an external email or refund exactly once.

**Exercise:** A provider retries evt_7 with a fresh signed timestamp after the original response was lost. **Solution:** Verify the new delivery, recognize its retained equivalent meaning, and acknowledge without another receipt. **Variation:** Another event ID names pi_7 with a different amount. **Worked solution:** Reject or quarantine the disagreement and reconcile against authoritative payment evidence. Do not overwrite the first receipt or call it a transient problem to retry indefinitely.

## 4.9.8.5 Replay authenticated synthetic deliveries

Save `webhook_replay.py` and run `python webhook_replay.py`. This example was executed with CPython 3.13.11 and SQLite 3.45.1. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=webhook_replay.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import stripe


SECRET = 'whsec_synthetic_fixture_only'


def sign(raw, timestamp=None):
    timestamp = int(time.time()) if timestamp is None else timestamp
    value = hmac.new(SECRET.encode(),str(timestamp).encode()+b'.'+raw,hashlib.sha256).hexdigest()
    return f't={timestamp},v1={value}'  # fixture sender, not a production verifier


def receive(path, raw, header, fail=False):
    if len(raw)>65536 or len(header)>4096:
        return 413
    try:
        timestamps = [part[2:] for part in header.split(',') if part.startswith('t=')]
        if (len(timestamps)!=1 or not timestamps[0].isascii() or not timestamps[0].isdecimal()
                or abs(int(time.time())-int(timestamps[0]))>300):
            return 400
        stripe.Webhook.construct_event(raw,header,SECRET,tolerance=300)
        event = json.loads(raw)
        if (event['object']!='event' or event['type']!='payment_intent.succeeded'
                or event['livemode'] is not False or type(event['id']) is not str or not event['id']):
            return 400
        if event['account']!='acct_acme':
            return 403
        obj = event['data']['object']
        if (obj['object']!='payment_intent' or type(obj['id']) is not str or not obj['id']
                or type(obj['amount_received']) is not int or obj['amount_received']<0 or obj['currency']!='usd'):
            return 400
        meaning = json.dumps({key:event[key] for key in ('account','type','data')},sort_keys=True,separators=(',',':'))
    except (ValueError,KeyError,TypeError,AttributeError,RecursionError,stripe.SignatureVerificationError):
        return 400
    with closing(sqlite3.connect(path,timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT meaning FROM seen WHERE event=?',(event['id'],)).fetchone()
            if old is not None:
                return 204 if old==(meaning,) else 409
            previous = db.execute('SELECT amount FROM receipts WHERE tenant=? AND payment=?',('acme',obj['id'])).fetchone()
            if previous is not None and previous!=(obj['amount_received'],):
                return 409
            db.execute('INSERT INTO receipts VALUES (?,?,?) ON CONFLICT DO NOTHING',('acme',obj['id'],obj['amount_received']))
            if fail:
                raise RuntimeError('before event completion')
            db.execute('INSERT INTO seen VALUES (?,?)',(event['id'],meaning))
    return 204


def main():
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/'replay.db'
        with closing(sqlite3.connect(path)) as db:
            db.executescript('CREATE TABLE seen(event TEXT PRIMARY KEY,meaning TEXT); CREATE TABLE receipts(tenant TEXT,payment TEXT,amount INTEGER,PRIMARY KEY(tenant,payment));')
        event={'object':'event','id':'evt_7','type':'payment_intent.succeeded','livemode':False,
               'account':'acct_acme','data':{'object':{'object':'payment_intent','id':'pi_7','amount_received':100,'currency':'usd'}}}
        raw=json.dumps(event).encode()
        assert receive(path,raw,sign(raw,int(time.time())-600))==400
        assert receive(path,raw+b' ',sign(raw))==400
        try:
            receive(path,raw,sign(raw),fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM receipts').fetchone()==(0,)
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert list(pool.map(lambda _: receive(path,raw,sign(raw)),range(2)))==[204,204]
        assert receive(path,raw,sign(raw,int(time.time())+1))==204
        event['id']='evt_other'; other=json.dumps(event).encode()
        assert receive(path,other,sign(other))==204
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM receipts').fetchone()==(1,)
            assert db.execute('SELECT count(*) FROM seen').fetchone()==(2,)
    print('PASS: SDK verification, freshness, repeated fresh signatures, competing events, effect rollback')


if __name__ == '__main__':
    main()
```

Install `stripe==17.1.0` in the Python environment before running. Executed output: `PASS: SDK verification, freshness, repeated fresh signatures, competing events, effect rollback`. No provider API key or network request is used. Actual Stripe delivery/retry schedules, HTTP ingress limits, production clocks, live accounts, database fault-to-HTTP mapping, and external effects remain untested.

Fresh delivery and new business work are different facts. Authenticate the delivery while retaining enough business memory for a legitimate retry to repair uncertainty without creating a second effect.

## Sources

- [Stripe: Receive events in your webhook endpoint](https://docs.stripe.com/webhooks) — raw-body verification, delivery timestamps, duplicate handling, and endpoint responsibilities.
- [Stripe Python 17.1.0 webhook source](https://raw.githubusercontent.com/stripe/stripe-python/v17.1.0/stripe/_webhook.py) — exact verifier behavior used here; additional timestamp policy is explicitly separate.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — local event/effect transaction and concurrent connections.

Verified on: 2026-12-13

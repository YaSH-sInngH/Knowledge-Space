<a id="topic-4-6-1"></a>
# 4.6.1 Webhooks: retries, signatures, and duplicate handling

Acme accepts a customer's payment, but its document dashboard still shows an unpaid account. The payment provider completed its work; Acme's callback endpoint was unavailable. When delivery resumes, the same notification arrives twice. A successful integration must recover the missing update without granting credit twice or accepting a forged notification from someone who merely knows the endpoint URL.

This hypothetical billing incident carries [4.6.1](README.md#topic-4-6-1). A webhook is a provider-initiated HTTP request informing another service about an event or requesting a product-specific response. Use [4.1.2](QA-4.1.2-http-idempotency.md#topic-4-1-2) for operation identity and [4.4.1](QA-4.4.1-celery-tasks-retries-and-idempotency.md#topic-4-4-1) for retry and retained work. We use a Stripe snapshot-event fixture and its official Python verifier, then separate authenticity, acceptance, and business completion.

## 4.6.1.1 Follow the two independent success decisions

The provider decides that a payment succeeded and attempts HTTP delivery to Acme. Acme decides whether it has safely accepted that delivery. A timeout between the two leaves the provider uncertain about acceptance. Retrying can recover a missed notification, but a lost response after Acme committed means a retry can deliver already accepted work.

```text
provider event -> HTTP delivery -> verify -> inbox commit
                       ^                         |
                       |                    success response
                 retry if uncertain              |
                                                 v
                                           later processing
```

A success response means what the receiver's contract says. For this notification receiver, it means the processing obligation is retained, not that every consequence has finished. A durable inbox is a local record of accepted events awaiting or having completed processing. It can be polled directly, avoiding a database-to-broker publication gap. If a broker is added, retain dispatch intent transactionally rather than acknowledging a database row and hoping an ordinary publish completes afterward.

Retry policy belongs to the exact provider, product, event format, and environment. Stripe documents retry and manual recovery behavior, but those settings are not a generic property of all webhooks. Do not require delivery order, a single attempt, or a forever-retained provider history unless that product's documented contract actually supplies it. Recovering a prolonged outage may require provider API reconciliation as well as automatic retries.

## 4.6.1.2 Verify the actual request before trusting its fields

A JSON field saying `payment_intent.succeeded` is not evidence that Stripe sent it. The receiver uses the configured endpoint signing secret and Stripe-Signature header to verify the exact raw request body. A signature here is a message authentication code using a shared secret: it authenticates bytes under that secret, not the caller's permission to perform arbitrary operations in Acme.

Pass the body before parsing or reserializing it:

```python
stripe.Webhook.construct_event(raw, signature, secret, tolerance=300)
```

This construction fragment uses the official SDK. Changing whitespace can preserve the JSON meaning while changing the signed bytes. The test signs one body, appends a space, and verifies that acceptance fails. Only after signature verification does the receiver parse and canonicalize JSON for its own duplicate comparison. Canonicalization gives equivalent object-key order and insignificant formatting one representation; it is not a replacement for raw-byte signature verification.

The fixture supports a configured overlap of current and previous endpoint secrets for rotation. It tries only those trusted keys. The request cannot nominate an arbitrary secret or cause a key fetch from an attacker-controlled location. Signing secrets are separate from ordinary provider API credentials, and test/live endpoints and account scopes must be configured deliberately.

The SDK's checked version verifies the signed delivery timestamp against an old-age tolerance. The receiver additionally requires exactly one ASCII decimal timestamp and rejects values more than five minutes in either direction. Future rejection is this example's explicit application policy, not a claim about every SDK's default behavior. Clock synchronization and measured skew must support the chosen tolerance. The event's business creation time is not a substitute for the signed delivery timestamp.

A fresh valid signature does not make the event new. A provider retry can have a new signed delivery timestamp for the same event identity. Freshness limits reuse of one captured delivery; the inbox handles repeated legitimate deliveries. Never disable timestamp checks merely to make delayed processing work: verify at receipt, retain the accepted event, and process that trusted record later.

## 4.6.1.3 Keep provider-specific verification separate

| Example request profile | What the verifier needs | Why one generic verifier is insufficient |
|---|---|---|
| Stripe snapshot event | Raw body, Stripe-Signature, endpoint secret | Parsing/reformatting first changes signed bytes. |
| Twilio form webhook | Exact external URL, received form parameters, Twilio signature and configured credential | Proxy URL reconstruction and parameter handling affect verification. |
| LiveKit webhook | Original body and Authorization token through its SDK | Its signed-token/body-digest scheme differs from either profile above. |

Use the provider's maintained verifier for the selected endpoint type. A reverse proxy can make the internal application URL differ from Twilio's public callback URL. Reconstruct that URL from trusted deployment configuration or correctly constrained proxy metadata, not arbitrary forwarded headers. Pass all fields as required by the actual SDK rather than hard-coding today's small parameter set.

Also distinguish event notifications from synchronous control callbacks. Twilio voice callbacks can expect TwiML, its XML call-instruction format. Returning this lesson's empty 204 acknowledgement would not supply those instructions. Signature verification, response timing, and recovery must fit the callback's job. [4.6.2](README.md#topic-4-6-2) will apply those distinctions to a voice architecture.

## 4.6.1.4 Bind a verified provider account to local authority

Our fixture uses a Connect-style account field and a server-controlled mapping: `acct_acme` belongs to Acme and `acct_beta` to Beta. After verification, an unknown account is rejected. A submitted `tenant='acme'` field would not be a substitute for this mapping. Actual Stripe products and event formats require the corresponding account, customer, and resource-ownership checks; this fixture does not infer them from arbitrary customer-editable metadata.

The receiver accepts only the configured payment-success event for processing. Other verified event types in this fixture are deliberately ignored with a success response and create no obligation. Invalid or conflicting inputs are handled separately. The processing code records a payment receipt; it does not implement refunds, disputes, subscription entitlement state, or complete accounting.

Stripe's current documentation distinguishes snapshot events, which carry object state, from thin notifications, which use a different parsing/retrieval workflow. This lesson deliberately models the snapshot path accepted by `Webhook.construct_event`. Do not send a thin notification through this receiver and assume an embedded payment object exists. Select the format and API/schema version explicitly when building the real integration.

## 4.6.1.5 Accept an event once even when two deliveries arrive together

The inbox key is `(provider,event_id)`. Its row stores the accepted tenant, a canonical accepted snapshot, and processing state. In the reference, BEGIN IMMEDIATE obtains SQLite's write transaction before checking and inserting, so two connections cannot independently create the same inbox row. The primary key also enforces the identity in storage.

Before the lookup, decide what a repeated event must agree about. Comparing every envelope field would confuse delivery bookkeeping with payment meaning. Stripe describes `pending_webhooks` as an outstanding delivery count; its documented immutable snapshot is `data`. We do not assume that every envelope field has the same stability contract.

After verification and shape checks, retain this explicit projection:

```python
accepted = {key: event.get(key) for key in
            ('id', 'account', 'type', 'api_version', 'livemode', 'data')}
canonical = json.dumps(accepted, sort_keys=True, separators=(',', ':'), allow_nan=False)
```

This partial fragment keeps event identity, account, event type, rendering version, test/live mode, and the complete snapshot data. The dictionary comprehension copies those named fields; `get` represents an absent optional fixture field as `None`. The real endpoint must configure its accepted format, version, and environment. Sorting dictionary keys and removing insignificant spacing makes equivalent JSON produce the same stored text. `allow_nan=False` rejects non-finite numeric values instead of retaining nonstandard JSON numbers.

For `evt_7`, changing only `pending_webhooks` from 2 to 1 leaves this projection unchanged. Changing `amount_received` from 100 to 101 changes `data`, so the projection differs. Both deliveries must still pass raw-body verification with their own signatures. This is an application comparison policy supported by the selected snapshot contract, not a claim that we observed Stripe change its delivery counter on a live retry. The projection intentionally discards other envelope fields; a production audit requirement may retain a separately protected original body.

```python
prior = db.execute('SELECT tenant,canonical FROM inbox WHERE provider=? AND event_id=?',
                   ('stripe', event['id'])).fetchone()
if prior is not None:
    return 204 if prior == (tenant, canonical) else 409
```

This partial branch is inside the transaction. An identical accepted event returns success again. Reusing that event ID with changed semantic payload is a conflict and must not overwrite history. The example returns HTTP 409, meaning conflicting request state; production handling should retain restricted diagnostic evidence and alert or quarantine according to the provider's retry behavior. Repeatedly rejecting a genuine conflict without an operational owner is not a recovery policy.

A new event is inserted before success is returned. HTTP 204 is a successful response with no body. A storage failure returns HTTP 503, meaning acceptance is currently unavailable, rather than falsely claiming success. A signature or payload failure returns HTTP 400; an unmapped account returns 403, a refusal under the receiver's configured authority; an oversized input returns 413. These are this adapter's policies, not universal webhook status requirements.

The body-size check in this Python function happens after bytes have been supplied. A real server also needs ingress/body-reading limits, bounded header size, request timeouts, and controlled database admission. Do not claim this function alone prevents an HTTP server from buffering an oversized request.

## 4.6.1.6 Deduplicate the business effect separately

An event identity and a business identity answer different questions. Two distinct events can both describe the same successful payment object. The receipt key `(tenant,payment_object_id)` prevents a second receipt even if the inbox correctly retains both event IDs.

Begin with one retained row: `evt_7` belongs to Acme, contains payment `pi_7` for 100 minor currency units in USD, and has state `pending`. No receipt exists. A worker must load that accepted row rather than accept a fresh tenant or amount from its caller. The following partial fragments belong inside one `BEGIN IMMEDIATE` transaction in `process_one`; the complete function appears below.

```python
row = db.execute('SELECT tenant,canonical,state FROM inbox WHERE provider=? AND event_id=?',
                 ('stripe', event_id)).fetchone()
if row is None:
    raise ValueError('unknown accepted event')
tenant, canonical, state = row
if state == 'done':
    return False
obj = json.loads(canonical)['data']['object']
value = (obj['amount_received'], obj['currency'])
```

`fetchone()` gives one row or `None`. Unpacking names its three columns; for `evt_7` they are `acme`, the accepted snapshot text, and `pending`. The state test falls through, so parsing retrieves `pi_7` and `value` becomes `(100, 'usd')`. A completed row returns `False` because this invocation has no new receipt to create. Returning on every existing inbox row would be wrong: acceptance created that row before processing began.

Now look for the business identity, which intentionally excludes the event ID:

```python
old = db.execute('SELECT amount,currency FROM receipts WHERE tenant=? AND object_id=?',
                 (tenant, obj['id'])).fetchone()
if old is not None and old != value:
    raise ValueError('conflicting business effect; reconcile before retrying')
db.execute('INSERT INTO receipts VALUES (?,?,?,?) ON CONFLICT DO NOTHING',
           (tenant, obj['id'], *value))
```

The question is whether Acme already has a receipt for `pi_7`. Initially `old` is `None`; `*value` expands the tuple into the amount and currency arguments, so the insert stores `('acme', 'pi_7', 100, 'usd')`. On a later event with that same payment, `old` is `(100, 'usd')`; the insert encounters the primary key and does nothing. The preceding comparison matters: blindly ignoring a conflict would also hide a disagreement such as `(999, 'usd')`.

Finally record completion in the same transaction:

```python
if fail:
    raise InjectedFailure('after effect, before done marker')
db.execute("UPDATE inbox SET state='done' WHERE provider=? AND event_id=?",
           ('stripe', event_id))
return old is None
```

`fail` is a test switch, not a production retry policy. Raising before the update leaves the transaction context with an exception, so it rolls back the receipt as well. Without the injected failure, the context commits on exit; returning `True` means this transaction created the receipt. Moving the receipt commit before the done marker would split the recovery boundary and require additional reasoning.

| Operation after accepting `evt_7` | Retained inbox state | Retained receipts |
|---|---|---|
| Inject failure after receipt insertion | `evt_7: pending` | None; insertion rolled back |
| Retry `evt_7` successfully | `evt_7: done` | `acme, pi_7, 100, usd` |
| Process `evt_7` again | `evt_7: done` | Same single receipt |
| Accept and process `evt_same_effect` for `pi_7` | Both events `done` | Same single receipt |
| Accept and process `evt_conflict` for `pi_7`, amount 999 | First two `done`; conflict `pending` | Original receipt unchanged |

In the fourth row, a new event needs its own inbox record but not a new business receipt. In the last row, the comparison raises before completion; the worker transaction rolls back and preserves the conflicting obligation for investigation. These are the states asserted by the runnable checks below.

That pending conflict needs a terminal investigation/quarantine policy before deploying an automatic polling worker. It is not a transient error to retry forever. The fixture invokes named events explicitly, so no unbounded retry loop is implemented.

Only local database effects share this transaction. Email, SMS, and model-provider work need their own retained intents, operation identity, or reconciliation. A duplicate-safe receipt does not prove a notification was sent exactly once. Retain event and business deduplication evidence for the relevant resend/recovery horizon; deleting it too soon can reopen duplicate behavior.

Out-of-order state events require another rule. A late “active” event must not undo a newer cancellation merely because it arrived later. Use the provider's resource-version contract when available, conditional domain transitions, or fetch/reconcile current authoritative state. Event creation time alone is not automatically a total order. Our success-only receipt example avoids pretending to implement a full ordered subscription state machine.

## 4.6.1.7 Run the receiver and processing core

Save this block as `webhook_core.py` and the checks in the next section as `webhook_checks.py`. Install `stripe==17.1.0`, then run `python webhook_checks.py`. Executed with CPython 3.13.11 and SQLite 3.45.1. All secrets and account IDs are synthetic fixtures; no provider API key, live endpoint, or external request is used. The receiver returns HTTP-style status integers but is not an HTTP server.

```python file=webhook_core.py
from contextlib import closing
import json
import sqlite3
import time

import stripe


class InjectedFailure(Exception):
    pass


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
            CREATE TABLE inbox(provider TEXT,event_id TEXT,tenant TEXT,canonical TEXT,
                state TEXT NOT NULL DEFAULT 'pending',PRIMARY KEY(provider,event_id));
            CREATE TABLE receipts(tenant TEXT,object_id TEXT,amount INTEGER,currency TEXT,
                PRIMARY KEY(tenant,object_id));
        ''')


def verify(raw, signature, secrets):
    parts = signature.split(',')
    timestamps = [part[2:] for part in parts if part.startswith('t=')]
    if (len(timestamps) != 1 or not timestamps[0].isascii()
            or not timestamps[0].isdecimal()
            or abs(int(time.time()) - int(timestamps[0])) > 300):
        raise ValueError('invalid delivery timestamp')
    for secret in secrets:
        try:
            stripe.Webhook.construct_event(raw, signature, secret, tolerance=300)
            return json.loads(raw)
        except stripe.SignatureVerificationError:
            continue
    raise ValueError('invalid webhook signature')


def receive(path, raw, signature, secrets, accounts, fail=False):
    if len(raw) > 65_536 or len(signature) > 4096:
        return 413
    try:
        event = verify(raw, signature, secrets)
        if (type(event) is not dict or event.get('object') != 'event'
                or type(event.get('id')) is not str or not event['id']
                or type(event.get('type')) is not str
                or type(event.get('account')) is not str):
            return 400
        tenant = accounts.get(event['account'])
        if tenant is None:
            return 403
        if event['type'] != 'payment_intent.succeeded':
            return 204  # deliberately ignored; no processing obligation accepted
        obj = event['data']['object']
        if (obj.get('object') != 'payment_intent'
                or type(obj.get('id')) is not str or not obj['id']
                or type(obj.get('amount_received')) is not int or obj['amount_received'] < 0
                or type(obj.get('currency')) is not str or len(obj['currency']) != 3):
            return 400
        accepted = {key: event.get(key) for key in
                    ('id', 'account', 'type', 'api_version', 'livemode', 'data')}
        canonical = json.dumps(accepted, sort_keys=True, separators=(',', ':'), allow_nan=False)
    except (ValueError, TypeError, KeyError, UnicodeDecodeError, AttributeError):
        return 400
    try:
        with closing(sqlite3.connect(path, timeout=2)) as db:
            with db:
                db.execute('BEGIN IMMEDIATE')
                prior = db.execute('SELECT tenant,canonical FROM inbox WHERE provider=? AND event_id=?',
                                   ('stripe', event['id'])).fetchone()
                if prior is not None:
                    return 204 if prior == (tenant, canonical) else 409
                db.execute('INSERT INTO inbox(provider,event_id,tenant,canonical) VALUES (?,?,?,?)',
                           ('stripe', event['id'], tenant, canonical))
                if fail:
                    raise InjectedFailure('before inbox commit')
        return 204  # commit and connection cleanup succeeded
    except (sqlite3.Error, InjectedFailure):
        return 503


def process_one(path, event_id, fail=False):
    with closing(sqlite3.connect(path, timeout=2)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT tenant,canonical,state FROM inbox WHERE provider=? AND event_id=?',
                             ('stripe', event_id)).fetchone()
            if row is None:
                raise ValueError('unknown accepted event')
            tenant, canonical, state = row
            if state == 'done':
                return False
            obj = json.loads(canonical)['data']['object']
            value = (obj['amount_received'], obj['currency'])
            old = db.execute('SELECT amount,currency FROM receipts WHERE tenant=? AND object_id=?',
                             (tenant, obj['id'])).fetchone()
            if old is not None and old != value:
                raise ValueError('conflicting business effect; reconcile before retrying')
            db.execute('INSERT INTO receipts VALUES (?,?,?,?) ON CONFLICT DO NOTHING',
                       (tenant, obj['id'], *value))
            if fail:
                raise InjectedFailure('after effect, before done marker')
            db.execute("UPDATE inbox SET state='done' WHERE provider=? AND event_id=?",
                       ('stripe', event_id))
            return old is None
```

The code uses the provider SDK for verification, bounded in-memory input, and a temporary local database. Account mappings and signing-key configuration are trusted inputs. Validate that configuration at application startup; missing secrets are a service-configuration failure, not evidence that every caller is malicious.

## 4.6.1.8 Verify negative cases and commit boundaries

The test sender below computes signatures solely to generate known fixture inputs. The production verifier remains the official SDK; the test signer is not an alternative implementation to deploy. A thread pool supplies simultaneous deliveries through separate database connections. Local failure flags exercise transaction rollback without claiming an actual machine crash.

```python file=webhook_checks.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import hmac
import json
from pathlib import Path
import sqlite3
import tempfile
import time

from webhook_core import setup, receive, process_one, InjectedFailure


OLD, NEW = 'whsec_fixture_old_only', 'whsec_fixture_new_only'
ACCOUNTS = {'acct_acme': 'acme', 'acct_beta': 'beta'}


def signature(raw, secret=NEW, timestamp=None):
    timestamp = int(time.time()) if timestamp is None else timestamp
    # Test sender only; verification uses the official Stripe SDK.
    message = str(timestamp).encode() + b'.' + raw
    digest = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return f't={timestamp},v1={digest}'


def event(identifier='evt_7', object_id='pi_7', amount=100, account='acct_acme'):
    return json.dumps({'object': 'event', 'id': identifier, 'type': 'payment_intent.succeeded',
                      'account': account, 'livemode': False,
                      'data': {'object': {'object': 'payment_intent', 'id': object_id,
                                          'amount_received': amount, 'currency': 'usd'}}}).encode()


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'webhooks.db'
        setup(path)
        raw = event()
        def deliver(body=raw, header=None, **kwargs):
            return receive(path, body, signature(body) if header is None else header,
                           (NEW, OLD), ACCOUNTS, **kwargs)
        assert deliver(header=signature(raw, 'wrong-secret')) == 400
        assert deliver(header='') == 400
        assert deliver(header=signature(raw) + ',t=1') == 400
        assert deliver(b'[]') == 400
        assert deliver(b'{}') == 400
        invalid = json.loads(raw)
        invalid['data']['object'] = []
        assert deliver(json.dumps(invalid).encode()) == 400
        assert deliver(raw + b' ', signature(raw)) == 400  # raw-byte binding
        assert deliver(header=signature(raw, timestamp=int(time.time()) - 600)) == 400
        assert deliver(header=signature(raw, timestamp=int(time.time()) + 600)) == 400
        assert deliver(b'\xff') == 400
        assert deliver(b'x' * 65_537, '') == 413
        assert deliver(event(account='acct_unknown')) == 403
        assert deliver(fail=True) == 503
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM inbox').fetchone()[0] == 0
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert list(pool.map(lambda _: deliver(), range(2))) == [204, 204]
        assert deliver(header=signature(raw, OLD)) == 204  # overlap rotation
        formatted = json.dumps(json.loads(raw), indent=2).encode()
        assert deliver(formatted) == 204  # verified before canonical duplicate comparison
        delivery = json.loads(event(identifier='evt_counter', object_id='pi_counter'))
        delivery['pending_webhooks'] = 2
        assert deliver(json.dumps(delivery).encode()) == 204
        delivery['pending_webhooks'] = 1
        assert deliver(json.dumps(delivery).encode()) == 204
        delivery['data']['object']['amount_received'] = 101
        assert deliver(json.dumps(delivery).encode()) == 409
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT count(*) FROM inbox WHERE event_id='evt_counter'").fetchone()[0] == 1
        assert deliver(event(amount=101)) == 409
        try:
            process_one(path, 'evt_7', fail=True)
        except InjectedFailure:
            pass
        else:
            raise AssertionError('processing failure not injected')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM receipts').fetchone()[0] == 0
            assert db.execute("SELECT state FROM inbox WHERE event_id='evt_7'").fetchone()[0] == 'pending'
        assert process_one(path, 'evt_7') is True
        assert process_one(path, 'evt_7') is False
        assert deliver(event(identifier='evt_same_effect')) == 204
        assert process_one(path, 'evt_same_effect') is False
        assert deliver(event(identifier='evt_conflict', amount=999)) == 204
        try:
            process_one(path, 'evt_conflict')
        except ValueError:
            pass
        else:
            raise AssertionError('conflicting receipt overwritten')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT * FROM receipts').fetchall() == [('acme', 'pi_7', 100, 'usd')]
            assert db.execute("SELECT state FROM inbox WHERE event_id='evt_conflict'").fetchone()[0] == 'pending'
    print('signature/rotation/replay window; concurrent duplicates; commit failures; one business receipt passed')


if __name__ == '__main__':
    main()
```

Executed output: `signature/rotation/replay window; concurrent duplicates; commit failures; one business receipt passed`. The tests reject changed raw bytes, a wrong or missing signature, duplicate timestamp fields, old/future delivery timestamps, signed malformed event shapes, invalid UTF-8, an oversized body, and an unmapped account. They verify overlapping-key rotation, canonical duplicate comparison after verification, a changed delivery counter acknowledged without a new row while changed snapshot data conflicts, one accepted event under competing connections, receipt rollback, repeated processing, and two event IDs producing one receipt. A conflicting business effect remains pending for reconciliation.

The experiment does not verify a real provider's delivery schedule, reverse-proxy configuration, HTTPS transport, disk/power-loss durability, a deployed worker, or external effect idempotency. Provider-specific live/sandbox integration and recovery drills are still required. No Staffmind deployment claim follows from this fixture.

## 4.6.1.9 Try losing the success response

**Exercise:** Acme commits an inbox row, sends 204, and the connection drops before Stripe receives it. Stripe retries with a new signed timestamp. Should the receiver reject it as a replay, create another job, or acknowledge it again?

**Explanation:** Verify the new delivery, find the retained event identity and equivalent payload, and acknowledge it again without a second obligation. A fresh delivery timestamp and an old business event are compatible. The original inbox row still owns processing, including recovery if its worker later fails.

**Implementation variation:** Add a retained email-outbox intent to receipt creation, then inject failure after database commit but before email submission and after submission but before recording progress. Predict which cases produce retryable intent and which produce uncertain or duplicate external sends. Separately deliver cancellation and activation events out of order and define a provider-supported reconciliation rule. A correct explanation must identify the store that makes each piece of progress recoverable.

**Worked solution for the variation:** Give the email intent a unique business key such as `(acme, pi_7, receipt_email)`. Insert it in the same transaction that inserts the receipt and marks the inbox done. A repeated event reuses that intent instead of creating another send. The dispatcher reads pending intents independently of HTTP delivery.

| Failure point | Database after recovery | What the dispatcher can conclude |
|---|---|---|
| Before receipt/outbox transaction commits | No new receipt or intent; inbox still pending | Retry the local transaction |
| After commit, before email submission | Receipt retained, inbox done, email intent pending | Submit the retained intent |
| After provider accepts, before local sent marker | Same local pending intent | Provider outcome is uncertain locally |
| After sent marker commits | Receipt retained, intent marked sent | No new submission needed |

The third row is the hard boundary. Reuse the intent's operation key if the email provider supports a suitable idempotency contract, or reconcile using its documented lookup capability. Without either, retry can send twice; marking sent before submission instead risks sending nothing. A database transaction cannot make an unrelated email service participate in its commit. A timeout alone does not tell us which outcome occurred.

For ordering, suppose the local account is active, cancellation reaches Acme first, and an older activation arrives later. Applying arrival order would wrongly reactivate it. One possible policy treats these notifications as reconciliation triggers: retain a reconciliation obligation, retrieve the provider's current subscription state, and apply that observed state through a serialized per-subscription worker. Under the exercise assumption that retrieval reports cancelled after both changes, both triggers converge to cancelled. If retrieval fails, retain pending work rather than infer active from the old event. This is not proof of permanent freshness: provider changes during retrieval/application require another trigger or periodic reconciliation, and concurrent reconcilers must not overwrite newer observations. Use a documented resource version if the selected resource supplies one; event timestamps alone do not supply that contract.

A webhook is an interrupted handoff waiting to happen. Authenticating the bytes, retaining the obligation, and naming the business effect let retries repair that interruption without becoming new unauthorized or duplicate work.

## Sources

- [Stripe: Receive events in your webhook endpoint](https://docs.stripe.com/webhooks) — raw-body verification, timely acknowledgement, duplicate handling, and endpoint responsibilities.
- [Stripe: How events work](https://docs.stripe.com/events/how-events-work) and [Manage webhook endpoints](https://docs.stripe.com/events/manage-webhook-endpoints) — snapshot/thin formats, retry and recovery behavior, ordering qualifications, and signature troubleshooting, checked on the verification date.
- [Stripe: The Event object](https://docs.stripe.com/api/events/object) — immutable snapshot `data`, event identity/account/version fields, and the delivery-count meaning of `pending_webhooks`; supports the explicit accepted-snapshot comparison policy.
- [Stripe Python 17.1.0 webhook source](https://raw.githubusercontent.com/stripe/stripe-python/v17.1.0/stripe/_webhook.py) — exact executed verifier, signature comparison, timestamp tolerance, and snapshot parsing; the symmetric future-time bound is our additional policy.
- [Twilio: Secure webhooks](https://www.twilio.com/docs/usage/webhooks/webhooks-security) and [TwiML for Programmable Voice](https://www.twilio.com/docs/voice/twiml) — URL/form verification and product-specific synchronous call instructions.
- [LiveKit: Webhooks](https://docs.livekit.io/intro/basics/rooms-participants-tracks/webhooks-events/) — distinct SDK verification and webhook lifecycle contract.

Verified on: 2026-12-13

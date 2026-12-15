<a id="topic-5-4-2"></a>
# 5.4.2 Deduplication and webhook duplicate handling

Guide receives a payment notification that Acme's invoice 7 is paid and issues its local receipt. The provider retries the notification because the acknowledgement was lost. Then a second event ID describes the same paid invoice. A set of seen event IDs stops the first duplicate, but does nothing about the second. We need to distinguish repeated delivery from repeated business meaning.

## 5.4.2.1 Ask what each identity actually names

A **webhook** is a provider-initiated HTTP request notifying an application of an event. A **delivery** is one attempt to send that notification. An **event identity** names the provider's event, while a **business identity** names the application fact or effect we must preserve. Deduplication recognizes repeated identity within a declared namespace; it does not infer all semantic equivalence automatically.

In the scenario, `(account, event)` identifies a provider event. `(account, invoice)` identifies the one invoice whose successful payment should yield one local receipt. Event `evt-1` arriving twice repeats delivery of one event. Events `evt-1` and `evt-2` for the same paid invoice are different event identities that must converge on the same receipt.

```text
acct-A / evt-1 -----+
  repeated evt-1 ---+--> one invoice receipt
acct-A / evt-2 -----+
acct-B / evt-1 --------> independent Beta receipt
```

The account namespace prevents unrelated provider accounts from colliding. A provider's precise identity scope is part of its contract, not a guess from the shape of its strings. The business receipt key also must follow the actual domain: invoice ID can name one invoice, while a subscription ID can cover many legitimate billing periods and would be too coarse.

## 5.4.2.2 Authenticate before trusting the identity

A request carrying `evt-1` is not trustworthy merely because its JSON parses. Verify the provider's signature over the required original bytes, enforce its timestamp and replay rules, and map the verified account to trusted application records. HTTP success for an attacker-selected duplicate would otherwise let them reserve another event's identity or create a false payment.

Use the provider's supported verification library and the deployed API/event version. [4.10.3](QA-4.10.3-replay-a-signed-webhook.md#topic-4-10-3) develops signed delivery tests. This lesson's complete script deliberately begins **after** that adapter: `receive_verified` receives synthetic already-authenticated fields and is not a public HTTP endpoint or a Stripe signature verifier.

Even an authenticated event must satisfy business rules. Our trusted table binds provider account and invoice to a tenant and expected amount. The tenant is obtained from that table, not copied from a caller-controlled `tenant` field. An authenticated provider event about an unknown invoice is not permission to credit an arbitrary Guide account.

## 5.4.2.3 Retain both identities in one transaction

An inbox primary key on `(account, event)` prevents repeated event handling. A receipt primary key on `(account, invoice)` prevents two paid notifications issuing two local receipts. They protect different outcomes, so storing both is intentional.

The partial event comparison from `receive_verified` is:

```python
if prior is not None:
    if prior != meaning:
        raise ValueError('event identity conflict')
    return 'acknowledge'
```

`meaning` is `(invoice, kind, amount)`, the relevant immutable meaning for this narrowly defined event contract. The same identity with different meaning is a conflict. Transport metadata such as delivery time or a newly computed signature is not included; legitimate retries can change such metadata without changing the event.

For a new event, insert the inbox row and then the receipt:

```sql
INSERT INTO receipts VALUES (?,?,?,?)
ON CONFLICT(account,invoice) DO NOTHING;
```

The targeted conflict is deliberate. A generic “ignore every database error” would conceal malformed data or a different constraint failure. The code has already looked up the invoice's trusted amount and tenant, so distinct supported notifications about the same invoice agree on receipt meaning. Production reconciliation needs an explicit policy if authoritative invoice state itself changes.

Both rows commit together. A failure before commit permits the provider to retry without leaving a poisoned seen-event marker. A repeat after commit can be acknowledged without adding a second effect. If work is deferred, durable inbox retention plus reliable pending-work discovery must precede the acknowledgement; acknowledging before an in-memory task starts provides no recovery path.

## 5.4.2.4 Execute delivery and business duplicates separately

Save and run the linked Python 3.13 file. It uses a temporary SQLite database and no credentials, network server, or provider account. Its only supported event kind is the synthetic `invoice.paid` shape; it is not an exhaustive payment integration.

Runnable file: [webhook_duplicates.py](code/5.4.2/webhook_duplicates.py). From `docs/sde`, run `python code/5.4.2/webhook_duplicates.py`. The complete file is reproduced below.

```python file=webhook_duplicates.py
"""Starts AFTER signature verification; synthetic trusted event envelopes."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE expected (
          account TEXT, invoice TEXT, tenant TEXT, amount INTEGER,
          PRIMARY KEY(account,invoice));
        INSERT INTO expected VALUES ('acct-A','inv-7','Acme',500);
        INSERT INTO expected VALUES ('acct-B','inv-7','Beta',800);
        INSERT INTO expected VALUES ('acct-A','inv-8','Acme',500);
        CREATE TABLE inbox (
          account TEXT, event TEXT, invoice TEXT, kind TEXT, amount INTEGER,
          PRIMARY KEY(account,event));
        CREATE TABLE receipts (
          account TEXT, invoice TEXT, tenant TEXT, amount INTEGER,
          PRIMARY KEY(account,invoice));
        ''')


def receive_verified(path, account, event, invoice, kind, amount):
    if any(type(x) is not str or not x for x in (account, event, invoice, kind)):
        raise ValueError('invalid envelope identity')
    if kind != 'invoice.paid' or type(amount) is not int or amount <= 0:
        raise ValueError('unsupported or malformed event')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            expected = db.execute('SELECT tenant,amount FROM expected '
                                  'WHERE account=? AND invoice=?', (account, invoice)).fetchone()
            if expected is None or expected[1] != amount:
                raise ValueError('unknown invoice or mismatched amount')
            meaning = (invoice, kind, amount)
            prior = db.execute('SELECT invoice,kind,amount FROM inbox '
                               'WHERE account=? AND event=?', (account, event)).fetchone()
            if prior is not None:
                if prior != meaning:
                    raise ValueError('event identity conflict')
                return 'acknowledge'
            db.execute('INSERT INTO inbox VALUES (?,?,?,?,?)', (account, event, *meaning))
            db.execute('INSERT INTO receipts VALUES (?,?,?,?) '
                       'ON CONFLICT(account,invoice) DO NOTHING',
                       (account, invoice, expected[0], amount))
        return 'acknowledge'


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'webhooks.db'
        setup(path)
        for event in ['evt-1', 'evt-1', 'evt-2']:
            assert receive_verified(path, 'acct-A', event, 'inv-7', 'invoice.paid', 500) == 'acknowledge'
        assert receive_verified(path, 'acct-B', 'evt-1', 'inv-7', 'invoice.paid', 800) == 'acknowledge'
        for args in [('acct-A', 'bad', 'inv-7', 'invoice.paid', 499),
                     ('acct-X', 'bad', 'inv-7', 'invoice.paid', 500),
                     ('acct-A', 'bad', 'inv-7', 'invoice.paid', True),
                     ('acct-A', 'evt-1', 'inv-8', 'invoice.paid', 500)]:
            try:
                receive_verified(path, *args)
            except ValueError:
                pass
            else:
                raise AssertionError('invalid event accepted')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM inbox').fetchone() == (3,)
            assert db.execute('SELECT tenant,amount FROM receipts ORDER BY tenant').fetchall() == [
                ('Acme', 500), ('Beta', 800)]
    print('same-event replay, distinct-event duplicate, account scope, invalid inputs passed')


if __name__ == '__main__':
    main()
```


The sequence `evt-1, evt-1, evt-2` for acct-A produces two retained event identities and one receipt. Acct-B's `evt-1` is independent and creates Beta's receipt. The final assertions require three inbox rows and exactly the expected Acme/Beta amounts. Wrong amounts, unknown accounts, a boolean masquerading as an integer amount, and reuse of an existing event for another known invoice are refused without changing those results.

This file was executed with CPython 3.13.11 and SQLite 3.45.1. It establishes the local transaction and identity rules. Signature verification, provider retries, network acknowledgement, currency handling, and actual money movement are outside this fixture. An issued local receipt must not be described as proof that this script settled a payment.

## 5.4.2.5 Handle disorder without erasing legitimate changes

Stripe documents that webhook events can be duplicated and arrive out of order, and distinguishes repeated event IDs from some separate event objects describing duplicate business events. That supports designing both identity layers. It does not justify ignoring every future notification with the same object ID.

A refund is a new business transition, not a duplicate paid event to discard. A subscription can legitimately change several times. For evolving state, use a provider-supported revision or authoritative state reconciliation, plus transition rules appropriate to the domain. Event creation timestamps alone may tie or fail to express business order. Avoid inventing a total order by sorting delivery arrival times.

Retention is part of deduplication too. Removing inbox identities before the provider's automatic or manual replay horizon allows old deliveries to re-enter. A receipt constraint can still protect the one-receipt fact, but another effect that lacks a retained business identity may repeat. Retain only necessary data, restrict access to private payloads, and preserve enough diagnostic identity to investigate conflicting events.

## 5.4.2.6 Try choosing the wrong business key

A team uses `(account, subscription)` as the receipt key for recurring invoices. What happens in month two?

The second invoice may be incorrectly suppressed because the subscription already has a receipt. Use an identity for the intended effect, such as the particular invoice, and treat subscription lifecycle updates as separate transitions.

For another exercise, deduplicate using a hash of raw webhook bytes. The same logical event could be represented with different JSON whitespace or envelope metadata, while equal-looking payloads from different accounts could be improperly merged if account scope is omitted. Verify the provider identity and normalize the declared immutable meaning; raw transport equality is not a universal business rule.

A duplicate is always a duplicate of something specific: a delivery, an event, or a business effect. Naming each identity lets the receiver acknowledge repeats without discarding the next legitimate change.

## Sources

- [Stripe: Receive events at a webhook endpoint](https://docs.stripe.com/webhooks) — Signature verification, duplicate-event handling, account/event concerns, and ordering; current documentation, no live provider exercised.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Local transaction contexts and bound SQL parameters.

Verified on: 2026-12-15

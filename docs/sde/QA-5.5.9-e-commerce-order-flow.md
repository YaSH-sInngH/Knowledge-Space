<a id="topic-5-5-9"></a>
# 5.5.9 Tier 2: e-commerce order flow

Acme orders the last printed Guide handbook. Checkout loses its reply, Acme retries, then cancels while the payment provider is still processing. Beta buys the returned stock. A late paid event arrives for Acme. The service cannot fulfill both orders from one unit, and it cannot ignore the money already received. We will design the order as a record of decisions and remaining obligations rather than one boolean called paid.

## 5.5.9.1 Freeze the accepted purchase meaning

A cart is editable intent; an accepted order is a retained commercial snapshot. Record product identity, quantity, unit price, currency, relevant taxes/discounts, and versions of rules needed to explain the quote. Re-reading today's catalog price during a retry can turn one accepted purchase into another meaning.

The create-order request carries a tenant/principal-scoped intent key. Replays return the accepted order, not another stock reservation or payment attempt. Validate prices on the server and authorize the customer; a browser-provided total is not authoritative. The fixture fixes one SKU, USD-cent pricing, and trusted tenant context to focus on the workflow.

Order, inventory reservation, payment attempt, payment event, and shipment each have their own identities. A provider's event ID is not the order ID, and a shipping retry should not create a new paid order. Identity boundaries make recovery auditable.

```text
accept order + reserve stock + outbox
                 |
            request payment -> provider
                 ^                 |
                 +-- verified paid/rejected/unknown evidence
                 |
          fulfill OR retain refund/recovery obligation
```

## 5.5.9.2 Preserve one local transaction before splitting services

For one database, reserve current available stock, insert the order snapshot, and retain payment-request intent in one transaction. If any insertion fails, release follows from rollback rather than a fragile second request. A targeted conditional stock update makes insufficient capacity an explicit outcome.

A payment call cannot join that local SQL transaction merely because the API invokes it next. The outbox from [5.4.3](QA-5.4.3-outbox-pattern-and-enqueue-before-commit-race.md#topic-5-4-3) preserves the obligation; the external request uses stable identity and reconciliation as appropriate to the provider. An accepted order can therefore truthfully be awaiting payment while the provider is unavailable.

If inventory and orders belong to different services, the original atomic reservation is no longer available without a supported distributed protocol. A saga can retain each completed step and its compensating action, but intermediate states become visible. [5.4.8](QA-5.4.8-saga-and-compensation-concept.md#topic-5-4-8) explains why compensation is a business repair rather than erasing history.

## 5.5.9.3 Let cancellation race against retained payment facts

A confirmed cancellation of an awaiting order releases only that order's reservation, exactly once. It does not establish that an in-flight provider operation never captured funds. A late successful payment on a cancelled order creates a refund/reconciliation obligation instead of resurrecting fulfillment automatically.

The important branch in `paid_verified` is:

```python
if state == 'awaiting':
    next_state, action = 'paid', 'fulfill'
elif state == 'cancelled':
    next_state, action = 'refund_pending', 'refund'
```

The next state and outbox action commit with the verified event identity. Sending a refund request is not evidence it completed, so `refund_pending` remains honest until a supported provider outcome is reconciled. Distinct events describing the same business payment must also converge on one protected action under the actual provider object identity.

The fixture assumes one correlated successful payment per order from a trusted synthetic provider namespace. Production adapters must bind provider account, payment object, order, amount, and currency, reject conflicting facts, and define partial payments or multiple captures explicitly. A status label from an unauthenticated webhook is not sufficient.

## 5.5.9.4 Execute the last-unit and late-payment history

The complete Python 3.13 file uses one local SQLite authority and an outbox table. No payment provider, email service, or shipper is contacted.

Runnable file: [order_flow.py](code/5.5.9/order_flow.py). From `docs/sde`, run `python code/5.5.9/order_flow.py`. The complete file is reproduced below.

```python file=order_flow.py
"""One-SKU local order and late-payment recovery fixture."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE stock(sku TEXT PRIMARY KEY,available INTEGER CHECK(available>=0),price INTEGER);
        INSERT INTO stock VALUES ('book',1,500);
        CREATE TABLE orders(tenant TEXT NOT NULL,key TEXT NOT NULL,sku TEXT,quantity INTEGER,unit_price INTEGER,state TEXT,
                            PRIMARY KEY(tenant,key));
        CREATE TABLE events(event TEXT PRIMARY KEY,tenant TEXT NOT NULL,key TEXT NOT NULL,amount INTEGER);
        CREATE TABLE outbox(tenant TEXT NOT NULL,key TEXT NOT NULL,action TEXT,PRIMARY KEY(tenant,key,action));
        ''')


def place(path, tenant, key, sku, quantity):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError('invalid quantity')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT sku,quantity FROM orders WHERE tenant=? AND key=?', (tenant,key)).fetchone()
            if old:
                if old != (sku,quantity):
                    raise ValueError('order identity conflict')
                return 'replay'
            price = db.execute('SELECT price FROM stock WHERE sku=?', (sku,)).fetchone()
            if price is None:
                raise ValueError('unknown SKU')
            if not db.execute('UPDATE stock SET available=available-? WHERE sku=? AND available>=?',
                              (quantity,sku,quantity)).rowcount:
                return 'unavailable'
            db.execute('INSERT INTO orders VALUES (?,?,?,?,?,?)', (tenant,key,sku,quantity,price[0],'awaiting'))
            db.execute('INSERT INTO outbox VALUES (?,?,?)', (tenant,key,'request_payment'))
        return 'accepted'


def cancel(path, tenant, key):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT sku,quantity,state FROM orders WHERE tenant=? AND key=?', (tenant,key)).fetchone()
            if row[2] != 'awaiting':
                return False
            db.execute("UPDATE orders SET state='cancelled' WHERE tenant=? AND key=?", (tenant,key))
            db.execute('UPDATE stock SET available=available+? WHERE sku=?', (row[1],row[0]))
        return True


def paid_verified(path, event, tenant, key, amount):
    if type(amount) is not int or amount <= 0:
        raise ValueError('invalid verified payment amount')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            quantity, price, state = db.execute('SELECT quantity,unit_price,state FROM orders '
                                               'WHERE tenant=? AND key=?', (tenant,key)).fetchone()
            if amount != quantity*price:
                raise ValueError('payment does not match accepted quote')
            prior = db.execute('SELECT tenant,key,amount FROM events WHERE event=?', (event,)).fetchone()
            if prior:
                if prior != (tenant,key,amount):
                    raise ValueError('event identity conflict')
                return
            db.execute('INSERT INTO events VALUES (?,?,?,?)', (event,tenant,key,amount))
            if state == 'awaiting':
                next_state, action = 'paid', 'fulfill'
            elif state == 'cancelled':
                next_state, action = 'refund_pending', 'refund'
            else:
                return
            db.execute('UPDATE orders SET state=? WHERE tenant=? AND key=?', (next_state,tenant,key))
            db.execute('INSERT INTO outbox VALUES (?,?,?) ON CONFLICT DO NOTHING', (tenant,key,action))


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'orders.db'; setup(path)
        assert place(path,'Acme','o1','book',1) == 'accepted'
        assert place(path,'Acme','o1','book',1) == 'replay'
        assert place(path,'Beta','o2','book',1) == 'unavailable'
        assert cancel(path,'Acme','o1')
        assert not cancel(path,'Acme','o1')
        assert place(path,'Beta','o2','book',1) == 'accepted'
        paid_verified(path,'payment-A','Acme','o1',500)
        paid_verified(path,'payment-A','Acme','o1',500)
        paid_verified(path,'payment-B','Beta','o2',500)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT tenant,state FROM orders ORDER BY tenant').fetchall() == [
                ('Acme','refund_pending'),('Beta','paid')]
            assert db.execute('SELECT available FROM stock').fetchone() == (0,)
            assert db.execute("SELECT count(*) FROM outbox WHERE action='refund'").fetchone() == (1,)
            assert db.execute("SELECT count(*) FROM outbox WHERE action='fulfill'").fetchone() == (1,)
    print('quote retention, reservation replay, cancel release, late payment refund, fulfillment passed')


if __name__ == '__main__':
    main()
```


Acme's `o1` consumes the single available unit. Replaying it leaves one reservation. Beta's initial attempt is refused. Cancelling `o1` restores one unit; cancelling again restores nothing. Beta then accepts `o2`. Acme's late payment becomes `refund_pending`, while Beta's payment becomes `paid` with one fulfillment obligation. Duplicate payment-A produces no additional action.

Execution used CPython 3.13.11 and SQLite 3.45.1. Assertions check final stock zero, the two different order outcomes, and exactly one refund and one fulfillment action. The fixed local model omits shipping, taxes, expiry, provider authentication, and actual settlement. Its `paid_verified` boundary begins after a complete adapter has authenticated and correlated the provider evidence.

## 5.5.9.5 Let order scale expose the actual scarce path

Suppose a flash sale creates 5,000 checkout attempts per second for one SKU with 100 units. The critical contention is the SKU's reservation authority, not the number of API workers. Queueing/admission, per-user purchase limits, and explicit sold-out responses can protect that path. Cached product pages can scale separately, but their displayed stock is not a reservation.

A shopping cart with several SKUs needs deterministic lock ordering or another reasoned multi-item reservation strategy. Partial reservation can be a valid product policy, but it must not accidentally charge a full cart while retaining only one line. Use idempotent reservation identities so retries cannot double-hold units.

Keeping a single database until measured needs justify extraction can preserve simple atomicity. A microservice boundary is worthwhile when its operational or ownership benefit compensates for the distributed workflow it introduces. Do not add an event bus merely to obscure an invariant that previously fit one transaction.

## 5.5.9.6 Reconcile every external obligation

Separate acceptance latency, payment completion time, inventory contention, outbox age, fulfillment lag, and pending refund age. A queue with no messages can still hide accepted orders whose dispatch intent was lost. Reconcile order state with provider and warehouse records, not just with a broker's acknowledgement counters.

Provider documentation distinguishes event delivery from business completion and warns about duplicated/out-of-order webhooks. Apply current-state transition rules rather than assigning status from the most recently received callback. Refunds, disputes, returned shipments, and chargebacks add further retained facts; they should not rewrite the original accepted quote.

## 5.5.9.7 Try making money override inventory

Acme's late payment event arrives after Beta receives the final unit. A handler blindly sets every paid order to ready-to-ship. What invariant fails?

Both orders can acquire fulfillment obligations for one unit. Keep payment evidence, but transition cancelled orders to an explicit financial recovery path rather than fabricating inventory.

For another exercise, delete the cancellation row after returning stock. A delayed payment may now have no discoverable order meaning. Retain enough state and identity for the provider replay/reconciliation horizon, even when customer-facing order visibility has changed.

An order flow is reliable when it can preserve an awkward truth: stock may be gone while money still arrives. Retained transitions and explicit follow-up obligations let the system resolve that truth without overselling or pretending the payment did not happen.

## Sources

- [AWS saga orchestration pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/saga-orchestration.html) — Local steps, compensating recovery, idempotency, and lack of saga isolation; no managed workflow executed.
- [AWS transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Retained publication obligations alongside accepted business state.
- [Stripe webhooks](https://docs.stripe.com/webhooks) — Authentication, duplicate delivery, and out-of-order provider evidence; no Stripe operation executed.

Verified on: 2026-12-15

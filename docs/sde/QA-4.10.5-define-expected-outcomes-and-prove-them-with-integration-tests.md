<a id="topic-4-10-5"></a>
# 4.10.5 Define expected outcomes and prove them with integration tests

All four drills pass separately. Then someone changes how the combined service dispatches requests, and the webhook handler stops running. Another change returns the old order receipt while accidentally inserting a new order. Green tests for isolated helpers would not establish that the assembled application still honors Acme's purchase.

We will carry one order through overlapping retries, worker death, payment notification replay, and an unauthorized document edit. This is the same hypothetical Guide scenario developed in [4.10.1](QA-4.10.1-concurrently-retry-an-order-request.md#topic-4-10-1), [4.10.2](QA-4.10.2-crash-a-worker-after-an-external-side-effect.md#topic-4-10-2), [4.10.3](QA-4.10.3-replay-a-signed-webhook.md#topic-4-10-3), and [4.10.4](QA-4.10.4-attempt-cross-tenant-reads-and-writes.md#topic-4-10-4). The testing distinctions and broader failure catalogue belong to [Chapter 14](README.md#chapter-14); no later implementation is required here.

## 4.10.5.1 Write the answer before inspecting the implementation

An integration test exercises components together across meaningful boundaries. Here those boundaries include HTTP parsing and dispatch, SQL transactions on independent connections, the pinned signature verifier, and a separate worker process calling a separate provider database through HTTP. The provider itself remains a fake: a controlled implementation of a limited external contract.

A test needs an oracle, an independently stated rule for deciding whether the observed result is correct. Do not obtain the expected balance from the server's calculation helper: the same arithmetic mistake could then appear on both sides of the assertion. For this scenario the arithmetic is small enough to derive directly. Acme starts with 20, spends seven once, and retains 13. Five credits minus one leaves four.

| Trigger | Caller or recovery result | Durable evidence required |
|---|---|---|
| Eight copies of `k7` | Eight identical 201 receipts for order 1 | One order; Acme 13; stock 4; one unfinished delivery |
| Quantity two under `k7` | 409 conflict | Every observed business row unchanged |
| Empty stock on a fresh fixture | 409 unavailable | No debit, order, delivery, or retained request |
| Worker killed after provider success | Child exits abnormally | One provider effect; local reference absent |
| Replacement worker | Completes using `provider-1` | Same one provider effect; local reference present |
| Six copies of signed `evt_1` | Six 200 acknowledgments | One inbox event and one receipt |
| New `evt_2`, same payment | 200 acknowledgment | Two inbox events but still one receipt |
| Tampered, old, or malformed signed input | 400 invalid webhook | Inbox and receipts unchanged |
| Different payment mapped to an already receipted order | 409 receipt conflict | Original payment relationship retained; new event not processed |
| Out-of-range document selector | 404 for GET and PATCH | All documents unchanged |
| Alice reads or edits Beta's document | 404 under this disclosure policy | No foreign title disclosed; all documents unchanged |
| Alice edits Acme's document | 200 with revised title | Only Acme's selected row changes |

The table is a supporting specification, not a replacement for understanding the drills. Each row comes from a mechanism already traced: transaction boundaries, retained identities, raw-body verification, or scoped authorization. Failures can now be explained in terms of the broken decision rather than dismissed as “the test disagrees.”

## 4.10.5.2 Assemble the same handlers and isolate each experiment

Save all four earlier Python files beside `integration_drill.py` below. Use Python 3.13 with `stripe==17.1.0`; the other dependencies are in the standard library. Run `.venv/bin/python integration_drill.py` in the virtual environment from 4.10.3. These scripts contain assertions, so run them normally rather than with Python's `-O` option, which disables plain `assert` statements.

The combined handler is a small multiple-inheritance composition:

```python
class Application(Tenants, Webhooks):
    pass
```

Python searches the class's method resolution order for a requested method. Here GET and PATCH resolve to `Tenants`, POST resolves to `Webhooks`, and an ordinary order POST delegates onward to the common `Handler`. These are the actual earlier handlers, not rewritten testing substitutes. A production router would usually express the routes directly; the small composition lets this drill detect whether the saved pieces cooperate.

Every test receives fresh databases and servers. `setUp` creates an `ExitStack`, an object that collects context managers and exits them in reverse acquisition order. First it owns the temporary directory, then the application server, then the provider server. Cleanup therefore stops the provider and application before deleting their database files. `addCleanup` registers that cleanup even when a later setup step fails. A failing assertion must not leave a listening server or another test's balance behind.

The tables are created directly by these small fixtures. This tests their actual constraints and transactions, but not a production migration chain. Replacing a production database with SQLite would be an invalid substitute for testing database-specific isolation or SQL; here SQLite is explicitly the database being exercised.

## 4.10.5.3 Observe the state between failure and repair

A focused crash test first accepts the order, then calls `crash_after_effect`. That helper waits for the child's provider-success checkpoint and terminates it. The test does not restart immediately and inspect only the final happy state. It first establishes the intermediate facts:

```python
self.assertEqual(effects(self.remote),
                 [('guide-order:1','{"quantity": 1}','provider-1')])
self.assertEqual(snapshot(self.app)['delivery'],[(1,None)])
```

The first assertion reads the provider's retained effect independently. The second reads the application's unfinished record. Together they establish the exact disagreement recovery must resolve. Only then does `worker` run again, after which the local reference must be `provider-1` and the provider count must remain one.

The stock test exposes another boundary that response-only tests miss. It deliberately sets stock to zero, then submits an otherwise affordable order. The wallet update runs before stock rejection, so a missing rollback would leave balance 13 despite the 409 response. Comparing the full snapshot catches that debit. Counting retained requests additionally ensures that rejected acceptance did not reserve `k7` as a successful purchase.

Finally, `test_one_order_across_all_boundaries` repeats the journey on one application database. Retries create order 1, worker recovery records its provider reference, replay retains one payment receipt, and the attempted cross-tenant edit leaves the documents untouched. A last retry still returns order 1. The final snapshot requires the original balance and stock deltas exactly once; neither downstream recovery nor payment notification may debit again.

```text
retry batch -> order 1 -> provider effect -> worker killed
                               |
                               v
                       same-key recovery
                               |
                               v
signed replay -> one receipt -> foreign edit denied
                               |
                               v
                 verify both databases and reply
```

This diagram follows the test's causal order. It does not imply that a payment webhook normally waits for a processing-worker crash, or that the provider and payment service are one system. We choose this order to exercise all four established boundaries against the same retained purchase.

## 4.10.5.4 Complete executable suite

The nine named tests separate diagnostic checks from the complete journey. Three regression tests make distinct-payment conflicts, malformed signed envelopes, and document ID boundaries observable through HTTP and retained state. `unittest` discovers methods beginning with `test`, gives each a fresh setup, records assertion failures, and returns a failing process status when a test fails. This makes the suite suitable for an automated check without treating printed success text as evidence.

```python file=integration_drill.py
"""Independent outcomes over the same four saved implementations."""
from contextlib import ExitStack, closing
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from order_drill import (connect, concurrent_retry, initialize, request,
                         serve, snapshot)
from crash_drill import (Provider, crash_after_effect, effects,
                         initialize_provider, worker)
from webhook_drill import (Webhooks, counts, encode, event, initialize_webhooks,
                           replay, signature, webhook_state)
from tenant_drill import Tenants, documents, initialize_tenants


class Application(Tenants, Webhooks):
    # GET/PATCH from Tenants; POST from Webhooks, then Handler for orders.
    pass


class Outcomes(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack()
        self.addCleanup(self.resources.close)
        directory = self.resources.enter_context(TemporaryDirectory())
        self.app = Path(directory)/'app.db'
        self.remote = Path(directory)/'provider.db'
        initialize(self.app)
        initialize_webhooks(self.app)
        initialize_tenants(self.app)
        initialize_provider(self.remote)
        self.base = self.resources.enter_context(serve(self.app,Application))
        self.provider = self.resources.enter_context(serve(self.remote,Provider))

    def order(self):
        return request(self.base,'/orders',{'sku':'guide','quantity':1})

    def test_concurrent_order_and_conflict(self):
        self.assertEqual(concurrent_retry(self.base),
                         [(201,{'order':1,'quantity':1})]*8)
        self.assertEqual(snapshot(self.app), {
            'wallet':[('acme',13),('beta',20)], 'stock':[('guide',4)],
            'orders':[(1,'acme',1)], 'delivery':[(1,None)]})
        before = snapshot(self.app)
        self.assertEqual(request(self.base,'/orders',
                                 {'sku':'guide','quantity':2})[0],409)
        self.assertEqual(snapshot(self.app),before)

    def test_failed_stock_rolls_back_debit(self):
        with closing(connect(self.app)) as db:
            db.execute("UPDATE stock SET units=0 WHERE sku='guide'")
        before = snapshot(self.app)
        self.assertEqual(self.order()[0],409)
        self.assertEqual(snapshot(self.app),before)
        with closing(connect(self.app)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM requests').fetchone()[0],0)

    def test_crash_before_local_completion(self):
        self.assertEqual(self.order(),(201,{'order':1,'quantity':1}))
        crash_after_effect(self.app,self.provider)
        self.assertEqual(effects(self.remote),
                         [('guide-order:1','{"quantity": 1}','provider-1')])
        self.assertEqual(snapshot(self.app)['delivery'],[(1,None)])
        worker(self.app,self.provider)
        self.assertEqual(snapshot(self.app)['delivery'],[(1,'provider-1')])
        self.assertEqual(len(effects(self.remote)),1)

    def test_signed_replays_and_rejections(self):
        self.order()
        raw = encode(event())
        self.assertEqual(replay(self.base,raw),[(200,{'accepted':True})]*6)
        self.assertEqual(counts(self.app),(1,1))
        second = encode(event('evt_2'))
        self.assertEqual(request(self.base,'/webhooks',raw=second,token=None,
                         extra={'Stripe-Signature':signature(second)})[0],200)
        for body,header in [(raw+b' ',signature(raw)),
                            (raw,signature(raw,int(time.time())-1000))]:
            self.assertEqual(request(self.base,'/webhooks',raw=body,token=None,
                             extra={'Stripe-Signature':header})[0],400)
        self.assertEqual(counts(self.app),(2,1))

    def test_conflicting_payment_is_not_a_replay(self):
        self.assertEqual(self.order()[0],201)
        raw = encode(event())
        self.assertEqual(request(self.base,'/webhooks',raw=raw,token=None,
                         extra={'Stripe-Signature':signature(raw)})[0],200)
        before = webhook_state(self.app)
        with closing(connect(self.app)) as db:
            db.execute("INSERT INTO expected VALUES ('pi_other',1,700,'usd')")
        changed = event('evt_other')
        changed['data']['object']['id'] = 'pi_other'
        other = encode(changed)
        self.assertEqual(request(self.base,'/webhooks',raw=other,token=None,
                         extra={'Stripe-Signature':signature(other)}),
                         (409,{'error':'receipt_conflict'}))
        self.assertEqual(webhook_state(self.app),before)
        self.assertEqual(before,(
            [('acct_fixture',0,'evt_1','pi_guide1')],
            [('acct_fixture',0,'pi_guide1',1)]))

    def test_malformed_signed_envelopes(self):
        before = webhook_state(self.app)
        for malformed in ([], None, 'event', {'object':'event','data':[]},
                          {'object':'event','data':{'object':[]}}):
            with self.subTest(payload=malformed):
                raw = encode(malformed)
                self.assertEqual(request(self.base,'/webhooks',raw=raw,token=None,
                                 extra={'Stripe-Signature':signature(raw)}),
                                 (400,{'error':'invalid_webhook'}))
        self.assertEqual(webhook_state(self.app),before)

    def test_document_id_boundaries(self):
        before = documents(self.app)
        for identifier in ('0','-1','9223372036854775807',
                           '9223372036854775808','9'*100):
            route = '/tenants/acme/documents/'+identifier
            for method,body in [('GET',None),('PATCH',{'title':'stolen'})]:
                with self.subTest(identifier=identifier,method=method):
                    self.assertEqual(request(self.base,route,body,method=method),
                                     (404,{'error':'missing'}))
        self.assertEqual(documents(self.app),before)

    def test_tenant_denial_and_authorized_control(self):
        before = documents(self.app)
        foreign = '/tenants/beta/documents/7'
        self.assertEqual(request(self.base,foreign,method='GET'),
                         (404,{'error':'missing'}))
        self.assertEqual(request(self.base,foreign,{'title':'stolen'},
                                 method='PATCH')[0],404)
        self.assertEqual(documents(self.app),before)
        self.assertEqual(request(self.base,'/tenants/acme/documents/7',
                                 {'title':'Revised'},method='PATCH'),
                         (200,{'title':'Revised'}))
        self.assertEqual(documents(self.app),[
            ('acme',7,'Revised'),('beta',7,'Beta Guide'),('beta',8,'Beta Plans')])

    def test_one_order_across_all_boundaries(self):
        self.assertEqual(concurrent_retry(self.base),
                         [(201,{'order':1,'quantity':1})]*8)
        crash_after_effect(self.app,self.provider)
        worker(self.app,self.provider)
        raw = encode(event())
        self.assertEqual(replay(self.base,raw),[(200,{'accepted':True})]*6)
        before = documents(self.app)
        self.assertEqual(request(self.base,'/tenants/beta/documents/7',
                                 {'title':'stolen'},method='PATCH')[0],404)
        self.assertEqual(self.order(),(201,{'order':1,'quantity':1}))
        self.assertEqual(snapshot(self.app), {
            'wallet':[('acme',13),('beta',20)], 'stock':[('guide',4)],
            'orders':[(1,'acme',1)], 'delivery':[(1,'provider-1')]})
        self.assertEqual(effects(self.remote),
                         [('guide-order:1','{"quantity": 1}','provider-1')])
        self.assertEqual(counts(self.app),(1,1))
        self.assertEqual(documents(self.app),before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
```

The saved suite was executed with Python 3.13.11, SQLite 3.45.1, and stripe-python 17.1.0. All nine tests passed. The four earlier scripts were also executed individually; their additional scope, validation, fresh-signature, viewer, and revocation cases complement these nine integration cases.

In separate disposable copies, three deliberate behavioral mutations were also run: committing instead of rolling back an unavailable purchase, changing the provider key only on recovery, and removing the subject restriction from document reads. The stock, crash, and tenant tests respectively failed with assertion failures. These checks show that those tests detect those particular faults; they do not establish exhaustive bug detection.

Passing establishes observed behavior for these inputs and coordinated fault boundaries. It is not a mathematical proof over every execution, a throughput benchmark, or validation of a deployed provider. The local harness does not exercise TLS, real credential verification, a broker, PostgreSQL, database failover, hardware failures, provider-side retention expiry, or recovery-time objectives. Promote a guarantee only after testing the component and failure mode that actually provide it. These limits describe the evidence boundary, not unresolved claims that the example silently assumes true.

## 4.10.5.5 Try making a believable bug survive

Before running anything, choose one of these edits in a disposable copy: replace `db.rollback()` with `db.commit()` when stock is unavailable; change the worker's business key only on recovery; or remove the subject condition from the document read query. Name the exact test that should fail and the state it should observe.

The stock test should find a debit without an order. Simply deleting the explicit rollback is a different experiment: the `closing` context still closes the connection on return, and SQLite rolls back its unfinished transaction, so that deletion alone leaves this test green. The commit mutation deliberately makes the rejected debit durable. The crash mutation must leave the first attempt's key intact and change only the recovery attempt; the crash test should then find two provider effects after recovery. The tenant test should receive Beta's title rather than a denial. If the expected test stays green, investigate whether the edited code was loaded, the triggering path ran, or the oracle omitted the relevant consequence. This exercise changes behavior, rather than testing whether the source contains a preferred line of code.

As a further variation, add a membership-revocation case to this suite rather than relying solely on 4.10.4's script. Commit Alice's membership removal, then require both GET and PATCH to fail while the documents remain unchanged. A proposed fix that merely denies all document access should still fail the authorized control case.

A good correctness test makes a failure observable at the boundary where it matters. Responses tell us what the caller learned; retained state tells us what the system became responsible for.

## Sources

- [Python 3.13: unittest](https://docs.python.org/3.13/library/unittest.html) — test fixtures, assertions, setup, cleanup, discovery, and command-line execution used by this suite.
- [Python 3.13: contextlib.ExitStack](https://docs.python.org/3.13/library/contextlib.html#contextlib.ExitStack) — dynamic context management and reverse-order resource cleanup.
- [Python 3.13: multiprocessing](https://docs.python.org/3.13/library/multiprocessing.html) — the actual spawned-process and termination boundary imported from the worker drill.

- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — closing a database rolls back an unfinished explicit transaction, explaining why removing a rollback call differs from committing rejected work.

Verified on: 2026-12-13

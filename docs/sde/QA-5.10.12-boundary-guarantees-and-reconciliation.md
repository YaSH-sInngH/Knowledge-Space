<a id="topic-5-10-12"></a>
# 5.10.12 Define guarantees at each boundary and how reconciliation repairs uncertain outcomes

Guide's worker times out while submitting an export notification. The job row says pending, the queue says delivered, and the provider may already have accepted the send. Marking everything failed hides a possible successful effect; retrying everything can repeat it. We need to preserve uncertainty, name what each record proves, and assign a recovery decision to the authority that can resolve it.

## 5.10.12.1 Translate success into a fact at one boundary

A **guarantee** is a promise about allowed outcomes under stated assumptions. It needs an object, operation, failure model, and evidence boundary. “Reliable event processing” is too broad. “Domain row and outgoing event commit atomically in this database transaction” is specific enough to implement and test.

Follow the export from [5.10.11](QA-5.10.11-commit-publish-consume-ack-crash-boundaries.md#topic-5-10-11). Source commit establishes the domain fact and retained publication intent. Broker acceptance establishes a recoverable delivery under its chosen queue configuration. Consumer commit establishes the local effect and inbox receipt. Provider acceptance establishes only the provider's agreed submission outcome. None implies every later stage has completed.

| Retained evidence | What it can establish | What remains independent |
| --- | --- | --- |
| Domain and outbox commit | Accepted local intent | Broker delivery |
| Publisher acceptance evidence | Broker accepted under its contract | Consumer business completion |
| Consumer inbox and effect commit | Local projection applied once per retained identity | External provider outcome |
| Matching provider receipt | Defined provider operation accepted | Final human receipt or attention |

**Safety** prevents forbidden states, such as incompatible committed allocations or repeated effects beyond the chosen contract. **Liveness** addresses eventual progress under suitable conditions. **Durability** concerns survival of accepted state under the storage/failure assumptions. A safety-preserving refusal can still violate an availability objective; the denominator from [5.7.4](QA-5.7.4-reliability-and-slos.md#topic-5-7-4) must record that cost honestly.

## 5.10.12.2 Preserve an unknown outcome as a first-class state

**Reconciliation** compares retained intent with authoritative observations and repairs the local record or schedules a safe next action. It is not synonymous with retry. Sometimes the right action is to record an already accepted result; sometimes it is to wait for evidence; sometimes the contract permits replay; sometimes the remaining uncertainty requires operator review.

The important distinction is known rejection versus unknown acceptance. A response explicitly proving the provider rejected before accepting work can justify a new attempt under its rules. A timeout proves neither acceptance nor rejection. Likewise, a lookup returning “not found” may reflect lag, a wrong scope, an unsupported query, or expired retention. Absence is safe negative evidence only when the authority's documented contract makes it so.

Our operation retains tenant, stable logical identity, original payload, a safe replay deadline, attempt count, status, and eventual receipt. The same identity must carry the same meaning. A positive provider result for different content becomes `manual-conflict`, not success. The operator must investigate evidence under the correct tenant and destination before any new effect is authorized. Unlike a merely unresolved result, a detected meaning conflict stays stopped in the automatic reconciler until an explicit review resolves it.

```text
unknown -> matching accepted evidence -> complete
    |
    +-> safe replay contract still valid -> bounded retry
    |
    +-> no safe evidence/contract -> manual uncertainty
```

The arrows are policy decisions, not proof that a provider implements lookup or deduplication. The runnable provider is a deterministic fake with explicit behaviors; a real adapter must verify those capabilities for the actual operation.

## 5.10.12.3 Recover the result before dispatching new work

First query the authority using the retained tenant and operation identity. The partial positive path is:

```python
if status == "accepted":
    payload, receipt = evidence
    if payload != operation.payload:
        operation.state = "manual-conflict"
        return operation.state
    operation.receipt, operation.state = receipt, "complete"
```

Suppose the original provider accepted `acme/one` and returned `accepted-1`, but the worker lost that response. Lookup recovers the matching receipt. The reconciler sets local completion without another submission. The external effect count stays one, and attempt count stays one. Repairing a missing local fact is different from repeating the action.

Completion in this model means provider submission accepted. It does not mean the document was read, the recipient mailbox accepted the message, or a downstream business obligation disappeared. A later bounce, refund requirement, or delivery failure has its own facts and recovery workflow.

## 5.10.12.4 Bound replay by the contract, not by optimism

A **retention interval** is how long a receiver keeps enough request/result state to support its idempotency promise. Before attempting replay, the application needs a conservative safe deadline for that retained identity. It must account for the provider's actual definition of the interval and relevant timing uncertainty, not invent a deadline from the current process start time.

The partial guard is:

```python
if (not provider.replay_supported or now >= operation.replay_until
        or operation.attempts >= max_attempts):
    operation.state = "manual-uncertainty"
    return operation.state
```

At exact deadline equality, automatic resubmission stops. A weak “not found” at second 99 can still permit replay only because the separate deduplication contract remains valid through the assumed deadline 100. The same weak negative at second 100 does not justify another effect. This is independent of whether a particular fake provider happens to retain its records longer.

Our fake can hide a retained result from lookup while still recognizing it on submit. Replaying the same identity within the valid contract returns the old receipt and creates no second effect. Without replay support, the reconciler refuses to submit merely on weak absence. A plain provider with an actually definitive no-acceptance result could support a different safe transition; this model intentionally does not pretend its generic negative has that strength.

## 5.10.12.5 Give repeated uncertainty an owner and a budget

The attempt limit includes the original submission; each recovery call can make at most one additional attempt. A provider outage can consume the remaining attempts without creating any effect, then move the operation to manual uncertainty. Production recovery also needs backoff, a deadline, fair per-tenant scheduling, and a cost reservation where uncertain work may still be billed. Avoid retrying simultaneously at the HTTP client, queue consumer, workflow engine, and provider adapter without one coordinated budget.

Manual uncertainty is not a resolved failure. Retain the original identity, payload fingerprint, last authoritative evidence, timestamps with known meaning, retry history, assigned owner, and next review time. If positive evidence later becomes available, a new reconciliation pass may repair completion even after automatic replay stopped. The test explicitly checks that transition.

An operator must not resolve ambiguity by generating a fresh key and resending a potentially accepted charge or notification. An approved new operation is a new business decision, not a technical retry. If compensation is needed, retain it as another operation with its own authority, identity, and uncertain-outcome handling.

## 5.10.12.6 Put the model back into a durable system

This script mutates one in-memory operation object sequentially. A real reconciler persists transitions and uses conditional versions or claims so two recovery workers cannot independently dispatch conflicting actions. Lookup results can age, but a valid receiver deduplication contract protects replay of the same intent within its actual scope. Fresh keys defeat that protection.

The provider's retained identity check and accepted effect must themselves be coupled under its protocol. A provider that stores a receipt first and loses the effect, or performs the effect first and loses the receipt, has merely moved the same gap. Verify the named receiver guarantee rather than assuming any endpoint accepting a key has solved it.

The original request's tenant/source identity also cannot authorize private output indefinitely. Reconciliation can record an accepted external fact while the serving endpoint still refuses access after revocation. Distinguish historical truth from current permission, and keep diagnostic records free of unnecessary private content.

## 5.10.12.7 Execute the evidence decisions

Python 3.13 standard library is sufficient. The saved file tests positive result repair without resubmission, hidden lookup plus safe replay, expired replay refusal, later positive repair, a bounded outage, a response lost after a recovery submission is accepted, no receiver deduplication, and conflicting evidence that remains stopped. It makes no real provider calls and does not validate wall-clock deadline accuracy or durable recovery state.

Runnable file: [uncertain_outcomes.py](code/5.10.12/uncertain_outcomes.py). From `docs/sde`, run `python code/5.10.12/uncertain_outcomes.py`. The complete saved file follows.

```python file=uncertain_outcomes.py
"""Evidence-driven recovery against a deterministic fake provider."""
from dataclasses import dataclass


@dataclass
class Operation:
    tenant: str
    identity: str
    payload: str
    replay_until: int
    attempts: int = 1
    state: str = "unknown"
    receipt: str | None = None


class Provider:
    def __init__(self, replay_supported=True):
        self.records, self.effects = {}, []
        self.available, self.hide_lookup = True, False
        self.replay_supported = replay_supported
        self.drop_response = False

    def submit(self, operation):
        if not self.available:
            raise TimeoutError("transport unavailable")
        key = (operation.tenant, operation.identity)
        if self.replay_supported and key in self.records:
            payload, receipt = self.records[key]
            if payload != operation.payload:
                raise ValueError("intent conflict")
        else:
            receipt = f"accepted-{len(self.effects) + 1}"
            self.effects.append((key, operation.payload))
            self.records[key] = (operation.payload, receipt)
        if self.drop_response:
            raise TimeoutError("accepted but response lost")
        return receipt

    def lookup(self, operation):
        if not self.available:
            return "unavailable", None
        if self.hide_lookup:
            return "not-found", None
        found = self.records.get((operation.tenant, operation.identity))
        return ("accepted", found) if found else ("not-found", None)


def recover(operation, provider, now, max_attempts=3):
    if operation.state in ("complete", "manual-conflict"):
        return operation.state
    status, evidence = provider.lookup(operation)
    if status == "accepted":
        payload, receipt = evidence
        if payload != operation.payload:
            operation.state = "manual-conflict"
            return operation.state
        operation.receipt, operation.state = receipt, "complete"
        return operation.state
    if (not provider.replay_supported or now >= operation.replay_until
            or operation.attempts >= max_attempts):
        operation.state = "manual-uncertainty"
        return operation.state
    operation.attempts += 1
    try:
        receipt = provider.submit(operation)
    except TimeoutError:
        operation.state = "unknown"
    except ValueError:
        operation.state = "manual-conflict"
    else:
        operation.receipt, operation.state = receipt, "complete"
    return operation.state


if __name__ == "__main__":
    accepted, provider = Operation("acme", "one", "ready", 100), Provider()
    provider.submit(accepted)  # Original response is deliberately not saved locally.
    assert recover(accepted, provider, 10) == "complete"
    assert len(provider.effects) == 1 and accepted.attempts == 1
    hidden, lagged = Operation("acme", "two", "ready", 100), Provider()
    lagged.submit(hidden)
    lagged.hide_lookup = True
    assert recover(hidden, lagged, 99) == "complete" and len(lagged.effects) == 1
    expired, late = Operation("acme", "three", "ready", 100), Provider()
    late.submit(expired)
    late.hide_lookup = True
    assert recover(expired, late, 100) == "manual-uncertainty"
    assert len(late.effects) == 1 and expired.attempts == 1
    late.hide_lookup = False
    assert recover(expired, late, 101) == "complete"
    outage, unavailable = Operation("beta", "one", "ready", 100), Provider()
    unavailable.available = False
    assert recover(outage, unavailable, 1) == "unknown"
    assert recover(outage, unavailable, 2) == "unknown"
    assert recover(outage, unavailable, 3) == "manual-uncertainty"
    assert not unavailable.effects
    no_key, plain = Operation("acme", "four", "ready", 100), Provider(False)
    plain.hide_lookup = True
    assert recover(no_key, plain, 1) == "manual-uncertainty" and not plain.effects
    conflict, wrong = Operation("acme", "five", "new", 100), Provider()
    wrong.records[("acme", "five")] = ("old", "accepted-old")
    assert recover(conflict, wrong, 1) == "manual-conflict"
    wrong.hide_lookup = True
    assert recover(conflict, wrong, 2) == "manual-conflict" and not wrong.effects
    lost, response_lost = Operation("acme", "six", "ready", 100), Provider()
    response_lost.hide_lookup, response_lost.drop_response = True, True
    assert recover(lost, response_lost, 1) == "unknown"
    assert len(response_lost.effects) == 1
    response_lost.hide_lookup = False
    assert recover(lost, response_lost, 2) == "complete"
    assert len(response_lost.effects) == 1
    print("positive evidence repairs completion; weak absence permits only contracted replay")
    print("retention equality, bounded outage retries, missing dedup, and conflicts handled")
```

## 5.10.12.8 Try making every absence a rejection

Exercise: change the reconciler to generate a fresh identity whenever lookup says not found. Run the hidden-result case conceptually, and explain why a successful second submission is not proof of a correct repair. Then design a retained record for an unresolved expired request.

Solution: the original effect exists behind the hidden lookup. A fresh identity can create another one, so recovering a response by repeating the effect violates the intended boundary. The unresolved record must preserve the old scoped identity and meaning, distinguish weak absence from definitive rejection, assign an owner and next evidence check, and prevent automatic fresh-key dispatch.

As a final design exercise, describe each arrow in Guide's export flow using a fact, the component that owns it, and a crash test that could falsify it. A complete answer separates local commit, broker acceptance, consumer application, external acceptance, and authorized serving; it never uses one stage's receipt to assert another stage's result.

A reliable workflow does not turn every timeout into failure or every retry into new work. It keeps the original intent and repairs its recorded outcome only when the next authority supplies evidence strong enough for that decision.

## Sources

- [Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — AWS Builders Library; retained caller intent, response recovery, and changed-meaning conflicts.
- [RabbitMQ 4.4 Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms) — Distinct publisher/broker and broker/consumer evidence boundaries.
- [etcd v3.6 API Guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/) — An explicit example of operation completion versus a client’s uncertainty after timeout or network disruption.
- [AWS Transactional Outbox Pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Atomic local intent and the duplicate-aware downstream obligations that remain.

Verified on: 2026-12-17

<a id="topic-5-10-10"></a>
# 5.10.10 Why a distributed lock alone cannot make every side effect safe

Guide sends an export-ready email while holding the designated publisher lock. The provider accepts it, then the worker disappears before saving completion. Another worker obtains the lock, sees the unfinished job, and sends the email again. The workers never overlapped. Even a perfect lock would not have prevented this duplicate.

## 5.10.10.1 Separate exclusion from repeating an operation

A **side effect** changes state beyond a pure computation, such as sending mail, charging an account, or publishing an artifact. Mutual exclusion prevents two participating holders from executing a protected section concurrently under the lock protocol. **Idempotency** ensures repeating the same logical operation does not repeat its intended effect at the specified boundary.

The two properties address different schedules. A stale paused holder can overlap a successor, motivating fencing from [5.10.9](QA-5.10.9-leases-and-fencing-tokens.md#topic-5-10-9). But our email duplicate occurs in two fully separate, valid ownership periods. No fencing comparison between old and new holders can establish that this business email was already accepted unless the destination or another authority retains its identity.

```text
A owns lock -> provider accepts -> A loses local progress
B owns lock -> job looks pending -> provider accepts again
```

The next worker's uncertainty is unavoidable with this incomplete protocol. It sees pending local state in both worlds: the first send was accepted, or the first send never reached the provider. Retrying fixes the second world and duplicates the first. Refusing to retry avoids the duplicate in the first world and loses the email in the second.

## 5.10.10.2 Let the receiver recognize the logical intent

A stable **idempotency key** names the logical operation across retries. It must retain meaning: tenant, operation kind, relevant recipient or destination, and the payload relationship required by the API. A new key per network attempt cannot let the receiver recognize a retry of the same intent.

In the fixture, provider submission has this partial replay path:

```python
if identity is not None and identity in self.receipts:
    old_payload, receipt = self.receipts[identity]
    if payload != old_payload:
        raise ValueError("provider identity conflict")
    return receipt
```

The first accepted email stores its payload and receipt. The later call with the same identity returns that receipt rather than appending another effect. Different content under the same identity raises. This is a property of the modeled provider contract; a real provider's key scope, supported operation types, retention interval, concurrency behavior, and failure responses must be verified before relying on it.

A retained acceptance receipt does not prove the human received or read the message. Email submission, provider delivery, recipient mailbox acceptance, and user attention are different boundaries. Choose the one the service is promising and report failures at the appropriate later stage separately.

## 5.10.10.3 Walk through the crash gap without a false rollback

The local workflow first checks its own retained `done` dictionary. If absent, it calls the provider. Immediately afterward the injected fault raises `SimulatedCrash` before the local completion assignment. The provider's `effects` list and retained receipt remain changed. The exception does not undo external acceptance.

The critical partial sequence is:

```python
receipt = provider.submit(identity if stable_identity else None, payload)
if crash:
    raise SimulatedCrash("accepted externally; local completion not recorded")
self.done[identity] = (payload, receipt)
```

Using `None` asks this fake provider to execute without deduplication. After the injected fault, a second serialized run creates `accepted-2`. With a stable identity, the same schedule recovers `accepted-1` and records local completion without another effect. The first path proves that overlap is not necessary for duplication.

The fault is a controlled exception after the provider call, not an actual process termination. Ordinary context-manager cleanup releases the Python lock. We deliberately grant both attempts perfect serialization so no distributed-lock bug can explain away the duplicate. The next lesson uses real process exits at stored crash boundaries.

## 5.10.10.4 Understand what an application database can and cannot cover

A local transaction can atomically record a domain change and an outbox intent. It cannot automatically include an unrelated provider's side effect. Marking the job done before sending loses work if the process fails before the send. Marking it done afterward leaves the ambiguous acceptance gap. Holding a database transaction or distributed lock across the call does not merge the two authorities into one transaction.

A receiver that participates in a compatible atomic protocol can offer stronger guarantees, but support and cost must be explicit. More commonly, durable intent, stable request identity, receiver deduplication, status lookup, and reconciliation cooperate. If the destination supports none of the necessary mechanisms, choose an honest weaker contract: possible duplicate delivery, at-most-one attempt with possible loss, or a human-owned uncertainty queue.

**At-most-once execution** and **at-least-once delivery** describe different choices about repetition and loss; neither should be casually advertised as end-to-end exactly once. “Exactly once” needs a named effect boundary, failure model, retention assumptions, and recovery procedure. A queue's own duplicate handling does not automatically govern an external email submission.

## 5.10.10.5 Use locks where they still help

A lock can reduce duplicated expensive preparation, bound local contention, or help coordinate one owner while it performs recoverable work. A fence can protect a cooperating publication pointer. Those are valuable properties. Keep the domain identity and conditional effect checks even when the lock normally makes races rare.

For immutable exports, staging the same bytes twice can be acceptable if publication is idempotent and orphan cleanup is owned. For charges or irreversible notifications, the harm and repair process differ. A compensation, such as a refund, is a new operation with its own failure and identity; it does not make a duplicate charge historically disappear.

Tenant and permission checks also survive replay. Returning a retained private artifact to the original request identity still requires current serving authorization. Stable identity solves repeated intent, not permanent access rights.

## 5.10.10.6 Execute two perfectly serialized retries

Python 3.13 standard library is sufficient. The file runs the same injected gap with and without provider deduplication, verifies two effects versus one, recovers a retained receipt, and refuses changed local intent. All provider work is a deterministic in-memory fake; no email or external action occurs.

Runnable file: [locked_side_effect.py](code/5.10.10/locked_side_effect.py). From `docs/sde`, run `python code/5.10.10/locked_side_effect.py`. The complete saved file follows.

```python file=locked_side_effect.py
"""Perfectly serialized attempts still repeat an external effect after lost progress."""
from threading import Lock


class SimulatedCrash(RuntimeError):
    pass


class Provider:
    def __init__(self):
        self.effects, self.receipts = [], {}

    def submit(self, identity, payload):
        if identity is not None and identity in self.receipts:
            old_payload, receipt = self.receipts[identity]
            if payload != old_payload:
                raise ValueError("provider identity conflict")
            return receipt
        receipt = f"accepted-{len(self.effects) + 1}"
        self.effects.append(payload)
        if identity is not None:
            self.receipts[identity] = (payload, receipt)
        return receipt


class Workflow:
    def __init__(self):
        self.lock, self.done = Lock(), {}

    def run(self, identity, payload, provider, stable_identity, crash=False):
        with self.lock:
            if identity in self.done:
                prior_payload, receipt = self.done[identity]
                if prior_payload != payload:
                    raise ValueError("local identity conflict")
                return receipt
            receipt = provider.submit(identity if stable_identity else None, payload)
            if crash:
                raise SimulatedCrash("accepted externally; local completion not recorded")
            self.done[identity] = (payload, receipt)
            return receipt


def first_attempt(workflow, provider, stable):
    try:
        workflow.run("export-email-7", "ready notice", provider, stable, crash=True)
    except SimulatedCrash:
        return
    raise AssertionError("fault point not reached")


if __name__ == "__main__":
    unsafe, ordinary = Workflow(), Provider()
    first_attempt(unsafe, ordinary, False)
    unsafe.run("export-email-7", "ready notice", ordinary, False)
    assert len(ordinary.effects) == 2
    safe, idempotent = Workflow(), Provider()
    first_attempt(safe, idempotent, True)
    assert "export-email-7" not in safe.done
    receipt = safe.run("export-email-7", "ready notice", idempotent, True)
    assert receipt == "accepted-1" and len(idempotent.effects) == 1
    assert safe.run("export-email-7", "ready notice", idempotent, True) == receipt
    try:
        safe.run("export-email-7", "different content", idempotent, True)
    except ValueError:
        pass
    else:
        raise AssertionError("same intent changed meaning")
    print("serialized retry without receiver dedup produced 2 effects")
    print("stable receiver identity produced 1 effect and recovered its retained receipt")
```

## 5.10.10.7 Try changing the key after a timeout

Exercise: the worker times out and generates a fresh provider key for its retry. What evidence lets the provider connect that request to the accepted first send? Then suppose the provider's retention window has elapsed.

Solution: a fresh key supplies no such connection, so the provider can create a second effect. After retention expires, even reusing the old key may no longer provide the original guarantee. Reconcile the retained operation through a supported lookup or route it to an owned uncertain state; never silently assume a retry is safe beyond the verified contract.

The tests do not establish provider support, receipt durability, recipient delivery, or production distributed-lock behavior. They isolate why mutual exclusion alone cannot resolve a lost record of external acceptance.

A lock controls who may try now; retained intent controls what a repeated try means. When acceptance crosses an independent authority, reliable recovery must preserve that distinction instead of treating an unfinished local row as proof that nothing happened.

## Sources

- [Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — AWS Builders Library; caller intent identity, retained result semantics, and handling repeated requests with changed meaning.
- [AWS Transactional Outbox Pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Durable local handoff and consumer duplicate obligations, distinct from an external provider transaction.
- [The Chubby lock service for loosely-coupled distributed systems](https://storage.googleapis.com/gweb-research2023-media/pubtools/4444.pdf) — Burrows, 2006; lock sequencers protect cooperating recipients against obsolete authority, a different property from business-effect deduplication.

Verified on: 2026-12-17

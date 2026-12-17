<a id="topic-5-10-8"></a>
# 5.10.8 Ordering scope and duplicate/out-of-order events

Guide receives document-usage changes in the order sequence 2, sequence 1, sequence 2 again. Applying them blindly can repeat a charge; treating the largest number as the only useful update can discard a missing increment. The right response depends on what the event means and which sequence actually owns its order.

## 5.10.8.1 Ask where the sequence is defined

An **aggregate** is the domain object whose related changes share a consistency boundary, here one tenant-owned document's usage balance. An **event sequence** numbers accepted changes within that aggregate. Acme's manual and Beta's manual can both have sequence 1 without conflict; their identities are `(tenant, document, sequence)`.

An **event identity** names one logical fact across transport retries. It is different from a delivery attempt, a timestamp, and a broker offset. A duplicate delivery of the same fact retains the same identity and meaning. Two genuinely repeated usage changes have different identities even if their amounts are equal.

A broker's ordering guarantee also has scope. Kafka's log ordering is per partition, not one total order across all topic partitions. RabbitMQ documents conditions affecting observed queue order, including requeueing and multiple consumers. Enqueue order is not automatically processing-completion order: a slow worker can finish message 1 after another finishes message 2.

```text
aggregate A: 1 -> 2 -> 3
aggregate B: 1 -> 2
transport:   A2, B1, A1, A2, A3
```

These interleaved deliveries need not be globally sorted to process each aggregate correctly. One total-order stream can simplify reasoning but introduces coordination and throughput constraints. First state which decisions truly require ordering across aggregates.

## 5.10.8.2 Distinguish replacement state from a missing operation

Suppose sequence 2 is a complete validated snapshot with value 8. A projection may be able to accept it and ignore an older sequence-1 snapshot, because sequence 2 already includes the full preceding state. That policy still needs a trusted generation source, snapshot completeness, tenant identity, and correct deletion semantics.

Our events are instead **deltas**, changes applied to a prior value. Sequence 1 adds 3; sequence 2 adds 5. Receiving only sequence 2 cannot establish the intended value 8. Returning 5 and remembering last sequence 2 would cause a later sequence 1 to be discarded as old. Greatest-version-wins is therefore inappropriate for this delta contract.

These integer additions commute: applying both in either order gives the same final sum if each is counted exactly once. If only that final total matters, deduplication and eventual completeness may suffice without strict processing order. Here we additionally require a projection that represents a complete contiguous source prefix, so a displayed sequence never conceals a missing earlier fact. Noncommuting transitions, such as enabling a feature and then using it, can create a stronger need for order.

We choose to retain out-of-order deltas until the next expected position arrives. A **gap** is a missing earlier position in the sequence. The projection starts each new aggregate at value 0 and last applied 0. This baseline is a fixture assumption, not a rule for joining an arbitrary production stream midway through its history.

## 5.10.8.3 Remember receipt and application separately

The projection stores four relationships: the current value, the last applied sequence, pending events by sequence, and retained event identities. The partial next-position rule is:

```python
while self.last.get(key, 0) + 1 in pending:
    next_sequence = self.last.get(key, 0) + 1
    current = pending.pop(next_sequence)
```

`key` is `(tenant, document)`. Dictionary `get` supplies zero before the first event. `pending.pop` removes the event at the exact next position. Applying its delta updates the value and advances last applied. The loop repeats because that advance can release the next buffered event.

Receive Acme sequence 2 first: it becomes pending and the value stays absent, meaning no committed projection state has yet been constructed for this aggregate. Receive Beta's independent sequence 1: Beta becomes 4 immediately. Receive Acme sequence 1: value goes from 0 to 3, last becomes 1, then buffered sequence 2 changes 3 to 8 and last to 2.

Retain the original event under `(tenant, identity)` before reporting a successful local receipt. An identical repeat returns `duplicate` and does not add 5 again. Reusing that identity with delta 99 raises. A new identity claiming an already occupied sequence position also raises rather than silently overwriting the fact at that position.

The fixture performs these steps sequentially. In a real consumer, the inbox receipt, domain effect, and sequence advance belong in one authoritative transaction or equivalent atomic protocol. Recording only the receipt first can lose the effect after a crash; applying first without the receipt can repeat it. [5.4.1](QA-5.4.1-idempotent-consumers-and-idempotency-keys.md#topic-5-4-1) develops that identity boundary.

## 5.10.8.4 Bound the wait without inventing missing facts

An indefinitely missing event can fill memory with later deltas. The model permits two pending later positions per aggregate. When that gap buffer is full, a new far-ahead event returns `gap-buffer-full` without recording its identity as accepted. The producer or transport can retry after repair.

The immediate next event is still accepted even when two later events are waiting, because applying it can drain the buffer. The implementation can briefly hold one extra item during this synchronous step. It is a count bound on waiting out-of-order events, not a byte bound or a complete global-memory limit.

A real service also needs a gap-age threshold, a repair owner, durable pending state when acknowledged, and limits across aggregates and tenants. It can fetch missing history, rebuild from an authoritative snapshot with a defined baseline, or quarantine the aggregate with an observable error. Skipping an event just because it is old enough changes the business meaning and requires an explicit domain rule.

The receipt dictionary grows without retention limits in this teaching version. Expiring identities sooner than transport or administrative replay can return duplicates creates another correctness window. Snapshot compaction and deduplication retention must be designed together, not independently tuned to reduce memory.

## 5.10.8.5 Establish the sequence at its source

Two writers cannot both assign “next sequence 7” from stale counters and expect the consumer to guess which is correct. Allocate positions through the source aggregate's authoritative transaction, conditional version, or log. A broker offset can help locate delivery but is not automatically the aggregate's domain version, especially after repartitioning or re-publishing.

For Guide's document lifecycle, a newer completion event may also come from an obsolete processing attempt. Aggregate order alone does not establish that attempt's current authority. Combine event identity and sequence with source revision and the relevant publication fence. Tenant authorization and deletion eligibility remain independently enforced before exposing private content.

## 5.10.8.6 Execute the mixed delivery

Python 3.13 standard library is sufficient. The complete file checks reversed order, duplicate and conflicting meaning, cross-tenant IDs, bounded buffering, refusal without a retained receipt, and repair that drains the newly complete prefix. Its values are synthetic usage counters, not financial or provider measurements.

Runnable file: [ordered_projection.py](code/5.10.8/ordered_projection.py). From `docs/sde`, run `python code/5.10.8/ordered_projection.py`. The complete saved file follows.

```python file=ordered_projection.py
"""Sequential tenant-scoped delta projection with retained dedup and gap buffering."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    tenant: str
    document: str
    identity: str
    sequence: int
    delta: int


class Projection:
    def __init__(self, pending_limit=2):
        self.values, self.last, self.pending, self.seen = {}, {}, {}, {}
        self.pending_limit = pending_limit

    def receive(self, event):
        if (not all(isinstance(v, str) and v for v in
                    (event.tenant, event.document, event.identity))
                or type(event.sequence) is not int or event.sequence <= 0
                or type(event.delta) is not int):
            raise ValueError("invalid event")
        receipt = (event.tenant, event.identity)
        if receipt in self.seen:
            if self.seen[receipt] != event:
                raise ValueError("event identity conflict")
            return "duplicate"
        key = (event.tenant, event.document)
        last = self.last.get(key, 0)
        pending = self.pending.setdefault(key, {})
        if event.sequence <= last or event.sequence in pending:
            raise ValueError("sequence position already belongs to another event")
        if event.sequence > last + 1 and len(pending) >= self.pending_limit:
            return "gap-buffer-full"
        self.seen[receipt] = event
        pending[event.sequence] = event
        while self.last.get(key, 0) + 1 in pending:
            next_sequence = self.last.get(key, 0) + 1
            current = pending.pop(next_sequence)
            self.values[key] = self.values.get(key, 0) + current.delta
            self.last[key] = next_sequence
        return "applied" if event.sequence <= self.last.get(key, 0) else "buffered"


if __name__ == "__main__":
    projection = Projection()
    second = Event("acme", "manual", "e2", 2, 5)
    assert projection.receive(second) == "buffered"
    assert ("acme", "manual") not in projection.values
    assert projection.receive(Event("beta", "manual", "e2", 1, 4)) == "applied"
    assert projection.receive(Event("acme", "manual", "e1", 1, 3)) == "applied"
    assert projection.values[("acme", "manual")] == 8
    assert projection.receive(second) == "duplicate"
    assert projection.receive(Event("acme", "manual", "e3", 3, -2)) == "applied"
    assert projection.values[("acme", "manual")] == 6
    assert projection.values[("beta", "manual")] == 4
    try:
        projection.receive(Event("acme", "manual", "e2", 2, 99))
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting duplicate accepted")
    gap = Projection()
    assert gap.receive(Event("acme", "x", "g3", 3, 3)) == "buffered"
    assert gap.receive(Event("acme", "x", "g4", 4, 4)) == "buffered"
    assert gap.receive(Event("acme", "x", "g5", 5, 5)) == "gap-buffer-full"
    assert ("acme", "g5") not in gap.seen
    gap.receive(Event("acme", "x", "g1", 1, 1))
    gap.receive(Event("acme", "x", "g2", 2, 2))
    assert gap.values[("acme", "x")] == 10 and gap.last[("acme", "x")] == 4
    print("out-of-order deltas wait; duplicates do not repeat; tenant scopes remain separate")
    print("bounded gap buffer refuses without receipt and missing prefix repair drains it")
```

## 5.10.8.7 Try swapping event semantics

Exercise: change events into complete state snapshots and let sequence 2 carry value 8. When can it safely replace sequence 1? Then explain whether a queue reporting first-in-first-out delivery guarantees that parallel consumers commit these snapshots in that order.

Solution: replacement is valid only if the snapshot is authoritative, complete for the aggregate, and accepted under a current generation/eligibility rule. Parallel workers can still complete in reverse order, so the destination must reject an older snapshot after a newer one is installed. Broker order and sink update conditions cooperate; neither substitutes for the other.

The script has no real broker, persistence, concurrent consumer transactions, or gap-repair client. It verifies the local state transitions the durable implementation must preserve.

Order is meaningful only within a named stream of facts and for a defined operation. Before discarding an old event, determine whether it is an obsolete snapshot, a duplicate fact, or the missing step your current state still needs.

## Sources

- [Apache Kafka 4.1 Design](https://kafka.apache.org/41/design/design/) — Partition-log ordering, consumer position, and delivery boundaries; no Kafka client is executed.
- [RabbitMQ 4.4 Queues: Message Ordering](https://www.rabbitmq.com/docs/queues#message-ordering) — Documented ordering scope and effects of redelivery and consumer behavior.
- [AWS Transactional Outbox Pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Duplicate handling, transaction-to-message handoff, and ordering as explicit consumer obligations.

Verified on: 2026-12-17

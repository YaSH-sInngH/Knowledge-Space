<a id="topic-5-10-7"></a>
# 5.10.7 Physical vs logical clocks

Guide merges logs from a document worker and the index service. The index says it accepted a result five milliseconds before the worker says it sent it. Sorting timestamps makes the effect appear before its cause. No backwards network journey occurred; the machines disagree about physical time. We need to distinguish measuring elapsed duration, describing civil time, and preserving dependency order.

## 5.10.7.1 Give each clock the job it can actually perform

A **physical clock** approximates real-world time. A **wall clock** supplies timestamps suitable for dates and cross-system correlation when their uncertainty is understood. **Clock offset** is a difference from a reference at an instant; **clock drift** is a difference in rate over time. Synchronization reduces uncertainty under assumptions about clocks and communication, but two printed timestamps are not proof of causal order.

Use illustrative reference positions 1,000 and 1,005 milliseconds for a send and its later receive. A's wall clock is 20 milliseconds ahead, so it prints 1,020. B's is 20 behind, so it prints 985. Sorting these labels reverses the actual send-before-receive relationship.

```text
reference: send 1000 ----------> receive 1005
A clock:        1020
B clock:                              985
```

The reference positions belong to the synthetic experiment, not a clock available to a distributed implementation. A production log merger usually lacks that ground truth. Correlation IDs and message relationships provide evidence timestamps alone cannot supply.

A **monotonic clock** does not move backward and is suitable for differences within its stated scope. Python 3.13's `monotonic_ns` returns integer nanoseconds with an unspecified origin. Subtract two readings from an appropriate local clock lifetime to measure an elapsed timeout. Do not compare arbitrary origins across hosts or persist the number as a civil deadline that must survive reboot. A monotonic counter alone also does not prove a distributed lease is still valid.

## 5.10.7.2 Derive order from what can influence what

Define **happens-before** through three relationships: events in one process follow its execution order; a message send precedes its receive; and these relationships compose transitively. Events with neither direction established are **concurrent** in this causal sense. They need not occur at exactly the same physical instant.

A **logical clock** records ordering information rather than seconds. A Lamport clock stores one integer counter. Before a local event, increment it. On receipt of a message carrying counter m, set the receiver to `max(local, m) + 1`. The result ensures a cause's counter is smaller than a dependent event's counter.

The partial receive rule is:

```python
self.scalar = max(self.scalar, scalar) + 1
```

If A sends at 1 and B has already recorded its own independent event at 1, B's receive becomes 2. Taking only `scalar + 1` could move B backward if it had already advanced much farther. Taking `max` without the final increment could assign the same value to send and receive, losing the strict-order property.

The implication is one-way. Happens-before implies increasing Lamport values, but increasing values alone do not prove happens-before. Sorting by `(counter, node_id)` can break ties into a deterministic total order, yet that tie-breaker is a convention, not evidence that one concurrent event caused the other. It also does not create consensus or make every replica see all events immediately.

## 5.10.7.3 Preserve enough information to notice concurrency

A **vector clock** stores one counter per participating process or replica identity. A local event increments that participant's component. A receiver merges corresponding components with `max`, then increments its own. For this fixed two-participant model, A's first event is `(1,0)` and B's unrelated first event is `(0,1)`.

Compare vectors component by component. Left precedes right when every left component is at most the corresponding right component, and at least one is strictly smaller. If neither vector precedes the other and they differ, their recorded histories are concurrent under the model. The script's `before` function encodes that relationship explicitly.

After B receives A's event, B's vector becomes `(1,2)`: it knows A's first event and its own two events. A can independently record another event, becoming `(2,0)`. Both new events have scalar value 2, while their vectors are incomparable. B knows an event A has not seen, and A has progressed beyond the A history B knows.

When A later receives B's `(1,2)`, it merges to `(2,2)` and increments its own component, yielding `(3,2)`. This is the same dependency-carrying idea used by [5.10.2](QA-5.10.2-eventual-causal-and-session-consistency.md#topic-5-10-2), represented compactly for a fixed participant set rather than retaining explicit event identities.

## 5.10.7.4 Explain what the timestamp still cannot decide

A vector can identify concurrent document edits; it cannot choose which edit the product should keep. That requires application meaning: retain siblings, merge compatible content, or ask an editor. A last-write-wins rule based on the largest wall-clock value imposes a winner even when clock error and concurrent intent make “last” ambiguous.

Vector size and membership are costs. An unbounded new identity per writer can make metadata grow; pruning or compressing history requires a rule that preserves the distinctions the application still needs. Restarting a participant with the same identity and reset counter can falsely reuse old history. The fixture assumes two stable identities, nondecreasing counters, and truthful messages; it supplies no Byzantine protection or persistent recovery protocol.

Logical time also does not answer “has thirty seconds elapsed?” A fast local loop can advance a logical counter a million times in a millisecond. Use the appropriate physical or monotonic measurement for durations, logical metadata for dependencies, and an explicitly safe protocol when the two interact in leases or externally visible deadlines.

## 5.10.7.5 Build and run the comparison

The `Clock` class retains a scalar and a vector. `event` advances both before returning an immutable snapshot; `receive` consumes a remote snapshot and advances local knowledge. `zip` pairs corresponding vector components, and its length check prevents silently comparing clocks from different-sized memberships. All inputs are trusted fixture values.

Python 3.13 standard library is sufficient. The run checks reversed physical labels, the send/receive implication, incomparable independent histories, merged values, and the fact that equal scalar labels do not identify the same event. It does not measure actual synchronization error or operating-system clock behavior.

Runnable file: [clock_orders.py](code/5.10.7/clock_orders.py). From `docs/sde`, run `python code/5.10.7/clock_orders.py`. The complete saved file follows.

```python file=clock_orders.py
"""Synthetic physical timestamps, Lamport counters, and two-component vectors."""
class Clock:
    def __init__(self, node, size=2):
        self.node, self.scalar = node, 0
        self.vector = [0] * size

    def event(self):
        self.scalar += 1
        self.vector[self.node] += 1
        return self.scalar, tuple(self.vector)

    def receive(self, scalar, vector):
        if len(vector) != len(self.vector):
            raise ValueError("vector membership mismatch")
        self.scalar = max(self.scalar, scalar) + 1
        self.vector = [max(local, remote) for local, remote in zip(self.vector, vector)]
        self.vector[self.node] += 1
        return self.scalar, tuple(self.vector)


def before(left, right):
    if len(left) != len(right):
        raise ValueError("vector membership mismatch")
    return all(a <= b for a, b in zip(left, right)) and any(
        a < b for a, b in zip(left, right))


if __name__ == "__main__":
    physical_send = 1000 + 20
    physical_receive = 1005 - 20
    assert physical_receive < physical_send
    a, b = Clock(0), Clock(1)
    sent = a.event()
    independent = b.event()
    assert sent == (1, (1, 0)) and independent == (1, (0, 1))
    assert not before(sent[1], independent[1])
    assert not before(independent[1], sent[1])
    received = b.receive(*sent)
    assert received == (2, (1, 2)) and before(sent[1], received[1])
    concurrent = a.event()
    assert concurrent == (2, (2, 0))
    assert not before(concurrent[1], received[1]) and not before(received[1], concurrent[1])
    a.receive(*received)
    assert a.vector == [3, 2] and a.scalar == 3
    print("physical receive appears earlier; logical receive follows send")
    print("equal scalar values and vector incomparability expose distinct questions")
```

## 5.10.7.6 Try replacing a duration with a logical difference

Exercise: a worker receives Lamport value 500 after starting at 10. Can it conclude that a 30-second lease expired? Then give two different events with logical values 1 and 2 that still have no causal relationship.

Solution: the difference counts ordering progress, not seconds, so it cannot measure lease duration. A can perform two local events while B independently performs one; A's value 2 and B's value 1 have no causal link until communication or another dependency connects them. An order-compatible label is weaker evidence than an observed dependency.

For a larger variation, add a third vector component and trace a message A to B to C. C's receipt must carry the transitive A knowledge. The tuple dimensions and process identities must remain consistent throughout the experiment.

Time labels are useful when their meaning matches the question. Measure duration with an appropriate elapsed-time clock, carry dependencies with logical history, and never infer either guarantee merely from a neatly sorted log.

## Sources

- [Time, Clocks, and the Ordering of Events in a Distributed System](https://lamport.azurewebsites.net/pubs/time-clocks.pdf) — Lamport, 1978; happens-before, logical clock rules, and the relationship to physical clocks.
- [Dynamo: Amazon’s Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — Original 2007 paper; vector-based version ancestry and concurrent-version reconciliation.
- [Python 3.13 Time](https://docs.python.org/3.13/library/time.html#time.monotonic_ns) — Monotonic elapsed-time API, unspecified origin, and integer nanosecond representation.

Verified on: 2026-12-17

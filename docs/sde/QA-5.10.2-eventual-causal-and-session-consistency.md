<a id="topic-5-10-2"></a>
# 5.10.2 Eventual, causal, and session consistency

Alice publishes revision 2 of Acme's manual and comments, “Use the corrected limits.” Bob's replica receives the comment before the revision. It displays the instruction beside revision 1. Both updates might eventually arrive everywhere, yet the intermediate view is confusing. Alice also refreshes through another replica and sees her own change disappear. These are two different continuity problems.

## 5.10.2.1 Separate eventual agreement from sensible intermediate views

**Eventual consistency** requires replicas to converge once updates stop and the system's delivery, repair, and conflict-resolution assumptions are satisfied. It does not alone specify a maximum convergence time or which intermediate observations are permitted. Our hypothetical replicas eventually receive the same manual revision and comment, but that promise says little about what Bob sees before repair.

**Causal consistency** preserves dependencies between operations. An operation depends on earlier work when it follows that work in a participating execution, reads its result, or inherits such a dependency transitively. Alice's comment was written after she knew revision 2 existed, so exposing the comment without its prerequisite is the failure we want to prevent. Independent updates do not need one universal order.

```text
revision 2 ----> comment about revision 2

unrelated update       may become visible independently
```

The arrow is a dependency, not an instruction that network packets must arrive in this order. A replica can receive the comment early, retain it privately, and delay visibility until the required revision is present. This distinction between receipt and visibility will also matter for consensus logs and queue processing later in 5.10.

Causal visibility is not an atomic transaction across every related field. Nor does it ensure Bob immediately observes Alice's latest completed operation when he has no dependency context. [5.10.1](QA-5.10.1-linearizability-vs-serializability.md#topic-5-10-1) explains the additional real-time requirement that linearizability imposes.

## 5.10.2.2 Remember what a session is entitled to keep seeing

A **session** is the sequence of related operations for which a client carries continuity information. It may span servers and connections; a connection by itself is not its guarantee. **Read-your-writes** means later reads in the session reflect its earlier completed writes. **Monotonic reads** means a session does not move back to a state that omits updates it already observed.

Alice's refresh violates read-your-writes when revision 2 was her completed write. If she merely read Bob's revision 2 and later saw revision 1, monotonic reads would still be the relevant continuity promise. The same stale response can violate more than one promise, depending on how the session reached it.

Two related write guarantees complete the dependency story. **Monotonic writes** preserve the session's required write order. **Writes-follow-reads** carries observed dependencies into a later write, so a comment based on revision 2 is not applied as though revision 2 had never existed. These promises describe the operation history; they do not require wall-clock timestamps to be accurate.

| Need | Information that must follow the client |
| --- | --- |
| See my completed write | Its accepted dependency/version context |
| Do not lose an observed update | The observed frontier |
| Publish a response to what I read | The read dependencies on the new write |

A **frontier** records how far the session's knowledge has progressed. For a single authoritative log, a position can sometimes represent it. With concurrent writers, one scalar revision may be insufficient; dependency sets or vector-like summaries represent multiple independent histories. A signed or server-retained token needs trusted interpretation rather than allowing clients to invent arbitrary internal state.

## 5.10.2.3 Build a tiny visibility model

Our event has an identity, a set of prerequisite event identities, and a short payload. `frozenset` is an immutable set, suitable for retaining dependencies in a frozen record. Replicas keep all received events separately from the identities currently visible.

The partial readiness decision is:

```python
candidate.dependencies <= self.visible
```

For sets, `<=` means subset, not numeric comparison. It asks whether every prerequisite is already visible. On receiving `reply`, whose dependency set is `{revision-2}`, an empty replica stores it but exposes nothing. Receiving `other`, which has no dependencies, exposes only `other`. Receiving `revision-2` then permits that revision, and a later pass through pending work permits the reply.

The loop matters. Exposing one prerequisite can make another event ready, which may in turn release more dependents. Stopping after one pass would leave a deliverable reply hidden until an unrelated future receive. Duplicates with identical meaning do not change the visible set; reusing one identity with different content raises a conflict.

This model retains every event and scans them repeatedly, trading efficiency for visible reasoning. It does not implement vector-clock compression, garbage collection, deleted-object policy, or merge semantics for competing values. Cyclic or permanently missing dependencies remain pending; a real producer protocol must prevent invalid dependencies and provide repair or a defined terminal failure.

## 5.10.2.4 Refuse a replica that cannot honor the frontier

The partial session read is:

```python
if not self.required <= replica.visible:
    return None
self.required.update(replica.visible)
```

`required` contains completed writes and previously observed events. After Alice's completed revision-2 write, replica B has only `other`, so her read returns `None`, meaning this replica cannot yet satisfy the session. The caller can wait, route to a suitable replica, or fail within its deadline. It must not silently substitute a stale success while claiming the guarantee.

After B catches up, the session observes revision, reply, and other. It now refuses A until A catches up to all three. This is intentionally conservative: the model carries every observed event, even across unrelated data. Production dependency tracking should scope context appropriately while preserving the promised relationship. Sticky routing alone fails if the chosen replica restarts or is replaced without the remembered history.

A subsequent `next_event` copies the frontier into its dependencies. After that event is accepted, `completed_write` extends the frontier again. Generating an event is not itself proof that it committed; the method for remembering completion must run only after the chosen write boundary actually succeeds.

## 5.10.2.5 Connect the mechanism to an actual documented API

MongoDB's current manual documents causal session guarantees under specified read/write concern settings, including majority reads and majority writes for the described combined guarantees. **Read concern** selects read visibility semantics; **write concern** selects the acknowledgements a write requests. A session flag without the required surrounding configuration is not a universal causal-consistency proof.

That is a documented example, not the engine implemented by our set model. The lesson uses no MongoDB client, assumes no undocumented driver behavior, and does not infer snapshot isolation from causal continuity. Database version, driver support, thread use, and context transfer between sessions must be checked for a real deployment.

## 5.10.2.6 Run reversed delivery and changing replicas

Python 3.13 standard library is sufficient. The script first delivers a dependent reply before its cause, lets unrelated work proceed, rejects a stale session read, and then delivers missing events until both replicas converge. Convergence is observed because the test explicitly supplies all required events; no background anti-entropy protocol is being claimed.

Runnable file: [causal_visibility.py](code/5.10.2/causal_visibility.py). From `docs/sde`, run `python code/5.10.2/causal_visibility.py`. The complete saved file follows.

```python file=causal_visibility.py
"""Dependency-closed visibility sets and a conservative session frontier."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    identity: str
    dependencies: frozenset
    payload: str


class Replica:
    def __init__(self):
        self.received, self.visible = {}, set()

    def receive(self, event):
        prior = self.received.get(event.identity)
        if prior is not None and prior != event:
            raise ValueError("event identity conflict")
        self.received[event.identity] = event
        while True:
            ready = {key for key, candidate in self.received.items()
                     if key not in self.visible and candidate.dependencies <= self.visible}
            if not ready:
                break
            self.visible.update(ready)


class Session:
    def __init__(self):
        self.required = set()

    def completed_write(self, event):
        self.required.update(event.dependencies)
        self.required.add(event.identity)

    def read(self, replica):
        if not self.required <= replica.visible:
            return None
        self.required.update(replica.visible)
        return frozenset(replica.visible)

    def next_event(self, identity, payload):
        return Event(identity, frozenset(self.required), payload)


if __name__ == "__main__":
    revision = Event("revision-2", frozenset(), "manual revision 2")
    reply = Event("reply", frozenset({"revision-2"}), "use revision 2")
    independent = Event("other", frozenset(), "unrelated public update")
    a, b = Replica(), Replica()
    b.receive(reply)
    assert not b.visible
    b.receive(independent)
    assert b.visible == {"other"}
    a.receive(revision)
    session = Session()
    session.completed_write(revision)
    assert session.read(b) is None
    b.receive(revision)
    assert b.visible == {"revision-2", "reply", "other"}
    assert session.read(b) == frozenset(b.visible)
    assert session.read(a) is None
    followup = session.next_event("followup", "approved reply")
    assert followup.dependencies == frozenset(b.visible)
    for event in (reply, independent, followup):
        a.receive(event)
    b.receive(followup)
    assert a.visible == b.visible
    before = set(b.visible)
    b.receive(reply)
    assert b.visible == before
    print("dependent reply waits; independent update proceeds; session refuses stale replica")
    print("repaired replicas converge with dependency-closed visibility")
```

## 5.10.2.7 Try dropping the context between services

Exercise: Alice's browser reads revision 2, then calls a comment service without its dependency context. That service writes a comment with an empty dependency set. Can the replica's subset check repair the missing causal information? What happens if the browser loses its session token during failover?

Solution: the replica cannot reconstruct an omitted dependency from an arbitrary text payload. The comment can become visible immediately, producing the original anomaly. Losing the token similarly loses the evidence needed for the session's continuity unless the server retains or reconstructs it. Dependencies must cross the actual service and recovery boundaries where the promise is expected to hold.

These tests verify the chosen visibility rules on synthetic event sets. They do not test a distributed database, establish bounded staleness, or make stale tenant permissions safe.

Eventual agreement answers where replicas can end up; causal and session guarantees constrain the route a reader takes there. Those constraints survive movement between servers only when the relevant history moves with the operation.

## Sources

- [MongoDB: Read Isolation, Consistency, and Recency](https://www.mongodb.com/docs/manual/core/read-isolation-consistency-recency/) — Current manual, shown as MongoDB 9.0 at verification; session guarantees and the documented concern requirements, not an executed MongoDB experiment.
- [Time, Clocks, and the Ordering of Events in a Distributed System](https://lamport.azurewebsites.net/pubs/time-clocks.pdf) — Lamport, 1978; dependency order rather than a universal physical-clock order.
- [Dynamo: Amazon’s Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — Original 2007 paper; eventual repair, version histories, and explicit reconciliation rather than immediate agreement.

Verified on: 2026-12-17

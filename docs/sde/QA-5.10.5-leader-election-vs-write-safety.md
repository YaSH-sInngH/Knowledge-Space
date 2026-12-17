<a id="topic-5-10-5"></a>
# 5.10.5 Distinguish leader election from safety of subsequent writes

Guide elects worker B to replace A as the publisher of its search-index generation. B publishes the new generation; A resumes after a long pause and overwrites the pointer with old work. The election service still reports B correctly. The failure happened at the resource that accepted A's write, outside the service that chose a leader.

## 5.10.5.1 Follow the authority across the next call

[5.10.4](QA-5.10.4-leader-election-and-consensus.md#topic-5-10-4) derived one vote per term and majority election. That decides which participant wins under that protocol. It does not stop old instructions on A's processor or intercept A's already queued storage request.

An **authority epoch** is a generation that distinguishes one leadership period from another. A wins epoch 1. After A becomes unreachable, B wins epoch 2. A's old local belief remains epoch 1 until it learns otherwise. If the index service accepts every write from a shared credential without inspecting epoch, both workers can mutate it.

```text
election authority: A/1 ------> B/2
resource requests:  A/1 paused ------> arrives late
                              B/2 -> current output
```

The late arrival is the problem. A process pause need not be a crash; scheduling, suspension, or a disconnected request path can leave old work alive. Increasing a timeout only changes how often the situation occurs. It does not make an unbounded pause impossible.

## 5.10.5.2 Expose the check-then-act gap

A plausible repair asks the election service, “Am I still current?” immediately before writing. A receives yes in epoch 1 and pauses between that check and the resource call. B wins epoch 2. A later acts on its retained yes. This is a **time-of-check/time-of-use** gap: the fact checked earlier is no longer assured when the effect occurs.

The partial bad path is:

```python
checked_before_pause = authority.current(old, "A")
# Later, after a different leader has been chosen:
if checked_before_pause:
    unsafe_value = "stale"
```

Moving the check closer narrows the interval but does not eliminate it. Checking after the write can detect corruption only after the effect. A mutex inside A's process has no authority over B or over the resource server.

The decision must travel with the request and be enforced by the component that changes the relevant state. If that component cannot condition the effect atomically on valid authority, election by itself cannot give the desired write guarantee.

## 5.10.5.3 Activate the new generation at the protected resource

Our tiny model separates two operations. The authority chooses B/2. Then a trusted control path calls `resource.activate(2, "B")`. Only after activation does this resource reject every epoch-1 write. The partial write condition is:

```python
if (epoch, owner) != (self.epoch, self.owner):
    return False
self.value = value
```

The condition and mutation are one modeled sequential resource operation. The caller does not check separately and then send an unconditional write. Both owner and epoch are compared; a higher-looking number from an untrusted caller must not be treated as proof of authority. In a real service, activation and token provenance need authenticated access and the resource's transaction or synchronization mechanism.

The test intentionally accepts A's write after B is elected but before B is activated at the resource. That result defines the actual boundary: election has changed, resource authority has not. A design promising “no old writes after election completes” needs a protocol that couples these decisions at the required boundary, or it must delay reporting the new leader ready until the necessary resources are fenced.

This is stronger than a resource that only remembers the highest token seen on successful writes. Such a resource starts rejecting token 1 after seeing token 2, not automatically at the moment a separate election allocates token 2. [5.10.9](QA-5.10.9-leases-and-fencing-tokens.md#topic-5-10-9) will distinguish these fencing policies precisely.

## 5.10.5.4 Keep state-machine writes and outside effects separate

Inside a consensus log, term checks, quorum commitment, and log matching cooperate to stop an obsolete leader from committing an incompatible command. That protection belongs to the whole protocol, not to the leader role alone. A stale leader also cannot safely answer arbitrary current reads merely from local state; it needs the read protocol's required authority evidence.

An external index store, blob destination, email provider, or payment API is not automatically a member of that log. An elected worker's credentials may remain usable there after its leadership expires. Each destination needs a suitable conditional update, version guard, idempotency mechanism, or other domain-specific boundary.

For a search generation, a useful pattern writes immutable artifacts under unique names, then conditionally changes one authoritative publication pointer. Old staged blobs may remain for cleanup, but they do not become current through an unconditional pointer overwrite. For an email, there may be no reversible current pointer at all. Do not assume a mechanism suitable for a database row also makes every external effect safe.

## 5.10.5.5 Preserve the authority through recovery

Epochs must not be reused for the same protected authority scope. If restoration resets the counter to 1 while a paused old client still carries 1, the comparison can accept obsolete work as current. Restore monotonic state or establish a new unambiguous incarnation through a trusted recovery protocol.

The scope is also explicit. A token for Acme's index is not authority over Beta's index. A valid leader may still perform two same-epoch writes out of order; epochs order authority generations, not every operation within one generation. Source revision, per-command sequence, and request identity can be needed as separate checks.

These distinctions help a design review ask concrete questions: who issues authority, when the resource learns it, which comparisons it makes with the mutation, and what survives a restart. “We elect one worker” leaves all four unanswered.

## 5.10.5.6 Execute the delayed write

Python 3.13 standard library is sufficient. The authority is an in-memory trusted allocator, not a consensus implementation. The resource is sequential, and the test orders the pause, election, activation, and writes explicitly. It checks the open activation gap, obsolete-epoch rejection after activation, current writes, owner mismatch, and attempted activation rollback.

Runnable file: [leader_write_boundary.py](code/5.10.5/leader_write_boundary.py). From `docs/sde`, run `python code/5.10.5/leader_write_boundary.py`. The complete saved file follows.

```python file=leader_write_boundary.py
"""Election choice and resource activation are deliberately separate boundaries."""
class Authority:
    def __init__(self):
        self.epoch, self.owner = 0, None

    def elect(self, owner):
        self.epoch += 1
        self.owner = owner
        return self.epoch

    def current(self, epoch, owner):
        return (epoch, owner) == (self.epoch, self.owner)


class Resource:
    def __init__(self):
        self.epoch, self.owner, self.value = 0, None, "initial"

    def activate(self, epoch, owner):
        if epoch <= self.epoch:
            raise ValueError("activation must advance authority")
        self.epoch, self.owner = epoch, owner

    def write(self, epoch, owner, value):
        if (epoch, owner) != (self.epoch, self.owner):
            return False
        self.value = value
        return True


if __name__ == "__main__":
    authority, resource = Authority(), Resource()
    old = authority.elect("A")
    resource.activate(old, "A")
    checked_before_pause = authority.current(old, "A")
    new = authority.elect("B")
    assert checked_before_pause and not authority.current(old, "A")
    assert resource.write(old, "A", "before resource activation")
    resource.activate(new, "B")
    assert not resource.write(old, "A", "stale")
    assert resource.write(new, "B", "current")
    unsafe_value = "current"
    if checked_before_pause:
        unsafe_value = "stale"
    assert unsafe_value == "stale" and resource.value == "current"
    assert not resource.write(new, "A", "wrong owner")
    try:
        resource.activate(old, "A")
    except ValueError:
        pass
    else:
        raise AssertionError("old activation accepted")
    print("election alone leaves old resource authority; activation closes that boundary")
    print("check-then-write is stale; resource-conditioned write rejects old epoch")
```

## 5.10.5.7 Try protecting two resources

Exercise: B becomes active at the index pointer but fails before activation at the export pointer. May it report that every old publication path is fenced? Then suppose A's resource write includes epoch 2 copied from an unauthenticated request header.

Solution: only the index boundary has changed; the export resource needs its own activation or a protocol that atomically controls both. An unauthenticated larger epoch is not a capability. Protect token issuance and validation, and bind authority to the resource scope rather than trusting a client's integer.

The model does not test network calls, real election failure, resource crashes, or a multi-resource transaction. It shows exactly why those boundaries need explicit enforcement.

Leadership chooses a coordinator; write safety depends on what the destination will accept. Carry authority to the mutation boundary and name the instant at which that boundary stops trusting the old leader.

## Sources

- [The Chubby lock service for loosely-coupled distributed systems](https://storage.googleapis.com/gweb-research2023-media/pubtools/4444.pdf) — Burrows, 2006; sequencers carried to recipient servers to reject obsolete lock authority.
- [In Search of an Understandable Consensus Algorithm](https://raft.github.io/raft.pdf) — 2014 extended paper; leader terms cooperate with log/commit rules and safe read obligations.
- [etcd v3.6 API Guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/) — Scope of transactional KV guarantees versus other interfaces; they do not extend automatically to external resources.

Verified on: 2026-12-17

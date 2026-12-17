<a id="topic-5-10-3"></a>
# 5.10.3 Replication/quorum trade-offs and network-partition behavior

Guide keeps three copies of its revision pointer. A write waits for two acknowledgements and a read asks two replicas. The team concludes that reads must always be correct because the sets overlap. Then a writer reaches only A, pauses, and two consecutive reads return revision 2 followed by revision 1. The set arithmetic was right; the protocol claim was larger than the arithmetic proved.

## 5.10.3.1 First decide what an acknowledgement certifies

A **replica** is one copy maintained by a protocol. A **quorum** is a qualifying set of participants whose responses let a specified operation proceed. Let N be the number of members for this key, W the required write acknowledgements, and R the required read responses. Initially N is three, with fixed members A, B, and C.

An acknowledgement might mean a value reached volatile memory, durable storage, or a committed replicated-log position. Those are different promises. Our first reasoning step assumes a completed write reached durable state on a W-sized subset of the same fixed membership consulted by reads. The toy script stores integers in memory and therefore tests none of that durability assumption.

At W=2, a write completed on A and B. At R=2, every possible read pair includes A or B. More generally, two subsets of one N-member universe must overlap when `R + W > N`; otherwise their combined sizes would require more disjoint members than exist. The partial executable check enumerates every pair:

```python
assert all(write & read for write in writes for read in reads)
```

Set `&` computes intersection. `all` requires every candidate pair to have at least one common member. With three members and size two, AB intersects AB, AC, and BC; the same holds for the other write sets.

## 5.10.3.2 Keep intersection separate from choosing a valid value

Intersection says a reader meets at least one replica from a completed write set. It does not say that replica returns the correct version, that concurrent writers have a meaningful common order, or that a partial write cannot become visible. It also does not provide transaction isolation across keys.

Consider the simple protocol “read two replicas and return the largest revision number.” All replicas start at 1. A writer stores 2 only at A, then stalls before its second acknowledgement. The write has no success response. A read of A and B returns 2. After that read completes, a second read of B and C returns 1.

```text
copies: A=2, B=1, C=1
read A+B -> 2
                       read B+C -> 1
```

A pending write can be included when explaining a linearizable history, but once the first read returns its value, the write must have taken effect before that read in the explanation. With no later write back to 1, the second completed read cannot then go backward. The implementation has a **new-old inversion**: a read exposes new state that the next nonoverlapping read fails to preserve.

This does not refute quorum-based atomic register protocols. It shows that their version ordering, read propagation or write-back rules, durable acknowledgements, and recovery behavior do substantive work beyond set intersection. The script intentionally omits those mechanisms so the failed inference is easy to inspect. [5.10.1](QA-5.10.1-linearizability-vs-serializability.md#topic-5-10-1) supplies the history-based way to test the claim.

## 5.10.3.3 Split the members and follow each operation

A **network partition** prevents required communication between groups while the machines themselves may remain running. Split A away from B and C. In a fixed majority protocol, B and C can potentially complete a two-member decision; A cannot. This statement assumes the relevant protocol also establishes authority and the necessary state on the majority side. Mere reachability is not proof that a safe leader or correct read path exists.

```text
A       X       B <----> C
minority        majority of original three
```

A can wait or return unavailable rather than invent a current revision. Serving a locally cached old public page may still be a separate permitted product operation. Serving an unverified current private-membership decision is a different promise. CAP's formal availability asks for the specified operation to complete at nonfailed nodes; an HTTP error does not satisfy it merely because bytes came back.

The choices are made per operation. A strict metadata mutation may refuse in the minority while a clearly stale analytical estimate remains useful. Record both the visibility guarantee and the failure behavior instead of labelling the entire product only “consistent” or “available.”

## 5.10.3.4 Change the parameters and expose the cost

Larger W waits for more write participants; larger R waits for more read participants. Their effect on useful latency depends on replica placement, response distributions, and the chosen protocol. In an idealized wait-for-W path, the Wth needed acknowledgement matters; reducing a count does not eliminate every slow dependency or automatically make all reads local.

A five-member majority requires three votes and can make progress with two unavailable members under otherwise suitable conditions. Adding a fourth voting member to a three-member majority cluster still requires three and does not increase the number of failures tolerated for majority progress beyond one. These are set-size statements, not benchmarks. More members can add storage, bandwidth, and write coordination costs.

If writes must exclude competing write quorums by overlap, `2W > N` is another useful intersection condition. For N=4 and W=2, AB and CD are disjoint. That equation is still not a complete election, ordering, or recovery algorithm. A leader-based log protocol imposes additional rules about terms, candidate logs, and commitment.

## 5.10.3.5 Do not silently replace the membership universe

A **sloppy quorum** can acknowledge on substitute nodes when preferred replicas are unavailable. **Hinted handoff** retains information so substitute state can later reach its intended owner. The original 2007 Dynamo paper develops availability-oriented replication and reconciliation using such mechanisms; it is not a claim about every current Amazon product.

If a write acknowledges on substitute D and E while a read consults original A and B, both count two but the sets are disjoint. Saying `2 + 2 > 3` used N=3 from a universe the write no longer obeyed. Membership changes and failover require an explicit protocol that preserves the needed overlap or accepts a weaker observation contract.

Repair also needs meaning. Keeping both concurrently authored revisions may be safer than choosing the greatest physical timestamp. A max-version rule is useful only when the source and semantics of versions justify the ordering. Tenant/source identity, deletions, and permission changes need their own reconciliation rules rather than a generic “last one wins.”

## 5.10.3.6 Execute the arithmetic and its counterexample

Python 3.13 standard library is sufficient. `combinations` enumerates subsets without changing member order; converting each to `frozenset` makes intersections direct. The script checks all fixed 2-of-3 intersections, majority reachability, the partial-write regression, substitute-node disjointness, and disjoint two-member sets among four members.

Runnable file: [quorum_sets.py](code/5.10.3/quorum_sets.py). From `docs/sde`, run `python code/5.10.3/quorum_sets.py`. The complete saved file follows.

```python file=quorum_sets.py
"""Fixed-membership set intersection and a non-atomic max-version counterexample."""
from itertools import combinations


def quorums(members, count):
    members = tuple(members)
    if len(set(members)) != len(members) or not 1 <= count <= len(members):
        raise ValueError("unique members and valid quorum size required")
    return tuple(frozenset(group) for group in combinations(members, count))


def can_finish(reachable, members, required):
    return len(set(reachable) & set(members)) >= required


def read_max(replicas, selected):
    return max(replicas[node] for node in selected)


if __name__ == "__main__":
    members = ("A", "B", "C")
    writes, reads = quorums(members, 2), quorums(members, 2)
    assert all(write & read for write in writes for read in reads)
    assert not can_finish({"A"}, members, 2)
    assert can_finish({"B", "C"}, members, 2)
    replicas = {"A": 1, "B": 1, "C": 1}
    replicas["A"] = 2  # Writer stalls before a second acknowledgement.
    assert read_max(replicas, ("A", "B")) == 2
    assert read_max(replicas, ("B", "C")) == 1
    assert len({"D", "E"}) + len({"A", "B"}) > len(members)
    assert not ({"D", "E"} & {"A", "B"})
    four = quorums(("A", "B", "C", "D"), 2)
    assert any(not (left & right) for left in four for right in four)
    print("all fixed 2-of-3 read/write quorums intersect; minority cannot finish")
    print("max-version reads regress after partial write; substitute sets need not intersect")
```

## 5.10.3.7 Try moving the replicas across regions

Exercise: put A in region one and B,C in region two. Which side can satisfy W=2 after the inter-region link fails? If both regions must accept metadata updates independently, what unresolved decision does that create?

Solution: only region two has a qualifying majority of the original set. Allowing region one to accept independent successful writes changes the consistency contract and creates reconciliation work after reconnection. It is not accomplished safely by reducing a timeout or pretending A is a majority.

The tests exercise finite sets and a deliberately incomplete read protocol. They do not simulate network transport, prove crash recovery, or establish a production quorum service's consistency.

A quorum is evidence gathered from a particular membership under a particular protocol. Intersection tells us where evidence must meet; the protocol must still make that meeting mean a safe decision.

## Sources

- [Dynamo: Amazon’s Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — Original 2007 design; N/R/W parameters, sloppy quorums, hinted handoff, and version reconciliation.
- [Perspectives on the CAP Theorem](https://groups.csail.mit.edu/tds/papers/Gilbert/Brewer2.pdf) — Gilbert and Lynch, authors’ follow-up account of consistency, availability, and partition trade-offs.
- [In Search of an Understandable Consensus Algorithm](https://raft.github.io/raft.pdf) — Ongaro and Ousterhout, 2014 extended paper; fixed majorities and additional log/election constraints beyond quorum arithmetic.

Verified on: 2026-12-17

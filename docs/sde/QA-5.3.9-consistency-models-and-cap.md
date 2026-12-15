<a id="topic-5-3-9"></a>
# 5.3.9 Consistency models and CAP

Acme removes Alice from the tenant while Guide's two regions cannot communicate. The removal succeeds in region A. Alice then asks region B for a private document. B still has yesterday's membership state. Should B answer from that state, wait, or refuse? Naming the database's consistency model helps only if we can explain which of those observations it permits.

## 5.3.9.1 Describe a history before attaching a label

A **history** records operations, their invocation and completion, and their results. Consider one membership key whose value starts as `allowed`. The revocation write completes in A, then a read begins in B and returns `allowed`. We care about the order of completion and invocation, not whether two machine clocks print the same timestamp.

**Linearizability** requires operations on the specified object to behave as though each took effect at one instant between its call and return, in an order consistent with real-time precedence. If revocation completed before the read began, that read cannot return the earlier value unless an intervening operation restored membership. The object scope matters: a linearizable single key does not automatically give an atomic transaction across unrelated keys.

```text
A: write denied ---- completed
B:                             read -> allowed
                    real-time precedence
```

For this simple register, that result violates linearizability. A read overlapping the write could be ordered before it and return `allowed`. “Latest” is therefore not a vague clock comparison; it is constrained by the operations' actual overlap and the object's semantics.

**Sequential consistency** also requires a single order preserving each client's program order, but does not impose the same real-time order between different clients. It can permit histories that linearizability rejects. **Causal consistency** preserves dependencies: if one operation learns from another, observers must not see the dependent effect without the prerequisite cause under the model's rules. Independent concurrent operations need not share one total order.

**Eventual consistency** promises convergence when updates cease and the required communication and repair assumptions hold. It does not by itself promise an immediate read sees a completed write, specify a convergence deadline, or decide which conflicting update should win. For Guide, that may suit a public usage estimate while failing the immediate-revocation requirement.

## 5.3.9.2 Session promises solve a narrower problem

The editor's stale refresh in [5.3.6](QA-5.3.6-replication.md#topic-5-3-6) motivates **read-your-writes**: a client's later reads reflect its own completed writes. **Monotonic reads** prevent a client that has observed a version from later moving backward to an earlier one. These session guarantees improve continuity, but neither automatically makes Bob observe Alice's write immediately.

A browser pinned to a primary can satisfy some session requirements while a worker reads a stale replica. State which clients, objects, and failover transitions a promise covers. Database transaction isolation is another dimension: serializability concerns whether transactions can be explained by a serial execution. Strict serializability additionally respects real-time order. Reusing the word “consistent” across all these promises conceals differences rather than resolving them.

## 5.3.9.3 Derive the partition dilemma

A **network partition** prevents groups of nodes from exchanging required messages even though nodes may still run. In the CAP discussion, C means the relevant strong consistency property, usually linearizability of a read/write object. A means every request to a nonfailed node eventually receives the required operation response. P represents admitting executions with lost communication between groups.

Return to B after A's completed revocation. From B's local observations, two worlds are indistinguishable: A revoked Alice, or A did nothing. If B must finish a membership read while no messages can cross, it must choose an answer using the same local evidence in both worlds. Returning `allowed` is wrong in the revocation world. Returning `denied` as though a stored revocation existed is wrong in the unchanged register world. Waiting or returning an unavailable error avoids asserting an unjustified register value but gives up the theorem's availability requirement.

That is why “pick any two” is a misleading design recipe. A real network can partition; the operational question is which operations may complete with weaker information and which must refuse or wait. The theorem does not promise low latency whenever the network is healthy, nor does its formal availability mean a monthly uptime percentage or a useful deadline.

For Guide's access decision, failure to obtain authoritative membership can safely deny service without claiming that membership was actually revoked. This preserves the security policy at the cost of access during the partition. A UI may present “temporarily unable to verify access,” rather than inventing a permanent membership change. Errors do not satisfy the formal always-completing register operation merely because an HTTP response was sent.

## 5.3.9.4 Reconciliation needs domain meaning

Suppose two disconnected regions accept edits to the same document. On reconnection, choosing the largest wall-clock timestamp can discard a valid edit if clocks differ. Keeping both revisions exposes a conflict for application resolution. An automatic merge needs semantics appropriate to the data; concatenating two authorization decisions is not a meaningful security rule.

The original Dynamo paper is a documented example of choosing high availability for selected Amazon workloads while using versions and application-assisted conflict resolution. It describes that system in 2007, not every current AWS service or a universal recommendation. The relevant lesson is that accepting divergence creates work the application must understand later.

Quorum arithmetic also needs care. If a replica set has N members, a write waits for W acknowledgements, and a read consults R members, `R + W > N` gives set intersection under a fixed shared membership. It is not, alone, a proof of linearizability. Version selection, concurrent writes, recovery, membership changes, and whether all acknowledgements refer to the same replica set still matter.

## 5.3.9.5 Try classifying the observation

Alice writes revision 2 and reads it. Her next request reaches another replica and returns revision 1, with no intervening edit. Which session promise is broken?

Monotonic reads is broken because her observed version moved backward. Read-your-writes is broken too if revision 2 was her completed write and the session contract covers both requests. This does not require proving a global ordering across every user's operations.

For a second exercise, allow a disconnected region to serve cached public help pages but refuse private-document permission checks. Has Guide chosen one universal CAP label? No. It has made different operation-level choices based on the harm caused by stale information. Those choices are more useful to implement and defend than a single label for the entire application.

This conceptual lesson verifies definitions and the indistinguishability reasoning against the sources. It makes no claim of a deployed system passing a distributed history checker.

Consistency is a promise about what a caller may observe, including when communication fails. A defensible design names the observation it forbids and the operation it is willing to delay to keep that promise.

## Sources

- [Gilbert and Lynch, Perspectives on the CAP Theorem](https://groups.csail.mit.edu/tds/papers/Gilbert/Brewer2.pdf) — Authors’ explanation of CAP, safety, liveness, and practical partition tradeoffs; follow-up to their original proof.
- [Jepsen: Linearizability](https://jepsen.io/consistency/models/linearizable) — Precise real-time ordering and object-scope interpretation, with original research references.
- [Dynamo: Amazon’s Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — Original 2007 system design, versioning, availability choices, and application reconciliation.

Verified on: 2026-12-15

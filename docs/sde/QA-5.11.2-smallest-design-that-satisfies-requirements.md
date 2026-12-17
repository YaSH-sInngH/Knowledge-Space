<a id="topic-5-11-2"></a>
# 5.11.2 start with the smallest design that satisfies requirements

Guide's proposed first release has an API gateway, six independently deployed services, two brokers, a distributed cache, and a search cluster. Asked which requirement each component satisfies, the team answers that the architecture must be ready to scale. Meanwhile, the same design still exceeds its model-provider concurrency limit. We need to reduce the drawing without reducing the promises it must keep.

## 5.11.2.1 Define small in terms of obligations, not box count

A **design constraint** is a condition a candidate must respect: a tenant boundary, a deadline, a maximum supported load, or an available operating budget. A **candidate architecture** is a proposed arrangement of ownership, data, and execution paths that might meet those conditions. It is not validated merely because the boxes are familiar.

For Guide, retain the requirements from [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1): accepted uploads retain a revision and recoverable job; at least 95% become searchable within five minutes; question success is at least 99.9%; and at least 95% of eligible questions receive a successful terminal response within eight seconds, measured over the stated 30-day period. Tenant permission and source eligibility are checked at their disclosure boundaries.

The smallest design is the least complicated candidate that actually satisfies those requirements with adequate evidence and operating margin. Fewer lines of code are not automatically fewer failure modes. A short handler that loses accepted work when its process exits is not a sufficient architecture.

Measure complexity through independently failing dependencies, cross-authority consistency protocols, deployment coordination, operational ownership, and recovery procedures. These costs do not disappear inside a single executable, but spreading one business invariant across several services usually adds a coordination obligation. [5.11.1](QA-5.11.1-business-invariants-and-consistency-boundaries.md#topic-5-11-1) showed why that boundary must come from the rule being protected.

## 5.11.2.2 Remove the first shortcut that breaks acceptance

The most understandable candidate does everything in one upload request: store the revision, extract text, build retrieval state, and return. A slow extraction keeps the caller waiting. If the connection fails after storage but before the response, retry semantics become uncertain. If the process dies while accepted work exists only in memory, the promised recoverable job is lost.

Separate the user-visible acceptance from subsequent work. A transaction retains the immutable accepted revision, scoped request receipt, and processing obligation together. A worker later claims that obligation, produces derived data, and conditionally publishes readiness for the still-eligible revision. This changes execution timing without requiring a new service boundary for every stage.

A **modular monolith** is one application organized into explicit internal responsibilities rather than independent network services. Guide can keep intake, processing policy, source eligibility, and question orchestration in one codebase. Its API and worker may run as separate processes with different resource limits while sharing application contracts and deployment ownership. A process boundary is not automatically a separately owned service.

```text
users -> API process -> transactional metadata/content
             |                      |
             |                retained job table
             |                      |
             +-> question path   worker process
                       |             |
                 model provider   derived retrieval state
```

This is a candidate, not a claim that one server supplies production availability. Identity verification, secure ingress, backups, monitoring, and a tested deployment topology still belong in the operating design. “One codebase” does not mean “one unprotected machine.”

## 5.11.2.3 Let the transaction carry the first work queue

A **durable job table** retains pending work in the database. Workers claim rows through a defined transactional protocol, handle retries with stable job identity, and publish current results under a revision/attempt guard. The initial architecture can use that table instead of a separate broker if its latency, query load, fan-out, and recovery behavior meet the workload.

This is not an in-memory background task attached to the HTTP response. Retained intent survives API process loss. Claim expiry does not stop a paused old worker; publication still needs the current authority condition. [5.5.5](QA-5.5.5-job-scheduler-and-task-queue.md#topic-5-5-5) develops that claim boundary, and [5.10.9](QA-5.10.9-leases-and-fencing-tokens.md#topic-5-10-9) explains what an expiry cannot guarantee.

For this first teaching candidate, accepted plain-text bytes can reside in the same transactional store as their manifest. This avoids an external-storage acceptance protocol initially. It is a choice to test, not a recommendation to put arbitrary future media inside the metadata database. Guide's earlier assumptions imply about 365 decimal gigabytes of originals per year before retention, plus indexes, backups, and replicas. Backup/restore time, storage price, write volume, and the maximum 20-megabyte upload are real acceptance gates for that choice.

If those gates fail, immutable object storage with staged upload and a transactional accepted manifest may be justified. The extra component then has a named reason and a recoverable handoff protocol. Smaller architecture is not a reason to ignore data volume.

## 5.11.2.4 Reject a simple design that fails known capacity arithmetic

Question traffic is 80,000 per day, about 0.93 per second on average, with an illustrative tenfold sustained peak of about 9.26 per second. If each uncached question occupies a model slot for four seconds on average, the peak needs about 37.04 active calls on average. The hypothetical provider limit is 32.

No arrangement of API replicas changes that account-level limit. A queue absorbs a finite burst but cannot keep growing under permanently excess input while preserving an eight-second deadline. Rate limiting protects the system, yet rejecting eligible work still consumes the question-success budget. A deliberately lower product requirement must be negotiated; it cannot be introduced by quietly excluding refusals from measurement.

This means the current candidate cannot be approved against the original workload using those assumptions. Options include a verified quota increase, a tested shorter model path, safe reusable answers, or an explicitly changed workload promise. An illustrative limit of 48 would clear this mean-occupancy objection, but it would not establish the latency distribution, failure behavior, or provider availability.

Keep an unresolved capacity item visible until measurements close it. Calling the candidate “minimal and production ready” before that would substitute aesthetic simplicity for sufficiency. The point is to select the smallest viable system, not the smallest drawing regardless of known contradictions.

## 5.11.2.5 Avoid speculative boundaries while preserving useful ones

A **module boundary** separates code responsibilities and interfaces. A **service boundary** adds independent deployment and a network/API contract, usually with separate data authority and operating ownership. Modules can prepare for later extraction without paying every distributed-system cost on the first day.

Keep model-provider access behind one adapter so retries, deadlines, and usage evidence have a clear owner. Keep source authorization at the retrieval/disclosure boundary rather than scattered among presentation methods. These are concrete boundaries even if the calls remain in one process. A network service that all callers bypass through shared SQL is not a meaningful ownership boundary merely because it has a URL.

Martin Fowler's Monolith First essay argues for learning boundaries before extracting services, based on reported experience rather than a controlled universal result. His trade-off discussion also identifies situations where independent deployment or isolation can justify services. A legally required isolation boundary, an established organizational owner, or an existing platform constraint can make a separate service necessary from the start. Simplicity is evaluated under those actual conditions.

## 5.11.2.6 Test sufficiency with a short set of falsifiable gates

For Guide, a useful acceptance exercise attempts an upload while the API process exits after commit, duplicates a processing delivery, revokes access before a cached response, and offers the stated peak question load. Another exercise restores accepted state and processing obligations into an isolated environment. The result must be interpreted at the promised user boundary, not only as “the worker process stayed up.”

These are proposed system-level checks, not experiments executed by this conceptual lesson. The saved examples in earlier lessons test individual mechanisms; none alone demonstrates this entire architecture's 30-day objectives. [5.7.4](QA-5.7.4-reliability-and-slos.md#topic-5-7-4) explains the separate measurement and recovery evidence required.

A compact decision record can say: choose one modular application with durable database jobs for the initial workload; retain tenant/current-source enforcement at serving; defer a response cache and broker until evidence warrants them; leave provider capacity approval open until the offered-load test passes. It should also name the owner and observation that would trigger reconsideration. This is more useful than a claim that the chosen style scales indefinitely.

## 5.11.2.7 Try removing one component at a time

Exercise: remove the durable job table and use a list in API memory. Which requirement fails under a process crash? Then retain the table but remove a separate message broker. Which evidence decides whether that second removal is acceptable?

Solution: the list can lose accepted processing work and violates the recoverability promise. Removing the broker may be acceptable if the table's claim, wake-up latency, throughput, fan-out, and recovery protocol still satisfy the workload; measure those properties. Broker absence is neither a correctness defect by definition nor a reason to skip operational evidence.

For a changed requirement, suppose an external compliance rule requires one tenant's data to reside in an independently administered store. Explain why the “fewest databases” candidate may no longer be feasible. The constraint changes the candidate set; optimizing simplicity happens inside that set, not by arguing the requirement away.

This is a conceptual architecture exercise and has no artificial runnable example. Its evidence consists of explicit assumptions, arithmetic linked to earlier capacity work, documented design trade-offs, and proposed validation gates.

The smallest sufficient design preserves every required promise while minimizing the obligations needed to keep it. Keep the system easy to change, and let a failed requirement—not architectural fashion—justify the next boundary.

## Sources

- [Monolith First](https://martinfowler.com/bliki/MonolithFirst.html) — Martin Fowler, 2015; experience-based argument for learning service boundaries before extraction, with caveats.
- [Microservice Trade-Offs](https://martinfowler.com/articles/microservice-trade-offs.html) — Martin Fowler, 2015; benefits and coordination/operating costs of service separation.
- [Google SRE: Simplicity](https://sre.google/sre-book/simplicity/) — Google SRE book, 2016; operational value of reducing unnecessary system complexity.
- [AWS Transactional Outbox Pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Retained transactional handoff rather than a fragile post-response or in-memory obligation.

Verified on: 2026-12-17

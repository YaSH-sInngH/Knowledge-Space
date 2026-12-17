<a id="topic-5-11-3"></a>
# 5.11.3 justify every queue/cache/service split with a requirement or measurement

Guide's onboarding burst contains 400 revisions. The team proposes a broker because uploads are slow, a cache because queries repeat, and another service because ingestion uses CPU. Each proposal might help, but each can also add a new failure path while leaving the original bottleneck unchanged. We need to connect the observation, mechanism, and expected improvement before approving a component.

## 5.11.3.1 Ask what the new component changes

A queue changes when accepted work runs and how it is buffered or distributed. A cache changes which work can be reused. A service split changes deployment, ownership, scaling, and failure boundaries. These mechanisms answer different questions. A queue does not create processing capacity; a cache is not permission to serve old private data; another process does not necessarily need an independently owned network service.

Use the same hypothetical Guide from [5.11.2](QA-5.11.2-smallest-design-that-satisfies-requirements.md#topic-5-11-2). It already retains jobs transactionally, so adding a broker must justify something beyond the existence of background work. The claim might be independent fan-out, a measured claim-query bottleneck, transport interoperability, or an operational capability the current job store cannot provide adequately.

For each proposal, keep a causal explanation: the workload or requirement, the observed limiting resource, how the mechanism changes that resource, what new obligations appear, and how a representative test can reject the proposal. Those are supporting notes on one decision, not a scorecard that mechanically chooses an architecture.

## 5.11.3.2 Let a burst reveal the capacity behind the queue

Start with an intentionally simple scheduling model: all 400 revisions arrive at logical second zero; eight workers each complete one job in two seconds; no setup, failure, contention, or external quota slows them. Eight jobs finish at second 2, the next eight at 4, and the last group at 100. Every modeled job meets the five-minute, or 300-second, readiness threshold.

Now increase each job's work to eight seconds while keeping eight workers. The last group finishes at 400 seconds. By second 300, each worker can finish only `floor(300/8) = 37` jobs, so 296 of 400, or 74%, meet the threshold. Retaining all jobs reliably in a larger queue does not change that arithmetic.

```text
400 accepted jobs -> retained backlog -> 8 workers
                                         |
                              service time changed 2s -> 8s
                                         |
                              completion tail 100s -> 400s
```

Under these fixed assumptions, twelve workers finish the last job at 272 seconds. That is a model prediction, not evidence twelve real workers can operate independently. If all workers contend for one database lock, saturate one CPU allocation, or share a provider limit, the predicted improvement may disappear.

For continuous traffic, compare sustainable admitted arrival rate with actual departure capacity. Eight workers at eight seconds supply at most one completion per second under the idealized model. Four arrivals per second would grow the backlog by about three jobs per second instead of draining it. A queue is useful for a finite burst whose debt can be repaid; it cannot make a permanent capacity deficit compatible with a useful deadline.

## 5.11.3.3 Construct the scheduling experiment one decision at a time

The saved model keeps a **min-heap**, a structure that efficiently retrieves its smallest value. Each heap entry is the earliest time one worker becomes free. Pop the earliest worker, start at the later of arrival and availability, compute finish, and return the worker's new availability:

```python
free = heapq.heappop(available)
started = max(arrived, free)
finished = started + service_seconds
heapq.heappush(available, finished)
```

With eight initial zeroes, the first eight starts are zero and their finishes are eight in the slower case. The ninth pop returns eight, so the ninth job starts at eight and finishes at sixteen. Updating only `finished` without returning it to the heap would lose a worker; starting at `arrived` regardless of `free` would pretend workers can process overlapping jobs without limit.

The output retains arrival, start, and finish separately. Readiness duration is finish minus arrival, which includes waiting. Measuring worker execution alone would report eight seconds for every job while hiding the 392-second wait experienced by the final group. In a real pipeline, add all stages belonging to the promised acceptance-to-ready boundary.

The idealized per-job work is uniform. Test actual payload sizes, slow documents, retry behavior, cold starts, fair tenant scheduling, and downstream saturation before using this experiment as capacity evidence. The service objectives measured over 30 days are also not established by one synthetic burst.

## 5.11.3.4 Require reuse to beat its own lookup cost

Suppose an uncached metadata read costs an illustrative 20 milliseconds, and every cache lookup adds two milliseconds. A miss then pays 22; a hit pays two. If h is the safe hit fraction, expected read-path latency is `2 + (1-h)*20`. It improves on the 20-millisecond baseline only when h exceeds 0.10.

At no hits the cache makes the path worse, 22 milliseconds. At 10% hits it merely ties. At 25% hits it predicts 17 milliseconds. This small expected saving might be worth a simple in-process cache, or might not justify another deployed data service. Compare absolute saved work and operating costs, not just a reported hit percentage.

These times are fictional constant inputs. They exclude authorization, which must remain correctly enforced on both paths, and do not predict tail latency. Averages can improve while misses or synchronized expiry make the slowest requests worse. The **working set**, the data actively reused during an interval, and its size relative to available cache capacity determine whether the assumed hit fraction is plausible.

Use tenant/document/revision keys for immutable eligible content, define freshness/invalidation, and test revoked access even with a warm cache. **Cache stampede** means many misses trigger the same underlying expensive load at once; bounded single-flight or another load-coordination policy may be needed. A model response cache adds answer-equivalence and quality obligations beyond ordinary metadata lookup.

The cache arithmetic is a sensitivity calculation, not a benchmark or an implemented cache. Existing caching lessons supply actual mechanisms. Here the purpose is to expose a break-even assumption before adding infrastructure.

## 5.11.3.5 Split execution before committing to distributed ownership

If parsing consumes CPU and delays question handling, isolate its runtime resources and measure the effect. Running worker processes from the same codebase can remove that contention without an independent network API or separate database. **Failure isolation** means a fault or resource exhaustion in one part does not automatically destroy another part's required behavior; it depends on actual resource and dependency boundaries, not service names.

An independent ingestion service can be justified when separate owners need independent releases, a specific trust boundary is required, or independently sized resources and data ownership provide a demonstrated benefit. It also introduces remote failures, authentication, version compatibility, retry ownership, and cross-authority handoff. Shared database writes can preserve coupling even after deployment becomes independent.

A small reduction in deploy time is not automatically worth losing a transactional invariant. Conversely, keeping modules together after measured contention or a hard isolation requirement makes the original design inadequate is not principled simplicity. Revisit the actual requirement and the cheapest change that closes its evidence gap.

## 5.11.3.6 Write a decision another engineer can challenge

For the onboarding problem, a defensible proposal might say: retain the current job authority; first profile the eight-second stage; provision a candidate twelve-worker test only if downstream capacity permits; accept the change only when the stated payload mix meets readiness and question isolation objectives; measure backlog age, retries, cost, and tenant fairness. Defer the broker unless a separate transport or operational requirement appears.

For the metadata cache, state the safe key and authorization policy, measured reuse distribution, expected origin work avoided, and warm/cold/degraded test. For a service split, name the owned data and compatibility boundary along with deployment and rollback evidence. An **architecture decision record**, or ADR, retains the decision, its context, alternatives, and consequences so later constraints can be compared with the original reasoning.

Do not promote any fictional number in this lesson to a measured Guide result. The real evidence must identify workload, versions, environment, observed distributions, and costs. [5.7.2](QA-5.7.2-observability.md#topic-5-7-2) and [5.7.3](QA-5.7.3-cost.md#topic-5-7-3) explain what to retain for that comparison.

## 5.11.3.7 Run the burst and cache sensitivity calculations

Python 3.13 standard library is sufficient. The script uses integer logical seconds for scheduling and `Fraction` for exact latency arithmetic. It tests the first group and ninth job, the final completion times, the 300-second boundary count, empty arrivals, and the cache break-even cases. It creates no broker, worker deployment, or cache server.

Runnable file: [component_evidence.py](code/5.11.3/component_evidence.py). From `docs/sde`, run `python code/5.11.3/component_evidence.py`. The complete saved file follows.

```python file=component_evidence.py
"""Deterministic burst scheduling and exact expected cache-latency arithmetic."""
from fractions import Fraction
import heapq


def schedule(arrivals, workers, service_seconds):
    arrivals = tuple(arrivals)
    if (type(workers) is not int or workers <= 0
            or type(service_seconds) is not int or service_seconds <= 0
            or any(type(t) is not int or t < 0 for t in arrivals)
            or arrivals != tuple(sorted(arrivals))):
        raise ValueError("positive workers/service and ordered nonnegative integer arrivals required")
    available = [0] * workers
    heapq.heapify(available)
    outcomes = []
    for arrived in arrivals:
        free = heapq.heappop(available)
        started = max(arrived, free)
        finished = started + service_seconds
        heapq.heappush(available, finished)
        outcomes.append((arrived, started, finished))
    return outcomes


def on_time(outcomes, deadline_seconds):
    return sum(finished - arrived <= deadline_seconds
               for arrived, started, finished in outcomes)


def cached_read_ms(hits, total, lookup_ms=2, origin_ms=20):
    if (type(total) is not int or type(hits) is not int
            or total <= 0 or not 0 <= hits <= total
            or type(lookup_ms) is not int or lookup_ms < 0
            or type(origin_ms) is not int or origin_ms < 0):
        raise ValueError("valid counts and nonnegative integer costs required")
    return Fraction(lookup_ms) + Fraction(total - hits, total) * origin_ms


if __name__ == "__main__":
    burst = [0] * 400
    initial = schedule(burst, 8, 2)
    slower = schedule(burst, 8, 8)
    scaled = schedule(burst, 12, 8)
    assert max(row[2] for row in initial) == 100
    assert max(row[2] for row in slower) == 400
    assert on_time(slower, 300) == 296
    assert on_time(scaled, 300) == 400 and max(row[2] for row in scaled) == 272
    assert slower[:9] == [(0, 0, 8)] * 8 + [(0, 8, 16)]
    assert cached_read_ms(0, 10) == 22
    assert cached_read_ms(1, 10) == 20
    assert cached_read_ms(100, 400) == 17
    assert schedule([], 8, 2) == []
    print("400-job burst: 100s initial, 400s slower, 272s with 12 modeled workers")
    print("slower case: 296/400 within 300s; cache at 25% hits: 17ms versus 20ms origin")
```

## 5.11.3.8 Try adding workers behind a fixed provider limit

Exercise: all twelve workers now need a provider that permits only eight simultaneous operations, each still taking eight seconds. Can the 272-second prediction remain justified? Then suppose measured safe reuse falls from 25% to 5%.

Solution: the model's independent-worker assumption no longer holds; the provider restores at most eight active operations unless another change reduces that dependency. At 5% cache hits, expected read latency is `2 + 0.95*20 = 21` milliseconds, worse than the original path under these fixed costs. Both proposals need re-evaluation when their critical assumptions change.

For a larger exercise, introduce a small group of large revisions and a failed retry into the schedule. Compare readiness by tenant and size class, not only the global mean. A queue policy that helps the median can still starve a critical cohort.

A component earns its place when its mechanism changes the constraint that matters and the improvement survives a representative test. Keep the evidence beside the decision so a changed workload can overturn it honestly.

## Sources

- [Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions.html) — Michael Nygard, 2011; retaining decision context, status, and consequences for later review.
- [Avoiding insurmountable queue backlogs](https://aws.amazon.com/builders-library/avoiding-insurmountable-queue-backlogs/) — AWS Builders Library, 2019; queue debt, admission, prioritization, and recovery capacity.
- [Amazon ElastiCache: Caching Strategies for Memcached](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/Strategies.html) — Official lazy-loading, miss-cost, write-through, and TTL trade-offs; no ElastiCache benchmark is claimed.
- [Microservice Trade-Offs](https://martinfowler.com/articles/microservice-trade-offs.html) — Martin Fowler, 2015; independent deployment/isolation benefits and distributed-system/operating costs.
- [Python 3.13 heapq](https://docs.python.org/3.13/library/heapq.html) — Min-heap operations used in the runnable scheduling model.

Verified on: 2026-12-17

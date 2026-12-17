<a id="topic-5-7-2"></a>
# 5.7.2 Observability

Guide's dashboard reports a healthy average response time while employees complain that questions hang. The model provider also reports many successful calls. Neither view tells us how many people received a useful response before their deadline. We need evidence that follows the user's operation, then lets us locate where its time and failures came from.

## 5.7.2.1 Start with the question the evidence must answer

**Observability** is the ability to investigate a system's behavior from the evidence it exposes. **Instrumentation** is the code or configuration that produces that evidence. A dashboard is one prepared view; it cannot anticipate every investigation. For this hypothetical incident, our first question is: which eligible question attempts produced an acceptable protocol result within eight seconds, and what blocked the others?

An eligible attempt here is a valid, authorized question inside the agreed product workload, counted before overload admission. A foreign user's unauthorized attempt is recorded for security but excluded from this service denominator. An authorized question refused because our queue is full stays included. Otherwise the service could improve its apparent reliability by rejecting the work it cannot handle.

Separate the user's attempt from provider attempts and from retained logical question identity. One question may trigger two provider attempts, yet should produce only one terminal outcome at the chosen request boundary. A client retry is a new request attempt if this indicator counts requests; a logical-operation indicator needs a separate retained identity and completion rule. Do not mix those boundaries in one numerator and denominator.

## 5.7.2.2 Use each signal for the kind of evidence it preserves

A **metric** summarizes quantities over time, such as requests per second or active model calls. A **log** records an event with fields that help explain it. A **trace** connects operations belonging to one execution; a **span** is one timed operation within that trace. OpenTelemetry supplies conventions and tooling for collecting such signals. The runnable example below is an offline reducer, not an OpenTelemetry implementation or exporter.

| Evidence | Question in this incident | Example |
| --- | --- | --- |
| Metric | How widespread is the symptom? | Eligible fast-success fraction |
| Log | What happened to this request? | Terminal timeout with trace ID |
| Trace | Which work consumed its time? | Queue wait and model span |

A **trace ID** is a correlation identifier, not proof of identity or permission. Propagate suitable context through HTTP calls and queued work so related events can be found, but validate untrusted incoming metadata. A delayed message may start a new trace linked to its producer rather than pretending one synchronous request lasted for days. Identity needed for authorization belongs to the trusted application context, not arbitrary tracing baggage.

## 5.7.2.3 Follow the slow request before aggregating it

Take a synthetic 9,500-millisecond request. The illustrative trace has 200 milliseconds waiting for admission, 100 fetching sources, 9,000 generating an answer, and 200 validating and delivering it. A millisecond is one thousandth of a second. These intervals are invented to make the accounting visible; no provider timings were measured.

```text
question: 0 ---------------------------------- 9500 ms
          queue | retrieve | model        | return
             200      100          9000        200
```

In this deliberately sequential trace, the intervals add to the parent duration. In a real parallel request, child spans can overlap; summing every child duration can exceed wall-clock latency. Compare parent elapsed time and the longest dependency chain instead of attributing all summed child time to user delay.

The model call can succeed while the eight-second user objective fails. Similarly, HTTP 200, the protocol's successful response code, does not establish factual answer quality. Record validated response outcome and source version where appropriate, then evaluate answer correctness separately. Logging every prompt is neither necessary for this diagnosis nor a safe default for private documents.

## 5.7.2.4 Make the distribution survive aggregation

The mean hides which requests are slow. A percentile is a value at or below which a specified fraction of observations falls; p99 concerns the 99th percentile. Percentiles from different replicas cannot generally be averaged into a correct service-wide percentile. Retain mergeable counts at useful latency boundaries instead.

A **histogram** groups observations by value ranges. Our reducer keeps cumulative counts: a 100-millisecond success increments every boundary at least 100, while a 9,500-millisecond success increments only the all-results count. Boundaries are 100, 1,000, and 8,000 milliseconds. The partial update is:

```python
for upper in self.boundaries:
    if result.elapsed_ms <= upper:
        self.buckets[(result.outcome, upper)] += 1
```

`upper` is a bucket's inclusive upper bound. The final `all` count also includes observations beyond the largest finite boundary. Counts from equivalent replicas can be added before computing a ratio. The exact fraction of successful eligible requests at or below 8,000 milliseconds comes directly from that boundary; a general percentile between boundaries would require an estimate or a different representation.

Keep outcome in the bucket key. A fast overload refusal must not become evidence of fast successful service, and a timeout at exactly 8,000 milliseconds remains an error even though its duration fits the latency boundary. In the test, four eligible attempts produce only one fast success: one cache hit is good, one model response is slow, one overload is fast but unsuccessful, and one timeout is unsuccessful.

## 5.7.2.5 Bound labels and preserve safe investigative detail

**Cardinality** is the number of distinct label combinations stored as separate metric series. Adding a unique request ID creates a new combination per request. Multiplying route, outcome, tenant, user, document, and model labels can make the telemetry system itself expensive or unreliable.

The reducer uses a fixed route name and four bounded outcomes for counters. Trace IDs remain in event records, where access and retention can be controlled, rather than becoming counter labels. A real multi-tenant investigation still needs scoped evidence: use access-controlled logs, carefully selected cohorts, or justified bounded per-tenant views. A global average can hide that one small tenant is entirely failing; avoiding unbounded labels must not become an excuse to ignore that customer.

The log schema is an allowlist: trace, route, outcome, elapsed time, and eligibility. There is no prompt, document body, authorization header, or arbitrary exception string. A production trace ID can itself be sensitive through correlation, so retention, access control, and export destinations need review. Audit records for security decisions also have distinct completeness and tamper-resistance requirements from sampled debug logs.

## 5.7.2.6 Connect the symptom to the limiting resource

For Guide, inspect request **traffic**, failure outcomes, latency distributions, and **saturation**, the degree to which a bounded resource is occupied. Relevant saturation evidence includes active model slots divided by their verified limit, queue age as well as depth, database pool wait, and the telemetry export queue itself. A short queue can still contain an old stuck job.

At rising queue age and full model slots, adding API replicas may merely admit more waiting work. Compare provider attempt count with request count to spot retry amplification. Use traces to examine the affected path and deployment/configuration versions to test a hypothesis. Alert people on actionable user symptoms or imminent exhaustion, and attach a concrete diagnostic starting point. A noisy list of every exception does not establish operational ownership.

Sampling retains only some traces or logs. It can make diagnosis affordable, but sampled events are not automatically a complete error-budget denominator. Export loss, uninstrumented early failures, and a dead collector can also make a dashboard look quiet. Monitor evidence delivery, reconcile independent ingress counts, and use external synthetic requests to detect paths that never reach application instrumentation.

## 5.7.2.7 Execute the counting decisions

Python 3.13 standard library is sufficient. `Counter` is a dictionary-like accumulator with zero for an unseen count. The reducer accepts one preclassified terminal fact per trace, refuses duplicates before mutation, separates eligible histograms from all request outcomes, and retains only allowlisted log fields. Its in-memory `_seen` set is an unbounded teaching guard; production request lifecycle instrumentation should define one terminal owner and durable aggregation semantics rather than retaining every trace forever.

Runnable file: [request_evidence.py](code/5.7.2/request_evidence.py). From `docs/sde`, run `python code/5.7.2/request_evidence.py`. The complete saved file follows.

```python file=request_evidence.py
"""Offline telemetry reduction over synthetic, already classified request facts."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Result:
    trace: str
    outcome: str
    elapsed_ms: int
    eligible: bool = True


class Evidence:
    outcomes = frozenset(("ok", "overload", "timeout", "denied"))
    boundaries = (100, 1000, 8000)

    def __init__(self):
        self.counts = Counter()
        self.buckets = Counter()
        self.logs = []
        self._seen = set()

    def record(self, result):
        if (not result.trace or result.outcome not in self.outcomes
                or type(result.elapsed_ms) is not int or result.elapsed_ms < 0
                or type(result.eligible) is not bool):
            raise ValueError("invalid terminal result")
        if result.trace in self._seen:
            raise ValueError("duplicate terminal result")
        self._seen.add(result.trace)
        self.counts[("questions", result.outcome)] += 1
        if result.eligible:
            for upper in self.boundaries:
                if result.elapsed_ms <= upper:
                    self.buckets[(result.outcome, upper)] += 1
            self.buckets[(result.outcome, "all")] += 1
        self.logs.append({"trace": result.trace, "route": "questions",
                          "outcome": result.outcome, "elapsed_ms": result.elapsed_ms,
                          "eligible": result.eligible})

    def eligible_total(self):
        return sum(self.buckets[(outcome, "all")] for outcome in self.outcomes)

    def successful_within(self, upper):
        if upper not in self.boundaries:
            raise ValueError("threshold must be an instrumented boundary")
        return self.buckets[("ok", upper)]


if __name__ == "__main__":
    evidence = Evidence()
    inputs = (Result("cache-hit", "ok", 100),
              Result("slow-model", "ok", 9500),
              Result("queue-full", "overload", 0),
              Result("deadline", "timeout", 8000),
              Result("foreign-user", "denied", 1, False))
    for result in inputs:
        evidence.record(result)
    assert evidence.eligible_total() == 4
    assert evidence.successful_within(8000) == 1
    assert evidence.buckets[("timeout", 8000)] == 1
    assert evidence.buckets[("ok", "all")] == 2
    assert len(evidence.counts) == 4
    assert all(len(labels) == 2 for labels in evidence.counts)
    before = (dict(evidence.counts), len(evidence.logs))
    try:
        evidence.record(inputs[0])
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate terminal event accepted")
    assert (dict(evidence.counts), len(evidence.logs)) == before
    for row in evidence.logs:
        assert set(row) == {"trace", "route", "outcome", "elapsed_ms", "eligible"}
    print("5 terminal facts; 4 eligible; 1 fast success; duplicate and field checks passed")
```

## 5.7.2.8 Try counting what the provider counts

Exercise: the slow-model request needed two provider calls. Add both to a provider-attempt counter. Should the request denominator rise from four to five? What happens if the overload outcome is removed because it returned a client-error response?

Solution: provider attempts rise independently; there are still four eligible request attempts. Removing the authorized overload would change the population after seeing a bad outcome and inflate the reported success fraction. Preserve the definition chosen before admission. Unauthorized or genuinely out-of-contract abuse needs a separate explicit classification, not a blanket exclusion based on status code.

For an investigation exercise, explain what additional evidence distinguishes slow source retrieval from model saturation without collecting prompt bodies. Per-stage spans, pool/slot occupancy, queue wait, bounded outcome counts, and deployment versions make the hypotheses testable. The local script tests reduction semantics only; it does not verify SDK propagation, distributed clock alignment, sampling, or telemetry delivery.

Useful evidence preserves the difference between a successful component and a successful user operation. Design the counting boundary first, then retain enough safe detail to explain why a request crossed it badly.

## Sources

- [OpenTelemetry Signals](https://opentelemetry.io/docs/concepts/signals/) — Roles of metrics, traces, logs, and context; conceptual documentation checked on the verification date, with no SDK version assumed.
- [Monitoring Distributed Systems](https://sre.google/sre-book/monitoring-distributed-systems/) — Google SRE book, 2016; user symptoms, traffic, latency, errors, saturation, and distributions.
- [Prometheus Instrumentation](https://prometheus.io/docs/practices/instrumentation/) — Official guidance on bounded labels, cardinality, and instrumentation design.
- [OpenTelemetry Traces](https://opentelemetry.io/docs/concepts/signals/traces/) — Span relationships, trace identity, and causal execution context.

Verified on: 2026-12-17

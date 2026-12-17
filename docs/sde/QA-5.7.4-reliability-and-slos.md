<a id="topic-5-7-4"></a>
# 5.7.4 Reliability and SLOs

Guide adds replicas and retries, yet employees still wait beyond the eight-second question deadline. The team asks whether the system is reliable because its servers are usually running. A useful answer must start with the user's operation: what should succeed, how quickly, for whom, and over what period? Only then can redundant components or recovery procedures be judged against a meaningful promise.

## 5.7.4.1 Make the promise observable before choosing a target

**Reliability** means delivering the required behavior under the stated conditions over time. **Availability** concerns whether the needed service can be obtained; durability concerns whether accepted data survives. These properties interact but are not interchangeable. A reachable endpoint returning stale private material is available at one narrow protocol boundary and still incorrect.

A **service level indicator**, or SLI, is a defined measurement of service behavior. A **service level objective**, or SLO, is the target for that indicator over a specified period. A **service level agreement**, or SLA, adds a contractual commitment and consequences under its terms. An internal SLO alone promises no commercial remedy.

Retain Guide's two objectives from [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1): at least 99.9% of eligible question attempts receive a successful terminal response, and at least 95% of eligible attempts receive that successful response within eight seconds, each measured over 30 days. For this lesson, interpret the reporting period as a rolling window, which advances continuously rather than resetting on the first of the month. These remain hypothetical requirements to validate, not measured performance or universal recommendations. Success may include a legitimate insufficient-evidence result.

Eligibility follows [5.7.2](QA-5.7.2-observability.md#topic-5-7-2): valid authorized attempts inside the agreed workload enter before admission. Overload refusals and timeouts are bad events. Unauthorized traffic is separately counted, not included in this particular ratio. Use a separate numerator for each indicator. Availability counts successful terminal handling regardless of duration; fast-success counts successful handling at or below the inclusive eight-second threshold. Both divide by the same eligible-attempt population. Do not turn the 99.9% availability objective into a 99.9% fast-success objective without explicitly agreeing to that stronger requirement. Returning an infrastructure fallback as “insufficient evidence” would misclassify failure; that response is legitimate only when retrieval actually establishes the product's defined evidence condition.

Answer truthfulness needs its own evaluated quality evidence. This operational indicator cannot establish semantic correctness for every answer merely from response status and duration. Document where the measurement is collected, what client-visible failures it misses, and how source/permission violations are handled as safety incidents independently of any budget.

## 5.7.4.2 Turn a percentage into a finite amount of failure

Use availability for the first budget calculation. Suppose a complete illustrative window contains 100,000 eligible attempts, of which 99,880 receive a successful terminal response. The SLI is `99,880 / 100,000 = 99.88%`, below 99.9%. An **error budget** is the allowed fraction of bad outcomes under the objective; here it is `1 - 0.999 = 0.001`.

For N eligible events and target T, allowed bad events are `N * (1 - T)`. N is the measured event count and T the target as a fraction. Thus 100,000 events allow 100 bad events. We observed 120, leaving a signed remainder of -20. A negative remainder makes the overrun visible rather than flooring the display at zero and hiding its extent.

The partial calculation is:

```python
allowance = counts.total * (1 - target)
remaining = allowance - counts.bad
```

An allowance can be fractional for small event counts; it is a ratio-derived threshold, not permission to invent a fraction of a request. Compliance still compares the actual integer outcomes with the stated ratio. The script uses `Fraction` to retain exact rational values at target boundaries instead of relying on binary floating-point rounding. For the separate fast-success indicator, 95,000 successful responses within eight seconds out of 100,000 eligible attempts meet the 95% target exactly. The arithmetic is reusable; choosing the correct events for its input is part of the measurement contract.

A request-ratio objective does not imply a fixed number of allowed outage minutes. One busy-minute outage and one quiet-minute outage can lose very different numbers of requests. A time-based objective needs a separately defined measurement of good time intervals. State which model you use before translating a percentage into a recovery promise.

## 5.7.4.3 Keep a healthy aggregate from hiding a failed customer

For the availability indicator, Acme has 99,900 attempts and 99,890 successful terminal outcomes. Beta has 100 attempts and 90 good outcomes. Combining their raw counts gives 99,980 good out of 100,000, or 99.98%, which meets the aggregate objective. Beta nevertheless receives only 90% good service.

The correct aggregation sums numerators and denominators before dividing. Averaging the two percentages would weight a 100-request tenant like a 99,900-request tenant and answer a different question. Even correct weighting does not guarantee fairness. Choose explicit tenant, route, region, or critical-operation objectives where the product promise requires them, and preserve investigable evidence without uncontrolled metric-label growth.

Zero observed requests gives no ratio; the script returns `None`, meaning insufficient observations for this calculation. Missing instrumentation may instead have hidden real requests. The calculator cannot distinguish quiet traffic from total collection failure, so independent ingress reconciliation, telemetry-health evidence, and external probes remain part of the measurement design.

## 5.7.4.4 Notice a rapidly worsening window before the month is lost

A **burn rate** compares the observed bad fraction with the fraction the objective allows. At target 99.9%, a recent 1.5% bad fraction burns at `0.015 / 0.001 = 15` times the allowed rate. A 2% recent fraction burns at 20 times. This expresses urgency in relation to the objective rather than choosing an arbitrary error count.

For a deliberately simplified alert branch, require burn above 14.4 in both the previous hour and previous five minutes. The long window requires sustained enough impact; the short window checks that the problem is still active. Google SRE's workbook presents this as one fast-burn branch among several, not a complete universal alert policy. The script tests only this branch using precomputed counts with the same ending time.

```text
complete eligible counts -> good / total -> window SLI
                 |
                 +-> bad fraction / allowed fraction
                                     |
                        long AND short burn -> page
```

A **page** is an urgent notification to an on-call responder. Here 150 bad out of 10,000 in the hour and 20 bad out of 1,000 in five minutes satisfy both conditions. If the last five minutes recover completely, this branch stops paging even while the hour remains bad. If a window is empty, the function returns unknown rather than claiming a clean recovery.

Why 14.4? Under uniform event volume, a 30-day period has 720 hours. One hour at 14.4 times the allowed fraction consumes `14.4 / 720 = 2%` of that period's budget. Event traffic varies, so use actual counts to calculate actual consumption; the time-based derivation is an interpretation under the stated assumption. Sparse traffic also needs a separate low-volume policy and synthetic evidence, not blindly copied thresholds.

## 5.7.4.5 Let the objective change the architecture

If every uncached question needs both retrieval and the model, both are on the success path. Under an intentionally simplified independent-failure model, two required components each available 99.9% yield `0.999 * 0.999 = 99.8001%` combined availability. Independence, matching measurement boundaries, and instantaneous availability assumptions matter. Shared network, identity, quota, or deployment faults make naive multiplication an unreliable prediction.

Replicas help only when they remove the relevant failure mode. Two application replicas sharing one exhausted provider quota do not create more model slots. Retries can repair transient failures but also consume the remaining deadline and amplify overload. Use bounded attempts, one clear retry owner, admission control, and a queue whose wait budget leaves time for useful work. [5.4.6](QA-5.4.6-timeouts.md#topic-5-4-6) develops that deadline reasoning.

Degradation must preserve meaning. Serving a stale public status panel may be acceptable under an agreed freshness limit; serving a private export after current authorization becomes unavailable is not an acceptable reliability optimization under [5.7.1](QA-5.7.1-security-and-multi-tenancy-design-review.md#topic-5-7-1). Count the refused legitimate operation as a failure while preserving the security boundary. An error budget is a planning tool, not permission to violate data integrity or tenant isolation.

## 5.7.4.6 Plan how service returns after the state is lost

A **recovery time objective**, or RTO, is the maximum targeted elapsed time to restore the required service after a defined disruption. A **recovery point objective**, or RPO, is the maximum acceptable data-loss interval, measured back from the disruption to the recovered state. They are objectives until exercises demonstrate them for the stated failure, workload, and recovery boundary.

For a hypothetical database-loss exercise, Guide might require restoration within 30 minutes and no more than five minutes of lost accepted updates. A replica containing the same accidental deletion may not supply a recoverable old state. Restoring a database also does not rebuild missing identity configuration, encryption-key access, queue obligations, indexes, and external payment facts automatically.

An actual drill should restore an isolated copy, reconcile accepted operation identities, verify source eligibility, and measure elapsed recovery and the newest recovered accepted update. A backup job's success status alone verifies none of that end-to-end behavior. These drills are not executed by the arithmetic script below; the example objectives are requirements to test.

## 5.7.4.7 Agree on an action before the objective is missed

A budget policy names who responds, which changes slow down when failure grows, and what evidence permits normal delivery again. An exhausted budget can justify pausing risky feature rollout while prioritizing recovery and the failure mechanism. It need not block an urgent security correction; exceptions should have an accountable decision and a bounded plan.

The responder needs an actionable runbook, a short procedure for this symptom: compare eligible outcomes with ingress, inspect queue age and active model slots, identify recent changes, reduce offered expensive work safely, and verify recovery from the user's boundary. A dashboard without ownership cannot execute that sequence.

## 5.7.4.8 Run the exact ratios and alert decisions

The Python 3.13 standard-library file checks the availability-budget overrun, the separate 95% fast-success boundary, weighted cohort aggregation, a hidden failing tenant, paired burn windows, recovery, exact threshold equality, empty data, and invalid counts. It takes synthetic already classified counts; it does not collect a 30-day production window, evaluate answer quality, or run failover.

Runnable file: [slo_budget.py](code/5.7.4/slo_budget.py). From `docs/sde`, run `python code/5.7.4/slo_budget.py`. The complete saved file follows.

```python file=slo_budget.py
"""Exact event-ratio budget arithmetic over synthetic complete counts."""
from dataclasses import dataclass
from fractions import Fraction as F


@dataclass(frozen=True)
class Counts:
    total: int
    good: int

    def __post_init__(self):
        if (type(self.total) is not int or type(self.good) is not int
                or not 0 <= self.good <= self.total):
            raise ValueError("counts require 0 <= good <= total")

    @property
    def bad(self):
        return self.total - self.good


def check_target(target):
    if not isinstance(target, F) or not 0 < target < 1:
        raise ValueError("target must be a Fraction strictly between zero and one")


def report(counts, target):
    check_target(target)
    if counts.total == 0:
        return None
    allowance = counts.total * (1 - target)
    return {"sli": F(counts.good, counts.total),
            "allowed_bad": allowance,
            "remaining": allowance - counts.bad,
            "burn": F(counts.bad, counts.total) / (1 - target)}


def combine(groups):
    groups = tuple(groups)
    return Counts(sum(group.total for group in groups),
                  sum(group.good for group in groups))


def fast_page(long_counts, short_counts, target, threshold=F(72, 5)):
    # Callers provide one-hour and five-minute counts with the same end time.
    long, short = report(long_counts, target), report(short_counts, target)
    if long is None or short is None:
        return None
    return long["burn"] > threshold and short["burn"] > threshold


if __name__ == "__main__":
    target = F(999, 1000)
    window = report(Counts(100_000, 99_880), target)
    assert window["allowed_bad"] == 100
    assert window["remaining"] == -20 and window["burn"] == F(6, 5)
    assert window["sli"] == F(2497, 2500)
    fast = report(Counts(100_000, 95_000), F(95, 100))
    assert fast["sli"] == F(95, 100) and fast["remaining"] == 0
    acme, beta = Counts(99_900, 99_890), Counts(100, 90)
    aggregate = report(combine((acme, beta)), target)
    assert combine(iter((acme, beta))) == combine((acme, beta))
    assert aggregate["sli"] == F(4999, 5000) and aggregate["sli"] >= target
    assert report(beta, target)["sli"] == F(9, 10)
    hour, recent = Counts(10_000, 9850), Counts(1000, 980)
    assert fast_page(hour, recent, target) is True
    assert fast_page(hour, Counts(1000, 1000), target) is False
    assert fast_page(hour, Counts(0, 0), target) is None
    assert report(Counts(0, 0), target) is None
    assert fast_page(Counts(10_000, 9856), recent, target) is False
    for total, good in ((1, 2), (-1, 0), (1, True)):
        try:
            Counts(total, good)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid counts accepted")
    print("100000 events: 120 bad; allowance 100; remaining -20; burn 1.2x")
    print("weighted cohorts, paired windows, exact threshold, and unknown-data checks passed")
```

## 5.7.4.9 Try improving the percentage by dropping failures

Exercise: remove the 120 bad attempts from the denominator and recompute the indicator. Why does the resulting 100% fail to demonstrate improvement? Then design one check that would expose an outage before requests reach the application.

Solution: the service performed exactly the same work, but the measurement discarded every observed failure. That changes the definition after the outcome and rewards refusal. An independent synthetic request through the public route can reveal a broken ingress path; pair it with ingress and application counts to investigate missing terminal evidence. A synthetic probe is a controlled sample and cannot alone establish every real user's success ratio.

For a recovery exercise, state the event that starts the RTO clock, the user-visible capability that stops it, and the accepted update used to establish RPO. Those definitions make a future drill falsifiable. The saved tests verify exact calculations only; targets, provider dependencies, alert delivery, and recovery behavior still require deployment evidence.

Reliability becomes an engineering property when a user outcome, a measurement boundary, and an operational response agree. An SLO tells us what to defend; experiments and recovery evidence tell us whether the design can defend it.

## Sources

- [Service Level Objectives](https://sre.google/sre-book/service-level-objectives/) — Google SRE book, 2016; SLI, SLO, SLA, and the importance of a precisely chosen measurement.
- [Implementing SLOs](https://sre.google/workbook/implementing-slos/) — Google SRE workbook, 2018; good-event ratios, error budgets, and measurement implementation.
- [Alerting on SLOs](https://sre.google/workbook/alerting-on-slos/) — Google SRE workbook, 2018; burn rates, paired windows, 14.4x fast-burn example, and low-traffic limitations.
- [Example Error Budget Policy](https://sre.google/workbook/error-budget-policy/) — Google SRE workbook, 2018; an example linking budget condition with operational and release decisions.
- AWS Well-Architected: [Disaster Recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html) and [Plan for Disaster Recovery](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/plan-for-disaster-recovery-dr.html) — RTO/RPO definitions, whole-workload restoration, and validation by recovery tests.
- [Python 3.13 Fractions](https://docs.python.org/3.13/library/fractions.html) — Exact rational construction and arithmetic used by the calculator.

Verified on: 2026-12-17

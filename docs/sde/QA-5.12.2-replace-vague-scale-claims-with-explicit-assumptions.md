<a id="topic-5-12-2"></a>
# 5.12.2 replace vague scale claims such as "1M requests" with explicit assumptions in each exercise

A Guide exercise asks you to “design for 1M requests.” One reader interprets that as a day's question traffic; another treats it as an import completed in a minute; a third sizes storage for one million requests retained over a month. They produce incompatible architectures without necessarily making an arithmetic mistake. The prompt never identified the workload they were supposed to solve.

## 5.12.2.1 Repair the premise before defending an architecture

[5.12.1](QA-5.12.1-scale-time-peaks-payloads-concurrency-and-mix.md#topic-5-12-1) gave each workload its operation, interval, peak duration, payload, resource boundary, and backend work ledger. Here we practice writing a complete exercise from an incomplete sentence. The goal is a reproducible assumption set, not guessing which hidden interpretation an interviewer intended.

Ask whether the million counts distinct users, accepted business operations, HTTP attempts, provider calls, queued events, or stored objects. **Offered load** is work arriving at a declared boundary; **completed throughput** is work finished at that boundary per interval. Retries can increase attempts without increasing distinct intent. Dropping work can reduce completed throughput without reducing what users needed.

When information is unavailable, choose a clearly labelled hypothetical value, explain which decision depends on it, and test another plausible value. Do not quietly relabel an assumption as a measured limit later in the answer. A useful assumption record states the value, unit/window, scope, status, and evidence that would replace it. For example, “four seconds mean active provider occupancy; assumed from the teaching scenario; replace with a representative prompt/model trace.”

The existing high-volume chatbot in [5.5.16](QA-5.5.16-high-volume-chatbot.md#topic-5-5-16) explicitly chose one million questions per day. We retain that interpretation for Exercise A, then change only named assumptions in later exercises. This is a sensitivity study, not an assertion that the product requirements changed unnoticed.

## 5.12.2.2 Fix the shared operation contract for the exercises

All exercises below count fresh, valid, authorized question attempts entering Guide before admission. A logical question can later make more than one provider attempt, but provider retries are not extra user questions. Upload and background processing traffic are excluded from these calculations and must be added separately before sizing shared resources.

Unless an exercise explicitly changes it, use the following hypothetical contract. Each uncached question makes one provider attempt with four seconds of mean active-slot occupancy; the account has 32 concurrent provider slots. There is no full-answer reuse and no retries initially. Preserve Guide's separate objectives: 99.9% successful terminal handling and 95% successful terminal handling within eight seconds over 30 days. Refused eligible work and timeouts remain bad outcomes rather than disappearing from the denominator.

Question-body sizes, measured in decimal bytes at this API boundary, have this assumed distribution: 90% are 1,000 bytes, 9% are 10,000, and 1% are 64,000. Their mean is 2,440 bytes. These are question bodies, not original uploaded manuals or assembled model prompts. Separately assume 1,500 input tokens and 300 output tokens for the provider workload; actual tokenization and context assembly require measurement. The byte mixture does not prove those token counts.

For backend context, retain the earlier question path: one mandatory authoritative eligibility read, three display-metadata lookups, and attempt/result retention writes. Its warm metadata hit assumption is 80%; cold means zero hits. A response-cache change does not remove authorization. The calculator below sizes only offered question rate and active provider demand; complete database, network, storage, and retry-bookkeeping sizing still requires the stage ledger in [5.2.1](QA-5.2.1-dau-to-qps-storage-bandwidth-and-cache-size.md#topic-5-2-1).

These explicit common assumptions form the starting point for every exercise. Each change below keeps the other fields fixed, so a later comparison has a known meaning. Every numeric result is a calculation from these inputs, not a production measurement or provider quota quotation.

## 5.12.2.3 Exercise A: one million questions in one day

Prompt: use the shared contract, one million question attempts per 86,400-second planning day, and a tenfold busy rate sustained for 300 seconds. Can the assumed 32-slot provider serve the entire peak uncached under the four-second mean occupancy? Estimate the raw incoming question-body traffic during that plateau, excluding protocol overhead.

Solution: mean arrival is `1,000,000 / 86,400`, about 11.574 per second. Peak is about 115.741. Serving all uncached calls would require approximately `115.741 * 4 = 462.963` active slots on average under the matching stable-flow assumption. Thirty-two slots fail that necessary mean-capacity check. The effective service cannot have that many active calls if the limit is enforced; work must wait, be refused, or be served through a legitimately different path.

The declared plateau contains about 34,722 expected questions, comfortably within the daily total. Its raw body rate is `115.741 * 2440`, about 282,407 bytes per second, or about 2.259 megabits per second. That relatively modest ingress does not make the model workload modest. The constrained resource in this exercise is active inference, not question upload bytes.

The smallest capacity correction must address that boundary. More API replicas alone do not create provider slots. A queue cannot sustain excess offered work indefinitely within an eight-second response objective. A quota increase, reduced work, safe reuse, or an explicitly renegotiated workload needs its own evidence.

## 5.12.2.4 Exercise B: the same count in one minute

Prompt: keep the operation, payload distribution, no-response-reuse/no-retry policy, four-second mean occupancy, and 32-slot limit. Change the interval to 60 seconds and the sustained peak to twice that minute's mean for five seconds. Compare required active model capacity with Exercise A.

Solution: the mean is about 16,666.667 question attempts per second and the peak about 33,333.333. The required mean active-call population at peak is about 133,333.333. This is approximately 288 times Exercise A's peak active demand: the interval shrank by a factor of 1,440 while the selected peak multiplier fell from ten to two.

The five-second plateau accounts for about 166,667 expected questions, so it does not exceed the one-million-minute total. A tenfold plateau lasting ten seconds would instead imply more than the entire minute's volume and should be rejected under this constant-plateau definition.

No amount of rhetorical confidence makes 32 slots adequate here. State that the offered workload and available capacity are incompatible, then ask whether the million refers to asynchronous submissions, cached status reads, or a different product operation. Changing it to a cheap operation may yield a feasible design, but must be declared as a changed premise rather than presented as the same GenAI service at a larger scale.

## 5.12.2.5 Exercise C: one million over a 30-day interval

Prompt: restore the common uncached four-second operation and 32-slot limit. Spread one million question attempts over exactly 30 planning days and allow a twentyfold rate sustained for one hour. Does the mean-capacity check establish the original eight-second objective?

Solution: the mean is about 0.386 per second, peak about 7.716, and required mean active calls about 30.864. That falls below 32 but leaves little mean headroom. It removes the obvious capacity contradiction, not the need for a queueing/latency experiment. Variable service times, short bursts, cold metadata, tenant concentration, and provider failures can still create deadline misses.

A thirty-day count also does not establish any particular day or time zone's distribution. Our record specifies a planning interval and one plateau; more detailed arrival evidence is still missing. The correct conclusion is “passes this necessary arithmetic check under these assumptions,” not “meets the SLO.” An SLO, a service level objective, is a target for a defined indicator and period; this calculation is not an observed indicator.

## 5.12.2.6 Add safe answer reuse and retries without changing their meaning

Return to Exercise A's one-million-day and 300-second tenfold plateau. Now explicitly assume 80% of question attempts can safely reuse a complete answer during the peak, after current authorization and answer-equivalence checks. Remaining misses average 1.05 provider attempts, including retries, each occupying a slot for four seconds. The 80% metadata-cache assumption in the common contract is a separate cache and supplies no evidence for this answer-reuse claim.

The partial provider-attempt rate is:

```python
model_attempts = peak * (1 - scenario.answer_hit_fraction) * scenario.attempts_per_miss
```

The plateau produces about 24.306 provider attempts per second and requires about 97.222 active slots on average. Without retries it would require about 92.593, matching the earlier chatbot estimate. Counting incoming questions rather than uncached attempts would overestimate reuse savings; forgetting retries would underestimate the remaining demand.

The algebraic answer-hit boundary for fitting the mean under 32 slots is about 93.088% with one attempt per miss, or 93.417% at 1.05 attempts per miss. Equality merely reaches modeled mean capacity; useful operating margin and the latency objective require more evidence. Do not engineer unsafe reuse to hit this number. Personalized questions, revoked source access, or changing tool state may make that reuse fraction impossible.

## 5.12.2.7 Preserve assumptions in an executable record

The immutable `Scenario` record stores the count, interval, plateau, safe answer-hit fraction, attempts per miss, mean occupancy, and provider capacity. `dataclasses.replace` constructs a changed record while retaining explicitly unchanged fields; it does not edit the original scenario in place.

The partial demand calculation is:

```python
required = model_attempts * scenario.mean_slot_seconds
```

`required` is the active population needed to serve the offered stage rate under these assumptions. The returned `mean_capacity_insufficient` flag checks whether this exceeds the configured limit. False means only that this inequality passed. It is not an automatic architecture approval.

The code uses `Fraction` throughout and converts to floating point only for rounded display. It rejects nonpositive intervals, invalid hit fractions, and a sustained plateau whose volume cannot fit its parent interval. These checks protect a small part of scenario meaning. They cannot verify that the selected service time, cache eligibility, payload mix, or customer demand is realistic.

## 5.12.2.8 Match a load test to the repaired premise

A **closed workload model** maintains a population of virtual users, simulated clients that start their next iteration after the previous one completes. With forty users, no think time, and four-second mean iterations, the simple steady-flow relation gives about ten starts per second. If mean iteration time doubles to eight seconds, offered starts fall to about five per second. The target can look less overloaded because the generator quietly reduced demand.

An **open arrival model** schedules starts independently of previous completions. This suits testing a stated offered rate, provided the generator has enough execution resources and reports starts it failed to issue. Grafana k6's documentation explains this distinction and the response-time coupling often discussed as coordinated omission. A closed model can still be the right model for an explicitly fixed user population; the error is using it to claim an independently specified arrival rate was maintained.

The saved file demonstrates the forty-user arithmetic only. It neither installs k6 nor generates requests. A real experiment must report scheduled, actually issued, admitted, completed, refused, and timed-out work; include the intended payload/tenant mix; observe server and generator saturation; and preserve the original outcome denominator. Increasing client concurrency until a target number appears is not a substitute for a declared arrival process.

## 5.12.2.9 Run and challenge the four records

Python 3.13 standard library is sufficient. The script checks all three time interpretations, the answer-reuse/retry variation, exact algebraic boundaries, invalid records, and the closed-population rate change. The shared payload and database assumptions are teaching context, not an implemented traffic generator or a full-system simulator.

Runnable file: [explicit_scenarios.py](code/5.12.2/explicit_scenarios.py). From `docs/sde`, run `python code/5.12.2/explicit_scenarios.py`. The complete saved file follows.

```python file=explicit_scenarios.py
"""Reproducible one-million-question scenarios; arithmetic, not a load test."""
from dataclasses import dataclass, replace
from fractions import Fraction as F


@dataclass(frozen=True)
class Scenario:
    name: str
    questions: int
    interval_seconds: int
    peak_factor: F
    peak_seconds: int
    answer_hit_fraction: F = F(0)
    attempts_per_miss: F = F(1)
    mean_slot_seconds: F = F(4)
    provider_slots: int = 32

    def __post_init__(self):
        if (not isinstance(self.name, str) or not self.name
                or type(self.questions) is not int or self.questions <= 0
                or type(self.interval_seconds) is not int or self.interval_seconds <= 0
                or type(self.peak_seconds) is not int
                or not 0 < self.peak_seconds <= self.interval_seconds
                or type(self.provider_slots) is not int or self.provider_slots <= 0):
            raise ValueError("invalid identity, count, time, or capacity")
        if (not all(isinstance(value, F) for value in (
                self.peak_factor, self.answer_hit_fraction,
                self.attempts_per_miss, self.mean_slot_seconds))
                or self.peak_factor < 1 or not 0 <= self.answer_hit_fraction <= 1
                or self.attempts_per_miss < 1 or self.mean_slot_seconds <= 0):
            raise ValueError("invalid exact workload assumption")
        if self.peak_factor * self.peak_seconds > self.interval_seconds:
            raise ValueError("sustained peak volume exceeds interval count")


def forecast(scenario):
    mean = F(scenario.questions, scenario.interval_seconds)
    peak = mean * scenario.peak_factor
    model_attempts = peak * (1 - scenario.answer_hit_fraction) * scenario.attempts_per_miss
    required = model_attempts * scenario.mean_slot_seconds
    uncached_required = peak * scenario.attempts_per_miss * scenario.mean_slot_seconds
    necessary_hit = max(F(0), 1 - F(scenario.provider_slots) / uncached_required)
    return {"mean_qps": mean, "peak_qps": peak,
            "peak_model_attempts": model_attempts,
            "required_mean_slots": required,
            "mean_capacity_insufficient": required > scenario.provider_slots,
            "hit_boundary_for_mean_capacity": necessary_hit}


def fixed_user_rate(users, mean_iteration_seconds):
    if (type(users) is not int or users <= 0
            or not isinstance(mean_iteration_seconds, F) or mean_iteration_seconds <= 0):
        raise ValueError("positive users and exact mean iteration time required")
    return F(users) / mean_iteration_seconds


if __name__ == "__main__":
    day = Scenario("one million per day", 1_000_000, 86_400, F(10), 300)
    minute = Scenario("one million per minute", 1_000_000, 60, F(2), 5)
    month = Scenario("one million per 30 days", 1_000_000, 30 * 86_400, F(20), 3600)
    cached_day = replace(day, name="day with 80% safe reuse and retries",
                         answer_hit_fraction=F(4, 5), attempts_per_miss=F(21, 20))
    mean_body_bytes = F(90, 100) * 1000 + F(9, 100) * 10_000 + F(1, 100) * 64_000
    assert mean_body_bytes == 2440
    assert forecast(day)["peak_qps"] * mean_body_bytes == F(7_625_000, 27)
    assert forecast(day)["required_mean_slots"] == F(12_500, 27)
    assert forecast(minute)["required_mean_slots"] == F(400_000, 3)
    assert forecast(month)["required_mean_slots"] == F(2500, 81)
    assert forecast(cached_day)["required_mean_slots"] == F(875, 9)
    assert forecast(day)["hit_boundary_for_mean_capacity"] == F(2909, 3125)
    assert forecast(cached_day)["hit_boundary_for_mean_capacity"] == F(4087, 4375)
    assert forecast(day)["mean_capacity_insufficient"]
    assert not forecast(month)["mean_capacity_insufficient"]
    assert forecast(cached_day)["mean_capacity_insufficient"]
    assert fixed_user_rate(40, F(4)) == 10
    assert fixed_user_rate(40, F(8)) == 5
    for changes in ({"interval_seconds": 0}, {"peak_seconds": 10, "peak_factor": F(10),
                                            "interval_seconds": 60},
                    {"answer_hit_fraction": F(11, 10)}):
        try:
            replace(day, **changes)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid scenario accepted")
    for scenario in (day, minute, month, cached_day):
        result = forecast(scenario)
        print(f"{scenario.name}: peak {float(result['peak_qps']):.3f}/s; "
              f"required mean slots {float(result['required_mean_slots']):.3f}")
    print("closed population of 40: 10/s at 4s, only 5/s at 8s; no live traffic generated")
```

## 5.12.2.10 Try repairing a final incomplete prompt

Prompt: “Guide must handle 1M requests and be fast.” Using Exercise A's stated one-million-day workload, payload mixture, plateau, no-response-reuse/no-retry path, model occupancy, and provider limit, write the missing success/latency sentence and identify the first falsifiable capacity claim. Then say which two assumptions you would measure first.

Solution: specify the original separate 99.9% successful-terminal and 95% successful-within-eight-seconds objectives over 30 days for valid authorized attempts counted before admission. The first failed claim is that 32 active slots can sustain the roughly 115.741-per-second uncached plateau at four seconds mean occupancy. Measure the offered busy-window demand and actual model-slot occupancy distribution first, with representative prompt/context sizes. If answer reuse is proposed, its safe peak-effective eligibility/hit rate becomes another critical measured input.

A complete repair also records excluded upload/background streams, current-source authorization, and the failure/retry budget. An estimate is allowed to begin with unknowns. It becomes misleading when those unknowns disappear from the explanation while their guessed values continue driving the design.

A useful scale claim can be expanded back into its operation, time window, work distribution, and success boundary. When an assumption changes, carry that change through the numbers before carrying the old architecture into a new scenario.

## Sources

- [Google SRE: Introducing Non-Abstract Large System Design](https://sre.google/workbook/non-abstract-design/) — Google SRE workbook, 2018; explicitly stated workload/resource assumptions, dimensional calculations, and iterative design reasoning.
- [Grafana k6: Open and Closed Models](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/) — Current conceptual documentation checked on the verification date; iteration-coupled closed models versus independently scheduled arrival models. No k6 executable/API version is assumed.
- [A Proof for the Queuing Formula: L = λW](https://bpb-us-e1.wpmucdn.com/sites.mit.edu/dist/9/2055/files/2020/05/ContentServer.pdf) — Little, 1961; consistently scoped mean rate, population, and time, not a percentile or overloaded-flow guarantee.
- [Python 3.13 Data Classes](https://docs.python.org/3.13/library/dataclasses.html) — Frozen scenario records and replace for explicit assumption changes.

Verified on: 2026-12-17

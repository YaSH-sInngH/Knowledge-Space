<a id="topic-5-4-7"></a>
# 5.4.7 Circuit breaker

Guide's model endpoint remains unavailable for several minutes. Short timeouts stop each caller eventually, but every new request still occupies a slot until its own timeout. Retry limits reduce repetitions without preventing the next thousand callers from making the same likely-to-fail call. We need a temporary refusal based on the dependency's observed condition, with a controlled way to discover recovery.

## 5.4.7.1 Refuse a likely failure before holding its resources

A **circuit breaker** records dependency outcomes and temporarily stops new calls after a configured failure condition. Its electrical analogy supplies awkward names: **closed** permits calls, **open** refuses them, and **half-open** admits limited recovery probes. A refusal should happen before acquiring scarce downstream resources where practical.

A timeout limits waiting for one operation. A retry decides whether to repeat it. A rate limiter controls traffic under a policy even when the dependency is healthy. A breaker uses observed failure state to decide whether a new dependency attempt is worthwhile. These mechanisms can cooperate, but replacing one with another changes the property.

```text
closed -- failure threshold --> open
  ^                              |
  |                         cooldown ends
  |                              v
  +-- probe succeeds ------- half-open
                                 |
                      probe fails -> open
```

Guide must also decide what the user receives when the model route is refused. A clear temporary-unavailability response is safer than presenting a stale or fabricated answer as freshly generated. A cached answer, if offered, still needs current source eligibility, authorization, and honest labeling.

## 5.4.7.2 Choose what counts as dependency failure

Our small policy trips after two consecutive relevant failures and waits 100 logical milliseconds before permitting one probe. These numbers are illustrative. A production policy might use a rolling failure proportion plus a minimum sample size; one failure among one call and a hundred failures among a thousand calls are different evidence.

Count failures that indicate the protected dependency's health. A client validation error or an authorization denial does not necessarily mean the dependency is unhealthy for every tenant. Provider-wide timeouts may justify a broader breaker than a tenant-specific quota error. Scope the breaker so one noisy tenant or one broken operation does not unnecessarily block unrelated useful work.

Success resets this fixture's consecutive-failure count. That means intermittent failure can avoid tripping forever; it is a known consequence of this chosen detector, not a universal breaker behavior. Define the detector before promising it will respond to a particular outage pattern.

## 5.4.7.3 Admit one recovery question, not another stampede

After cooldown, letting every waiting caller through would recreate the overload. The first caller changes open to half-open and receives a probe permit. While the probe is active, other callers are refused.

This partial branch from `before` makes the transition explicit:

```python
if self.state == 'half_open':
    raise CircuitOpen('probe already active')
```

A successful probe closes the circuit. A failed one opens it again and restarts cooldown. The probe itself needs a timeout and guaranteed completion handling; otherwise half-open can remain stuck forever. An application wrapper must report cancellations and dependency failures according to policy, rather than abandoning its permit without a recovery path.

## 5.4.7.4 Stop late results from rewriting newer evidence

Suppose two calls were admitted while closed. One completes the failure threshold and opens the circuit. The other eventually succeeds. Blindly resetting state on that late success would erase the open decision without running the controlled recovery probe.

A **generation** identifies the current state era. Each opening and successful recovery advances it. A permit remembers the generation in which it was admitted:

```python
if permit.generation != self.generation:
    return False
```

The old completion is ignored for current breaker state. This is local policy bookkeeping, not a distributed fencing token protecting an external resource. A forged or reused permit is outside the trusted caller model; a production wrapper should keep permits private and consume completion once.

## 5.4.7.5 Execute the state transitions

The complete Python 3.13 file exposes admission and completion separately so the test can place a late result precisely. `Permit` is an immutable dataclass holding generation and whether the call is a probe. Time is an injected ordered logical clock; no sleep or provider request is needed.

Runnable file: [breaker_state.py](code/5.4.7/breaker_state.py). From `docs/sde`, run `python code/5.4.7/breaker_state.py`. The complete file is reproduced below.

```python file=breaker_state.py
"""Serialized policy model; no network client, thread safety, or durable state."""
from dataclasses import dataclass


class CircuitOpen(RuntimeError):
    pass


@dataclass(frozen=True)
class Permit:
    generation: int
    probe: bool


class Breaker:
    def __init__(self, threshold=2, cooldown_ms=100):
        if threshold <= 0 or cooldown_ms <= 0:
            raise ValueError('positive policy required')
        self.threshold, self.cooldown = threshold, cooldown_ms
        self.state, self.failures, self.generation = 'closed', 0, 0
        self.opened_at, self.last_now = None, 0

    def observe_time(self, now_ms):
        if now_ms < self.last_now:
            raise ValueError('time moved backward')
        self.last_now = now_ms

    def before(self, now_ms):
        self.observe_time(now_ms)
        if self.state == 'open':
            if now_ms - self.opened_at < self.cooldown:
                raise CircuitOpen('cooldown')
            self.state = 'half_open'
            return Permit(self.generation, True)
        if self.state == 'half_open':
            raise CircuitOpen('probe already active')
        return Permit(self.generation, False)

    def complete(self, permit, ok, now_ms):
        self.observe_time(now_ms)
        if permit.generation != self.generation:
            return False  # late completion cannot reset a later generation
        if permit.probe:
            if self.state != 'half_open':
                return False
            if ok:
                self.state, self.failures = 'closed', 0
                self.generation += 1
            else:
                self.trip(now_ms)
        elif self.state == 'closed':
            self.failures = 0 if ok else self.failures + 1
            if self.failures >= self.threshold:
                self.trip(now_ms)
        else:
            return False
        return True

    def trip(self, now_ms):
        self.state, self.opened_at = 'open', now_ms
        self.generation += 1


def expect_blocked(breaker, now):
    try:
        breaker.before(now)
    except CircuitOpen:
        return
    raise AssertionError('call was admitted')


def main():
    breaker = Breaker()
    breaker.complete(breaker.before(0), False, 0)
    second, late = breaker.before(1), breaker.before(1)
    breaker.complete(second, False, 1)
    assert breaker.state == 'open'
    assert not breaker.complete(late, True, 2)
    expect_blocked(breaker, 50)
    probe = breaker.before(101)
    assert probe.probe and breaker.state == 'half_open'
    expect_blocked(breaker, 101)
    breaker.complete(probe, False, 101)
    assert breaker.state == 'open'
    probe = breaker.before(201)
    breaker.complete(probe, True, 201)
    assert breaker.state == 'closed' and breaker.failures == 0
    print('trip, cooldown, one probe, failed recovery, success, late completion passed')


if __name__ == '__main__':
    main()
```


The trace fails at time 0, reaches the threshold at time 1, and ignores a late success at time 2. A request at 50 is blocked. At 101, exactly one probe is admitted and another request is blocked; its failure opens the next generation. At 201, a successful probe closes the breaker and clears the consecutive count.

This file was executed with CPython 3.13.11. It verifies the state machine and named late-result policy. It is intentionally serialized and does not implement synchronization, HTTP timeouts, distributed state, or a complete client wrapper. A multi-threaded production breaker needs atomic admission transitions; otherwise two callers can both decide they are the sole probe.

A breaker per process also means a fleet can send one probe per process. Randomized cooldown and explicit fleet-wide policy can reduce correlated probes, but shared breaker state introduces its own dependency. Decide whether the expected probing load is acceptable before turning a local design into global coordination.

## 5.4.7.6 Operate the refusal as an observable decision

Record transitions, refusal counts, probe outcomes, failure classification, and time spent open. A service that refuses quickly can have excellent request latency while being useless, so latency alone is misleading. Keep dependency attempts separate from synthetic breaker refusals in metrics; counting refusals as fresh dependency failures can prevent sensible recovery.

Retries should not hammer an open circuit. [5.4.5](QA-5.4.5-retries-with-backoff-and-jitter.md#topic-5-4-5) gives one owner a bounded retry budget. The breaker refusal should tell that owner no dependency attempt happened and whether the request should stop or be rescheduled under its durable job policy. A queue that endlessly requeues open-circuit work can still exhaust the application even while protecting the provider.

Microsoft's pattern guidance and Fowler's explanation document the closed/open/half-open mechanism. They do not supply Guide's thresholds, workload classification, or fallback authorization policy. Those choices need representative failure tests and operational measurement.

## 5.4.7.7 Try the misplaced success

Remove the generation comparison and let every successful completion reset the breaker. Why can an old slow success reopen traffic immediately after the failure threshold trips?

It reflects a call admitted under an earlier condition and bypasses the limited probe decision. Preserve state-generation checks or another explicitly reasoned concurrent completion policy.

For another exercise, a tenant submits many malformed requests that receive HTTP 400, meaning the request is invalid. Should those responses necessarily open a provider-wide breaker? No. The dependency may be correctly rejecting bad input while remaining healthy for valid requests. Classification and scope determine whether refusal protects the service or causes an avoidable outage.

A breaker turns repeated failure into a temporary admission decision. It helps only when its evidence, refusal scope, and path back to service are as carefully defined as the calls it protects.

## Sources

- [Microsoft Azure Architecture Center: Circuit Breaker](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker) — Closed/open/half-open behavior, controlled recovery, and distinction from retries.
- [Martin Fowler: Circuit Breaker](https://martinfowler.com/bliki/CircuitBreaker.html) — Failure counting and recovery motivation; March 6, 2014. The Python generation policy is original instructional code.

Verified on: 2026-12-15

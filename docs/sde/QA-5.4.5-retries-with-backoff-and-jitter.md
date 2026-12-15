<a id="topic-5-4-5"></a>
# 5.4.5 Retries with backoff and jitter

Guide's provider briefly rejects requests while overloaded. Every application instance immediately retries, so the recovering provider receives more work exactly when it has the least spare capacity. A retry can repair one caller's transient failure while worsening the shared failure. We need to decide whether retry is safe, who owns it, and how much time and extra load it may consume.

## 5.4.5.1 Retry a recoverable operation, not an unexplained error

A **transient failure** may disappear without changing the intended request. A network timeout does not prove nonexecution; [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4) demonstrated why stable external identity matters. A retry policy needs both a plausible recovery condition and a safe repeated-operation contract.

Our narrow policy retries HTTP 429, meaning too many requests under a traffic policy, and HTTP 503, meaning the service is temporarily unavailable. It does not retry HTTP 401, which requires valid authentication credentials. Those choices are scenario policy, not a universal table that makes every 503 safe to repeat. The real provider's operation semantics and documented retry guidance still decide eligibility.

Keep the same logical request key across attempts. A fresh key can turn uncertainty into duplicated model work. If the server reports a parameter conflict under that key, repeating it with progressively longer sleeps cannot fix the conflicting meaning.

## 5.4.5.2 Space the attempts without synchronizing the fleet

**Backoff** increases the wait between attempts. Capped exponential backoff starts with base b and doubles the ceiling for each retry, up to cap c. For zero-based retry index i, the ceiling is `min(c, b*2^i)`. With b=100 milliseconds, ceilings are 100, 200, 400, and so on until the cap.

Fixed exponential delays still make synchronized clients retry together. **Jitter** adds variation. This lesson uses full jitter: sample a delay uniformly between zero and the current ceiling. Different callers should use independent random state; seeding every production process identically could reproduce the synchronization we are trying to avoid.

```text
no jitter:  many clients -> retry at the same boundary
full jitter:              -> spread within allowed delay
```

Jitter changes distribution, not safety. It does not authorize replaying an external side effect, bound a monthly bill, or create spare capacity. A global or per-client **retry budget**, an allowance for extra attempts, can limit amplification independently of ordinary admission.

The partial delay calculation is:

```python
ceiling = min(cap_ms, base_ms * 2**index)
delay = max(jitter(ceiling + 1), reply.retry_after_ms)
```

`randrange(stop)` selects an integer from zero through `stop-1`, so adding one includes the ceiling in our millisecond range. A parsed server wait acts as a lower bound in this policy. If the response says wait 300 milliseconds and jitter selects 100, we wait at least 300. We do not shorten that lower bound merely because our preferred backoff cap is smaller.

The HTTP `Retry-After` field can express a delay or a date. The fixture accepts an already parsed nonnegative delay from a trusted adapter rather than implementing HTTP-date parsing. Production code needs validation, bounds, and a clock policy for date values. A wait longer than the request's remaining useful lifetime should stop the retry, not hold the request indefinitely.

## 5.4.5.3 Spend one deadline across all attempts

A **deadline** is the time after which an outcome is no longer useful to this caller. Before each attempt, compute remaining time from one monotonic budget. Resetting a fresh five-second timeout for every retry can turn a five-second user promise into a much longer operation.

The fixture's caller stops if the required wait reaches or exceeds the remaining budget:

```python
if delay >= deadline_ms - clock.now:
    raise RetryStopped('next attempt cannot fit after required wait')
```

The equality case leaves no time for a useful next attempt. A real implementation may reserve additional execution and response margin rather than using every last millisecond. Each called operation must enforce the budget it receives; calculating `remaining` does not interrupt a library that ignores it.

For a logical trace, each attempt takes 100 milliseconds. The first returns 503; midpoint jitter waits 50. Time is now 150. The second ends at 250 and reports a 300-millisecond wait. The third begins at 550 and succeeds at 650. With a 400-millisecond deadline, the second response still arrives, but its required wait would push the next attempt to 550, so the caller stops.

## 5.4.5.4 Execute the policy without making the test slow

The complete Python 3.13 file uses an injected clock and fixed synthetic replies. `Reply` is a dataclass, a compact declaration of fields; `frozen=True` prevents ordinary mutation of a reply's status after creation. Random samples test jitter bounds, while deterministic midpoint delays make the main trace reproducible.

Runnable file: [retry_budget.py](code/5.4.5/retry_budget.py). From `docs/sde`, run `python code/5.4.5/retry_budget.py`. The complete file is reproduced below.

```python file=retry_budget.py
"""Deterministic policy fixture; logical milliseconds, no real HTTP requests."""
from dataclasses import dataclass
import random


@dataclass(frozen=True)
class Reply:
    status: int
    retry_after_ms: int = 0


class RetryStopped(RuntimeError):
    pass


class Clock:
    def __init__(self):
        self.now = 0
        self.sleeps = []

    def sleep(self, delay):
        self.sleeps.append(delay)
        self.now += delay


def call_with_retry(operation, key, clock, deadline_ms, *, attempts=4,
                    base_ms=100, cap_ms=1000, jitter=None):
    if attempts <= 0 or base_ms <= 0 or cap_ms <= 0:
        raise ValueError('positive policy values required')
    jitter = jitter or random.Random().randrange
    for index in range(attempts):
        remaining = deadline_ms - clock.now
        if remaining <= 0:
            raise RetryStopped('deadline exhausted')
        reply = operation(key, remaining)
        if clock.now >= deadline_ms:
            raise RetryStopped('response missed deadline; reconcile outcome')
        if 200 <= reply.status < 300:
            return reply
        if reply.status not in {429, 503}:
            raise RetryStopped('non-retryable response')
        if index + 1 == attempts:
            raise RetryStopped('attempt budget exhausted')
        ceiling = min(cap_ms, base_ms * 2**index)
        delay = max(jitter(ceiling + 1), reply.retry_after_ms)
        if delay >= deadline_ms - clock.now:
            raise RetryStopped('next attempt cannot fit after required wait')
        clock.sleep(delay)
    raise AssertionError('unreachable')


def scenario(deadline):
    clock = Clock()
    replies = iter([Reply(503), Reply(429, 300), Reply(200)])
    keys = []
    def operation(key, remaining):
        keys.append(key)
        assert remaining >= 100
        clock.now += 100
        return next(replies)
    return clock, keys, operation


def main():
    clock, keys, operation = scenario(1200)
    reply = call_with_retry(operation, 'Acme:question7', clock, 1200,
                            jitter=lambda stop: (stop - 1)//2)
    assert reply.status == 200 and keys == ['Acme:question7'] * 3
    assert clock.sleeps == [50, 300] and clock.now == 650
    clock, keys, operation = scenario(400)
    try:
        call_with_retry(operation, 'Acme:question7', clock, 400,
                        jitter=lambda stop: (stop - 1)//2)
    except RetryStopped:
        pass
    else:
        raise AssertionError('insufficient budget accepted')
    assert len(keys) == 2 and clock.sleeps == [50]
    calls = []
    try:
        call_with_retry(lambda key, remaining: calls.append(key) or Reply(401),
                        'same-key', Clock(), 1000)
    except RetryStopped:
        pass
    assert calls == ['same-key']
    rng = random.Random(7)
    samples = [rng.randrange(101) for _ in range(20)]
    assert len(set(samples)) > 1 and all(0 <= value <= 100 for value in samples)
    print('stable identity, full-jitter bounds, server wait, deadline, and no auth retry passed')


if __name__ == '__main__':
    main()
```


The executed assertions confirm three calls with the same key, delays `[50, 300]`, total logical time 650, refusal to begin a third call under the shorter deadline, one authentication attempt, and varied jitter samples. This is policy evidence, not a real provider benchmark or proof that requests from thousands of hosts are uniformly distributed. No actual sleeping or HTTP traffic occurs.

The wrapper supports successful 2xx replies, where that HTTP class indicates success under the endpoint's contract. It raises a generic local stop exception for the experiment; a production interface should preserve whether the reason was deadline, attempts, nonretryable response, or ambiguous external completion so callers can decide how to recover.

## 5.4.5.5 Assign retry ownership before multiplying it

If an API layer, worker wrapper, and provider client each permit three total attempts, one logical operation can produce up to `3*3*3 = 27` deepest calls under the worst nested-failure schedule. That is an illustrative upper bound for those policies, not a measured Guide incident. [4.8.3](QA-4.8.3-retry-ownership-across-layers.md#topic-4-8-3) develops ownership across layers.

Prefer one deliberate retry owner for a given failure boundary. Check SDK defaults rather than assuming the visible loop is the only retrying component. Retained job attempts also need separate scheduling from short in-request retries: requeueing every second for hours is still a large retry budget.

AWS's first-party backoff articles document why synchronized retries and nested policies can aggravate overload. They motivate the design, while our chosen attempt counts and millisecond values are original illustrative settings. Monitor retries by reason, original operations versus attempts, deadline exhaustion, and dependency load; a higher eventual success rate can conceal rising cost.

## 5.4.5.6 Try finding the false recovery

A tenant sends the same key with changed request parameters and receives a conflict. Should the client retry with jitter?

No. Time does not repair the mismatch. Reconcile the intended operation and retained identity. A new key is appropriate only for an intentionally new operation, not an automatic escape from a conflicting replay.

For another exercise, let every layer run four total attempts. Three nested layers can issue up to 64 deepest calls. Explain which layer should own the retry and how the deadline and retry budget will be propagated before adding any random delay.

A retry spends more time and more shared capacity to resolve uncertainty. Backoff and jitter make that spending less synchronized; identity, deadlines, and ownership decide whether it is justified at all.

## Sources

- [AWS: Exponential Backoff and Jitter](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/) — Full-jitter mechanism and synchronized retry costs; first-party engineering article.
- [AWS: Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) — Retry ownership, overload, side-effect ambiguity, and bounded waiting; published December 2019.
- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#name-retry-after) — Retry-After field forms and HTTP response semantics; June 2022.

Verified on: 2026-12-15

<a id="topic-5-6-10"></a>
# 5.6.10 Code a rate limiter from scratch

Guide permits a small burst of report previews, then replenishes permission steadily. A counter reset every second permits a burst just before a boundary and another just after it. We want a local object whose state answers one precise question: may this scope start one more preview now?

## 5.6.10.1 Convert the policy into stored credit

A **token bucket** holds permission credits up to a capacity. Each admitted operation spends one token; elapsed time refills tokens at a configured rate. Capacity is the immediate burst allowance, while refill rate is the sustainable replenishment rate. [5.3.15](QA-5.3.15-token-bucket-rate-limiting.md#topic-5-3-15) introduced the distributed policy; here we construct a one-process implementation from its arithmetic.

Use capacity three and refill two tokens per second as illustrative values. At time zero, the first three requests succeed and the fourth fails. At half a second, exactly one token has returned. Waiting a hundred seconds cannot accumulate more than three. A token bucket permits bursts; it does not promise evenly spaced requests or a strict count in every rolling one-second interval.

The bucket belongs to one trusted scope selected outside the object. A caller must not create a fresh bucket for every request or choose arbitrary tenant identities to obtain new budgets. Multiple processes with separate buckets each grant their own allowance; this is a local limiter, not an account-wide distributed quota.

## 5.6.10.2 Avoid losing fractional refill progress

Storing only an integer token count and rounding each refill down loses progress on frequent calls. At two tokens per second, a request every tenth of a second would repeatedly earn zero if each call discarded its fraction. Preserve sub-token credit instead.

Our clock returns integer nanoseconds, one billion units per second. Represent one token as `TOKEN = 1_000_000_000` credit units. Refill at two tokens per second becomes two credit units per elapsed nanosecond. The units work out: `(nanoseconds) * (tokens/second)` equals billionths of a token.

The partial refill is:

```python
self._credit = min(self._maximum,
                   self._credit + (now - self._last) * self._rate)
self._last = now
```

`_last` remembers the clock reading through which refill has been accounted. `_credit` remembers the available fractional balance. At 499,999,999 nanoseconds after exhaustion and rate two, credit is 999,999,998, two units short of a token. Updating `_last` after a denied request is correct because the fractional balance was retained. Updating the time while discarding that balance would lose earned credit.

## 5.6.10.3 Make admission and wait calculation one decision

After refill, compare credit with one full token:

```python
if self._credit >= TOKEN:
    self._credit -= TOKEN
    return Decision(True, 0)
```

At exact equality the request succeeds and leaves zero. On denial, let `deficit` be the missing credit. The earliest possible refill time is deficit divided by rate, rounded upward to whole nanoseconds:

```python
retry = (deficit + self._rate - 1) // self._rate
```

With two missing credit units at rate two, retry is one nanosecond. With one missing unit at rate two, it is still one, because zero would falsely suggest immediate availability. The delay is advisory: another caller can consume the next token first. It is not a reservation.

```text
clock delta -> refill with cap -> enough credit?
                                  |          |
                                 yes         no
                                  |          |
                              spend one   report wait
```

A single lock covers reading the clock, refill, comparison, and deduction. Sampling time before acquiring the lock could let a delayed thread apply an older reading after a newer one. The clock check explicitly refuses backward readings before mutation; the default monotonic clock avoids civil-time adjustments. Its origin is irrelevant within one live instance.

## 5.6.10.4 Keep rate, concurrency, and business intent separate

A rate limiter controls starts over time. It does not cap active model calls when work duration grows, so Guide still needs a concurrency bound and a queue policy. Spending a token also does not make the downstream action idempotent. If the API counts every attempt, retries spend again; if it counts logical business operations, retained request identity and a different accounting boundary are needed.

Integer arithmetic makes the chosen rate exact in the logical clock model, but does not measure real processing latency or hardware clock precision. Production HTTP integration must translate a denial into an appropriate response and retry instruction. Authentication failures, infrastructure failures, and quota denials should not be collapsed into one ambiguous result.

## 5.6.10.5 Execute the exact boundary

The self-contained Python 3.13 file tests initial burst, repeated denial, one nanosecond before refill, exact refill, a long idle cap, a backward injected clock, and forty concurrent attempts against three tokens. No waiting, provider calls, or shared remote store is involved.

Runnable file: [rate_limiter.py](code/5.6.10/rate_limiter.py). From `docs/sde`, run `python code/5.6.10/rate_limiter.py`. The complete file is reproduced below.

```python file=rate_limiter.py
"""Integer-credit token bucket for one trusted local scope."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns

TOKEN = 1_000_000_000


@dataclass(frozen=True)
class Decision:
    allowed: bool
    retry_ns: int


class TokenBucket:
    def __init__(self, capacity, rate, clock=monotonic_ns):
        if any(type(x) is not int or x <= 0 for x in (capacity, rate)):
            raise ValueError("capacity and tokens/second rate must be positive integers")
        self._maximum = capacity * TOKEN
        self._credit = self._maximum
        self._rate = rate
        self._clock = clock
        self._last = clock()
        self._lock = Lock()

    def allow(self):
        with self._lock:
            now = self._clock()
            if now < self._last:
                raise ValueError("clock moved backwards")
            self._credit = min(self._maximum,
                               self._credit + (now - self._last) * self._rate)
            self._last = now
            if self._credit >= TOKEN:
                self._credit -= TOKEN
                return Decision(True, 0)
            deficit = TOKEN - self._credit
            retry = (deficit + self._rate - 1) // self._rate
            return Decision(False, retry)


if __name__ == "__main__":
    now = [0]
    bucket = TokenBucket(3, 2, lambda: now[0])
    assert [bucket.allow().allowed for _ in range(4)] == [True, True, True, False]
    assert bucket.allow().retry_ns == 500_000_000
    now[0] = 499_999_999
    assert bucket.allow() == Decision(False, 1)
    now[0] += 1
    assert bucket.allow() == Decision(True, 0)
    now[0] += 100 * TOKEN
    assert sum(bucket.allow().allowed for _ in range(4)) == 3
    from concurrent.futures import ThreadPoolExecutor
    shared = TokenBucket(3, 2, lambda: 0)
    with ThreadPoolExecutor(max_workers=8) as pool:
        admitted = list(pool.map(lambda _: shared.allow().allowed, range(40)))
    assert sum(admitted) == 3
    now[0] = -1
    try:
        bucket.allow()
    except ValueError:
        pass
    else:
        raise AssertionError("backward clock accepted")
    print("burst/refill/rounding/cap/backward-clock and 40-way admission checks passed")
```

## 5.6.10.6 Try a clock and a scope change

Exercise: use two independent instances with capacity three for the same account. How many simultaneous starts can they jointly allow? If the rate changes during a bucket's lifetime, should the new rate apply to time before the change?

Solution: the instances can jointly allow six, because they share no state. A dynamic rate change should first account for elapsed credit under the old policy at a defined transition instant, then apply the new rate going forward. This implementation instead fixes rate at construction, avoiding an ambiguous retroactive rule.

A limiter is a small accounting system: it earns permission, caps what can be retained, and spends at one authoritative decision. Precise arithmetic helps only when every competing request reaches that same authority.

## Sources

- [Python 3.13 Time](https://docs.python.org/3.13/library/time.html#time.monotonic_ns) — Nanosecond monotonic clock behavior used for elapsed time.
- [Python 3.13 Threading](https://docs.python.org/3.13/library/threading.html) — Lock boundary protecting compound admission state.
- [RFC 3290: Token Bucket](https://www.rfc-editor.org/rfc/rfc3290.html#appendix-A.2) — Token-bucket rate and burst model; the local API applies the model to unit-cost requests rather than network bytes.

Verified on: 2026-12-15

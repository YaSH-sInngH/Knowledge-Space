<a id="topic-5-3-17"></a>
# 5.3.17 Sliding-window rate limiting

Acme sends three requests just before a one-second counter resets and three more just after. A fixed counter allows all six because each calendar bucket contains only three. The downstream service sees six starts almost together. Guide now needs a literal rolling promise: at most three accepted requests in any trailing second, rather than three per named second.

## 5.3.17.1 Make the interval part of the promise

A **fixed window** counts within aligned intervals, such as milliseconds 0 through 999, then 1000 through 1999. Its boundary lets two full allowances occur close together. A **sliding window** moves with the current time. For this lesson, an admission at time t counts accepted events in `(t-W, t]`, where W is the window duration. The left boundary is excluded and the right boundary included.

Those parentheses are consequential. At time 1999 with W = 1000, an event at 999 is exactly outside the window. At 1998 it remains inside. A policy that includes both endpoints would make a different decision at exact expiry; choose and test the convention.

```text
time:       999  1000                 1999
accepted:   x x x
at 1000:    all three still count -> reject
at 1999:    old three expire      -> may admit
```

Unlike the [5.3.15 token bucket](QA-5.3.15-token-bucket-rate-limiting.md#topic-5-3-15), this exact log policy does not gradually replenish credit. Capacity becomes available when particular accepted timestamps leave the trailing interval. Unlike the [5.3.16 shaper](QA-5.3.16-leaky-bucket-rate-limiting.md#topic-5-3-16), it does not schedule future starts.

## 5.3.17.2 Keep only the accepted timestamps still relevant

Maintain a deque in arrival order. Because the clock does not move backward, old events occur at its front. Before checking capacity, remove every event at or before the cutoff:

```python
cutoff = now_ms - self.window
while self.events and self.events[0] <= cutoff:
    self.events.popleft()
```

After pruning, the deque contains exactly the accepted events in the current window. If its length is already the limit, refuse without appending. Otherwise append the current time. Rejected attempts do not extend the accepted-event log; this policy counts admissions, not every attempted request.

At time 1000, the cutoff is 0. The three timestamps at 999 remain, so the next request fails. At 1999, the cutoff is 999; all three are removed and one new timestamp is appended. Keeping repeated equal timestamps is necessary because they represent distinct accepted requests. Replacing the deque with a set would collapse a simultaneous burst into one event.

## 5.3.17.3 Execute the boundary that fixed windows miss

Save this complete Python 3.13 implementation as `sliding_window.py` and run it directly. The supplied clock is integer milliseconds. A live service needs a consistent monotonic time policy rather than accepting arbitrary caller timestamps.

Runnable file: [sliding_window.py](code/5.3.17/sliding_window.py). Run from `docs/sde` with `python code/5.3.17/sliding_window.py`. The complete file is reproduced below.

```python file=sliding_window.py
from collections import deque
from threading import Lock

class SlidingWindow:
    def __init__(self, limit, window_ms):
        if type(limit) is not int or type(window_ms) is not int:
            raise ValueError('integer configuration required')
        if limit <= 0 or window_ms <= 0:
            raise ValueError('positive configuration required')
        self.limit, self.window = limit, window_ms
        self.events = deque()
        self.last_ms = 0
        self.lock = Lock()

    def allow(self, now_ms):
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError('nonnegative integer time required')
        with self.lock:
            if now_ms < self.last_ms:
                raise ValueError('time moved backward')
            self.last_ms = now_ms
            cutoff = now_ms - self.window
            while self.events and self.events[0] <= cutoff:
                self.events.popleft()
            if len(self.events) >= self.limit:
                return False
            self.events.append(now_ms)
            return True

limiter = SlidingWindow(3, 1000)
assert [limiter.allow(999) for _ in range(3)] == [True] * 3
assert not limiter.allow(1000)
assert not limiter.allow(1998)
assert limiter.allow(1999)
assert list(limiter.events) == [1999]
# Deterministic varied arrivals: every admitted suffix meets the contract.
limiter = SlidingWindow(4, 10)
admitted = []
for time in [0, 0, 1, 2, 2, 9, 10, 10, 11, 15, 19, 20, 21]:
    if limiter.allow(time):
        admitted.append(time)
    assert sum(time - 10 < t <= time for t in admitted) <= 4
print('boundary burst rejection, exact expiry, rolling invariant passed')
```


The executed tests cover the cross-boundary burst, the millisecond before expiry, exact expiry, repeated timestamps, and a varied arrival trace. The final assertion independently counts the accepted suffix after every attempted admission. That checks the intended rolling promise rather than only copying the deque's operations.

Each timestamp is appended once and removed once. Across many admissions, deque maintenance has amortized constant work per accepted event; a single request after a long idle interval can remove many entries. Storage is bounded by the limit for one active key in this accepted-only implementation. Across millions of tenant or user keys, the number and lifetime of keys matter too.

The lock serializes threads using one object. No distributed store, failover, or multi-host clock policy was tested. In a Redis design, sorted-set scores can hold timestamps, but members must distinguish simultaneous accepted events. A unique event identity avoids replacing an earlier same-time member. Prune, count, and insert must form one atomic admission decision; separate commands let two callers both observe the final free place.

A retry with the same business request ID raises another policy question: are we limiting network attempts or new accepted work? This fixture counts each successful call. A separate retained idempotency decision may replay an existing result without starting work, so place the traffic and business admission boundaries deliberately.

## 5.3.17.4 Approximation changes the guarantee

An exact log remembers event times. A **sliding counter approximation** can instead combine the current aligned bucket count with a weighted portion of the previous bucket. For elapsed fraction f of the current bucket, one estimate is `current + previous * (1-f)`. It assumes something about where previous events occurred; a count alone cannot reveal their timestamps.

Suppose the previous bucket contains three events at its very end. Halfway through the next bucket, all three still belong to the literal trailing second, but the weighted estimate contributes only 1.5. Conversely, events at the old bucket's start may already be outside the literal window while their weighted contribution remains positive. Approximation can over-admit or over-reject relative to an exact log.

Cloudflare's first-party rate-limiting article describes a weighted rolling estimate in a specific distributed design. It is useful evidence of a deliberate cost/precision tradeoff, not a claim that every current Cloudflare policy uses that exact implementation or that our local limiter reproduces its deployment.

## 5.3.17.5 Try changing the accounting

Replace the deque with a set and repeat three admissions at 999. What goes wrong?

Each insert stores the same timestamp only once, so the length no longer counts accepted requests. The limiter can admit far more than three. A timestamp records when something occurred; it is not necessarily its unique identity.

For a second exercise, change `<= cutoff` to `< cutoff`. At 1999, the events at 999 remain, and the implementation refuses an admission our specified half-open interval allows. The algorithm is not meaningful until the boundary convention is stated.

Finally, decide whether this limiter enforces a strict monthly model bill. It does not. It counts unit admissions in a rolling time interval and forgets them afterward; billing needs durable accounting of the relevant consumption, including variable costs and recovery.

A rolling limit becomes precise when the interval and the counted events are precise. Exact logs buy that precision with retained state; approximations buy cheaper state by accepting a different promise.

## Sources

- [Cloudflare: Counting things, a lot of different things](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/) — First-party explanation of a weighted rolling-window estimate and distributed design tradeoffs; historical implementation, not a current universal product guarantee.
- [Redis ZREMRANGEBYSCORE](https://redis.io/docs/latest/commands/zremrangebyscore/) — Sorted-set score-range pruning; individual command behavior does not make a multi-command admission atomic.
- [Redis Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/) — Server-side noninterleaved execution relevant to coordinated admission.

Verified on: 2026-12-15

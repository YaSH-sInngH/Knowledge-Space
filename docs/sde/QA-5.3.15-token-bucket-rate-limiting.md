<a id="topic-5-3-15"></a>
# 5.3.15 Token bucket rate limiting

Acme's users sometimes submit three questions together after a meeting, then remain quiet. Guide should accommodate that small burst without allowing a tenant to consume every model slot indefinitely. A rule allowing one request every fixed interval is too rigid for the burst; an unlimited idle-time credit is too generous. We need bounded saved permission to start work.

## 5.3.15.1 Save permission, not requests

A **token bucket** holds credits called tokens. A request consumes a specified number of tokens; time replenishes them at a configured rate up to a capacity. These tokens are admission units, not language-model text tokens. The policy is a **policer** when it immediately accepts or rejects requests rather than queuing them for later.

For our hypothetical tenant policy, capacity B is 3 tokens and replenishment rate r is 2 tokens per second. Start full. Three simultaneous unit-cost questions are admitted and consume the balance from 3 to 0. A fourth is refused. After a quarter second the balance is 0.5, still insufficient for a unit request. At half a second one full token is available.

```text
idle time -> refill -> [at most 3 credits]
                                |
request costs 1 -----------------+
                                v
                     admit only if credit >= 1
```

After a long idle interval, the cap prevents collecting an entire day's unused allowance. If a time interval has length T seconds, admissions can consume at most the initial available B credits plus rT replenished credits. This explains the burst envelope `B + rT` under the model's assumptions. It is not a promise of evenly spaced starts.

## 5.3.15.2 Remember fractional credit correctly

Avoid a background timer that wakes every few milliseconds. Remember the last update time and replenish lazily when a request arrives. With balance b, elapsed time d, capacity B, and rate r, the updated balance is `min(B, b + r*d)` in consistent units.

Our implementation accepts integer milliseconds and integer tokens per second. It stores thousandths of a token, so `elapsed_ms * rate` produces the replenishment in those units:

```python
self.credit = min(self.capacity * 1000,
                  self.credit + elapsed * self.rate)
self.last_ms = now_ms
```

At 250 ms with rate 2, `elapsed * rate` is 500 thousandths. The balance is preserved even though the request is rejected. At 500 ms, only the additional 250 ms contributes another 500. Forgetting to advance `last_ms` would count the same elapsed interval twice; discarding fractional credit would under-admit frequent requests.

The admission decision follows only after refilling:

```python
required = cost * 1000
if self.credit < required:
    return False
self.credit -= required
return True
```

A weighted request can consume more than one token. Reject a configured cost greater than capacity as invalid here, because it could never succeed. Choosing the weight requires a product policy; a fixed request weight does not precisely predict a model's eventual billed token usage.

## 5.3.15.3 Execute a reproducible clock trace

Save this complete Python 3.13 implementation as `token_bucket.py`. Tests supply a deterministic clock; a live caller should obtain a monotonic time source and convert elapsed time consistently. Wall-clock corrections must not manufacture refill credit.

Runnable file: [token_bucket.py](code/5.3.15/token_bucket.py). Run from `docs/sde` with `python code/5.3.15/token_bucket.py`. The complete file is reproduced below.

```python file=token_bucket.py
from threading import Lock

class TokenBucket:
    def __init__(self, capacity, rate, start_ms=0):
        if any(type(x) is not int for x in (capacity, rate, start_ms)):
            raise ValueError('integer inputs required')
        if capacity <= 0 or rate <= 0 or start_ms < 0:
            raise ValueError('invalid configuration')
        self.capacity, self.rate = capacity, rate
        self.credit = capacity * 1000  # thousandths of a token
        self.last_ms = start_ms
        self.lock = Lock()

    def allow(self, now_ms, cost=1):
        if type(now_ms) is not int or type(cost) is not int:
            raise ValueError('integer inputs required')
        if not 1 <= cost <= self.capacity:
            raise ValueError('cost outside bucket capacity')
        with self.lock:
            if now_ms < self.last_ms:
                raise ValueError('time moved backward')
            elapsed = now_ms - self.last_ms
            self.credit = min(self.capacity * 1000,
                              self.credit + elapsed * self.rate)
            self.last_ms = now_ms
            required = cost * 1000
            if self.credit < required:
                return False
            self.credit -= required
            return True

bucket = TokenBucket(3, 2)
assert [bucket.allow(0) for _ in range(4)] == [True, True, True, False]
assert not bucket.allow(250) and bucket.credit == 500
assert bucket.allow(500) and bucket.credit == 0
assert bucket.allow(100_000, cost=3) and bucket.credit == 0
try:
    bucket.allow(99_999)
except ValueError:
    pass
else:
    raise AssertionError('backward time accepted')
print('burst, partial refill, cap, weighted cost, backward time passed')
```


The executed tests cover the initial burst, rejected partial refill, accumulated fractional credit, capped long-idle refill, weighted consumption, and backward time. `Lock` provides mutual exclusion among threads using this bucket object: only one can refill and debit at once. The integer input validation rejects booleans too, because their Python integer relationship would otherwise make surprising configuration values valid.

This is one-process state. Four independent copies provide four separate allowances. A distributed tenant limit needs one coordinated admission decision per relevant key. A Redis script can combine read, refill, comparison, and debit without command interleaving on the executing server, but atomic execution is not durable rollback after every possible script error, and failover can change retained state. Validate inputs before mutations and investigate the selected persistence and replication policy.

The local fixture does not test Redis, distributed time, state loss, or concurrent replicas. Key expiry is also semantic: forgetting a partially depleted bucket and recreating it full grants new credit. Expire only after enough idle time to make a full reset equivalent to the intended refill behavior, and choose a failure policy if the limiter is unavailable.

## 5.3.15.4 Keep the model-call pool a separate constraint

A rate limit counts starts over time. It does not bound active work when durations grow. If Guide admits two calls each second and calls last ten seconds, many calls can overlap even though the rate rule is satisfied. A **concurrency limit** bounds operations currently in progress, with a safe release or recovery mechanism. Both may be needed for the hypothetical 32-call provider pool.

A denied traffic request can return HTTP 429, meaning the caller has exceeded a request policy, with an appropriate retry indication. Retries should be delayed and spread out, not spun in a tight loop. No local rate algorithm is a substitute for a durable financial budget or for the provider's documented enforcement.

The network literature uses token buckets for byte traffic. RFC 2697 describes a related two-bucket marker; our one-bucket request policer does not implement its full three-color algorithm. The transferable mechanism is bounded credit replenished by time, with application-specific units and consequences.

## 5.3.15.5 Try changing one line

Replace `min(capacity, refill)` with an uncapped sum, using the corresponding scaled units. What happens after an hour of inactivity?

The tenant accumulates thousands of admissions and can release them at once. The long-term arithmetic may still mention a rate, but the bounded burst promise is gone. The cap is the mechanism that preserves it.

For a second exercise, initialize four gateway instances with a full capacity-3 bucket. How many simultaneous unit requests can they admit together? Up to 12 under that independent-state design. To promise three globally, coordinate the decision rather than dividing traffic optimistically.

The bucket remembers a bounded amount of unused permission. Once its units, clock, and authority are explicit, burst behavior follows from a few state changes rather than from a vague promise to slow traffic down.

## Sources

- [RFC 2697: A Single Rate Three Color Marker](https://www.rfc-editor.org/rfc/rfc2697.html) — Primary description of rate-replenished capped token credits; September 1999. The lesson implements a simpler single-bucket request policer.
- [Redis scripting with Lua](https://redis.io/docs/latest/develop/programmability/eval-intro/) — Atomic execution on the server and scripting lifecycle; not a distributed durability guarantee.

Verified on: 2026-12-15

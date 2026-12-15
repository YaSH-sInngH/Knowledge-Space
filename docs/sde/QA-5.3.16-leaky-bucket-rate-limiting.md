<a id="topic-5-3-16"></a>
# 5.3.16 Leaky bucket rate limiting

The token bucket admits Acme's three-question burst immediately. That suits the users, but suppose a downstream document converter performs poorly when several jobs start at once. Guide would rather spread those starts out while retaining a small amount of waiting work. Now the system must schedule requests, not merely decide whether a burst fits an allowance.

## 5.3.16.1 Decide whether excess traffic waits or fails

A **traffic shaper** changes when accepted work is released. A **policer** accepts or rejects without providing that waiting service. The name **leaky bucket** appears in descriptions of both queue-based shaping and meter-based admission. State the variant rather than treating the name as a complete contract.

Our variant is a bounded waiting queue with release opportunities spaced 500 milliseconds apart. An idle shaper releases the first accepted job immediately. At time zero, the next two jobs can reserve times 500 and 1000. A fourth is refused because both waiting places are occupied.

```text
arrivals -> [two waiting places] -> paced releases
                                      0, 500, 1000 ms
```

The waiting capacity excludes a job released immediately. That definition matters: a different product may count active and waiting requests differently. A capacity number without its counting rule invites off-by-one disagreements.

Pacing starts does not make completions equally spaced. If the first conversion lasts ten seconds and the second lasts one, they can overlap and finish in reverse order. Queue order, release rate, concurrency, and completion order are separate properties.

## 5.3.16.2 Derive the next release time

Remember `last_slot`, the last assigned release time. A new job cannot start before its arrival time, and it must not start sooner than one interval after the preceding reserved start. Therefore:

```python
slot = now_ms if self.last_slot is None else max(
    now_ms, self.last_slot + self.interval)
```

`max` chooses the later requirement. After a long idle interval, it chooses `now_ms` rather than keeping the old backlog's timetable. At time zero, the first slot is 0; the next is 500; the next is 1000. The delay is `slot - now_ms`, so the third job waits a full second in this hypothetical schedule.

A deque, a double-ended queue, remembers future reserved times in order. Before deciding capacity, remove reservations whose release time has arrived:

```python
while self.pending and self.pending[0] <= now_ms:
    self.pending.popleft()
```

The comparison includes equality: a slot at 500 is no longer waiting at time 500. `popleft` removes the earliest element efficiently. Then refuse a future slot when the number of remaining waiting reservations already reaches capacity. A refusal must not move `last_slot`, or rejected traffic would delay accepted work.

## 5.3.16.3 Execute the schedule without sleeping

Save the complete Python 3.13 reference as `leaky_schedule.py` and run directly. It calculates reservations under a deterministic clock, so the test needs no real-time sleeps.

Runnable file: [leaky_schedule.py](code/5.3.16/leaky_schedule.py). Run from `docs/sde` with `python code/5.3.16/leaky_schedule.py`. The complete file is reproduced below.

```python file=leaky_schedule.py
from collections import deque
from threading import Lock

class Shaper:
    def __init__(self, interval_ms, capacity):
        if type(interval_ms) is not int or type(capacity) is not int:
            raise ValueError('integer configuration required')
        if interval_ms <= 0 or capacity <= 0:
            raise ValueError('positive configuration required')
        self.interval = interval_ms
        self.capacity = capacity
        self.pending = deque()
        self.last_slot = None
        self.last_now = 0
        self.lock = Lock()

    def reserve(self, now_ms):
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError('nonnegative integer time required')
        with self.lock:
            if now_ms < self.last_now:
                raise ValueError('time moved backward')
            self.last_now = now_ms
            while self.pending and self.pending[0] <= now_ms:
                self.pending.popleft()
            slot = now_ms if self.last_slot is None else max(
                now_ms, self.last_slot + self.interval)
            if slot > now_ms and len(self.pending) >= self.capacity:
                return None
            if slot > now_ms:
                self.pending.append(slot)
            self.last_slot = slot
            return slot

shaper = Shaper(interval_ms=500, capacity=2)
assert [shaper.reserve(0) for _ in range(4)] == [0, 500, 1000, None]
assert shaper.reserve(250) is None
assert shaper.reserve(500) == 1500
assert shaper.reserve(5000) == 5000
assert shaper.reserve(5000) == 5500
print('paced reservations, bounded waiting, drain, and idle restart passed')
```


The output slots are exactly `0, 500, 1000, None`. At 250 both future places remain occupied, so the next request is refused. At 500 the first future slot has become due; the new request reserves 1500, preserving its position behind the existing 1000 slot. At 5000 the old reservations have drained, so a job can start immediately.

These tests were executed with Python 3.13.11. This is a scheduler model, not a durable work queue or a clock-driven release service. It assumes due reservations are released on schedule. A real worker pause can miss several due slots; waking and releasing all of them at once would create a catch-up burst. A strict pacer must reschedule relative to actual releases and define how delayed jobs and deadlines are handled. The fixture does not prove real-time spacing under process pauses.

The lock prevents threads sharing this object from reserving the same local state concurrently. It does not coordinate multiple hosts. A production shaper also needs bounded payload bytes, durable accepted work if promised, crash recovery, cancellation, and a policy for requests that expire before their reserved time. Removing a cancelled reservation can leave a harmless hole; reclaiming and shifting other reservations is a more complex scheduling decision.

## 5.3.16.4 Waiting consumes the user's deadline

If conversion can wait at most 600 milliseconds, the time-1000 reservation at arrival zero is already unusable. Reject it or offer an asynchronous job contract instead of promising a result it cannot deliver. An unbounded queue can keep the server accepting requests while every answer becomes late.

**Queueing delay** is time spent waiting before service starts. Service duration is time executing the work. Their sum, plus transport and other stages, contributes to response latency. A shaper trades some queueing delay for smoother offered starts; it does not create downstream capacity.

NGINX documents a leaky-bucket request limiter with delay, burst, and `nodelay` options. Those options alter whether excess traffic is delayed or admitted immediately under the module's accounting. The Python reservation model is not a reproduction of NGINX's implementation or an executed NGINX configuration. The point of the documented example is that the delay policy must be named explicitly.

## 5.3.16.5 Try distinguishing the two buckets

At time zero, send three unit requests to the capacity-3 token bucket in [5.3.15](QA-5.3.15-token-bucket-rate-limiting.md#topic-5-3-15), and to this shaper. Which one smooths the admitted start times?

The token bucket admits all three immediately if full. The shaper assigns 0, 500, and 1000 under its ideal release assumptions. Both can have a long-term rate, but their burst consequences differ.

For a second exercise, suppose every conversion now takes ten seconds. Does the 500-millisecond spacing cap active conversions at two? No. New starts can accumulate while earlier conversions remain active. Add a separate concurrency constraint and decide how it interacts with scheduled releases; pacing and active-capacity admission answer different questions.

A bounded shaper spends waiting time to smooth offered work. That trade is useful only when the queue, deadline, and actual release behavior are as explicit as the advertised rate.

## Sources

- [RFC 3290: Informal Management Model for Diffserv Routers](https://www.rfc-editor.org/rfc/rfc3290.html#appendix-A) — Queueing, shaping, and token/leaky-bucket distinctions; informational document, May 2002.
- [NGINX request-rate module](https://nginx.org/en/docs/http/ngx_http_limit_req_module.html) — Documented leaky-bucket limiter, burst accounting, and delay/nodelay choices; no configuration executed.

Verified on: 2026-12-15

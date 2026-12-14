<a id="topic-4-5-2"></a>
# 4.5.2 Time to live (TTL)

Alice sees Guide's old title forty seconds after an edit, although Acme configured a thirty-second cache lifetime. The old value was not necessarily kept past its expiry: a reader loaded it before the edit, paused, then inserted it twenty-five seconds later with a fresh thirty seconds. The entry's lifetime and its information age began at different moments.

This page covers [4.5.2](README.md#topic-4-5-2), building on [4.5.1](QA-4.5.1-cache-aside.md#topic-4-5-1). Time to live, TTL, describes an entry's remaining lifetime under the storage policy. It is a useful resource and freshness control, but it does not reveal when the source information became true or whether a concurrent edit has already made it obsolete. We keep the document service hypothetical and use real Redis commands for the storage checks.

## 4.5.2.1 Put the deadline in the write that creates the copy

Writing a value and then setting its expiry requires two operations. If the process fails between them, the entry can remain without a deadline. The reference first creates that intermediate state and observes PTTL equal to -1; it does not actually crash a process there.

Use SET with its expiration option in the same command:

```python
db.set(key, 'Guide', px=1000)
```

`px` gives a positive lifetime in milliseconds; `ex` gives seconds. The value and its expiry are installed together by this command. PTTL reports remaining milliseconds: a nonnegative duration for an expiring key, -1 for an existing key without expiry, and -2 when the key does not exist. These distinct states are useful for diagnosing accidental persistent entries.

Redis can expire a key when it is accessed and also performs active expiry work. Logical expiry and the exact instant physical memory is reclaimed are not the same promise. The fixture polls GET until the short-lived value is absent; it does not infer memory-reclamation timing from a configured eighty-millisecond duration.

Expiry also differs from eviction. Expiry follows a deadline; eviction removes keys under memory-pressure policy and can happen earlier. A cache reader must tolerate either absence. A no-eviction policy makes some writes fail under pressure rather than preserving unlimited capacity. TTL is neither a guaranteed residence time nor a memory budget.

## 4.5.2.2 Watch the next operation change the lifetime

A plain SET replacement normally removes an old expiry. Guide can start with one second remaining, then become permanent when an edit path writes a replacement without expiration. The reference verifies PTTL becomes -1 after that write.

`keepttl=True` preserves the existing deadline when supported by the command/server version. It does not automatically mean “give the new value a fresh full lifetime.” These are different policies: preserving age can make a replacement expire soon, while restarting a TTL can extend residency. Choose deliberately at every writer.

GET ordinarily reads without renewing expiry. GETEX reads and changes expiry in one command. It can implement sliding expiration, where activity extends eligibility. A hot old entry can then remain indefinitely unless there is a separate absolute age bound or successful refresh policy. A cosmetic inactivity policy may allow that; a maximum information-age requirement does not.

| Policy | Clock starts or changes at | Consequence for a hot entry |
|---|---|---|
| Fixed TTL per fill | Each cached write | Hits alone do not extend it |
| Sliding read renewal | Selected reads | Continuous access can keep it alive |
| Absolute validity deadline | A defined observation/version boundary | Late fills cannot choose a new deadline if enforced correctly |

The fixture shortens an entry's current TTL to 100 milliseconds, then GETEX assigns a new 1,000-millisecond lifetime. Its increased remaining lifetime is an observed policy change, not proof the source was read again.

## 4.5.2.3 Spend the age budget while loading

Return to Alice's stale title. Let a source read begin at time zero, a writer commit version 2 at second one, and the old reader fill version 1 at second twenty-five. A thirty-second TTL from fill time can retain it until second fifty-five. That can exceed thirty seconds since the edit without violating the storage command's TTL.

```text
0: read begins, obtains v1
1: source commits v2
25: paused reader fills v1 with TTL 30
55: that cached fill reaches its deadline
```

If the product budgets one second from the beginning of this source observation, a 600-millisecond load has already spent 600 milliseconds. Only 400 remain for cache eligibility. The local accounting fragment is:

```python
remaining_ms = (budget_ms * 1_000_000 - (now_ns - started_ns)) // 1_000_000
if remaining_ms <= 0:
    return False
```

Nanoseconds avoid floating-point rounding during elapsed-time subtraction. Integer floor division rounds the remaining lifetime downward so a fractional millisecond is not added to the budget. The complete helper refuses a too-late fill rather than starting a new full lifetime. In real request code, obtain both timestamps from one local monotonic clock, which measures elapsed duration without wall-clock adjustments.

This calculation accounts for elapsed time up to `now_ns`. It does not include a later process pause, network transit, or Redis queueing before SET actually executes. Therefore the relative-TTL helper is a teaching step, not a proof of an end-to-end hard age bound. Either reserve a justified additional margin or enforce an absolute deadline in a shared time domain with explicit clock assumptions.

Redis SET supports `pxat`, an absolute Unix-epoch-millisecond deadline. One possible cache protocol obtains a Redis server-time anchor before the source read and uses a fixed server deadline for later fills. A delayed SET cannot restart that deadline. The reference sets a deadline already in the server's past and observes no readable entry. Clock adjustments and failover still belong to that protocol's assumptions; an absolute timestamp is not a monotonic clock guarantee.

Do not serialize one host's monotonic timestamps as if another host could interpret them. Their origins are not a portable cross-machine time reference. Also account for upstream replica lag or already-stale inputs: bounding time since this read began does not prove the source snapshot was current then.

## 4.5.2.4 Allow stale display data only within a named interval

Acme wants a dashboard to remain readable during a short refresh failure. Introduce a soft deadline, after which a value needs refresh, and a hard deadline, after which this policy refuses to serve it. Between them, explicitly permitted stale display data can be served while a bounded refresh is attempted.

For a local model observed at 100 seconds, with five seconds fresh and ten seconds additional stale grace:

```text
100 ---------- 105 -------------------- 115
      fresh          stale allowed          expired
```

At exactly 105, the value is stale. At exactly 115, it is expired. The Entry dataclass is a small immutable record holding the value, observation time, fresh duration, and extra stale grace. It computes both boundaries from the original observation; reading it never restarts them. The fixture uses positive configured durations and a single nondecreasing clock. If a refresh fails at 114, the model still expires at 115. Extending grace on every failure would silently replace a maximum age with an unlimited one.

This record uses an injected one-process clock for reasoning. It is not a Redis envelope with portable distributed timestamps. Production shared envelopes need a clock/age protocol suitable for their readers and a Redis outer lifetime consistent with the hard deadline. Background refresh also needs capacity, ownership, and failure handling; [4.5.4](README.md#topic-4-5-4) develops those concerns.

The stale policy applies to permitted headings, not revoked authorization, unavailable price guarantees, or other values requiring current authority. A display field's tolerable age cannot be copied into every decision merely because the cache infrastructure is shared.

## 4.5.2.5 Spread expiry without exceeding the product's limit

If a deployment fills many entries at the same instant with the same TTL, their misses can concentrate later. Jitter varies deadlines to spread that cohort. With a strict maximum of 1,000 milliseconds, the fixture chooses an illustrative base 800 plus a random integer from -200 through 200, giving 600 through 1,000 milliseconds.

Adding positive jitter to a base already equal to the maximum would exceed the stated age allowance. Likewise, jitter on the storage lifetime must be combined with elapsed loading age if freshness is measured from observation. It spreads entry expiry across many keys; it does not prevent many requests for one hot key from missing together.

A longer TTL can improve reuse and reduce source work while increasing potential staleness and memory occupancy. A shorter one can increase refresh cost and expose the source to repeated misses. Measure changes, edit frequency, miss cost, eviction behavior, and age requirements. There is no universal duration independent of the meaning of the cached answer.

## 4.5.2.6 Run the lifetime and age checks

Save as `ttl_policy.py` beside the exact `redis_fixture.py` from [4.5.1](QA-4.5.1-cache-aside.md#topic-4-5-1). Install `redis==8.2.0`, ensure Docker has `redis:7`, and run `python ttl_policy.py`. Tested with CPython 3.13.11 and Redis 7.4.12. The Entry model uses illustrative integer seconds; the fill-accounting helper uses injected nanoseconds; Redis expiration uses the server's actual clock. They are deliberately distinguished.

```python file=ttl_policy.py
from dataclasses import dataclass
import random
import time

from redis_fixture import RedisLab


@dataclass(frozen=True)
class Entry:
    value: str
    observed: int
    fresh_for: int
    stale_grace: int

    def status(self, now):
        if now < self.observed:
            raise ValueError('clock moved backwards')
        if now < self.observed + self.fresh_for:
            return 'fresh'
        if now < self.observed + self.fresh_for + self.stale_grace:
            return 'stale'
        return 'expired'


def fill_with_budget(db, key, payload, started_ns, now_ns, budget_ms):
    if now_ns < started_ns or type(budget_ms) is not int or budget_ms <= 0:
        raise ValueError('invalid age budget')
    remaining_ms = (budget_ms * 1_000_000 - (now_ns - started_ns)) // 1_000_000
    if remaining_ms <= 0:
        return False
    db.set(key, payload, px=remaining_ms)
    return True


def main():
    entry = Entry('Guide', observed=100, fresh_for=5, stale_grace=10)
    assert entry.status(104) == 'fresh'
    assert entry.status(105) == 'stale'
    assert entry.status(114) == 'stale'
    assert entry.status(115) == 'expired'
    rng = random.Random(7)
    lifetimes = [800 + rng.randint(-200, 200) for _ in range(100)]
    assert all(600 <= value <= 1000 for value in lifetimes)
    assert len(set(lifetimes)) > 1
    with RedisLab() as lab:
        db = lab.db
        key = 'lesson:ttl'
        assert db.pttl(key) == -2
        db.set(key, 'Guide')
        assert db.pttl(key) == -1  # the gap before a separate EXPIRE
        db.set(key, 'Guide', px=1000)
        before = db.pttl(key)
        assert db.get(key) == 'Guide'
        assert 0 < db.pttl(key) <= before
        db.set(key, 'Revised')
        assert db.pttl(key) == -1  # replacement removed expiry
        db.set(key, 'Revised', px=1000)
        before = db.pttl(key)
        db.set(key, 'Guide again', keepttl=True)
        assert 0 < db.pttl(key) <= before
        db.pexpire(key, 100)
        assert db.getex(key, px=1000) == 'Guide again'
        assert 100 < db.pttl(key) <= 1000
        assert fill_with_budget(db, 'lesson:budget', 'Guide', 0, 600_000_000, 1000)
        assert 0 < db.pttl('lesson:budget') <= 400
        assert not fill_with_budget(db, 'lesson:too-late', 'old', 0, 1_100_000_000, 1000)
        assert db.get('lesson:too-late') is None
        sec, micros = db.time()
        expired_ms = sec * 1000 + micros // 1000 - 1
        db.set('lesson:absolute', 'already late', pxat=expired_ms)
        assert db.get('lesson:absolute') is None
        db.set('lesson:expires', 'short-lived', px=80)
        deadline = time.monotonic() + 3
        while db.get('lesson:expires') is not None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert db.get('lesson:expires') is None
        assert db.pttl('lesson:expires') == -2
        print('Redis', db.info('server')['redis_version'])
    print('soft/hard boundaries; bounded jitter; replacement/preservation; age-budget fill; expiry passed')


if __name__ == '__main__':
    main()
```

Executed output reported Redis 7.4.12 and `soft/hard boundaries; bounded jitter; replacement/preservation; age-budget fill; expiry passed`. PTTL assertions observe actual server state. The polling loop's three-second guard bounds the test, not Redis expiry latency in every deployment. The random seed makes the bounded-jitter check reproducible; it is not a measured traffic-smoothing experiment.

No production clock adjustment, distributed age protocol, failover, memory-pressure eviction, or background refresher was tested. The relative fill helper's later command-transit limitation remains explicit rather than being described as a verified hard freshness guarantee.

## 4.5.2.7 Try preserving a hard deadline

**Exercise:** A value was observed at 100, becomes stale at 105, and must stop being served at 115. Refresh fails at 114. A teammate proposes resetting its Redis TTL to ten seconds. Does the original policy still hold?

**Explanation:** Not if that reset permits serving until 124. The hard deadline remains 115 regardless of refresh failure. Preserve the fixed deadline or remaining permitted interval and return a defined failure after it. A successful refresh with a new sufficiently current observation may establish a new deadline; a failed refresh cannot supply that evidence.

**Implementation variation:** Replace the local age helper with a fixed Redis-time deadline established before source loading. Test a fill delayed past that deadline, a fill just before it, and a source that reports an older snapshot. State clock-change assumptions and how request processing after cache retrieval affects any promise about age at response delivery. A correct storage deadline alone does not bound all subsequent application or network delays.

Expiration answers how long a stored copy remains eligible under a chosen clock. Freshness requires connecting that clock to the observation, the update it may have missed, and the moment the answer is actually used.

## Sources

- [Redis EXPIRE](https://redis.io/docs/latest/commands/expire/) and [PTTL](https://redis.io/docs/latest/commands/pttl/) — expiration behavior, mutation effects, and remaining-lifetime/absence states.
- [Redis SET](https://redis.io/docs/latest/commands/set/) and [GETEX](https://redis.io/docs/latest/commands/getex/) — atomic expiry, replacement, KEEPTTL, absolute PXAT deadlines, and read renewal used on Redis 7.4.12.
- [Redis key eviction](https://redis.io/docs/latest/develop/reference/eviction/) — memory-pressure removal and no-eviction behavior, separate from expiration.
- [Python 3.13: monotonic_ns](https://docs.python.org/3.13/library/time.html#time.monotonic_ns) — local monotonic elapsed-time measurement and its reference-point limitations.

Verified on: 2026-12-13

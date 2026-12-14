<a id="topic-4-5-4"></a>
# 4.5.4 Cache stampede

Guide is shared in a busy Acme chat. Its cached heading expires, and eight requests miss before any replacement is ready. Each request independently loads the same answer. Expiration removed one value but created eight competing pieces of source work; under a larger burst, the cache intended to protect the source can become the trigger for overload.

This page covers [4.5.4](README.md#topic-4-5-4), building on [4.5.1](QA-4.5.1-cache-aside.md#topic-4-5-1), [4.5.2](QA-4.5.2-time-to-live-ttl.md#topic-4-5-2), and [4.5.3](QA-4.5.3-cache-invalidation.md#topic-4-5-3). A cache stampede is concentrated repeated fill work after shared misses or invalidations. We will count that work, coalesce it, then make an expired fill owner expose the difference between reducing load and preserving correctness.

## 4.5.4.1 Count the overlapping work before optimizing it

The first experiment empties one key, starts eight clients, and holds them at a barrier after they all observe a miss. A barrier is a synchronization point that waits until the chosen number of threads has arrived. Releasing them together guarantees the relevant interleaving without relying on a guessed sleep.

All eight then execute the controlled loader step and write Guide. The final cache contains one answer, so inspecting only that answer would hide the eight executions. The counter measures loader invocations, not actual database queries or model-provider calls. It is evidence of duplicated work in this experiment, not a throughput benchmark.

An approximate planning argument explains the risk. If a missing hot key receives Q requests per second and its fill takes L seconds, roughly `Q*L` requests can arrive before the first fill finishes, assuming steady arrivals and no coalescing. Q is arrival rate and L is fill duration, not a fixed latency guaranteed by the system. Once duplicates overload the source, L can grow, causing more overlap and another increase in load.

Increasing the TTL makes this transition less frequent but does not prevent a burst when it eventually happens. Adding jitter spreads many keys' expiries; it does not stop every reader of this one key from seeing the same absence. First control work for the shared question.

## 4.5.4.2 Let one caller fill while the others reuse its result

Single-flight coalescing means one fill is in progress for an identity while other callers wait for that fill's answer. In one process, a map from key to a shared future can represent that relationship. A future is a result that will become available later. Its ownership, error propagation, removal, and cancellation policy need definition; canceling one waiting request should not automatically destroy work other waiters still need.

A process-local map does not coordinate separate API workers. Our experiment instead gives each client a short Redis lease, a permission that expires, for one fill identity. Acquisition uses SET with NX, meaning only if absent, and PX for the lease duration:

```python
token = secrets.token_hex(24)
if db.set(lease, token, nx=True, px=5000):
    # this acquisition may attempt the fill
    ...
```

This partial fragment is from `get_or_fill`. The random token distinguishes this acquisition from another owner's later acquisition. The five-second duration is a fixture choice, not a recommended production setting. Losing the reply can leave acquisition uncertain; callers must not treat an ambiguous failure as evidence that no owner exists.

After acquiring, check the cache again. Another owner may have filled it between the initial miss and this acquisition. Skipping this recheck can repeat work even though the lease mechanism itself behaved correctly.

```text
miss -> acquire lease -> recheck -> fill -> publish
           |
        not owner
           |
    bounded wait -> check cache again
```

The complete code lets followers poll briefly while consuming a local wait budget. They do not call the loader merely because they failed to acquire. In production, jittered waiting, notifications backed by rechecking, or local shared futures can reduce polling traffic. A notification alone is not retained completion evidence; missed notifications still need a way to inspect the cache or job state.

## 4.5.4.3 Refuse publication by an obsolete owner

A finally block that blindly deletes the lease is unsafe. Owner A can pause beyond expiry, B can acquire, and A can then delete B's lease. Conditional release must compare the token and delete only on a match, within one atomic Redis operation.

Release alone is insufficient. A can also publish its result after B acquired ownership. The reference checks ownership at publication, writes the cached value, and removes the lease in one Lua script:

```lua
if redis.call('GET',KEYS[1]) ~= ARGV[1] then return 0 end
redis.call('SET',KEYS[2],ARGV[2],'PX',ARGV[3])
redis.call('DEL',KEYS[1])
return 1
```

`KEYS[1]` names the lease and `KEYS[2]` the cached value; ARGV carries token, value, and value lifetime. Redis prevents another client's command from interleaving this token check and publication. A check in Python followed by SET would reopen the race between those calls. The separate release script uses the same conditional token rule when loading fails or a recheck finds existing data.

The ownership test acquires A, forces its expiry, acquires B, and tries A's publish and release. Both return zero, leaving B's lease intact. B can then publish. This verifies the local server's conditional operations; it does not stop A's Python code, undo A's remote calls, or establish ownership across failover.

This lesson's key explicitly identifies document revision 1. Its fixture value does not change at the source during the fill. Lease ownership does not by itself solve source invalidation: for a mutable latest-heading key, a writer and delayed reader still need the version/dependency protocol from 4.5.3. Combine version admission and ownership checks atomically where their guarantees require it; do not infer current data from the possession of a lock token.

## 4.5.4.4 Bound waiting and handle failed fills

A loader failure leaves no new payload and attempts conditional release of its own lease. Cleanup is a secondary operation: if Redis fails during release, that failure must not replace the loader exception. Likewise, after a recheck finds a usable cached value, a release failure should not discard that answer. The reference records Redis cleanup errors as warnings and relies on the existing finite lease expiry when release cannot be confirmed. The next request can try again once ownership is available.

The function starts each acquired attempt with `published=False`. A successful publication script has already removed its lease, so it sets this flag before returning. The finally block skips release in that case. On other exits it attempts release but catches Redis errors locally:

```python
finally:
    if not published:
        try:
            db.eval(RELEASE, 1, lease, token)
        except redis.RedisError:
            log.warning('cache lease cleanup failed; relying on expiry',
                        exc_info=True)
```

This is a partial fragment from `get_or_fill`. Python runs finally even when the try body returns or raises; an uncaught cleanup exception would otherwise replace that outcome. Catching only the expected Redis cleanup errors preserves the pending return or exception, while `exc_info=True` records the cleanup traceback. No raw key or lease token is added to the warning. The fixture verifies loader error propagation, then succeeds with a recovery loader. If a process dies before release, lease expiry permits a future owner; the chosen duration trades abandoned-work recovery against false expiry during a legitimate slow fill.

The waiting policy raises Busy rather than letting every follower fall through to the source. An HTTP adapter could translate overload into HTTP 503, meaning the service cannot currently handle the request, with an appropriate retry policy. A product permitting stale display data may instead use its already-defined stale interval. These are decisions about the answer's consequence, not automatic behavior supplied by Redis.

The loop's monotonic deadline bounds its own waiting decisions. It uses time.monotonic, an elapsed-time clock unaffected by ordinary wall-clock adjustments; the lease and cached-entry expiry still use Redis server time. It cannot preempt a blocking loader, Redis call, connection-pool wait, or process pause. The callback receives that deadline and must use it to bound its underlying operations; cache timeouts also need to fit the remaining request budget. The test's callback obeys it, but the helper is not a general hard request-timeout implementation. Fixed five-millisecond polling keeps the fixture easy to reproduce; it is not a production retry-backoff recommendation.

Redis errors in lookup, acquisition, recheck, or publication propagate in this prototype. Release errors are handled as secondary cleanup failures and logged while preserving the primary outcome. It does not silently abandon coalescing and launch unlimited source work when the coordinator fails. A production fallback can be reasonable only with separate bounded source admission or an explicitly allowed stale answer. A cache outage and a failed fill are different signals and should be observable separately.

## 4.5.4.5 Protect the source across many different keys

Per-key coalescing turns eight misses for Guide into one loader, but eight thousand distinct uncached documents can still create eight thousand loaders. Add an overall source-work budget, connection limits, queue bounds, and deadlines. A semaphore is a finite set of permits held while work is active; it can limit simultaneous source calls within its scope.

A semaphore created separately by every worker multiplies its capacity across workers and replicas. If the source permits forty total calls, configure allocations or shared admission so the whole fleet respects that constraint. The Redis lease in this page coordinates a key, not that global capacity. [4.3.7](QA-4.3.7-rate-limiting-and-abuse-prevention.md#topic-4-3-7) distinguishes arrival rate, in-progress work, and paid-cost accounting.

Avoid unbounded per-key maps and waiting queues. Requests for attacker-generated keys can consume memory even if only one fill per key is allowed. Validate key inputs, authorize before lookup, bound distinct active fills and waiting callers, and decide when callers should receive a controlled failure instead of entering another queue.

## 4.5.4.6 Refresh before a permitted stale value becomes unusable

Soft and hard deadlines from 4.5.2 offer another load-shaping tool. When a value becomes soft-stale, an owner can refresh while permitted callers keep using the old value until its hard deadline. Coalesce that refresh too: starting a background task from every stale read merely relocates the stampede.

Keep the original hard deadline after refresh failure. Bound retries and retain a failure cooldown when appropriate so a broken source is not called once per request. Prewarming selected known hot keys can smooth a planned restart, but prewarming the entire dataset competes with real work and may load values nobody reads. Measure value reuse and warm-up capacity rather than assuming more cached entries is always better.

The Facebook memcache paper from 2013 documents a related combination: server-issued fill leases limit which client may repopulate a miss, and competing callers can wait and recheck. It also discusses explicitly permitted stale values. Our single-server Redis scripts are a different mechanism and inherit neither that deployment's measurements nor a general distributed-lock guarantee.

Observe concurrent fills, loader calls per logical miss episode, follower wait, abandoned leases, rejected publication, stale-served age, and source pressure. A high overall hit fraction can coexist with one destructive hot-key event. The useful unit of investigation is the failed transition, not only the daily average.

## 4.5.4.7 Run overlapping clients and lost ownership

Save as `stampede.py` beside `redis_fixture.py` from [4.5.1](QA-4.5.1-cache-aside.md#topic-4-5-1). Install `redis==8.2.0`, ensure Docker has `redis:7`, and run `python stampede.py`. Executed with CPython 3.13.11 and Redis 7.4.12. Every contender creates its own client. All clients use one real Redis server; the source loader is controlled test code, not a remote database or model provider.

```python file=stampede.py
from concurrent.futures import ThreadPoolExecutor
import secrets
import logging
from threading import Barrier, Event, Lock, get_ident
import time
from unittest.mock import patch

import redis

from redis_fixture import RedisLab, client


PUBLISH = '''
if redis.call('GET',KEYS[1]) ~= ARGV[1] then return 0 end
redis.call('SET',KEYS[2],ARGV[2],'PX',ARGV[3])
redis.call('DEL',KEYS[1])
return 1
'''
RELEASE = '''
if redis.call('GET',KEYS[1]) ~= ARGV[1] then return 0 end
return redis.call('DEL',KEYS[1])
'''


log = logging.getLogger(__name__)


class Busy(Exception):
    pass


def get_or_fill(db, key, loader, wait_seconds=3, on_wait=lambda: None):
    deadline = time.monotonic() + wait_seconds
    lease = key + ':lease'
    reported_wait = False
    while time.monotonic() < deadline:
        value = db.get(key)
        if value is not None:
            return value
        token = secrets.token_hex(24)
        if db.set(lease, token, nx=True, px=5000):
            published = False
            try:
                value = db.get(key)  # another owner may have filled before acquisition
                if value is not None:
                    return value
                value = loader(deadline)
                if db.eval(PUBLISH, 2, lease, key, token, value, 30_000):
                    published = True  # publication already removed this lease
                    return value
            finally:
                if not published:
                    try:
                        db.eval(RELEASE, 1, lease, token)
                    except redis.RedisError:
                        log.warning('cache lease cleanup failed; relying on expiry',
                                    exc_info=True)
        else:
            if not reported_wait:
                on_wait()
                reported_wait = True
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(remaining, 0.005))
    raise Busy('fill did not complete within local wait budget')


class ReleaseUnavailable:
    def __init__(self, db):
        self.db = db
        self.release_calls = 0

    def get(self, key):
        return self.db.get(key)

    def set(self, *args, **kwargs):
        return self.db.set(*args, **kwargs)

    def eval(self, script, *args):
        if script == RELEASE:
            self.release_calls += 1
            raise redis.ConnectionError('injected cleanup failure')
        return self.db.eval(script, *args)


class RecheckHit(ReleaseUnavailable):
    def __init__(self, db):
        super().__init__(db)
        self.reads = 0

    def get(self, key):
        self.reads += 1
        return None if self.reads == 1 else self.db.get(key)


def main():
    with RedisLab() as lab:
        key = 'lesson:{acme:7:revision1}:heading'
        count = [0]
        guard = Lock()
        gate = Barrier(8)
        def naive(_):
            with client(lab.socket) as db:
                assert db.get(key) is None
                gate.wait(timeout=5)  # every caller has missed before any fills
                with guard:
                    count[0] += 1
                db.set(key, 'Guide', px=30_000)
                return 'Guide'
        with ThreadPoolExecutor(max_workers=8) as pool:
            assert list(pool.map(naive, range(8))) == ['Guide'] * 8
        assert count[0] == 8
        lab.db.delete(key)
        started, release, all_waiting = Event(), Event(), Event()
        waiting = set()
        count[0] = 0
        def loader(deadline):
            with guard:
                count[0] += 1
            started.set()
            if not release.wait(timeout=max(0, deadline - time.monotonic())):
                raise Busy('fixture source deadline')
            return 'Guide'
        def report_wait():
            with guard:
                waiting.add(get_ident())
                if len(waiting) == 7:
                    all_waiting.set()
        def guarded(_):
            with client(lab.socket) as db:
                return get_or_fill(db, key, loader, on_wait=report_wait)
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(guarded, i) for i in range(8)]
            try:
                assert started.wait(timeout=3)
                assert all_waiting.wait(timeout=3)
            finally:
                release.set()
            assert [f.result(timeout=5) for f in futures] == ['Guide'] * 8
        assert count[0] == 1
        busy = key + ':busy'
        lab.db.set(busy + ':lease', 'other-owner', px=5000)
        def forbidden(deadline):
            raise AssertionError('non-owner called source')
        try:
            get_or_fill(lab.db, busy, forbidden, wait_seconds=0.03)
        except Busy:
            pass
        else:
            raise AssertionError('wait budget ignored')
        failed = key + ':failed'
        def broken(deadline):
            raise RuntimeError('source failed')
        try:
            get_or_fill(lab.db, failed, broken)
        except RuntimeError:
            pass
        else:
            raise AssertionError('source error hidden')
        assert lab.db.get(failed) is None and lab.db.get(failed + ':lease') is None
        assert get_or_fill(lab.db, failed, lambda deadline: 'Recovered') == 'Recovered'
        ownership = key + ':ownership'
        lease = ownership + ':lease'
        assert lab.db.set(lease, 'owner-a', nx=True, px=5000)
        lab.db.pexpire(lease, 0)  # force expiry; not a scheduler-delay measurement
        assert lab.db.set(lease, 'owner-b', nx=True, px=5000)
        assert lab.db.eval(PUBLISH, 2, lease, ownership, 'owner-a', 'obsolete', 30_000) == 0
        assert lab.db.eval(RELEASE, 1, lease, 'owner-a') == 0
        assert lab.db.get(lease) == 'owner-b'
        assert lab.db.eval(PUBLISH, 2, lease, ownership, 'owner-b', 'Current', 30_000) == 1
        assert lab.db.get(ownership) == 'Current'
        with patch.object(log, 'warning') as warning:
            cleanup_failed = key + ':cleanup-failed'
            fault = ReleaseUnavailable(lab.db)
            try:
                get_or_fill(fault, cleanup_failed, broken)
            except RuntimeError as exc:
                assert str(exc) == 'source failed'
            else:
                raise AssertionError('primary source failure was lost')
            assert fault.release_calls == 1 and warning.call_count == 1
            assert lab.db.get(cleanup_failed) is None
            assert lab.db.get(cleanup_failed + ':lease') is not None
            published = key + ':published'
            fault = ReleaseUnavailable(lab.db)
            assert get_or_fill(fault, published, lambda deadline: 'Published') == 'Published'
            assert lab.db.get(published) == 'Published'
            assert lab.db.get(published + ':lease') is None
            assert fault.release_calls == 0 and warning.call_count == 1
            rechecked = key + ':rechecked'
            lab.db.set(rechecked, 'Existing', px=30_000)
            scripted = RecheckHit(lab.db)  # initial miss, then a real cached answer
            assert get_or_fill(scripted, rechecked, forbidden) == 'Existing'
            assert scripted.release_calls == 1 and warning.call_count == 2
        print('Redis', lab.db.info('server')['redis_version'])
    print('eight naive fills vs one guarded fill; wait/failure/ownership checks; cleanup outcome preservation passed')


if __name__ == '__main__':
    main()
```

Executed output reported Redis 7.4.12 and `eight naive fills vs one guarded fill; wait/failure/ownership checks; cleanup outcome preservation passed`. Events, synchronization objects that remain set until cleared, hold the guarded owner while seven followers demonstrably wait. Only then does the test release the owner and check eight identical results with one loader invocation. Forced expiry in the ownership case is a controlled state transition, not a measurement of scheduler delay. Additional adapters inject a release error while the loader fails, make release fail if incorrectly attempted after successful publication, and script an initial miss followed by a cached recheck hit. The assertions preserve the source exception and both successful answers, verify publication causes zero extra release calls, and verify two cleanup warnings. `patch.object` temporarily captures only the logger call for these assertions; Redis acquisition and publication still run against the real server. The release failures are injected before sending a command, not actual network partitions.

No multi-host process crash, failover, partition, global source budget, async cancellation, jittered production polling, or real upstream deadline compliance was verified. The comparison measures controlled duplicate work; it does not establish production throughput or latency improvement.

## 4.5.4.8 Try separating load protection from correctness

**Exercise:** Acme adds this lease around a mutable heading key but leaves writers using plain SQL update followed by cache deletion. An old reader still owns a valid lease after the writer commits. May it publish version 1 after version 2's invalidation?

**Explanation:** Yes, if publication checks only the lease token. The token proves this acquisition still owns the fill permission, not that its source snapshot survived a later invalidation. Enforce the relevant version floor or invalidate fill authority as part of the consistency protocol. Reducing duplicate loads and rejecting obsolete data are related but distinct requirements.

**Implementation variation:** Add a bounded global source permit budget and a soft-stale response policy. Test one hot key, many distinct keys, a failed owner, cancellation of one follower, and loss of coordination. Require that no stale answer exceeds the hard deadline, a departed owner cannot overwrite a successor, and a failed coordinator cannot bypass the global work limit. Explain which checks require real separate processes or a failover deployment beyond this fixture.

A stampede fix changes who may perform the expensive miss, not what counts as a correct answer. Good cache design protects the source while preserving separate rules for ownership, freshness, and the consequences of serving stale data.

## Sources

- [Redis: Distributed Locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) — single-instance token/expiry/release pattern and failover limitations; this lesson does not implement or claim Redlock guarantees.
- [Redis: Scripting with Lua](https://redis.io/docs/latest/develop/programmability/eval-intro/) — atomic ownership checks and conditional publication on the tested Redis server.
- [Python 3.13: finally clause](https://docs.python.org/3.13/reference/compound_stmts.html#finally-clause) — cleanup on return and exception paths, including how a new cleanup exception changes propagation.
- [Python 3.13: threading](https://docs.python.org/3.13/library/threading.html) — barriers, events, locks, and semaphore scope used or discussed in the local concurrency experiment.
- [Nishtala et al., Scaling Memcache at Facebook](https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final170_update.pdf) — NSDI, April 2013, section 3.2.1; documented fill-lease and waiting/stale-value mechanisms, distinct from this fixture.

Verified on: 2026-12-13

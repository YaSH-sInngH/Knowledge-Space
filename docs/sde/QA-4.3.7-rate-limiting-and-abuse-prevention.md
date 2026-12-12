<a id="topic-4-3-7"></a>
# 4.3.7 Rate limiting and abuse prevention

Alice's requests are authenticated and authorized, but a client bug submits Guide for summarization thirty-two times at once. Acme starts enough model work to exhaust its budget. Adding four API workers makes matters worse when each worker independently grants four requests: the apparent four-request allowance has become sixteen.

This page covers [4.3.7](README.md#topic-4-3-7). Start with [1.3.4](QA-1.3.4-rate-limiter.md#topic-1-3-4), which develops sliding windows and weighted token buckets, and [3.6.1](QA-3.6.1-redis-types-ttl-caching-locks-and-pubsub.md#topic-3-6-1) for Redis command atomicity and expiration. Here the problem is enforcing one shared admission policy and deciding what that policy does not protect. The workload is hypothetical; the local Redis experiment is real.

## 4.3.7.1 Choose the identity and the scarce resource

A rate limit bounds admitted work over time. A quota may additionally describe a longer allocation such as a daily paid-token budget. A concurrency limit bounds how much work is in progress simultaneously. They answer different questions: four admissions per minute can still accumulate many long-running jobs if each takes several minutes.

Acme chooses one bucket per authorized tenant and operation, initially `tenant:acme:summarize`. A bucket represents a refillable allowance. Its capacity bounds a burst; the refill rate controls sustained admission. Per-user buckets alone would allow a tenant with many users to multiply its total budget. Per-tenant buckets alone allow one user to consume the customer's shared allowance. Several limits can be justified, but they must have explicit accounting and coordination rules.

Establish tenant identity from the verified membership decision in [4.3.5](QA-4.3.5-multi-tenant-authorization.md#topic-4-3-5). Do not let callers choose an arbitrary quota key or alternate spellings to obtain fresh buckets. For unauthenticated login traffic, use separate controls before a trusted account identity exists. IP-address limits need careful proxy configuration, because accepting an arbitrary forwarded-address header allows spoofing, while shared networks can place many legitimate people behind one address.

Our example charges admitted attempts, even if work later fails or is canceled. Denials consume no allowance. This is distinct from idempotent business work: retrying one logical export may need [4.1.2's](QA-4.1.2-http-idempotency.md#topic-4-1-2) durable request identity to prevent duplicate effects. A rate limiter alone neither detects duplicate business operations nor proves a paid provider call happened only once.

## 4.3.7.2 Move the decision beside the shared state

The naive Redis sequence reads a balance, checks it in Python, and writes the new balance. Two clients can both read one token, both pass, and both write zero. Sharing the store did not make a multi-command decision atomic. The read-check-write progression in Chapter 19 explains this race; now the decision must run inside one server-side operation.

Redis executes a Lua script without interleaving other client commands during that execution. Lua is the scripting language used for these operations. Our short script loads one bucket, refills it, checks the requested cost, subtracts only when allowed, saves the state, and assigns an expiry. Keep scripts bounded because their execution blocks other server work. Atomic execution does not mean earlier script writes automatically roll back if a later command errors.

```text
API worker A --+
API worker B --+--> one Redis bucket + atomic decision
API worker C --+                |
                       admitted or rejected
```

Every worker uses the same key and policy version. The script's atomicity applies on that Redis server. It does not establish durability across failover, a cross-region global limit, or an exactly enforced financial ledger. Losing or evicting bucket state recreates a full bucket, so a policy that cannot tolerate extra allowance needs stronger state retention and failure handling.

## 4.3.7.3 Trace the balance without floating token fractions

Use a small numerical trace first: capacity is four tokens and refill is one token per second. Represent each token as 1,000 credit units and add one credit unit per elapsed millisecond. Starting credit is 4,000. A cost-three request needs 3,000, leaving 1,000. A cost-two request at the same instant needs 2,000 and fails without subtracting anything. Five hundred milliseconds later, credit is 1,500, so that same cost-two request still lacks 500; another 500 milliseconds supplies it.

In general, `interval` is the milliseconds needed to refill one token. Capacity in credit units is `capacity * interval`; cost is `cost * interval`. Elapsed milliseconds add directly to credit. The core Lua fragment is:

```lua
now = math.max(now, stamp)
credit = math.min(capacity*interval, credit + now-stamp)
local need = cost*interval
local wait = math.max(0, need-credit)
if credit >= need then
    credit = credit-need
    allowed = 1
end
```

`stamp` is the previous accounting time. Capping with `math.min` prevents inactivity from accumulating an unlimited burst. Because one credit unit refills per millisecond, `need-credit` is also the minimum additional waiting time for this cost if no other caller consumes credit. A denied request still saves the newly refilled balance and accounting timestamp; it does not charge the requested cost.

The server obtains its own time using Redis TIME, rather than trusting a caller-supplied clock. TIME is wall-clock time, not a monotonic elapsed clock. Clamping `now` to the previous timestamp prevents backward movement from subtracting credit or counting the same elapsed interval twice; a forward clock jump can still refill too early in real elapsed time. This implementation does not claim immunity to clock changes or time discrepancies after failover.

In the full script, `KEYS[1]` is the one bucket key and `ARGV[1]` through `ARGV[3]` carry capacity, interval, and cost from the Python wrapper. Lua's `tonumber` converts these textual arguments into numbers. `HMGET` reads the two hash fields together; missing credit defaults to a full bucket and a missing timestamp defaults to the current time. `HSET` saves both fields, and `PEXPIRE` attaches the millisecond lifetime. Python's `eval(BUCKET, 1, key, ...)` declares that exactly one following argument is a key; the rest are script arguments. The returned pair contains the admission flag and minimum wait, which the wrapper converts to a Boolean and integer.

The Python wrapper accepts positive integer capacity, interval, and cost, each at most one million, and rejects cost greater than capacity. No waiting time can make an oversized cost fit this bucket. The bound also keeps the stored credit arithmetic within exact integer range for Lua's numeric representation under ordinary epoch-millisecond timestamps. Configuration belongs to the server. Change the key's policy version when changing scale or capacity so old credit is not silently reinterpreted under a new policy.

## 4.3.7.4 Expire forgotten identities without granting free credit

Once the bucket has been idle long enough to refill completely, forgetting it is equivalent to reconstructing it as full. The script sets a time to live, TTL, of `capacity*interval + 1000` milliseconds on each visit. That is a conservative full-refill interval plus a small teaching margin. It retains empty or partial buckets long enough that ordinary expiration does not grant an early burst under a stable clock.

Repeated denials extend this retention. That is acceptable for this model, but attackers creating many distinct keys can still exhaust memory before TTL cleanup catches up. Bound identity length and cardinality, apply coarse ingress controls, use appropriate Redis privileges and memory policy, and monitor key growth. A TTL is not a complete memory-exhaustion defense.

A multi-dimensional design also needs a choice: if the tenant bucket passes but the user bucket fails, does the tenant still pay? Sequentially charging separate buckets gives that result unless deliberately compensated. An all-or-nothing admission needs a coordinated check before deductions. On Redis Cluster, a multi-key script also requires compatible key placement; otherwise the application cannot assume one script coordinates arbitrary keys. Our reference uses one key and makes no multi-bucket atomicity claim.

## 4.3.7.5 Tell the caller whether waiting can help

HTTP 429 means too many requests under the applicable policy. The adapter returns Retry-After as a whole number of seconds, rounded upward from the deficit. For a 500-millisecond wait, the value is `1`, not `0`. The estimate assumes no intervening competing use; it is not a reservation or a guarantee of admission at that instant. Clients should wait appropriately and avoid synchronized retry storms, often using randomized delay around their retry schedule.

HTTP 503 means the service is currently unable to handle the request. For Acme's paid summarization, a Redis connection failure returns 503 and does not start model work. Calling it 429 would falsely claim that a quota decision completed. An inexpensive public read endpoint might choose a deliberately bounded fallback instead; the choice must follow the consequence of admitting unaccounted work.

The client disables automatic Redis retries in this fixture. A timeout after script execution leaves the caller uncertain whether credit was charged, just as a lost refresh response leaves state uncertain. Repeating a mutating admission request can charge another attempt. The policy here accepts possible conservative overcharging of attempts; it is not an idempotent reservation protocol. Do not interpret a missing response as proof that the server did nothing.

## 4.3.7.6 Run shared admission and failure checks

Save the next block as `abuse_gate.py` and the fixture in the following section as `redis_fixture.py`, in one directory. Install `redis==8.2.0`, ensure Docker has `redis:7`, and run `python abuse_gate.py`. Tested with CPython 3.13.11, redis-py 8.2.0, and Redis 7.4.12. The program prints the actual server version because the image tag can move. Only features supported by the tested server are used.

```python file=abuse_gate.py
import math
import time
from concurrent.futures import ThreadPoolExecutor

import redis
from redis_fixture import RedisLab, client


BUCKET = '''
local capacity = tonumber(ARGV[1])
local interval = tonumber(ARGV[2])
local cost = tonumber(ARGV[3])
local clock = redis.call('TIME')
local now = tonumber(clock[1])*1000 + math.floor(tonumber(clock[2])/1000)
local old = redis.call('HMGET', KEYS[1], 'credit', 'stamp')
local credit = tonumber(old[1]) or capacity*interval
local stamp = tonumber(old[2]) or now
now = math.max(now, stamp)
credit = math.min(capacity*interval, credit + now-stamp)
local need = cost*interval
local allowed = 0
local wait = math.max(0, need-credit)
if credit >= need then
    credit = credit-need
    allowed = 1
end
redis.call('HSET', KEYS[1], 'credit', credit, 'stamp', now)
redis.call('PEXPIRE', KEYS[1], capacity*interval+1000)
return {allowed, wait}
'''


def admit(db, key, capacity, interval_ms, cost=1):
    if any(type(v) is not int or not 1 <= v <= 1_000_000
           for v in (capacity, interval_ms, cost)) or cost > capacity:
        raise ValueError('invalid or impossible bucket cost')
    allowed, wait = db.eval(BUCKET, 1, key, capacity, interval_ms, cost)
    return bool(allowed), int(wait)


def response(db, key, capacity=4, interval_ms=60_000, cost=1):
    try:
        allowed, wait = admit(db, key, capacity, interval_ms, cost)
    except redis.RedisError:
        return 503, {}  # dependency failed: do not admit paid work
    if allowed:
        return 200, {}
    return 429, {'Retry-After': str(max(1, math.ceil(wait / 1000)))}


def main():
    with RedisLab() as lab:
        key = 'lesson:v1:tenant:acme:summarize'
        def attempt(_):
            with client(lab.socket) as db:
                return response(db, key)[0]
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=8) as pool:
            statuses = list(pool.map(attempt, range(32)))
        assert time.monotonic() - started < 60
        assert statuses.count(200) == 4 and statuses.count(429) == 28
        assert 0 < lab.db.pttl(key) <= 241_000
        weighted = key + ':weighted'
        assert admit(lab.db, weighted, 4, 60_000, cost=3)[0]
        assert not admit(lab.db, weighted, 4, 60_000, cost=2)[0]
        assert admit(lab.db, weighted, 4, 60_000, cost=1)[0]
        try:
            admit(lab.db, weighted, 4, 60_000, cost=5)
        except ValueError:
            pass
        else:
            raise AssertionError('impossible cost accepted')
        refill = key + ':refill'
        sec, micros = lab.db.time()
        now = sec * 1000 + micros // 1000
        lab.db.hset(refill, mapping={'credit': 0, 'stamp': now - 2000})
        assert admit(lab.db, refill, 4, 1000, cost=2)[0]
        assert not admit(lab.db, refill, 4, 1000, cost=4)[0]
        expiry = key + ':expiry'
        assert admit(lab.db, expiry, 1, 50)[0]
        deadline = time.monotonic() + 3
        while lab.db.exists(expiry) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not lab.db.exists(expiry)
        print('Redis', lab.db.info('server')['redis_version'])
        lab.docker('stop', lab.name)
        assert response(lab.db, key)[0] == 503
        lab.name = None  # docker stop removed this --rm fixture
    print('shared burst, weighted cost, refill, expiry and outage checks passed')


if __name__ == '__main__':
    main()
```

The executed output reported Redis 7.4.12 and `shared burst, weighted cost, refill, expiry and outage checks passed`. Thirty-two calls use separate clients against one key; exactly four receive 200 and twenty-eight receive 429 before a new token can refill. The test's sixty-second elapsed guard makes that timing assumption explicit. A weighted cost-three admission leaves one token; a denied cost-two call does not consume it, so a later cost-one call succeeds.

The refill check seeds an earlier timestamp in this disposable fixture to exercise elapsed accounting without a long sleep. The expiration check observes actual key disappearance with a three-second polling guard, which is a test budget rather than a general expiration-latency guarantee. Stopping the fixture server then produces 503 rather than admission. No HTTP server is involved: the adapter returns status/header values for inspection. The experiment does not measure production throughput, distributed failover, or an upstream provider's quota behavior.

## 4.3.7.7 Keep fixture access separate from deployment access

This helper starts one disposable Redis server with networking disabled and persistence disabled. A temporary Unix socket is shared with the host. Its permissive local socket access is a teaching convenience for a trusted machine, not a production access-control policy. The helper removes only its uniquely named container and temporary directory. It does not flush an existing Redis database.

```python file=redis_fixture.py
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry


def client(socket):
    return redis.Redis(unix_socket_path=str(socket), decode_responses=True,
                       protocol=2, socket_timeout=2, socket_connect_timeout=2,
                       retry=Retry(NoBackoff(), 0))


class RedisLab:
    def __enter__(self):
        self.name = 'sde-abuse-' + secrets.token_hex(5)
        self.directory = tempfile.TemporaryDirectory(prefix='redis-auth-')
        directory = Path(self.directory.name)
        directory.chmod(0o777)
        self.socket = directory / 'redis.sock'
        try:
            self.docker('run', '--rm', '-d', '--network', 'none',
                        '--label', 'textbook.lesson=4.3', '--name', self.name,
                        '-v', f'{directory}:/fixture', 'redis:7',
                        'redis-server', '--port', '0', '--save', '',
                        '--appendonly', 'no', '--unixsocket', '/fixture/redis.sock',
                        '--unixsocketperm', '777')
            self.db = client(self.socket)
            deadline = time.monotonic() + 10
            while True:
                try:
                    self.db.ping()
                    return self
                except redis.ConnectionError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.05)
        except BaseException:
            self.__exit__(None, None, None)
            raise

    def docker(self, *args):
        result = subprocess.run(['docker', *args], capture_output=True,
                                text=True, timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return result.stdout.strip()

    def __exit__(self, *unused):
        if hasattr(self, 'db'):
            self.db.close()
        try:
            if self.name:
                self.docker('rm', '-f', self.name)
        finally:
            self.directory.cleanup()
```

A real deployment needs connection lifecycle ownership, access control, protected transport where applicable, bounded timeouts, and an explicit policy for state loss. The example's short-lived per-attempt clients make the shared-state test obvious; application workers would normally reuse appropriately managed connection pools rather than establish a new client for every request.

## 4.3.7.8 Protect what request counts cannot measure

The admission bucket is only one gate. A semaphore, a limited set of permits held while work is active, can constrain concurrent model calls. A process-local semaphore is multiplied by worker and replica counts; a shared concurrency lease requires careful handling of expiry, paused workers, and release. Queue length and deadlines also need bounds, otherwise rate-limited requests can accumulate as unbounded waiting work.

For GenAI endpoints, cap input bytes, parsed document size, retrieved context, output-token limits, tool calls, and execution time. One request can otherwise cost far more than another. Weighted admission can estimate that cost, but generated output and provider billing may differ from the estimate. A hard monetary budget needs an authoritative reservation and settlement design: reserve an upper bound before work, reconcile actual usage once, release unused allowance under defined failure rules, and relate retries to a durable operation identity. The volatile bucket is not that ledger.

Monitor rejected/admitted counts, dependency errors, waiting work, active operations, latency, and cost by authorized customer and operation. Keep labels bounded and avoid putting raw tokens, prompts, or attacker-controlled unique strings into metric labels. Investigate both abuse and accidental clients; a correct 429 response does not by itself tell you whether the policy is fair or suitably sized.

## 4.3.7.9 Try adding a second scarce resource

**Exercise:** Four accepted jobs each run for five minutes. The tenant's bucket refills one token every minute. Why can active jobs exceed four, and which additional control is needed?

**Explanation:** Capacity four bounds the immediate burst, while refill permits later starts before earlier jobs finish. A separate in-progress limit must hold a permit for the work's lifetime. Its scope must match the intended shared boundary across workers. A queue can absorb waiting only if its length and deadlines are also bounded; moving excess work into an unlimited queue does not remove the overload.

**Implementation variation:** Design tenant and user admission with all-or-nothing charging, then add an idempotent cost reservation for one summarization operation. State whether retries count as new traffic, whether they create a new reservation, and what happens after an uncertain Redis or database response. Test simultaneous callers, user denial without tenant deduction, dependency failure, and a provider response arriving after the client disconnects. Explain which component enforces each limit instead of calling the whole system “rate limited.”

Authorization determines whether a request is allowed in principle; admission determines whether the system can afford to begin it now. Reliable abuse prevention preserves that distinction while bounding the work, waiting, and cost that one accepted request can create.

## Sources

- [Redis: Scripting with Lua](https://redis.io/docs/latest/develop/programmability/eval-intro/) — atomic script execution, blocking consequences, and the server-side decision mechanism.
- [Redis TIME](https://redis.io/docs/latest/commands/time/) and [Redis PEXPIRE](https://redis.io/docs/latest/commands/pexpire/) — server wall-clock readings and millisecond key expiration used on Redis 7.4.12.
- [redis-py connection reference](https://redis.readthedocs.io/en/stable/connections.html) — documentation identifying 8.2.0 when checked; Unix sockets, client lifecycle, timeout, and retry configuration.
- [RFC 6585, section 4: 429 Too Many Requests](https://www.rfc-editor.org/rfc/rfc6585.html#section-4) and [RFC 9110: Retry-After](https://www.rfc-editor.org/rfc/rfc9110.html#name-retry-after) — April 2012 and June 2022; rejection and retry-delay semantics.
- [OWASP Denial of Service Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Denial_of_Service_Cheat_Sheet.html) — layered resource limits and application-level overload prevention beyond request counts.

Verified on: 2026-12-13

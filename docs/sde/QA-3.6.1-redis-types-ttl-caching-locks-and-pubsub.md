<a id="topic-3-6-1"></a>
# 3.6.1 Redis types, TTL, caching, locks, and pub/sub

Every person opening the same document makes the backend fetch its heading, permissions, and processing state again. When a popular guide is shared across a business, many requests repeat the same work. The service also needs to show processing progress and avoid asking several workers to rebuild the same preview.

A fast shared store sounds like one answer to all three problems. But a missing cached heading, a missing lock, and a missed processing notification have different consequences. We will follow a hypothetical document service as those consequences force us to distinguish storage, expiration, coordination, and messaging.

## 3.6.1.1 Give each repeated question an explicit key

Redis is a server that stores values under keys and offers operations on several data structures. Clients send commands over a connection; Redis keeps the working dataset in memory. Persistence and replication are configurable, so “in memory” does not mean “incapable of persistence.” Our disposable experiment intentionally disables persistence and uses one server.

Start with a cached document heading. The authoritative record is the record whose committed value the system treats as the source of truth; initially that remains in the document database. Redis stores a replaceable copy. A hit means the requested copy exists; a miss means the application must fetch or compute it.

The key must identify the question fully. For document 7 in business 1/location 10, we use a fixture key ending in `doc:1:10:7`. Scope matters after [3.5.3's location migration](QA-3.5.3-defend-your-business-to-location-scoped-migration.md#topic-3-5-3): omitting location can return the wrong representation. If the value varies by user permissions, locale, processing version, or model version, those dimensions need an explicit strategy too.

A key is not an authorization check. Authenticate and authorize the request independently before returning a cached private value. If a user loses access, the existence of a cached value must not grant it back.

Redis strings are sequences of bytes, not necessarily human language. A string can hold a serialized JSON object. JSON is a text format for objects, arrays, numbers, and other simple values. In our fixture it holds `{"title":"Guide","version":1}`. The Python client uses `decode_responses=True` so textual replies become Python strings; `json.loads` converts the JSON text into a Python dictionary.

## 3.6.1.2 Build a cache, then watch it become stale

The simplest cache-aside reader asks Redis first and consults the source only on a miss. This is the core fragment from the complete program:

```python
cached = client.get(key)
if cached is not None:
    return json.loads(cached)
reads += 1
value = dict(source['1:10:7'])
client.set(key, json.dumps(value), ex=30)
return value
```

`reads` counts source reads in this controlled test. Check `is not None`, rather than truthiness: an empty stored string is still a present value. `dict(...)` copies the fixture's source record so later source replacement cannot accidentally mutate the cached Python object. `json.dumps` serializes that value for storage.

The first request misses, increments `reads` from 0 to 1, and stores version 1. The next request returns version 1 without another source read. Now edit the source to version 2. Redis still returns version 1, because changing a database row does not inform a separate store automatically. Deleting the cache key invalidates that copy; the following miss fetches version 2 and increments `reads` to 2.

```text
request -> Redis GET -> hit  -> decode copy -> response
                    |
                    +-> miss -> source read -> Redis SET
                                      |
                                      +---------------> response
```

The source-to-Redis arrow is another write, with its own failure possibilities. This serial example does not solve concurrent invalidation races; [3.6.2](QA-3.6.2-redis-vs-postgres-for-caching.md#topic-3-6-2) develops those next.

`ex=30` supplies a time to live, or TTL: the key expires after 30 seconds unless another operation changes that state. Setting value and expiration in one SET avoids a crash gap between writing the value and adding an expiry. A TTL limits how long that particular cached write remains eligible to be read. It does not prove the source was current when the value was loaded, and it does not guarantee exactly 30 seconds of service-level staleness if an old source read can refill it later.

A plain SET replacement removes the existing expiration unless an expiry or supported TTL-preservation option is supplied. The test demonstrates this: a timed value is replaced without `ex`, and `TTL` returns -1, meaning the key exists without an expiration. After forced expiry it returns -2, meaning the key is absent. Commands that mutate an existing structure can have different expiration behavior; inspect the command rather than assuming every write resets or preserves TTL identically.

Expiration is not eviction. Expiration makes a key unavailable because its deadline passed. Eviction removes keys according to a memory-pressure policy. Under `noeviction`, memory pressure can instead reject writes that need more space. A cache reader must tolerate absence before the nominal TTL, and a writer must handle Redis errors. Never silently treat a cache write failure as a failure of an already committed source transaction.

## 3.6.1.3 Let the next operation choose the data structure

A JSON string is convenient when the backend always reads the whole heading record. The next request is different: a worker updates only the processing state. A Redis hash stores named fields under one key, allowing `HSET` and `HGET` to update and fetch individual fields. It resembles a small record, not a relational table with joins and foreign keys.

The fixture writes `state=ready` and `version=2` to a hash. `HGET` for `state` returns `ready`. These are separate commands from the cached JSON write; changing the hash does not automatically update the JSON string. Choosing a structure does not eliminate the need to identify which representation is authoritative.

When two documents need processing in order, a list gives an ordered sequence. `RPUSH` appends `doc7` then `doc8`; `LPOP` removes `doc7` from the opposite end. That is first-in, first-out behavior. But a worker that crashes after popping has already removed its item. A list used this way is not an acknowledged job queue. Reliable processing needs a recovery protocol or a more suitable queue abstraction.

To count distinct readers, use a set: adding `alice`, `alice`, and `bob` stores two unique members. It does not preserve the order of visits. To rank popular previews, use a sorted set, whose members have numeric scores. With scores `doc7=2` and `doc8=5`, a descending range returns `doc8` first. A score is data you maintain, not evidence of a global ranking policy.

Finally, processing changes may need to remain available after a consumer disconnects. A stream stores entries with IDs and fields; the test appends a document/version event and later reads it back by range. Streams also offer consumer-group mechanisms for tracking delivery and acknowledgments. Retention, pending-entry recovery, duplicate handling, and persistence configuration still determine the reliability of a real processing system.

| Structure | Question in this service | What it does not supply by itself |
|---|---|---|
| String | What is the cached heading? | Automatic source synchronization |
| Hash | What is this job's state field? | Relational constraints |
| List | Which item was queued first? | Crash-safe acknowledgment |
| Set | Which readers are distinct? | Visit order |
| Sorted set | Which document has the highest score? | Automatic score maintenance |
| Stream | Which retained events can I read? | Exactly-once business effects |

These six structures are the scope of this experiment, not a claim that newer Redis releases provide only six types. Check server and deployment support before choosing newer features.

## 3.6.1.4 Stop a herd of rebuilders without trusting an expired owner

If a popular preview disappears, many requests may miss together and all rebuild it. This is a cache stampede: duplicated work triggered by shared absence. A short-lived coordination key can let one worker attempt the rebuild while others wait briefly, serve an allowed stale copy, or return a controlled response.

A plausible but broken acquisition does GET, decides the key is absent, and then SETs it. Two workers can both observe absence. Use one conditional command instead:

```python
token_a = secrets.token_hex(16)
acquired = client.set(lease, token_a, nx=True, px=10000)
```

`nx=True` means set only if the key does not exist. `px=10000` sets a ten-second expiry in the same command. The random token identifies this acquisition. A successful reply means this server accepted it; a timeout can leave the client uncertain whether the write happened.

This is a lease: permission that expires. Suppose A acquires it, pauses longer than the deadline, and B acquires the now-absent key. If A resumes and blindly deletes the key, it deletes B's lease. Release must compare the stored token and delete only on a match, as one indivisible server operation.

The reference uses a short Lua script through `EVAL`. Lua is the scripting language Redis supports for server-side operations. `KEYS[1]` supplies the lease key; `ARGV[1]` supplies the releasing token. The script checks GET and conditionally executes DEL without another command interleaving between those steps. Keep scripts short because their execution blocks other server work. Atomic execution is not transaction rollback for arbitrary script errors.

The test forces A's expiry, gives B the lease, and attempts release with A's token. The script returns 0 and B's token remains. B's own release returns 1.

That prevents an obsolete release, but A can still perform work after its lease expires. A random token is not a fencing token: a monotonically increasing ownership number that the protected resource checks to reject older owners. For correctness-sensitive external effects, use a resource-enforced version or fencing protocol, database constraints, or another coordination design appropriate to the resource. A best-effort preview rebuild and a financial transfer do not justify the same lock assumptions.

This fixture tests one server. It does not establish safe ownership across Redis failover, network partitions, or paused workers. Replication behavior can allow ownership to be lost or duplicated under failures. Separate disposable cache data from coordination state whose eviction or loss would violate a requirement.

## 3.6.1.5 Send a notification, then disconnect the listener

The UI wants to know a preview changed. Publish/subscribe, often shortened to pub/sub, sends messages to currently subscribed listeners on a named channel. A publisher does not address a particular worker; every matching subscriber can receive the event.

In our test, publishing before subscription reports zero listeners. After the subscriber receives its subscription acknowledgment, a new publish reaches it. The acknowledgment matters: sending SUBSCRIBE and immediately publishing from another connection without waiting can race subscription establishment.

Closing and reopening the subscription does not replay the earlier event. Redis Pub/Sub has at-most-once delivery: a message may arrive once or not at all, with no retained redelivery to repair a disconnect. Use it as a hint to refresh state when missed hints are acceptable. Reconnecting clients must reconcile from the authoritative state rather than assuming they heard every transition.

The stream entry, by contrast, remains readable in the fixture after the pub/sub connection closes. That observation distinguishes retained data from a live notification. It does not prove crash durability, because this server has persistence disabled, nor does an entry ID prove the consumer completed a business operation.

## 3.6.1.6 Run the complete experiment

Executed here with CPython 3.13.11, Redis 7.4.7, and redis-py 5.3.1. The Python package is installed as `redis`; redis-py is its common project name. Use a disposable local directory and server. Only the fixture's known prefixed keys are deleted; no database-wide flush is used.

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install 'redis==5.3.1'
mkdir -m 777 redis-socket
docker run --rm -d --network none --name redis-lesson \
  -v "$PWD/redis-socket:/sockets" redis:7-alpine \
  redis-server --port 0 --unixsocket /sockets/redis.sock \
  --unixsocketperm 777 --save '' --appendonly no
export LESSON_REDIS_SOCKET="$PWD/redis-socket/redis.sock"
```

Wait until the socket is ready. The server publishes no TCP port and has no container network; the writable socket directory is a disposable local convenience, not a shared-service access policy. The image tag may resolve to a later patch, so the script prints the actual server version. Stop and remove the server with `docker stop redis-lesson` after the exercises; persistence is disabled intentionally.

Save the helper below as `redis_lab.py`. Socket timeouts bound connection and response waits. `wait_absent` polls with a monotonic clock, which measures elapsed time independently of changes to the wall clock. Its three-second budget is a test guard, not a Redis expiration guarantee.

```python file=redis_lab.py
import os
import time
import redis

def connect():
    return redis.Redis(
        unix_socket_path=os.environ['LESSON_REDIS_SOCKET'],
        decode_responses=True, socket_timeout=2,
        socket_connect_timeout=2,
    )

def wait_absent(client, key):
    deadline = time.monotonic() + 3
    while client.exists(key):
        if time.monotonic() >= deadline:
            raise AssertionError('key did not expire within the test budget')
        time.sleep(0.005)
```

Save the next block beside it as `redis_check.py` and run `.venv/bin/python redis_check.py`. Read its cache operations first, the structure checks second, and the lease and subscription transitions last; each is the mechanism developed above.

```python file=redis_check.py
import json
import secrets
from redis_lab import connect, wait_absent

PREFIX = 'lesson:3.6.1:'
RELEASE = '''
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
else
    return 0
end
'''

with connect() as client:
    print('Redis', client.info('server')['redis_version'])
    # Only remove this lesson's known fixture keys.
    names = ['doc:1:10:7','meta','queue','readers','ranking','events','lease','ttl']
    client.delete(*(PREFIX + name for name in names))
    key = PREFIX + 'doc:1:10:7'
    source = {'1:10:7': {'title': 'Guide', 'version': 1}}
    reads = 0
    def read_document():
        global reads
        cached = client.get(key)
        if cached is not None:
            return json.loads(cached)
        reads += 1
        value = dict(source['1:10:7'])
        client.set(key, json.dumps(value), ex=30)
        return value
    assert read_document()['version'] == 1
    assert read_document()['version'] == 1 and reads == 1
    source['1:10:7'] = {'title': 'Revised', 'version': 2}
    assert read_document()['version'] == 1
    client.delete(key)
    assert read_document()['version'] == 2 and reads == 2
    client.hset(PREFIX+'meta', mapping={'state':'ready','version':2})
    assert client.hget(PREFIX+'meta','state') == 'ready'
    client.rpush(PREFIX+'queue','doc7','doc8')
    assert client.lpop(PREFIX+'queue') == 'doc7'
    assert client.sadd(PREFIX+'readers','alice','alice','bob') == 2
    assert client.scard(PREFIX+'readers') == 2
    client.zadd(PREFIX+'ranking', {'doc7':2, 'doc8':5})
    assert client.zrevrange(PREFIX+'ranking',0,0) == ['doc8']
    event_id = client.xadd(PREFIX+'events', {'doc':'7','version':'2'})
    assert client.xrange(PREFIX+'events')[0][0] == event_id
    ttl_key = PREFIX+'ttl'
    client.set(ttl_key, 'old', ex=30)
    client.set(ttl_key, 'replacement')
    assert client.ttl(ttl_key) == -1
    client.pexpire(ttl_key, 40)
    wait_absent(client, ttl_key)
    assert client.ttl(ttl_key) == -2
    lease = PREFIX+'lease'
    token_a, token_b = secrets.token_hex(16), secrets.token_hex(16)
    assert client.set(lease, token_a, nx=True, px=10000)
    assert not client.set(lease, token_b, nx=True, px=10000)
    client.pexpire(lease,1)  # Force the expiry boundary for this experiment.
    wait_absent(client,lease)
    assert client.set(lease, token_b, nx=True, px=10000)
    assert client.eval(RELEASE,1,lease,token_a) == 0
    assert client.get(lease) == token_b
    assert client.eval(RELEASE,1,lease,token_b) == 1
    channel = PREFIX+'changes'
    assert client.publish(channel,'before subscription') == 0
    with client.pubsub() as subscriber:
        subscriber.subscribe(channel)
        acknowledgement = subscriber.get_message(timeout=2)
        assert acknowledgement['type'] == 'subscribe'
        assert client.publish(channel,'version=2') == 1
        message = subscriber.get_message(timeout=2)
        assert message['type'] == 'message' and message['data'] == 'version=2'
    with client.pubsub() as reconnected:
        reconnected.subscribe(channel)
        assert reconnected.get_message(timeout=2)['type'] == 'subscribe'
        assert reconnected.get_message(timeout=0.1) is None
    assert client.xrange(PREFIX+'events')[0][0] == event_id
    client.delete(*(PREFIX + name for name in names))
    print('cache stale until invalidated; six types; TTL reset/expiry; token-safe release; pubsub no replay; stream retained')
```

The executed assertions confirmed a source read avoided on a hit, stale data until invalidation, six structure behaviors, removal of TTL by plain SET, expiry, rejection of an obsolete release token, live pub/sub delivery without replay, and retention of the stream entry. These are local correctness observations. They do not measure throughput, latency under load, memory-pressure behavior, failover, or crash recovery.

## 3.6.1.7 Try choosing what may be lost

A teammate wants to put cached previews, rebuild leases, and the only copy of pending payment work into the same Redis instance with a policy that evicts any key under pressure. Which losses are recoverable?

A preview can be recomputed if the source and compute budget remain available. Losing a lease can admit another worker while the original still runs. Losing the only pending payment record can lose business work entirely. Therefore a single “Redis is fast” justification cannot establish the right memory, persistence, and recovery policy for all three.

For an implementation variation, replace the token-checked release with DEL in the expiry test. Predict the failure before running it: A's release removes B's token. Restore the script, then add a check that publication during a deliberate disconnection is not replayed after reconnect. Explain why a reconnecting UI must fetch the current version even when its notification channel appears healthy.

Redis becomes useful when a key's meaning and loss policy are explicit. The same speed that makes a cached copy cheap does not make its contents current, its lease permanent, or its notifications durable.

## Sources

- [Redis: Data Types](https://redis.io/docs/latest/develop/data-types/) — supported structure families; this experiment uses the classic six structures available on Redis 7.4.
- [Redis: SET](https://redis.io/docs/latest/commands/set/) — NX, expiry options, and replacement semantics; examples restrict themselves to options available on the tested server.
- [Redis: EXPIRE](https://redis.io/docs/latest/commands/expire/) — expiry behavior and interaction with value-changing commands.
- [Redis: Key Eviction](https://redis.io/docs/latest/develop/reference/eviction/) — memory policies and distinction from expiration.
- [Redis: Distributed Locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) — conditional acquisition, ownership tokens, checked release, and single-instance/failover limitations.
- [Redis: Pub/Sub](https://redis.io/docs/latest/develop/pubsub/) — subscription behavior and at-most-once delivery.
- [Redis: Streams](https://redis.io/docs/latest/develop/data-types/streams/) — retained entries, consumer groups, and acknowledgment mechanisms.
- [Redis: Persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) — persistence choices and their limitations; disabled in this fixture.

Verified on: 2026-12-12

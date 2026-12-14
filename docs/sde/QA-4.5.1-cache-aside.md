<a id="topic-4-5-1"></a>
# 4.5.1 Cache-aside

Every dashboard refresh asks Acme's database for Guide's heading. The result is usually unchanged, but each request still acquires a connection, runs a query, and transfers the same small answer. Keeping a copy can remove repeated work. The moment Guide is edited, however, that copy becomes a different kind of responsibility: someone must decide whether it is still acceptable to use.

This hypothetical service develops [4.5.1](README.md#topic-4-5-1). [3.6.2](QA-3.6.2-redis-vs-postgres-for-caching.md#topic-3-6-2) distinguished database page caching, projections, and external result caches. Here we build the application's on-demand read path, called cache-aside: the application checks a cache and loads the authoritative source itself when needed. Use [4.3.5](QA-4.3.5-multi-tenant-authorization.md#topic-4-3-5) for trusted tenant context and [4.3.7](QA-4.3.7-rate-limiting-and-abuse-prevention.md#topic-4-3-7) for bounding source demand during failure.

## 4.5.1.1 Cache an answer to a fully specified question

A cache hit means a usable cached answer was found. A miss means the application must obtain or reconstruct one. Neither says whether that answer is authorized or current enough for this operation. Our source remains a SQLite table; Redis stores disposable heading representations.

Guide is Acme's document 7; Beta's document 7 is Private. A key containing only 7 asks an incomplete question. The reference builds a namespace and a structured identity:

```python
return 'heading:v1:' + json.dumps([tenant, document], separators=(',', ':'))
```

The prefix identifies the heading representation and schema revision. JSON, JavaScript Object Notation, encodes the tenant and document as an array so delimiters inside an identifier cannot accidentally make two different tuples look alike. Compact separators avoid cosmetic whitespace variation. If the answer later varies by language, representation revision, or another input, that dimension must join the identity or be handled by another explicit strategy.

A key is not proof of permission. The reference checks current trusted fixture membership before any cache lookup. Alice cannot access Beta simply because Private is already cached. A real repository must additionally enforce any within-tenant document visibility; the fixture deliberately allows all documents in an authorized tenant. Cache only fields the caller may receive, and keep mutable authorization separate from a reusable display heading.

For a generated summary, the question can include source revision, model and prompt configuration, retrieval inputs, and an authorization boundary. Reusing a result based only on similar prompt text can return a different customer's answer or an answer based on obsolete documents. Cache identity comes from the meaning of the computation, not from how convenient a key is to type.

## 4.5.1.2 Let one request populate the next request's answer

Start with Redis empty and source row `(acme,7,Guide,1)`. Alice's first request misses, loads the row, constructs `{title: Guide, version: 1}`, serializes it, and writes a bounded-lifetime copy. The second request parses that copy and avoids the source query. The test's source-read counter stays at one.

```text
authorize -> cache lookup -> usable hit -> return heading
                  |
                 miss
                  v
             source query -> optional cache fill -> return
```

The application owns both arrows after the miss. A read-through abstraction can put that loading behind a cache interface; cache-aside leaves it in application code. Neither naming choice creates an automatic transaction with the source.

Redis GET returns None when no key exists. Test that absence explicitly. The subsequent JSON envelope distinguishes a found record from a known missing document. The partial decision is:

```python
if raw is not None:
    usable, data = self.decode(raw)
    if usable:
        return data
```

`usable` says the representation matched the expected schema. `data` may legitimately be None for a negatively cached absence. Returning two values avoids confusing that answer with an unusable or missing cache entry. An empty title is also valid: its string is empty, but its document still exists.

The GET error branch is another partial fragment from `read`:

```python
try:
    raw = self.cache.get(key)
except (redis.RedisError, UnicodeDecodeError):
    self.cache_faults += 1
    raw = None
```

Assigning None deliberately enters the ordinary miss path. In the byte-corruption test, a cached `b'\xff'` fails UTF-8 decoding, triggers one authoritative read, and is replaced by a valid envelope. The next request hits that reconstructed entry without another source read.

The decoder accepts only the defined envelope fields and exact value types. A corrupted or old-format value becomes a miss, not an application success built from unchecked data. Corruption can fail even before JSON parsing: this client decodes Redis bytes as UTF-8 inside GET, so invalid bytes raise UnicodeDecodeError there. The GET boundary catches that specific exception alongside Redis errors and reloads from the source; it does not catch arbitrary application exceptions. The source can reconstruct the answer and replace the unusable entry. The reference does not delete the key in a separate cleanup step because an unrelated writer could replace it between the failed decode and deletion; reconstruction is sufficient for this bounded demonstration.

## 4.5.1.3 Remember absence without turning errors into absence

Repeated requests for missing document 99 can also repeat work. Negative caching stores the fact that an authorized lookup found nothing. Our envelope is `{'state':'missing'}` with a shorter two-second lifetime, versus thirty seconds for a found heading. Those are illustrative policy values, not universal defaults.

The first miss for 99 runs SQL and stores the missing marker. The second returns None without another source read. If document 99 is created before expiry, the marker can hide it temporarily unless the creation path invalidates it. This is a freshness decision, and the shorter lifetime merely reduces one window.

Do not turn a source timeout, permission failure, or invalid input into “not found.” A cache fill is permitted only after a completed authoritative lookup establishes the result. Our test drops the fixture table and verifies the SQL error propagates rather than creating a missing marker. At the web boundary, a genuine absent visible resource can become HTTP 404; a source outage should be handled as an operational failure rather than falsely claiming absence.

Negative caching also needs bounded identity size and cardinality. An attacker generating endless random IDs can create many distinct short-lived entries. Bound input, memory, and admission; time to live, TTL, is not by itself an abuse-prevention policy. [4.5.2](README.md#topic-4-5-2) will examine expiry semantics in detail.

## 4.5.1.4 Keep cache failure separate from source failure

For a reconstructible display heading, a Redis read error can be treated as a miss if source capacity and the request deadline allow fallback. A Redis write error after a successful source read should not erase that successful answer. The construction fragment is:

```python
try:
    self.cache.set(key, json.dumps(envelope), ex=2 if data is None else 30)
except redis.RedisError:
    self.cache_faults += 1
return data
```

SET stores the value and expiry together. The application records a cache fault and returns the already obtained source answer. This prototype treats redis.RedisError subclasses as a degraded-cache signal; production telemetry should distinguish transport failure from authentication, wrong-type, or command errors requiring operator correction. The test injects a write timeout to exercise this decision; it does not pretend a timeout proves the write never reached Redis. A later attempt must tolerate either outcome.

This fallback policy can be dangerous at scale. With illustrative request rate Q and hit fraction h, one source read per miss gives approximately `Q*(1-h)` source reads. Losing a 90% hit cache moves demand from about one tenth of Q to Q under those assumptions. That arithmetic is not a measured result. Use bounded source concurrency, admission, cache timeouts, total deadlines, and a deliberate degraded response when the source cannot safely absorb misses.

Monitor errors separately from ordinary misses and schema-invalid entries. A superficially healthy hit fraction can hide long miss latency or a source overload during cache loss. Record source-read rate, cache-fill failures, payload size, and completion latency as well as hit fraction. Avoid putting raw private document text or unbounded cache-key values into logs and metric labels.

## 4.5.1.5 Edit Guide and discover the consistency boundary

The fixture updates the source to `(Revised,2)` but leaves the cached heading untouched. Alice still receives version 1. This is expected for this read path: the cache was not notified by the SQL commit. Deleting the key makes the next request load version 2.

That sequential deletion demonstrates the basic lifecycle, not a complete invalidation protocol. [3.6.2](QA-3.6.2-redis-vs-postgres-for-caching.md#topic-3-6-2) already showed a paused old reader recreating stale state after a writer deletes. [4.5.3](README.md#topic-4-5-3) will develop a version-aware alternative. Multiple misses also compute independently here; [4.5.4](README.md#topic-4-5-4) addresses the resulting burst of source work.

Choose the cached representation's freshness policy from its consequence. A briefly outdated heading may be acceptable while a current permission or account-balance check is not. If an operation requires current authoritative state, bypass this cache or use a protocol proving the required version. Successful serialization and a positive TTL do not establish that proof.

## 4.5.1.6 Run the read-path checks

Save `cache_aside.py` and the helper in the next section as `redis_fixture.py` in one directory. Install `redis==8.2.0`, ensure Docker has `redis:7`, and run `python cache_aside.py`. Executed with CPython 3.13.11, SQLite 3.45.1, and Redis 7.4.12. The server tag can move, so the script prints its actual version. The membership map is trusted fixture state, not a production authentication adapter.

```python file=cache_aside.py
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile

import redis
from redis_fixture import RedisLab


class Headings:
    def __init__(self, cache, path):
        self.cache, self.path = cache, path
        self.members = {('alice', 'acme'), ('bob', 'beta')}
        self.source_reads = self.cache_reads = self.cache_faults = 0

    @staticmethod
    def key(tenant, document):
        return 'heading:v1:' + json.dumps([tenant, document], separators=(',', ':'))

    @staticmethod
    def decode(raw):
        try:
            value = json.loads(raw)
            if value == {'state': 'missing'}:
                return True, None
            if type(value) is dict and set(value) == {'state', 'data'}:
                data = value['data']
                if (value['state'] == 'found' and type(data) is dict
                        and set(data) == {'title', 'version'}
                        and type(data['title']) is str
                        and type(data['version']) is int and data['version'] > 0):
                    return True, data
        except (ValueError, TypeError):
            pass
        return False, None

    def read(self, subject, tenant, document):
        if (subject, tenant) not in self.members:
            raise PermissionError('tenant not authorized')
        key = self.key(tenant, document)
        self.cache_reads += 1
        try:
            raw = self.cache.get(key)
        except (redis.RedisError, UnicodeDecodeError):
            self.cache_faults += 1
            raw = None
        if raw is not None:
            usable, data = self.decode(raw)
            if usable:
                return data
        self.source_reads += 1
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT title,version FROM documents WHERE tenant=? AND id=?',
                             (tenant, document)).fetchone()
        data = None if row is None else {'title': row[0], 'version': row[1]}
        envelope = {'state': 'missing'} if data is None else {'state': 'found', 'data': data}
        try:
            self.cache.set(key, json.dumps(envelope), ex=2 if data is None else 30)
        except redis.RedisError:
            self.cache_faults += 1
        return data


class WriteUnavailable:
    def __init__(self, client):
        self.get = client.get

    def set(self, *args, **kwargs):
        raise redis.TimeoutError('injected cache write timeout')


class ReadUnavailable:
    def __init__(self, client):
        self.set = client.set

    def get(self, *args, **kwargs):
        raise redis.ConnectionError('injected cache read failure')


def main():
    with tempfile.TemporaryDirectory() as directory, RedisLab() as lab:
        path = Path(directory) / 'source.db'
        with closing(sqlite3.connect(path)) as db:
            db.executescript('''
                CREATE TABLE documents(tenant TEXT,id INTEGER,title TEXT,version INTEGER,
                                       PRIMARY KEY(tenant,id));
                INSERT INTO documents VALUES ('acme',7,'Guide',1),('beta',7,'Private',1),
                                             ('acme',8,'',1);
            ''')
        service = Headings(lab.db, path)
        assert service.read('alice', 'acme', 7) == {'title': 'Guide', 'version': 1}
        assert service.read('alice', 'acme', 7)['title'] == 'Guide'
        assert service.source_reads == 1
        assert service.read('bob', 'beta', 7)['title'] == 'Private'
        before = service.cache_reads
        try:
            service.read('alice', 'beta', 7)
        except PermissionError:
            pass
        else:
            raise AssertionError('cross-tenant read permitted')
        assert service.cache_reads == before
        assert service.read('alice', 'acme', 8)['title'] == ''
        before = service.source_reads
        assert service.read('alice', 'acme', 99) is None
        assert service.read('alice', 'acme', 99) is None
        assert service.source_reads == before + 1
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute("UPDATE documents SET title='Revised',version=2 WHERE tenant='acme' AND id=7")
        assert service.read('alice', 'acme', 7)['version'] == 1
        lab.db.delete(service.key('acme', 7))
        assert service.read('alice', 'acme', 7)['version'] == 2
        lab.db.set(service.key('acme', 7), '{broken', ex=30)
        assert service.read('alice', 'acme', 7)['version'] == 2
        lab.db.set(service.key('acme', 7), b'\xff', ex=30)
        before = service.source_reads
        faults = service.cache_faults
        assert service.read('alice', 'acme', 7) == {'title': 'Revised', 'version': 2}
        assert service.source_reads == before + 1
        assert service.cache_faults == faults + 1
        assert service.read('alice', 'acme', 7)['version'] == 2
        assert service.source_reads == before + 1  # reconstructed entry is usable
        lab.db.delete(service.key('acme', 7))
        degraded = Headings(WriteUnavailable(lab.db), path)
        assert degraded.read('alice', 'acme', 7)['version'] == 2
        assert degraded.cache_faults == 1
        read_degraded = Headings(ReadUnavailable(lab.db), path)
        assert read_degraded.read('alice', 'acme', 7)['version'] == 2
        assert read_degraded.cache_faults == 1 and read_degraded.source_reads == 1
        lab.db.delete(service.key('acme', 7))
        with closing(sqlite3.connect(path)) as db:
            db.execute('DROP TABLE documents')
        try:
            degraded.read('alice', 'acme', 7)
        except sqlite3.OperationalError:
            pass
        else:
            raise AssertionError('source failure converted to absence')
        service.members.remove(('alice', 'acme'))
        before = service.cache_reads
        try:
            service.read('alice', 'acme', 8)  # this heading was cached earlier
        except PermissionError:
            pass
        else:
            raise AssertionError('revoked member served cached content')
        assert service.cache_reads == before
        print('Redis', lab.db.info('server')['redis_version'])
    print('hit/miss, tenant isolation, empty title, negative cache, stale edit, corrupt value, fault checks passed')


if __name__ == '__main__':
    main()
```

The executed result reported Redis 7.4.12 and `hit/miss, tenant isolation, empty title, negative cache, stale edit, corrupt value, fault checks passed`. Both malformed JSON and invalid UTF-8 are placed in the actual Redis key. The invalid-byte case asserts one extra source read, one cache fault, and a usable reconstructed hit. The write timeout and read failure are injected adapters around the real Redis client, exercising both fallback directions. The source failure is an actual SQL error in the temporary database. Removing Alice's membership also prevents access to a previously cached heading without a cache lookup. No throughput, web middleware, model-provider caching, concurrent fill, or network-partition behavior was tested.

## 4.5.1.7 Contain the local server

This helper starts its own uniquely named container with networking and persistence disabled, then uses a temporary Unix socket. Permissive socket access is a convenience for a trusted local test machine, not a production access policy. It removes only its own container and directory. Later pages reuse this exact helper; they state that dependency instead of repeating it.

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
        self.name = 'sde-cache-' + secrets.token_hex(5)
        self.directory = tempfile.TemporaryDirectory(prefix='redis-auth-')
        directory = Path(self.directory.name)
        directory.chmod(0o777)
        self.socket = directory / 'redis.sock'
        try:
            self.docker('run', '--rm', '-d', '--network', 'none',
                        '--label', 'textbook.lesson=4.5', '--name', self.name,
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

## 4.5.1.8 Try caching the next representation

**Exercise:** The heading endpoint gains a language parameter, but the cache key stays `(tenant,document)`. Alice requests English, then Bob requests French within Acme. What can happen, and which change is needed before tuning the TTL?

**Explanation:** Bob can receive the cached English representation because both requests ask the cache the same question despite requiring different answers. Include a canonical validated language identity in the representation key or use separate per-language fields with defined semantics. A shorter TTL reduces duration but does not repair the identity collision.

**Implementation variation:** Add a bounded language set and tests for cross-language separation, malformed envelope reconstruction, a negative entry followed by document creation, and a cache read outage. Require that unauthorized requests touch neither cache nor source, that successful source reads survive cache-fill failures, and that source errors never become negative entries. Then measure the additional source demand under the chosen fallback policy before claiming it is safe for your deployment.

A useful cache remembers an answer to a precise question while leaving the source authoritative. The hard part begins when the question changes, the source changes, or the service suddenly has to answer without its remembered copy.

## Sources

- [Microsoft Azure Architecture Center: Cache-Aside pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/cache-aside) — on-demand application loading, consistency limitations, and cache/source responsibilities.
- [redis-py connection reference](https://redis.readthedocs.io/en/stable/connections.html) — documentation identifying 8.2.0 when checked; response decoding, UTF-8 encoding, and strict decoding configuration exercised by the invalid-byte regression.
- [Redis SET](https://redis.io/docs/latest/commands/set/) — atomic value-plus-expiration options used on Redis 7.4.12; newer conditional options are not assumed.
- [AWS: Caching challenges and strategies](https://aws.amazon.com/builders-library/caching-challenges-and-strategies/) — December 5, 2019; first-party discussion of cache dependence, negative caching, failure modes, and source protection. No performance figures are borrowed for our fixture.

Verified on: 2026-12-13

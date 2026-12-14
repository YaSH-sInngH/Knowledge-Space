<a id="topic-4-5-3"></a>
# 4.5.3 Cache invalidation

Alice edits Guide and immediately sees Revised. Another reader briefly misses the cache, loads the old title, and pauses. Alice's write commits and deletes the cached heading. The paused reader resumes and inserts Guide again. Deletion worked; the stale value was created afterward.

This page covers [4.5.3](README.md#topic-4-5-3). [3.6.2](QA-3.6.2-redis-vs-postgres-for-caching.md#topic-3-6-2) established this late-fill interleaving, while [4.5.2](QA-4.5.2-time-to-live-ttl.md#topic-4-5-2) showed why a new TTL cannot prove current data. We now develop a version-aware admission protocol and its recovery costs. Our document service is hypothetical; the SQLite transactions and Redis scripts are executed locally.

## 4.5.3.1 Invalidate the right representation after the right commit

Invalidation means making a cached representation ineligible for future use. Deletion is one implementation, but a version change, dependency generation, or validity predicate can do the same job. Start from the representation's dependencies rather than assuming one source row corresponds to one key.

For the simple heading, `(tenant,document)` identifies the affected item. A title edit may also affect document lists, sorted search results, and precomputed summaries. A cached query containing ten documents depends on more than the key of one displayed document. Enumerate those dependencies, use an appropriate collection generation, or reconstruct the query from an authoritative projection. A wildcard deletion guessed from key names is not a complete dependency model.

Writing the source before invalidating avoids exposing a new cache value while the database transaction might still roll back. It does not close the process-crash gap after commit, nor prevent a late old fill. Writing Redis first has the opposite failure: the database may roll back while Redis already exposes new data. These systems do not share one local transaction merely because the application calls them sequentially.

TTL remains useful as a fallback for disposable data, but it does not acknowledge a particular edit. A second deletion after a fixed sleep similarly depends on a bound on every old reader's delay. Without that bound, the same old reader can simply resume after both deletions.

## 4.5.3.2 Retain the edit's invalidation intent

The source row has a monotonically increasing revision: 1 for Guide, 2 for Revised, and 3 for Newest. The edit transaction updates the row and inserts an outbox event for the new revision. An outbox is retained publication intent committed with the source change, as developed in [4.4.1](QA-4.4.1-celery-tasks-retries-and-idempotency.md#topic-4-4-1).

The construction fragment is:

```python
row = db.execute("UPDATE documents SET version=version+1,title=? "
                 "WHERE tenant='acme' AND id=7 RETURNING version", (title,)).fetchone()
db.execute('INSERT INTO outbox(version,delivered) VALUES (?,0)', (row[0],))
```

It belongs inside the immediate SQLite write transaction in the complete reference. RETURNING supplies the revision actually created by that update. Injecting failure between the update and outbox insertion rolls back the edit, so the source cannot commit revision 2 without retaining its intent through this writer path.

The relay later applies the event to Redis and then marks it delivered. A failure after Redis application but before marking can repeat the event. Outbox retention repairs missing intent; it does not make application immediate or unique. Our next operation must therefore tolerate duplicates and reordering.

The fixture has one document, so its outbox key is just revision. A real multi-document outbox also identifies tenant, document, source incarnation, and event identity. Every relevant writer must participate, including administrative edits and imports. A correct application path does not automatically constrain an independent database client.

## 4.5.3.3 Remember a revision floor after deleting the payload

A deletion forgets that revision 1 has become obsolete. Keep a watermark instead: a revision floor below which cache fills and reads are rejected. It is metadata that survives loss or expiry of the disposable payload.

After applying the revision-2 event, Redis stores floor 2 and removes a cached payload only if that payload's version is below 2. A late fill carrying revision 1 now fails. A fill carrying the source's revision 2 can succeed. An old revision-2 event arriving after floor 3 cannot move the floor backward or delete a cached revision 3.

```text
source v2 commits -> retained outbox event v2
                              |
                              v
                    floor := max(floor, 2)
                              |
                  cached v1 becomes ineligible
                              |
old reader tries v1 ----------> reject
new reader supplies v2 -------> accept
```

Redis executes the comparison and state changes inside short Lua scripts. Lua is Redis's server-side scripting language. The script's atomic execution prevents another client's command from interleaving the floor check and conditional payload write. It does not provide a transaction with SQLite or roll back arbitrary earlier script commands after a later runtime error.

The fill's decisive branch is:

```lua
local floor = redis.call('GET',KEYS[1])
if not floor then return -1 end
local version = tonumber(ARGV[1])
if version < tonumber(floor) then return 0 end
```

`KEYS[1]` names the floor; `KEYS[2]` names the payload hash. `ARGV` carries the candidate version, serialized payload, and payload lifetime. `tonumber` converts the numeric text for comparison. Return -1 means missing required metadata; zero means a rejected old fill. A successful fill returns one after writing both version and payload and adding payload expiry.

The script also refuses to overwrite an existing higher-version payload. That handles a version-2 reader arriving after a version-3 reader even if event propagation is temporarily behind both. The trusted source supplies candidate revisions; an untrusted client cannot be allowed to invent a very large revision and poison future admission.

## 4.5.3.4 Apply old events without undoing new knowledge

The invalidation script reads the existing floor and computes the larger of it and the event revision. It preserves the floor without a TTL and removes a payload only when the payload is older than the resulting floor. The read script checks floor and payload version together before returning the payload.

A separate GET of the floor followed by an unrelated payload GET would introduce another interleaving: an invalidation could happen between them. The short read script makes one Redis acceptance decision. It still returns a value that was eligible at that decision point; a later database edit or response delay can change the world before the caller uses it.

The experiment deliberately observes cached version 1 after the database commits version 2 but before the relay applies its event. That interval is part of this asynchronous design. The protocol prevents older fills after a known floor advances; it does not establish immediate freshness after every source commit.

If Alice must read her own edit immediately, return the committed source representation, bypass the cache, or carry a minimum required revision and consult authoritative state when the cache cannot satisfy it. A caller-supplied minimum revision can narrow acceptable results; it must not manufacture authority or source data. For an unconditional current-state guarantee, a direct authoritative read or a more tightly coordinated protocol is necessary.

## 4.5.3.5 Discover why metadata needs a recovery policy

Suppose the payload expires while an old reader is still paused. Floor 3 remains and rejects that reader's version 1. Now suppose memory pressure, restart, or an operator removes the floor instead. Treating absence as floor zero would allow the old value back. Replaying an old revision-2 event to recreate floor 2 would also discard knowledge of revision 3.

The reference therefore refuses fills, reads, and event advancement when the floor is missing. The relay raises an operational error and leaves its event pending instead of falsely marking it delivered. This is fail closed for cache admission; an application may still fetch the authoritative source without caching. It is not a reason to declare that the source document vanished.

The fixture uses the same recovery operation for initial bootstrap and missing-metadata recovery. It first obtains the SQLite write transaction used by `edit`, then reads the current committed source revision while other writers are excluded. It installs a floor only if missing, advances it without lowering any existing floor, and only then ends the transaction. Production recovery needs an equivalent exclusion relationship with every relevant writer; SQLite's database-wide writer exclusion is specific to this example. Do not recover by reading an arbitrarily stale replica and unconditionally resetting the floor. A no-TTL watermark consumes retained metadata capacity and needs deliberate cleanup, persistence, and eviction isolation. Without a justified bound on old readers, expiring that metadata casually reintroduces the stale-fill problem.

Follow the worked recovery after the loss. Source revision 4 has a pending outbox event, but the cache floor is absent. The first recovery attempt reads 4 and encounters an injected Redis failure before publication. Its SQL transaction exits and releases the writer lock; the source has not been changed by recovery. An ordinary edit then commits revision 5 and retains its event. Retrying recovery must read 5 rather than reuse its earlier observation of 4.

The first construction fragment is inside `recover_floor`:

```python
db.execute('BEGIN IMMEDIATE')
row = db.execute("SELECT version FROM documents WHERE tenant='acme' AND id=7").fetchone()
version = row[0]
```

The complete function checks that the document exists and validates the version before using it. If a competing writer could commit revision 6 after this read but before metadata installation, recovery could install a floor that missed that edit. Keeping the same write exclusion across both operations prevents that interleaving in this fixture. A test probe attempts BEGIN IMMEDIATE on a second connection at exactly this point and receives SQLITE_BUSY, SQLite's indication that the required database access is currently locked.

Then publish the source observation while the lock is still held:

```python
cache.db.set(cache.floor, version, nx=True)
if cache.advance(version) < version:
    raise RuntimeError('watermark disappeared during recovery')
```

NX creates only a missing floor, so a retry cannot blindly replace newer metadata. The normal atomic advance script raises the floor if necessary and removes an older payload. If metadata disappears again during recovery, the function fails instead of declaring success. The optional `before_publish` callback in the complete reference is fixture instrumentation for the competing-writer probe, not a caller-supplied operation in a production recovery API.

```text
recovery                         competing writer
BEGIN IMMEDIATE
read source v5                   BEGIN IMMEDIATE -> busy
SET NX floor 5
advance floor; remove older data
end transaction                  edit may now proceed
```

After recovery installs floor 5, the original version-1 fill and a retained version-4 snapshot both fail admission. A version-5 fill succeeds. Replaying event 2 leaves floor 5 intact; pending events 4 and 5 can then be safely applied and marked delivered. Another recovery call stays at 5.

Recovery holds SQLite's writer slot during bounded Redis operations, so it blocks unrelated writes too. Its source transaction only reads: rollback releases that exclusion but does not undo a Redis change already accepted. If a publication response is lost, retry reads authoritative state again and uses NX plus monotonic advancement instead of resetting the floor. The experiment injects a failure before Redis publication; it does not test a lost network response. A post-recovery edit can still be temporarily ahead of asynchronous invalidation, just as before recovery. No transaction spanning SQLite and Redis or unconditional immediate freshness is claimed.

Revisions also need meaning across deletion and recreation. Reusing document 7 with version 1 while old events still reference its earlier version 3 creates ambiguity. Preserve a monotonic generation or introduce a new source incarnation into the identity. The fixture uses versions within Lua's exact integer range and validates them before calls; a production 64-bit revision scheme needs an encoding/comparison strategy that does not lose precision.

## 4.5.3.6 Compare the protocol with a simpler versioned read

Another design asks the authoritative database for the current revision, then uses an immutable cache key containing that revision to fetch an expensive derived representation. Different revisions never overwrite each other. The current-revision lookup still costs a database operation, but that may be much cheaper than regenerating the whole answer.

A cached “current revision” pointer merely moves invalidation to that pointer unless it has its own correctness protocol. Similarly, a model summary keyed by source revision remains useful only if readers establish which revision is currently permitted and which other inputs affected generation. Permission revocation is not safely deferred just because display invalidation is asynchronous.

A documented industry example illustrates why conditional fills matter. Facebook's 2013 *Scaling Memcache at Facebook* paper describes server-issued lease tokens checked when clients fill a miss; invalidation can invalidate the token and cause an old fill to be refused. That implementation differs from our revision-floor scripts. The shared principle is that the cache must reject obsolete fill authority rather than rely only on deleting an earlier payload. We do not transfer the paper's measurements or deployment guarantees to this fixture.

## 4.5.3.7 Run the controlled interleavings

Save as `invalidation.py` beside `redis_fixture.py` from [4.5.1](QA-4.5.1-cache-aside.md#topic-4-5-1). Install `redis==8.2.0`, ensure Docker has `redis:7`, and run `python invalidation.py`. Executed with CPython 3.13.11, SQLite 3.45.1, and Redis 7.4.12. The matching `{acme:7}` hash tag in both Redis keys gives them the same Redis Cluster hash-slot identity, required for a multi-key script there, but no Redis Cluster test is claimed. The helper's server is disposable and persistence is disabled.

```python file=invalidation.py
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile

import redis

from redis_fixture import RedisLab


FILL = '''
local floor = redis.call('GET',KEYS[1])
if not floor then return -1 end
local version = tonumber(ARGV[1])
if version < tonumber(floor) then return 0 end
local existing = redis.call('HGET',KEYS[2],'version')
if existing and tonumber(existing) > version then return 0 end
redis.call('HSET',KEYS[2],'version',version,'payload',ARGV[2])
redis.call('PEXPIRE',KEYS[2],ARGV[3])
return 1
'''
ADVANCE = '''
local old = redis.call('GET',KEYS[1])
if not old then return -1 end
local floor = math.max(tonumber(old),tonumber(ARGV[1]))
redis.call('SET',KEYS[1],floor)
local version = redis.call('HGET',KEYS[2],'version')
if version and tonumber(version) < floor then redis.call('DEL',KEYS[2]) end
return floor
'''
READ = '''
local floor = redis.call('GET',KEYS[1])
local version = redis.call('HGET',KEYS[2],'version')
if not floor or not version or tonumber(version) < tonumber(floor) then return false end
return redis.call('HGET',KEYS[2],'payload')
'''


def snapshot(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT version,title FROM documents WHERE tenant='acme' AND id=7").fetchone()


def edit(path, title, fail=False):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("UPDATE documents SET version=version+1,title=? "
                             "WHERE tenant='acme' AND id=7 RETURNING version", (title,)).fetchone()
            if fail:
                raise RuntimeError('injected before outbox insertion')
            db.execute('INSERT INTO outbox(version,delivered) VALUES (?,0)', (row[0],))
            return row[0]


class GuardedCache:
    def __init__(self, db):
        self.db = db
        self.floor, self.data = 'lesson:{acme:7}:floor', 'lesson:{acme:7}:data'

    def fill(self, row):
        version, title = row
        self.validate(version)
        return self.db.eval(FILL, 2, self.floor, self.data, version,
                            json.dumps({'version': version, 'title': title}), 30_000)

    @staticmethod
    def validate(version):
        if type(version) is not int or not 0 < version < 2**53:
            raise ValueError('version outside exact Lua integer range')

    def advance(self, version):
        self.validate(version)
        return self.db.eval(ADVANCE, 2, self.floor, self.data, version)

    def read(self):
        value = self.db.eval(READ, 2, self.floor, self.data)
        return None if value is None else json.loads(value)


def relay(path, cache):
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute('SELECT version FROM outbox WHERE delivered=0 ORDER BY version').fetchall()
        for (version,) in rows:
            if cache.advance(version) < 0:
                raise RuntimeError('missing watermark requires controlled recovery')
            with db:
                db.execute('UPDATE outbox SET delivered=1 WHERE version=?', (version,))


def recover_floor(path, cache, before_publish=lambda: None):
    with closing(sqlite3.connect(path, timeout=2)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')  # same writer exclusion as edit()
            row = db.execute("SELECT version FROM documents WHERE tenant='acme' AND id=7").fetchone()
            if row is None:
                raise ValueError('recovery requires an existing authoritative document')
            version = row[0]
            cache.validate(version)
            before_publish()  # optional fixture probe while the writer lock is held
            cache.db.set(cache.floor, version, nx=True)
            if cache.advance(version) < version:
                raise RuntimeError('watermark disappeared during recovery')
            return version


class RecoveryUnavailable:
    def __init__(self, db):
        self.db = db

    def set(self, *args, **kwargs):
        raise redis.ConnectionError('injected failure before recovery publication')


def main():
    with tempfile.TemporaryDirectory() as directory, RedisLab() as lab:
        path = Path(directory) / 'source.db'
        with closing(sqlite3.connect(path)) as db:
            db.executescript('''
                CREATE TABLE documents(tenant TEXT,id INTEGER,version INTEGER,title TEXT,
                                       PRIMARY KEY(tenant,id));
                INSERT INTO documents VALUES ('acme',7,1,'Guide');
                CREATE TABLE outbox(version INTEGER PRIMARY KEY,delivered INTEGER);
            ''')
        cache = GuardedCache(lab.db)
        assert recover_floor(path, cache) == 1
        old = snapshot(path)
        assert cache.fill(old) == 1
        try:
            edit(path, 'rolled back', fail=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError('failure injection missing')
        assert snapshot(path) == old
        assert edit(path, 'Revised') == 2
        assert cache.read()['version'] == 1  # event propagation has not happened
        lab.db.delete('lesson:naive')
        lab.db.set('lesson:naive', json.dumps(old), ex=30)
        assert json.loads(lab.db.get('lesson:naive'))[0] == 1
        assert snapshot(path)[0] == 2
        relay(path, cache)
        assert cache.read() is None
        assert cache.fill(old) == 0
        assert cache.fill(snapshot(path)) == 1
        assert cache.read()['version'] == 2
        assert edit(path, 'Newest') == 3
        # Apply before marking delivered, then relay again: duplicated event.
        assert cache.advance(3) == 3
        relay(path, cache)
        assert cache.fill(snapshot(path)) == 1
        assert cache.advance(2) == 3
        assert cache.read()['version'] == 3
        lab.db.delete(cache.data)  # payload loss does not remove the retained floor
        assert cache.fill(old) == 0
        assert cache.fill(snapshot(path)) == 1
        lab.db.delete(cache.floor)  # metadata loss: ignore even an existing payload
        assert cache.read() is None
        assert cache.fill(old) == -1
        assert cache.advance(2) == -1  # stale event must not recreate a lost watermark
        assert edit(path, 'After metadata loss') == 4
        try:
            relay(path, cache)
        except RuntimeError:
            pass
        else:
            raise AssertionError('relay marked unprotected event delivered')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT * FROM outbox ORDER BY version').fetchall() == [(2, 1), (3, 1), (4, 0)]
        before_recovery = snapshot(path)
        unavailable = GuardedCache(RecoveryUnavailable(lab.db))
        try:
            recover_floor(path, unavailable)
        except redis.ConnectionError:
            pass
        else:
            raise AssertionError('recovery publication failure was hidden')
        assert cache.read() is None
        assert edit(path, 'After recovery failure') == 5  # SQL lock was released
        def competing_writer():
            with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as other:
                try:
                    other.execute('BEGIN IMMEDIATE')
                except sqlite3.OperationalError as exc:
                    assert exc.sqlite_errorcode == sqlite3.SQLITE_BUSY
                else:
                    raise AssertionError('writer entered during recovery')
        assert recover_floor(path, cache, before_publish=competing_writer) == 5
        assert cache.fill(old) == 0 and cache.fill(before_recovery) == 0
        assert cache.fill(snapshot(path)) == 1
        assert cache.read()['version'] == 5
        assert cache.advance(2) == 5
        relay(path, cache)  # pending 4 and 5 can now be marked after safe application
        assert recover_floor(path, cache) == 5  # retry does not lower the floor
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT * FROM outbox ORDER BY version').fetchall() == [
                (2, 1), (3, 1), (4, 1), (5, 1)]
        print('Redis', lab.db.info('server')['redis_version'])
    print('late-fill/outbox checks; missing-metadata denial; writer exclusion; failed and retried recovery passed')


if __name__ == '__main__':
    main()
```

Executed output reported Redis 7.4.12 and `late-fill/outbox checks; missing-metadata denial; writer exclusion; failed and retried recovery passed`. Each interleaving is controlled by statement order rather than timing-dependent sleeps. The script demonstrates actual SQL rollback, actual Redis conditional operations, duplicate application before outbox marking, old-event refusal to lower the floor, and a pending revision-4 event after metadata loss. Recovery checks then exercise an injected publication failure, writer access after that failure, a competing writer refused while recovery holds exclusion, rejection of old snapshots after recovery to revision 5, and safe replay/marking of the pending events.

The script is a focused protocol experiment, not a complete cache client. Tenant authorization, payload-size limits, source-incarnation handling, recovery from corrupted rather than absent control state, relay ownership across processes, and production metadata durability are not implemented. The worked missing-floor recovery is local to this SQLite writer protocol. No cross-host failover, replica-lag bound, cluster operation, or immediate source-to-cache propagation guarantee was verified.

## 4.5.3.8 Try losing the evidence of a newer revision

**Exercise:** Floor 3 disappears, and the oldest pending event is revision 2. A recovery worker proposes `SET floor 2`, then continues normal fills. What can go wrong even if that event is genuine?

**Explanation:** The event proves revision 2 once existed, not that it is the latest relevant revision. Installing it can admit version 2 after version 3 was already committed or previously invalidated. Recover from a coordinated authoritative revision and event boundary, or bypass caching while that knowledge is unavailable. Keeping the event genuine does not make its age irrelevant.

**Implementation variation:** Extend the fixture to two tenants and document deletion/recreation with new incarnation IDs. Deliver events out of order, duplicate them, remove only payloads, and then remove control metadata. Define which writes commit together, how bootstrap excludes unsafe interleavings, and how a strict read-after-write request behaves before event application. A correct result must distinguish cache unavailability from nonexistent or unauthorized data.

Invalidation is partly a problem of remembering that an older answer is no longer acceptable. Removing the value is easy; preserving enough authority to refuse its resurrection is where the consistency protocol begins.

## Sources

- [Redis: Scripting with Lua](https://redis.io/docs/latest/develop/programmability/eval-intro/) — server-side conditional operations and atomic script execution underlying the three local scripts.
- [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/) — shared hash tags and the same-slot requirement for multi-key operations; the fixture remains single-server.
- [SQLite Transaction documentation](https://www.sqlite.org/lang_transaction.html) — immediate write transactions, commit, and rollback used for source/outbox atomicity.
- [AWS Prescriptive Guidance: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — retained publication intent, dual-write failure, and duplicate downstream delivery.
- [Nishtala et al., Scaling Memcache at Facebook](https://www.usenix.org/system/files/conference/nsdi13/nsdi13-final170_update.pdf) — NSDI, April 2013, section 3.2.1; first-party description of cache-fill lease tokens and invalidation, distinct from our revision-floor implementation.

Verified on: 2026-12-13

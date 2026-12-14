<a id="topic-4-4-4"></a>
# 4.4.4 Redis queues

Acme already runs Redis for cached document headings. A developer appends job 7 to a list, and a worker pops it before starting a summary. The worker crashes. Redis is still running, but job 7 is nowhere in the ready list. Keeping a queue in a shared server did not preserve an obligation that the consumer removed before completing it.

This page covers [4.4.4](README.md#topic-4-4-4). [3.6.1](QA-3.6.1-redis-types-ttl-caching-locks-and-pubsub.md#topic-3-6-1) introduced Redis lists, streams, expiration, and Pub/Sub. [4.4.3](QA-4.4.3-rabbitmq-acknowledgements-redelivery-and-dead-letter-queues.md#topic-4-4-3) separated delivery from business completion. We now follow the missing job from a destructive pop to retained processing state and stream consumer-group recovery. All jobs are hypothetical; the Redis command experiment is executed on a real local server.

## 4.4.4.1 Notice what a pop promises

`RPUSH ready job7` appends an item to the right end of a list. `LPOP ready` removes from the left and returns the item, giving first-in, first-out selection. `BLPOP` can wait for an item rather than polling, but its returned item is still removed. Blocking changes waiting behavior, not acknowledgement or crash recovery.

The missing interval is:

```text
ready list -> pop returns job7 -> worker fails
                 |
          no retained obligation
```

The reference executes exactly the removal and observes an empty list; the crash is a deliberately identified failure point, not an actual killed worker process. At that point Redis has no acknowledgement record from which to reconstruct job 7. An application might recover it from a separate durable job table, but the list itself cannot infer it.

A reliable-list pattern atomically moves an item from ready to processing instead of removing the last server copy. `BLMOVE` provides the blocking move. Our construction fragment is:

```python
job = db.blmove(ready, processing, 1, src='LEFT', dest='RIGHT')
```

The arguments select the source's left end, the destination's right end, and a one-second blocking timeout if the source is empty. Here job 8 moves immediately because it is already available. On completion, a consumer would remove its processing record; a recovery owner would inspect abandoned processing work and return it to ready.

The move alone does not implement that recovery policy. A bare processing list has no built-in assignment timestamp, live-owner proof, retry budget, or result transaction. Repeated identical values also make value-based removal ambiguous unless the application gives each delivery a suitable identity. Adding timestamps in a second unrelated command creates another crash gap; a fuller protocol needs an atomic state transition and retained ownership/accounting metadata.

## 4.4.4.2 Retain delivery history in a consumer group

A Redis stream is an ordered set of entries with IDs and field/value data. `XADD` appends an entry; an ID identifies its position in that stream, not a globally authorized business operation. A consumer group tracks one subscription's delivery progress and outstanding work. Several named consumers can share that group's work, while another group has independent progress through the same retained entries.

Acme creates group `summaries` at `0-0`, meaning it begins before the existing retained history, and appends `{tenant: acme, job: 7}`. Worker A asks for entries not yet delivered in this group:

```python
result = db.xreadgroup(group, 'worker-a', {stream: '>'}, count=1)
```

The special `>` selects new-to-the-group entries. Unless NOACK is requested, delivery creates a pending entry: the group remembers that this entry was assigned but not acknowledged. The pending entries list, often abbreviated PEL, is delivery state, not a second copy of the payload.

The Python client returns nested pairs: stream name, then `(entry_id, fields)` pairs within that stream. `result[0][1][0]` therefore selects the first entry in the first stream's response. The reference verifies its ID matches the one returned by XADD, then uses XPENDING to observe one outstanding delivery.

Worker B asking with `>` does not automatically receive A's abandoned item. No new entries remain, so that request returns an empty list. Redis has remembered the obligation, but a recovery protocol still has to revisit it.

## 4.4.4.3 Reclaim an abandoned delivery without inventing exclusivity

`XAUTOCLAIM` scans pending entries whose idle time meets a threshold and transfers assignment to a named consumer. The reference uses:

```python
cursor, claimed, deleted = db.xautoclaim(
    stream, group, 'worker-b', 0, '0-0', count=10)
```

`0-0` is the scan's starting position; the returned cursor indicates where a later scan should continue. `claimed` contains reclaimed entries and their fields. On the Redis version tested here, `deleted` reports pending IDs whose payloads no longer exist and whose pending references were cleaned up. A production recovery loop must follow the cursor rather than assuming a small count scanned every pending item.

Zero minimum idle time deliberately makes the fixture eligible immediately. It is not a production timeout recommendation. Real recovery needs a threshold related to processing duration, renewal behavior, and the consequence of a false suspicion. A slow but live worker can exceed that threshold; reclaiming its pending entry does not stop its code from running.

```text
entry 7 -> worker A -> pending
                         |
                   reclaim after idle
                         |
                     worker B
                         |
                 commit result -> XACK
```

A's later completion can overlap B's attempt. XACK identifies the group and entry ID, not a cryptographic proof of the current owner, so pending ownership must not be mistaken for a resource-enforced lock. Use the business identity and conditional result transition from 4.4.1; an external resource may additionally need a version or fencing protocol if an old worker must be prevented from acting.

Our fixture commits `(acme,7)`, skips XACK, reclaims to worker C, and attempts the same effect again. SQLite's unique key retains one row. This demonstrates duplicate-effect suppression for that row while real Redis pending ownership changes. It does not prevent duplicate model calls.

## 4.4.4.4 Acknowledge a delivery without deleting history

`XACK(stream, group, id)` removes the group's pending reference. It does not delete the stream entry. The test observes zero pending entries and still finds entry 7 with XRANGE. A newly created `audit` group starting at `0-0` can independently consume the retained entry.

This distinction permits multiple subscriptions and replay, but retention is an additional policy. Trimming the stream or deleting entries can remove a payload while a group still has it pending. The PEL cannot reconstruct deleted bytes. Our test delivers job 9, trims the stream to zero entries, and then reclaims: Redis reports the deleted pending ID instead of returning work that can still be executed.

Monitor both delivery progress and the retained data needed for recovery. A declining pending count can mean acknowledgement or cleanup of already-lost payloads; it does not by itself prove business success. Coordinate retention with the slowest required group and recovery horizon, or keep an authoritative source from which lost obligations can be rebuilt. Approximate trimming and group-management choices also need explicit capacity and recovery policies.

Streams do not automatically create a dead-letter queue or bounded retry workflow. For permanent failures, retain a failure record and deliberately transfer or publish to an error destination before acknowledging according to the chosen safety protocol. If both source and destination are in compatible Redis key placement, an atomic operation may coordinate Redis state; it still cannot atomically commit an independent SQL database.

## 4.4.4.5 Distinguish three things called a Redis queue

| Mechanism | What it remembers | What the application still owes |
|---|---|---|
| Destructive list pop | Remaining ready items | Recovery of already removed work |
| Ready/processing list protocol | Reserved items if the move succeeds | Ownership, recovery, acknowledgement, retries |
| Stream consumer group | Retained entries plus group progress and pending state | Reclaim policy, retention safety, effect idempotency |

Redis Pub/Sub is another mechanism: it distributes notifications to currently connected subscribers without retained replay for a disconnected subscriber. It is useful for hints to refresh state, not a replacement for a recoverable job obligation under these requirements.

Celery using Redis is also not the stream-group code above. In Celery/Kombu 5.7.0, the Redis broker transport implements its own queue and acknowledgement emulation using Redis structures; configuring `broker_url` does not turn a task into an XREADGROUP consumer. Its visibility timeout influences when unacknowledged work can be redelivered. Jobs or delayed deliveries exceeding the relevant timeout can repeat; increasing it can delay recovery of genuinely abandoned work. Check the exact transport's settings rather than copying a timeout from another queue implementation.

## 4.4.4.6 Decide what survives Redis failure

Persistence, replication, eviction, and acknowledgement are separate decisions. Snapshot persistence can lose writes since the last retained snapshot. Append-only persistence has its own synchronization and recovery policy. Replication does not automatically make every acknowledged write survive failover. Losing queue state is different from losing a rebuildable cached heading.

Separate critical queue capacity and policies from disposable cache behavior where their loss requirements differ. An eviction policy that silently removes queue keys can erase obligations. A no-eviction policy instead makes memory pressure surface as failed writes; producers must detect and retain or reject those submissions. Configure access control, protected transport where appropriate, bounded payloads, and monitoring of ready, pending, idle, and retained-history state.

The fixture disables persistence intentionally and is single-server only. Its successful commands establish the local data-structure behavior, not durability after restart, failover safety, recovery-time objectives, or Celery Redis-transport behavior.

## 4.4.4.7 Run the list and stream transitions

Save `redis_queues.py` and the helper in the next section as `redis_fixture.py`. Install `redis==8.2.0`, ensure Docker has `redis:7`, and run `python redis_queues.py`. Tested with CPython 3.13.11, SQLite 3.45.1, and Redis 7.4.12. XAUTOCLAIM requires Redis 6.2 or later; the deleted-ID return behavior exercised here requires Redis 7.0 or later. Newer command options in current online documentation are not assumed available on this fixture.

```python file=redis_queues.py
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile

from redis_fixture import RedisLab


def effect(path, fields):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO effects VALUES (?,?) ON CONFLICT DO NOTHING',
                       (fields['tenant'], int(fields['job'])))


def main():
    with tempfile.TemporaryDirectory() as directory, RedisLab() as lab:
        db = lab.db
        ready, processing = 'lesson:ready', 'lesson:processing'
        db.rpush(ready, 'job7')
        assert db.lpop(ready) == 'job7'
        assert db.llen(ready) == 0  # crash here leaves no queue record
        db.rpush(ready, 'job8')
        assert db.blmove(ready, processing, 1, src='LEFT', dest='RIGHT') == 'job8'
        assert db.lrange(processing, 0, -1) == ['job8']
        stream, group = 'lesson:jobs', 'summaries'
        db.xgroup_create(stream, group, id='0-0', mkstream=True)
        identifier = db.xadd(stream, {'tenant': 'acme', 'job': '7'})
        result = db.xreadgroup(group, 'worker-a', {stream: '>'}, count=1)
        assert result[0][1][0][0] == identifier
        assert db.xpending(stream, group)['pending'] == 1
        assert db.xreadgroup(group, 'worker-b', {stream: '>'}, count=1) == []
        _, claimed, deleted = db.xautoclaim(stream, group, 'worker-b', 0, '0-0', count=10)
        assert deleted == [] and claimed[0][0] == identifier
        path = Path(directory) / 'effects.db'
        with closing(sqlite3.connect(path)) as sql:
            sql.execute('CREATE TABLE effects(tenant TEXT,job INTEGER,PRIMARY KEY(tenant,job))')
        effect(path, claimed[0][1])  # commit, then simulate failure before XACK
        _, again, _ = db.xautoclaim(stream, group, 'worker-c', 0, '0-0', count=10)
        effect(path, again[0][1])
        assert db.xack(stream, group, identifier) == 1
        assert db.xpending(stream, group)['pending'] == 0
        assert db.xrange(stream)[0][0] == identifier  # ack did not delete entry
        db.xgroup_create(stream, 'audit', id='0-0')
        audit = db.xreadgroup('audit', 'auditor', {stream: '>'}, count=1)
        assert audit[0][1][0][0] == identifier
        db.xack(stream, 'audit', identifier)
        doomed = db.xadd(stream, {'tenant': 'acme', 'job': '9'})
        assert db.xreadgroup(group, 'worker-a', {stream: '>'}, count=1)[0][1][0][0] == doomed
        db.xtrim(stream, maxlen=0, approximate=False)
        _, claimed, removed = db.xautoclaim(stream, group, 'worker-c', 0, '0-0')
        assert claimed == [] and doomed in removed  # payload was trimmed while pending
        with closing(sqlite3.connect(path)) as sql:
            assert sql.execute('SELECT * FROM effects').fetchall() == [('acme', 7)]
        print('Redis', db.info('server')['redis_version'])
    print('pop loss; processing list; pending reclaim; duplicate effect; independent group; trim loss passed')


if __name__ == '__main__':
    main()
```

Executed output reported Redis 7.4.12 and `pop loss; processing list; pending reclaim; duplicate effect; independent group; trim loss passed`. “Pop loss” means the retained list record is absent at the identified crash boundary. The test does not actually kill a consumer process or use a model provider. The deliberately trimmed job 9 produces no effect and cannot be recovered from the stream afterward.

## 4.4.4.8 Keep the server disposable

The helper below starts only its own uniquely named server, with networking and persistence disabled, and communicates through a temporary Unix socket. Permissive local socket access is for a trusted test machine, not a deployment security policy. It closes its client and removes only its container and temporary directory; no shared Redis database is flushed.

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
        self.name = 'sde-redisqueue-' + secrets.token_hex(5)
        self.directory = tempfile.TemporaryDirectory(prefix='redis-auth-')
        directory = Path(self.directory.name)
        directory.chmod(0o777)
        self.socket = directory / 'redis.sock'
        try:
            self.docker('run', '--rm', '-d', '--network', 'none',
                        '--label', 'textbook.lesson=4.4', '--name', self.name,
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

## 4.4.4.9 Try recovering a slow worker

**Exercise:** A's valid task takes forty seconds. B reclaims its pending entry after twenty seconds. A resumes and calls the model, while B also calls it. Which Redis operation prevented duplicate billing?

**Explanation:** None. Reclaim changed pending ownership; it did not stop A or make the provider enforce exclusive ownership. Size recovery thresholds around actual behavior, use heartbeat or bounded execution policy where appropriate, and protect consequential effects with operation identity or resource-enforced versions. A longer timeout trades slower failure recovery for fewer false suspicions; it does not eliminate uncertainty.

**Implementation variation:** Add a bounded recovery scan and a terminal failure stream. Test a lost response after publishing the failure record but before source acknowledgement, and ensure replay does not create contradictory terminal states. Then trim an entry still needed by a lagging group and explain which retained authority can rebuild it. If there is no such authority, report data loss rather than silently marking the job complete.

Remembering that a delivery is pending is a major improvement over forgetting it at pop time. The rest of reliable processing comes from deciding who may retry, how long payloads survive, and what repeated execution is allowed to change.

## Sources

- [Redis BLMOVE](https://redis.io/docs/latest/commands/blmove/) and [Redis Streams overview](https://redis.io/docs/latest/develop/data-types/streams/) — atomic list movement, stream entries, consumer-group delivery, pending state, acknowledgement, and retention concepts.
- [Redis XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/), [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/), and [XACK](https://redis.io/docs/latest/commands/xack/) — exact command meanings, scan cursor, version-dependent deleted IDs, and pending-reference removal used on Redis 7.4.12.
- [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/) — snapshot and append-only durability choices; the fixture deliberately enables neither.
- [Celery 5.7.0: Using Redis](https://docs.celeryq.dev/en/v5.7.0/getting-started/backends-and-brokers/redis.html) and [Kombu 5.7.0 Redis transport source](https://raw.githubusercontent.com/celery/kombu/v5.7.0/kombu/transport/redis.py) — transport-specific acknowledgement emulation and visibility-timeout qualifications, distinct from stream consumer groups.

Verified on: 2026-12-13

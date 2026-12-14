<a id="topic-4-4-5"></a>
# 4.4.5 Kafka concepts

Acme's summary worker finishes Guide, and the work queue retires its message. A month later, the search team wants to rebuild its index from document changes, while the billing team wants the same changes for independent usage accounting. A completed work item told one worker what to do; it did not necessarily retain a shared history that new readers could revisit.

This page covers [4.4.5](README.md#topic-4-4-5). Use [4.4.3](QA-4.4.3-rabbitmq-acknowledgements-redelivery-and-dead-letter-queues.md#topic-4-4-3) and [4.4.4](QA-4.4.4-redis-queues.md#topic-4-4-4) for delivery and retained-history vocabulary. Apache Kafka provides partitioned retained logs and multiple consumption models. We develop conventional consumer groups and their offset commits, using the verified Kafka 4.4 documentation; share groups are identified separately because their acknowledgement model differs.

## 4.4.5.1 Record a fact that several readers can revisit

Acme publishes a document-change event, a statement that a document revision was committed. The event carries a stable event identity, tenant, document identity, revision, schema version, and the necessary bounded metadata or a protected reference to larger content. It does not contain an instruction to trust arbitrary tenant access. The outbox from 4.4.1 still matters when a database commit and event publication must correspond.

A topic names a stream of records. A partition is one ordered log within that topic. Each appended record receives an offset, a position meaningful within that topic-partition. Offset 42 in partition 0 and offset 42 in partition 1 identify different positions. A topic is therefore not automatically one globally ordered sequence.

```text
changed-documents
  partition 0: ... 40 -> 42 -> 43
  partition 1: ... 12 -> 13 -> 14
       |                    |
       +------ independent ordered logs ------+
```

The illustrative gap at 41 is intentional: offsets are positions, not a promise that every integer corresponds to a visible application record. Compaction and transactional/control-record behavior can leave gaps for readers. Consumer logic should use actual returned positions rather than assuming the next payload must have the next consecutive number.

A producer chooses or derives a partition. With a stable key and partitioner, related document changes can be sent to the same partition so their append order can be consumed together. Use a key such as `(tenant,document)` when that is the ordering boundary. Keying every Acme event only by tenant can create a hot partition, a disproportionate concentration of work. Changing partition count or partitioning policy can change where future records with the same key go; preserving an entity's ordering across that change requires a migration policy.

Ordering is still specific. Log order does not prove event-time order across producers, nor that workers finish in that order after dispatching concurrent operations. If revision 2 must never overwrite revision 3, enforce revision-aware application updates too.

## 4.4.5.2 Divide work within a group and history between groups

A conventional consumer group is one subscription with shared progress. Kafka assigns each subscribed partition to at most one member of that group at a time. One consumer can own several partitions; adding consumers beyond the available partitions does not add partition-processing parallelism in this model.

Acme uses group `search-index` and group `usage`. Both can read the document-change history independently. Within `search-index`, workers share its assigned partitions; within `usage`, a separate set shares its own. Putting the search and billing processes in the same group would distribute partitions between them rather than ensure each system sees every event.

```text
retained topic -> group search-index -> index workers
              |
              +-> group usage -------> usage workers
```

The broker retains records according to topic policy, not because all conventional groups have finished. A new group can begin at an available earlier position while old groups keep their own progress. It cannot read data already removed by retention. Keeping a group permanently behind does not force the topic to keep its unread history forever.

Kafka 4.4 also documents share groups, whose members can share records from a partition and acknowledge individual records under a timed acquisition mechanism. The “one partition per group member assignment” reasoning here is about conventional consumer groups, not a claim that every Kafka consumption API has that constraint. Client support, protocol, and operational policy must match the model selected.

## 4.4.5.3 Separate fetched position from committed progress

A consumer can fetch a batch before finishing its business effects. Its current read position may therefore be ahead of safely completed work. A committed offset records where that group should resume for the partition. It denotes the next position to read, not the last record processed.

Suppose a batch contains offsets 40, 42, and 43. The previously committed position is 40. After safely finishing 40, committing 41 is valid: on restart the next visible record can be 42. After safely finishing the whole batch, commit 44. If concurrent work finishes 43 first, committing 44 would skip unfinished 40 and 42 after a crash.

The model keeps the returned batch in an ordered deque, a queue supporting removal from the front. A set remembers which offsets have finished. It advances only while the earliest outstanding returned record has finished:

```python
while self.pending and self.pending[0] in self.finished:
    earliest = self.pending.popleft()
    self.finished.remove(earliest)
    self.known.remove(earliest)
    self.commit = earliest + 1
```

This construction fragment is from `Frontier.complete`. Finishing 43 leaves the commit position at 40. Finishing 40 moves it to 41. Finishing 42 then removes both 42 and the already-finished 43, moving it to 44. The model supports a fixed batch with gaps; it is not a complete streaming consumer, rebalance handler, or Kafka commit client.

Automatic commit settings do not know whether an application has finished an external effect. When the application requires effect-before-progress ordering, configure and implement explicit commits around its actual completion policy. Committing first risks skipped work; committing after an external effect permits repeat work if the process fails between the two. The acknowledgement gap has changed form, not disappeared.

## 4.4.5.4 Make replay safe at the destination

The local model first applies offsets 40 and 42 to SQL, then simulates a crash before committing their Kafka progress. On restart it begins at 40 again. A `seen` table keyed by `(subscription,event_id)` and the counter update share one SQL transaction. The replay finds the seen event and does not increment the counter again.

The subscription is part of the deduplication identity because `usage` and `audit` are separate obligations. A single global “event was seen” flag would let one subscription accidentally suppress the other's effect. Event identities must also be bound to immutable payload meaning; a producer reusing an event ID for changed data is a correctness failure, not something the consumer should silently accept.

This protects a local transactional destination. A model provider, email service, or separate database requires its own cooperation, operation key, or reconciliation. If storing consumer progress in the same database as effects, carefully define its use during reassignment and restart so stale consumers cannot overwrite a newer owner's state.

A rebalance changes which consumers own partitions, for example after a member joins or fails. Stop or coordinate outstanding work for revoked partitions and commit only progress the client is still entitled to commit. Old asynchronous work can continue after assignment changes unless the application prevents its effects. Heartbeats and poll-interval limits help detect missing or unresponsive consumers; they do not make arbitrary external work cancel itself.

Long model inference inside the polling loop can interfere with required polling intervals. Use bounded batches and execution time, appropriate pause/resume and backpressure, or an explicitly designed worker handoff with safe partition progress. Merely adding a thread pool and committing the highest finished offset recreates the skipped-work bug.

## 4.4.5.5 Follow a write through replicas

A broker is a Kafka server hosting partition replicas. A partition has a leader and follower replicas; a replication factor of three means three copies in the configured replica placement, not three independent application messages. In-sync replicas, ISR, are those meeting the broker's replication-progress criteria.

Producer `acks=all` waits for the applicable in-sync replicas, not necessarily every configured replica regardless of health. A minimum-in-sync requirement can reject writes when too few qualifying replicas remain. For an illustrative replication factor of three and minimum ISR of two, a write policy trades availability for a requirement that enough replicas participate. Analyze placement, allowed leader elections, correlated failures, and actual storage policy before turning that into a durability claim.

Producer idempotence suppresses duplicates caused by supported producer retries using protocol identities and sequence tracking. It does not recognize two independent application submissions as the same business event. Kafka's Java producer configuration documents the required combination with acknowledgements, retries, and at-most-five in-flight requests for this feature. Python client names, defaults, and supported protocols depend on the chosen library; do not paste Java configuration syntax into an unspecified Python client and assume it is validated.

Kafka transactions can atomically publish output records and commit conventional consumer progress for a Kafka-to-Kafka processing step. Downstream `read_committed` consumption excludes aborted transactional output under that protocol. This is a meaningful exactly-once processing boundary when configured and used correctly, not a promise that a remote model call runs or bills once. External destinations require coordinated state or idempotent application behavior.

## 4.4.5.6 Retain the right history and observe the right delay

Time/size retention removes old log segments under policy. Log compaction is a different policy that eventually retains the relevant latest value per key rather than an unlimited history of every change. It is useful for rebuilding keyed state, but unsuitable as the sole source of every historical revision when those revisions must remain available. Deletion markers, cleanup timing, and retention must fit the application's recovery and privacy requirements.

A consumer whose stored position is no longer available needs an explicit reset policy. Earliest means earliest still retained, not the beginning of all time. Latest skips to the available end when a reset is needed; it does not override an ordinary valid committed position. Silently resetting past lost history may conceal missed accounting events, so some applications should stop and require recovery instead.

Consumer lag commonly compares an available end position with committed progress. It helps reveal backlog, but offset differences are not exact counts of visible application jobs, and zero lag does not prove a pending remote side effect completed. Also observe event age, processing latency, failed events, retained-history headroom, group churn, and actual destination progress.

## 4.4.5.7 Run the offset and destination model

Save as `offset_model.py`; run `python offset_model.py`. Tested with CPython 3.13.11 and SQLite 3.45.1, standard library only. This is an executable model of one finite partition batch, offset bookkeeping, and duplicate-safe SQL effects. It does not connect to Kafka or implement its protocol. The fixed event identities are trusted fixtures; no producer authorization or schema registry is implemented.

```python file=offset_model.py
from collections import deque
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile


class Frontier:
    def __init__(self, start, delivered):
        values = list(delivered)
        if values != sorted(set(values)) or any(v < start for v in values):
            raise ValueError('delivered offsets must increase from start')
        self.pending = deque(values)
        self.known = set(values)
        self.finished = set()
        self.commit = start

    def complete(self, offset):
        if offset not in self.known:
            raise ValueError('offset was not delivered')
        self.finished.add(offset)
        while self.pending and self.pending[0] in self.finished:
            earliest = self.pending.popleft()
            self.finished.remove(earliest)
            self.known.remove(earliest)
            self.commit = earliest + 1
        return self.commit


def apply(path, group, event):
    offset, event_id, tenant = event
    with closing(sqlite3.connect(path)) as db:
        with db:
            inserted = db.execute('INSERT INTO seen VALUES (?,?) ON CONFLICT DO NOTHING',
                                  (group, event_id)).rowcount
            if inserted:
                db.execute('''INSERT INTO totals VALUES (?,?,1)
                    ON CONFLICT(group_id,tenant) DO UPDATE SET count=count+1''',
                    (group, tenant))
    return offset + 1


def main():
    # A finite delivered batch, not a Kafka client or broker.
    events = [(40, 'event-40', 'acme'), (42, 'event-42', 'acme'),
              (43, 'event-43', 'beta')]
    frontier = Frontier(40, [event[0] for event in events])
    assert frontier.complete(43) == 40  # later completion cannot skip earlier work
    assert frontier.complete(40) == 41  # a restart at 41 would next fetch 42
    assert frontier.complete(42) == 44
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'consumer.db'
        with closing(sqlite3.connect(path)) as db:
            db.executescript('''
                CREATE TABLE seen(group_id TEXT,event_id TEXT,
                                  PRIMARY KEY(group_id,event_id));
                CREATE TABLE totals(group_id TEXT,tenant TEXT,count INTEGER,
                                    PRIMARY KEY(group_id,tenant));
            ''')
        committed = 40
        apply(path, 'usage', events[0])
        apply(path, 'usage', events[1])
        # Crash before an offset commit: effects exist, committed stays at 40.
        for event in events:
            if event[0] >= committed:
                next_offset = apply(path, 'usage', event)
                committed = next_offset  # model successful broker offset commit
        assert committed == 44
        for event in events:
            apply(path, 'audit', event)  # independent subscription and effect namespace
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT * FROM totals ORDER BY group_id,tenant').fetchall() == [
                ('audit', 'acme', 2), ('audit', 'beta', 1),
                ('usage', 'acme', 2), ('usage', 'beta', 1)]
            assert db.execute('SELECT count(*) FROM seen').fetchone()[0] == 6
    print('offset frontier 40/41/44; replay-safe SQL effects; independent group effects passed')


if __name__ == '__main__':
    main()
```

Executed output: `offset frontier 40/41/44; replay-safe SQL effects; independent group effects passed`. Replaying the already-applied first two events leaves usage totals at Acme two and Beta one. Independent audit processing produces the same counts in its own namespace. The integer assignment to `committed` represents a successful offset commit only within this model; it is not a broker acknowledgement.

No Kafka cluster, Python Kafka client, replication failure, rebalance, transaction, retention cleanup, or throughput benchmark was executed. The source-backed protocol explanations and this local SQL model provide different evidence and should be reported separately.

## 4.4.5.8 Try committing the highest completed offset

**Exercise:** Offsets 40, 42, and 43 are fetched. Forty-three finishes, then the consumer commits 44 and crashes. What happens to 40 and 42 after restart, and does producer idempotence repair it?

**Explanation:** Restart begins at 44, so the unfinished earlier records are skipped by that group unless an explicit recovery resets progress. Producer idempotence cannot help: it addresses duplicate publication retries, not a consumer falsely recording completed progress. Advance only across the completed prefix of the actually delivered partition work.

**Implementation variation:** Replace the model with a chosen maintained Python client and a disposable Kafka cluster. Disable automatic commits, process an event into SQL, kill the consumer before offset commit, and verify replay leaves one SQL effect. Then add a rebalance with outstanding work and document stale-owner prevention. A separate multi-broker experiment is required before claiming the configured replication failure policy was verified.

A retained log lets different readers revisit the same facts without sharing one notion of completion. The engineering responsibility is to make each reader's progress truthful about its own effects and recovery boundary.

## Sources

- [Apache Kafka 4.4: Introduction](https://kafka.apache.org/44/getting-started/introduction/) — topics, partitions, keys, retained records, producers, and independent consumption.
- [Apache Kafka 4.4: Design](https://kafka.apache.org/44/design/design/) — conventional and share groups, offsets, replication, compaction, delivery semantics, and the scope of Kafka transactions.
- [Apache Kafka 4.4: Producer Configs](https://kafka.apache.org/44/configuration/producer-configs/) — Java producer acknowledgement, idempotence, retry, and in-flight requirements; no unspecified Python-client compatibility is claimed.
- [Apache Kafka 4.4: Consumer and Share Consumer Configs](https://kafka.apache.org/44/configuration/consumer-configs/) — conventional consumer commit, reset, polling, isolation, and model-specific configuration behavior.

Verified on: 2026-12-13

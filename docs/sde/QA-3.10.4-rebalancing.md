<a id="topic-3-10-4"></a>
# 3.10.4 Rebalancing

A new database placement is ready, but the document service still routes every existing key to the old placements. Changing the hash formula immediately would make many reads look in the wrong place. Copying rows first is not enough either: a document can change or be deleted while its older copy is still in flight.

Rebalancing changes where data lives while preserving the service's identity, history, and write authority. Our hypothetical service will move one logical bucket from placement A to B, using a small change journal and a deliberately visible cutover pause.

## 3.10.4.1 Separate a key's bucket from its current owner

The simplest routing formula, `hash(key) % node_count`, couples key assignment directly to physical capacity. In the fixture's 1,000-key calculation, changing four nodes to five changes the placement of 801 keys. That is a mapping observation, not evidence that those keys were actually copied.

Instead, use a stable logical bucket space and a directory from buckets to placements. A key can keep bucket 7 while bucket 7 moves from A to B. The simulation uses 16 buckets; moving just bucket 7 changes 69 of its 1,000 key placements.

```text
key -> stable bucket 7 -> directory(epoch 1): A
                                  |
                          after controlled move
                                  |
                         directory(epoch 2): B
```

A logical bucket is a movement unit. More buckets give finer placement choices but add metadata, routing, and query/maintenance overhead. Bucket count should not be mistaken for machine count. Consistent hashing and virtual-node schemes are other ways to limit remapping; Dynamo's original paper documents those ideas, while this lesson implements a simpler fixed-bucket directory.

The directory's epoch is a monotonically increasing ownership generation. A request carrying epoch 1 must not overwrite a bucket already moved under epoch 2 merely because its cached directory entry still points somewhere reachable.

## 3.10.4.2 Keep the source authoritative while constructing the target

This fixture stores only bucket 7 in each placement database. A starts with ownership `(epoch=1,accepting=true)`; B starts inactive. Document 1 is Guide version 1 and document 2 is Draft version 1.

Every accepted application write takes a row lock on the ownership record, checks the request's epoch and acceptance flag, changes the document, and appends a journal record inside one local transaction. The journal is a durable record of the data change for this protocol, not an unreliable notification.

The critical write-path check is:

```sql
SELECT epoch,accepting FROM ownership
WHERE bucket=7 FOR UPDATE;
```

The Python function compares the result with `(requested_epoch,True)`. If it differs, the function raises `StaleRoute` and the transaction rolls back. Holding that row lock through commit lets the later fencing transaction wait for already-accepted writes and prevent subsequent accepted writes on the old owner.

This serializes all writes to this fixture's one bucket. It is an intentionally simple correctness mechanism, not a high-throughput migration algorithm. Every writer must obey it; a privileged direct SQL writer bypassing the guard invalidates the claim. A production design must enforce the protocol through its trusted write paths and permissions.

A Repeatable Read transaction captures both the document snapshot and its journal watermark, the highest visible sequence number. Because this one bucket's writers serialize through the same ownership lock until commit, its journal commits follow that serialized order here. A BIGSERIAL value alone does not generally establish commit order: another transaction can reserve a smaller sequence and commit later. Do not copy this watermark rule into an unconstrained multiwriter change stream.

## 3.10.4.3 Let deltas arrive before the old copy

After taking the snapshot, A changes document 1 to Revised version 2, marks document 2 deleted at version 2, and creates document 3. B receives these journal changes before the older snapshot rows.

A deletion is represented by a tombstone: a retained record saying that this identity was deleted at a particular version. Removing the target row physically at once would allow a later version-1 snapshot row to recreate it. Keeping version 2 with `deleted=true` makes the deletion part of the ordering evidence.

The target's copy operation uses a conditional upsert:

```sql
ON CONFLICT(doc_id) DO UPDATE
SET version=EXCLUDED.version,body=EXCLUDED.body,
    deleted=EXCLUDED.deleted
WHERE current.version<EXCLUDED.version
```

This is the conflict-handling fragment inside the complete INSERT. `current` names the target table row and `EXCLUDED` the proposed copied value. A version-1 Guide cannot replace version-2 Revised. A version-1 Draft cannot replace the version-2 tombstone. Replaying the same version again has no additional effect.

The rule assumes a single authoritative version history per document. Equal versions with different payloads need investigation; blindly choosing one would hide a broken source or ownership protocol. The script's controlled writer never creates such a conflict, and the final validation compares the full rows, including deleted state.

This is the same broad need addressed by snapshot-plus-change-stream migrations. PostgreSQL logical decoding provides a supported way to extract changes with snapshot/stream semantics, but has its own replay, retention, and consumer responsibilities. The fixture uses an application journal instead and does not claim to implement logical decoding.

## 3.10.4.4 Close the tail before publishing the new route

This fixture assumes one authorized migration controller. Its conditional directory update detects unexpected state, but does not implement election or serialization between competing controllers. A production control plane must prevent competing ownership grants, not merely notice a failed publication afterward.

A final source edit changes document 1 to version 3. The copy is not yet complete, so changing the directory now would expose an old target.

The controller locks A's ownership row, changes `accepting` to false, and reads the journal tail. Writers already holding the guard must finish before that lock is acquired; later writers see the closed flag and fail. After the fencing transaction commits, A can no longer accept writes through the guarded path.

B applies the tail, including already-delivered records. Version checks make that replay idempotent. Source and target rows then match exactly, including the deletion marker. Only after this comparison does B become accepting at epoch 2 and the directory change conditionally from A/epoch 1 to B/epoch 2.

```text
A active -> snapshot + changes -> close A's write gate
                                         |
                               replay final tail
                                         |
                                  compare data
                                         |
                          activate B / publish epoch 2
```

The directory update uses the expected previous owner and epoch in WHERE and checks one affected row. That detects an unexpected competing directory change instead of overwriting it without evidence.

There is an availability gap: A is closed before B's route is published. Requests using the old route receive a refresh/retry signal, not an accepted write on a stale authority. If activation and publication are interrupted, a recoverable controller must inspect the recorded states and resume safely. The script executes this order but does not implement recovery of every controller crash point.

The lesson's read comparisons are administrative validation queries. A production read path requiring current state must also respect placement generations; after new writes on B, an old direct read from A is no longer proof of current data.

## 3.10.4.5 Reject old epochs and budget the move itself

After cutover, both an A/epoch-1 write and a B/epoch-1 write fail. A fresh B/epoch-2 write succeeds, producing version 4. Retaining the old data temporarily does not authorize the old placement to accept new writes.

Do not “roll back” by simply re-enabling A after B has accepted changes. Its state is now behind. A reverse move needs its own transfer and newer ownership generation. Otherwise the repair can create the split-authority problem that [3.9.3](QA-3.9.3-failover.md#topic-3-9-3) explained for primary failover.

Move the whole required consistency unit: associated rows, relevant indexes, deduplication state, and other data needed by its operations. The fixture moves document state only and does not implement application-request deduplication. Idempotent copy replay is a different property from at-most-once business writes.

Copy work consumes source reads, target writes, network, log retention, and possibly replica capacity. If the change stream grows faster than the copy catches up, the move may never reach a small cutover tail without throttling writes or changing the plan. Reserve temporary capacity and monitor user latency while limiting transfer concurrency.

Cleanup also has a horizon. Retire the old copy, journal, and tombstones only after required retries, copy consumers, and recovery obligations can no longer refer to their older state. A convenient clock delay is not proof that every old consumer has finished. Data retirement and ownership publication are separate stages.

## 3.10.4.6 Rehearse out-of-order copy and cutover

Use `scale_lab.py` and the pinned environment from 3.10.1. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Save as `rebalance_check.py` and run `.venv/bin/python rebalance_check.py`.

A and B are independent databases on one local server. Each contains only the moving bucket, so its document/journal queries need no additional bucket column in this simplified schema. The directory lives in the third database. This is a controlled serial schedule with intentionally interleaved copy phases, not a real distributed migration under load.

`write` owns the source transaction and guard. `apply` owns a target batch transaction and conditional version updates. `snapshot` remembers the old rows; `watermark` bounds the changes that follow; `tail` catches the final source state after fencing. The final standard-library hash calculation compares mapping churn separately from actual database movement.

```python file=rebalance_check.py
from hashlib import sha256
from scale_lab import ScaleLab,scalar

class StaleRoute(Exception):
    pass


def write(db,epoch,doc_id,body,deleted=False):
    with db.transaction():
        guard=db.execute('SELECT epoch,accepting FROM ownership WHERE bucket=7 FOR UPDATE').fetchone()
        if guard!=(epoch,True):
            raise StaleRoute('refresh the placement directory')
        previous=db.execute('SELECT version FROM documents WHERE doc_id=%s',(doc_id,)).fetchone()
        version=1 if previous is None else previous[0]+1
        db.execute('''INSERT INTO documents VALUES(%s,%s,%s,%s)
            ON CONFLICT(doc_id) DO UPDATE SET version=EXCLUDED.version,
                body=EXCLUDED.body,deleted=EXCLUDED.deleted''',(doc_id,version,body,deleted))
        db.execute('INSERT INTO changes(doc_id,version,body,deleted) VALUES(%s,%s,%s,%s)',
                   (doc_id,version,body,deleted))
    return version


def apply(db,rows):
    with db.transaction():
        for row in rows:
            db.execute('''INSERT INTO documents AS current VALUES(%s,%s,%s,%s)
                ON CONFLICT(doc_id) DO UPDATE SET version=EXCLUDED.version,
                    body=EXCLUDED.body,deleted=EXCLUDED.deleted
                WHERE current.version<EXCLUDED.version''',row)


with ScaleLab() as lab:
    directory=lab.db
    directory.execute('CREATE DATABASE placement_a')
    directory.execute('CREATE DATABASE placement_b')
    a,b=lab.connect('placement_a'),lab.connect('placement_b')
    for db in (a,b):
        db.execute('CREATE TABLE ownership(bucket integer PRIMARY KEY,epoch integer,accepting boolean)')
        db.execute('''CREATE TABLE documents(doc_id integer PRIMARY KEY,version integer NOT NULL,
            body text NOT NULL,deleted boolean NOT NULL)''')
        db.execute('''CREATE TABLE changes(seq bigserial PRIMARY KEY,doc_id integer,
            version integer,body text,deleted boolean)''')
    a.execute('INSERT INTO ownership VALUES(7,1,true)')
    b.execute('INSERT INTO ownership VALUES(7,1,false)')
    directory.execute('CREATE TABLE routes(bucket integer PRIMARY KEY,placement text,epoch integer)')
    directory.execute("INSERT INTO routes VALUES(7,'a',1)")
    write(a,1,1,'Guide'); write(a,1,2,'Draft')
    with a.transaction():
        a.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        watermark=scalar(a,'SELECT COALESCE(MAX(seq),0) FROM changes')
        snapshot=a.execute('SELECT doc_id,version,body,deleted FROM documents ORDER BY doc_id').fetchall()
    write(a,1,1,'Revised')
    write(a,1,2,'Draft',deleted=True)
    write(a,1,3,'New document')
    delta=a.execute('SELECT doc_id,version,body,deleted FROM changes WHERE seq>%s ORDER BY seq',(watermark,)).fetchall()
    apply(b,delta)
    apply(b,snapshot)  # Deliberately deliver older copy data after new changes.
    assert b.execute('SELECT body,version FROM documents WHERE doc_id=1').fetchone()==('Revised',2)
    assert scalar(b,'SELECT deleted FROM documents WHERE doc_id=2') is True
    write(a,1,1,'Final source edit')
    with a.transaction():
        a.execute('SELECT bucket FROM ownership WHERE bucket=7 FOR UPDATE')
        a.execute('UPDATE ownership SET accepting=false WHERE bucket=7')
        tail=a.execute('SELECT doc_id,version,body,deleted FROM changes WHERE seq>%s ORDER BY seq',(watermark,)).fetchall()
    apply(b,tail)
    apply(b,tail)  # Replay is idempotent by document version.
    source=a.execute('SELECT * FROM documents ORDER BY doc_id').fetchall()
    assert b.execute('SELECT * FROM documents ORDER BY doc_id').fetchall()==source
    b.execute('UPDATE ownership SET epoch=2,accepting=true WHERE bucket=7')
    assert directory.execute("UPDATE routes SET placement='b',epoch=2 WHERE bucket=7 AND placement='a' AND epoch=1").rowcount==1
    for db,old_epoch in [(a,1),(b,1)]:
        try:
            write(db,old_epoch,1,'stale overwrite')
        except StaleRoute:
            pass
        else:
            raise AssertionError('stale ownership accepted')
    assert write(b,2,1,'After cutover')==4
    assert scalar(b,'SELECT count(*) FROM documents WHERE NOT deleted')==2
    hashes=[int.from_bytes(sha256(str(n).encode()).digest()[:8],'big') for n in range(1000)]
    modulo_moved=sum(h%4!=h%5 for h in hashes)
    bucket_moved=sum(h%16==7 for h in hashes)
    assert modulo_moved>600 and bucket_moved<modulo_moved
    print('v2 update and tombstone survived older copy; fenced tail matched exactly; stale epochs rejected; target v4 accepted')
    print('1000-key placement changes: modulo4->5',modulo_moved,'moving one of16 fixed buckets',bucket_moved)
```

The executed checks preserved a version-2 update and tombstone against an older snapshot, replayed the fenced tail twice without regression, compared complete source/target rows, rejected old ownership epochs, and accepted the target's version-4 update. Two live documents remained after excluding the tombstone. Mapping calculations changed 801 keys for modulo four-to-five and 69 for moving one fixed bucket.

No independent host failure, real concurrent writer stress, controller-crash recovery, logical-decoding deployment, multi-bucket journal ordering, automatic read routing, request deduplication, or production online-move performance was tested. Citus's managed shard-movement mechanisms are documented alternatives, not implemented by this harness.

## 3.10.4.7 Try racing a deletion with a copy

A target physically removes a copied document when it sees a delete, then receives an older initial snapshot row for that ID. What evidence prevents resurrection?

None remains if the deletion's ordering information was discarded. Preserve a tombstone or an equivalent version-aware deletion record through the copy/replay horizon, then reject the older state. A missing row is not enough to distinguish “never copied” from “deleted after copying.”

For an investigation variation, pause after fencing A but before publishing B. List which requests may succeed, which must retry or wait, and what durable state lets a restarted controller choose the next step. Preserve the single-writer invariant before optimizing away the cutover pause.

Rebalancing transfers authority as well as bytes. Versions protect the copied history, while fencing and placement generations determine which copy may continue that history.

## Sources

- [Dynamo: Amazon's Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — original SOSP 2007 paper; consistent hashing, virtual nodes, and partition movement concepts.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — the snapshot boundary used for the initial copy.
- [PostgreSQL 18: Explicit Locking](https://www.postgresql.org/docs/18/explicit-locking.html) — row-lock coordination used by the write guard and cutover fence.
- [PostgreSQL 18: Logical Decoding Concepts](https://www.postgresql.org/docs/18/logicaldecoding-explanation.html) — documented snapshot/change-stream mechanisms and replay obligations, discussed as an alternative.
- [Citus 13.0: Cluster Management](https://docs.citusdata.com/en/stable/admin_guide/cluster_management.html) — shard-placement/rebalancing operations and movement granularity; documentation only.

Verified on: 2026-12-12

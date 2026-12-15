<a id="topic-5-3-21"></a>
# 5.3.21 Distributed locks

Two Guide workers can finish the same ingestion attempt after a delivery timeout. The team adds a lock so only one should publish its result. Worker A acquires it and pauses. The lock expires; B acquires it and publishes a newer result. A resumes and publishes its old result afterward. The lock service made progress exactly as intended, yet the protected resource was corrupted.

## 5.3.21.1 Expiring permission does not stop a process

A **distributed lock** coordinates access among processes that cannot share one in-memory mutex. A mutex is a mutual-exclusion primitive; only its holder may enter the protected section under the primitive's rules. Across machines, clients can crash, pause, lose messages, or become separated from the authority while continuing to run.

A **lease** grants ownership for a limited interval. Expiry lets another worker proceed without waiting forever for a dead holder. It cannot forcibly stop an old process from executing instructions or delivering a delayed network request. The holder's belief and the authority's current decision can therefore diverge.

```text
A: acquire 1 -> pause ------------------> delayed write 1
lease:          expires
B:                    acquire 2 -> write 2
resource:                          must reject old write 1
```

A larger expiry reduces how often a long operation loses its lease, but increases recovery delay after a crash. No finite duration guarantees safety against an unbounded pause. Renewal improves continued ownership only while it succeeds under the authority's rules; a client must treat uncertain renewal as uncertain permission.

Before adding a lock, ask whether SQL already provides the needed condition. A uniqueness constraint, row lock, or conditional revision update may express the state transition directly. [5.3.11](QA-5.3.11-queue-stream-ordering-acknowledgement-redelivery-and-dlq.md#topic-5-3-11) used inbox identity and a version guard without assuming the worker executes only once. A lock should not replace those durable correctness boundaries.

## 5.3.21.2 Ownership-safe release solves one failure

A minimal lease acquisition must atomically establish ownership and expiry if the lease is available. With Redis, the documented single-instance pattern combines a conditional set with expiry and a unique owner value. Splitting “set if absent” and “set expiry” creates a crash window leaving a nonexpiring lock.

Release must compare the stored owner value before deleting. Otherwise A can wake after expiry and delete B's newly acquired lease. A random unique owner nonce can distinguish acquisitions for this equality check. It does not say which acquisition is newer.

Our model returns a monotonically increasing number on acquisition. That number also distinguishes owners for release, but its more important role is ordering authority generations. The authority must preserve nonreuse across recovery; resetting its counter can defeat the protection.

## 5.3.21.3 Make the resource reject obsolete authority

A **fencing token** is a generation attached to protected operations so the resource can reject older authority. Suppose A receives token 1 and B later receives token 2. The resource retains the greatest token it has accepted. After accepting B's token 2, it rejects a delayed operation carrying token 1.

The decisive condition must be enforced with the effect:

```sql
UPDATE resource SET fence=?, value=?
WHERE id=7 AND fence<=?;
```

Bind the incoming token into both token placeholders. If the stored fence is 2 and the incoming token is 1, the predicate is false and no update occurs. If it is 1 and the incoming token is 2, the row advances to fence 2 and stores B's result atomically. Checking the fence in a separate query and then updating unconditionally would reintroduce a race.

This highest-seen rule has a precise boundary: it rejects token 1 after the resource has observed token 2. Merely granting token 2 elsewhere does not instantaneously inform the resource. If the product must reject all old operations immediately at a new grant, integrate the generation change with resource authority or use a protocol that enforces that stronger boundary. Do not claim lease expiry alone supplies it.

Allowing equal tokens supports several operations by one lease generation. It does not order those operations internally or deduplicate them. Guide still needs operation identities and revision predicates where repeated or delayed operations within one generation could cause harm.

## 5.3.21.4 Execute the pause-and-resume history

Save this complete Python 3.13 fixture as `fencing_trace.py` and run directly. The lease authority is a serialized, deterministic model; the protected update uses an actual SQLite transaction.

Runnable file: [fencing_trace.py](code/5.3.21/fencing_trace.py). Run from `docs/sde` with `python code/5.3.21/fencing_trace.py`. The complete file is reproduced below.

```python file=fencing_trace.py
import sqlite3

class LeaseAuthority:
    # Serialized deterministic authority; not a network lock service.
    def __init__(self):
        self.current = None
        self.counter = 0
        self.last_ms = 0

    def acquire(self, owner, now_ms, ttl_ms):
        if type(now_ms) is not int or type(ttl_ms) is not int:
            raise ValueError('integer times required')
        if now_ms < self.last_ms or ttl_ms <= 0:
            raise ValueError('invalid time or duration')
        self.last_ms = now_ms
        if self.current is not None and now_ms < self.current[2]:
            return None
        self.counter += 1
        self.current = (owner, self.counter, now_ms + ttl_ms)
        return self.counter

    def release(self, owner, token):
        if self.current is None or self.current[:2] != (owner, token):
            return False
        self.current = None
        return True

with sqlite3.connect(':memory:') as db:
    db.execute('CREATE TABLE resource (id INTEGER PRIMARY KEY, fence INTEGER, value TEXT)')
    db.execute("INSERT INTO resource VALUES (7,0,'initial')")
    db.commit()
    def write(token, value):
        with db:
            changed = db.execute('UPDATE resource SET fence=?,value=? '
                                 'WHERE id=7 AND fence<=?',
                                 (token, value, token)).rowcount
        return changed == 1

    leases = LeaseAuthority()
    a = leases.acquire('worker-A', 0, 10)
    assert a == 1 and write(a, 'A before pause')
    assert leases.acquire('worker-B', 9, 10) is None
    b = leases.acquire('worker-B', 10, 10)
    assert b == 2 and write(b, 'B current result')
    assert not leases.release('worker-A', a)
    assert not write(a, 'A delayed result')
    assert db.execute('SELECT fence,value FROM resource').fetchone() == (2, 'B current result')
    assert leases.release('worker-B', b)
print('lease expiry, ownership-safe release, stale-write fencing passed')
```


At time 0, A obtains token 1 with expiry 10 and writes. B is refused at time 9. At time 10, equality means the old interval has ended, so B obtains token 2 and writes. A's release then fails the ownership comparison, preserving B's lease. A's delayed resource update affects zero rows because the stored fence is already 2. The final value remains B's result.

The assertions were executed with Python 3.13.11 and SQLite 3.45.1. They verify this exact history and the local conditional update. The authority is not durable, replicated, threaded, or networked; it cannot be used as a production lock service. No hardware failure, network partition, multi-host fencing, or recovery-time objective was tested.

The resource must also trust token issuance. An arbitrary caller allowed to submit a huge invented token could exclude legitimate holders. Authenticate callers, scope tokens to the resource or coordination domain, preserve monotonic authority across recovery, and prevent bypass writes that omit the fence. A token that is generated correctly but never checked by the storage path provides no protection.

## 5.3.21.5 Choose the coordination service from the failure model

A consensus-backed service coordinates a replicated decision history using a protocol for agreement despite specified failures. etcd documents linearizable key-value operations and ordered revisions, with qualifications for interfaces such as watches and explicitly weaker read modes. A lock recipe using those features still needs correct lease handling and enforcement at the external resource; buying the coordination service does not rewrite the resource API.

Google's Chubby paper describes sequencers carried to servers so stale lock-holder requests can be detected. That is a documented example of moving authority evidence to the place where an effect occurs. It does not imply every external API accepts such evidence.

Redis's lock documentation discusses asynchronous-failover risks, timing assumptions, and fencing, and links the debate around Redlock. A majority of independent lock instances is not interchangeable with a consensus proof. Evaluate the exact failure and timing assumptions rather than treating “distributed” as a sufficient guarantee. For a correctness-critical SQL transition, a database condition may be easier to substantiate than a separate lease whose failure assumptions the application cannot enforce.

If Guide calls a model provider that accepts neither a fencing token nor a durable idempotency identity, a lock cannot prove that the provider performs the call once. Retain intent and observed results, bound duplicate risk, and define reconciliation for ambiguous outcomes. The resource's capabilities constrain the promise.

## 5.3.21.6 Try removing the resource check

Replace `WHERE id=7 AND fence<=?` with an unconditional update for ID 7. Does ownership-safe release still protect the result?

No. A cannot delete B's lease, but it can still overwrite B's stored value. Safe release protects the lease record; fencing protects the resource effect. These mechanisms cooperate without providing the same property.

For a second exercise, restart the authority with its counter reset after the resource has stored fence 2. A legitimate new token 1 will be rejected. That prevents an obsolete-looking write but stalls progress; allowing it blindly would risk stale authority. Durable generation management is needed for both safe rejection and useful recovery.

A lease lets another worker proceed after silence; it does not silence the former worker. Correctness comes from making the effect itself reject obsolete authority, while retaining identities and state rules for failures a lock cannot solve.

## Sources

- [Redis distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) — Atomic acquisition, owner-aware release, failure assumptions, and explicit fencing discussion.
- [etcd 3.6 API guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/) — Linearizable key-value operations and revision/order qualifications; no etcd cluster tested.
- [Burrows: The Chubby lock service](https://storage.googleapis.com/gweb-research2023-media/pubtools/4444.pdf) — Original OSDI 2006 paper, including sequencers for stale-holder detection.

Verified on: 2026-12-15

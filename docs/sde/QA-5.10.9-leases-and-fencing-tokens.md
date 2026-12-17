<a id="topic-5-10-9"></a>
# 5.10.9 Leases and fencing tokens

Guide's index builder A holds a ten-second lease and pauses for eleven seconds. B acquires the released opportunity and publishes a new generation. A resumes and sends its delayed result. The lease expired correctly; the old process did not stop. To preserve progress and protect output, we need to distinguish expiring ownership from the recipient's rule for accepting a write.

## 5.10.9.1 Derive the lease from the failed-worker problem

A **lease** grants authority for a limited interval under an authority's clock and renewal rules. If a holder crashes, expiry lets another worker proceed without waiting forever. A time-to-live, or TTL, is a configured lifetime. The holder's locally stored token remains a byte string or integer after expiry; the authority has no mechanism that erases it from a paused process's memory.

The example uses one lease scope `acme/index`, a tenant-qualified publication target. At logical second 0, A receives generation 1 with expiry 10. At second 9, B cannot acquire. At exact equality 10, A's lease is expired and B receives generation 2. Equality is a deliberate interval convention: the lease is valid before its expiry, not at it.

```text
A/1: acquire -- pause ----------------------> old write
lease:             expires
B/2:                       acquire -> new write
resource:                       must compare generations
```

A longer TTL delays recovery after a dead worker and reduces some accidental expiries, but cannot protect against every pause or delayed request. Renewal helps only when the authority actually accepts it. A timeout during renewal leaves an uncertain outcome; it does not establish renewed ownership.

## 5.10.9.2 Keep release safe without confusing uniqueness with order

A release must identify the acquisition it is releasing. If A deletes the lease key unconditionally after B acquired, A can destroy B's ownership. The same owner/token comparison is needed for renewal; an expired A must not revive its old generation over B's current one.

The partial renewal condition is:

```sql
WHERE scope=? AND owner=? AND token=? AND expires>?
```

All four facts are checked by the authority's update. Our owner string distinguishes the worker in the fixture and token distinguishes the acquisition. A random acquisition nonce can provide equality-based ownership identity, but does not inherently order two acquisitions. A monotonically increasing generation supplies that extra newer-versus-older relation.

The source of generations must retain nonreuse across recovery. A database restore that rolls the generation counter backward can make a stale token compare as new. Also bind the token to the correct tenant/resource scope and authenticate the path that issues or submits it; a client inventing a larger integer must not obtain authority by arithmetic.

## 5.10.9.3 Let the resource remember the newest authority it has seen

A **fencing token** accompanies protected operations so the recipient can refuse obsolete authority. Our resource keeps a high-water mark, the largest accepted generation. The partial publication statement is:

```sql
UPDATE resource SET fence=?,value=?
WHERE scope=? AND fence<=?
```

The incoming token is used for both fence bindings. After token 2 has installed `current`, token 1 fails the predicate and changes no row. Checking the fence and updating the value in the same SQL statement avoids the separate check-then-write race from [5.10.5](QA-5.10.5-leader-election-vs-write-safety.md#topic-5-10-5).

Why `<=` rather than `<`? This policy permits multiple operations in the same authority generation. It fences older owners, but does not deduplicate repeated commands or order different commands within one owner period. A repeated increment under token 2 could still increment twice. Use request identity and, where needed, a per-operation sequence for those properties.

## 5.10.9.4 Name the boundary high-water fencing actually enforces

B acquiring token 2 does not by itself update a separate recipient's high-water mark. Before the resource has seen 2, it can still accept A's token 1. The script tests this explicitly. Only after the first successful token-2 publication does it reject the old token.

If the requirement is “no old operations after B is activated,” install the new epoch at the resource before reporting B ready, as in [5.10.5](QA-5.10.5-leader-election-vs-write-safety.md#topic-5-10-5). If the requirement is “only a currently live lease may write,” the resource needs a protocol that verifies live authority atomically with the effect, or a safe coupling to lease state. Merely carrying an increasing integer does not imply that stronger promise.

A recipient can instead validate a current sequencer through an authority-aware protocol. Chubby's published design describes sequencers containing lock generation information that clients carry to destination servers for validation. That documented mechanism motivates the recipient boundary; it does not turn this SQLite model into Chubby.

## 5.10.9.5 Put the teaching authority in real transactions

The saved example uses two SQLite tables. `lease` stores owner, expiry, and generation; `resource` stores the independently accepted fence and value. Acquisition begins `BEGIN IMMEDIATE`, which obtains the write transaction before reading and changing the lease row. This serializes the local competing acquisitions instead of letting both read the same available state.

Every function opens and closes its own connection. A committed resource fence is therefore re-read across connections, rather than surviving only in a Python object's memory. This tests actual local transaction behavior and retained database state. It does not simulate distributed consensus, clock skew, storage failure, or restoration from an old backup.

Time is supplied as trusted integer logical seconds. In a production service, clients cannot choose `now` to force expiry. The authority defines clock and renewal semantics; a holder measuring elapsed time uses an appropriate local monotonic clock and conservative protocol assumptions rather than comparing arbitrary host timestamps. [5.10.7](QA-5.10.7-physical-vs-logical-clocks.md#topic-5-10-7) explains those clock distinctions.

## 5.10.9.6 Run the stale holder against the resource

Python 3.13 standard library and its SQLite support are sufficient. The file creates a temporary database and tests pre-expiry refusal, expiry equality, stale renewal/release, an old publication before the newer fence arrives, rejection afterward, and a same-epoch second write. It then renews and releases B and issues four actual threaded acquisitions; one transaction should receive the next token, 3.

Runnable file: [lease_fences.py](code/5.10.9/lease_fences.py). From `docs/sde`, run `python code/5.10.9/lease_fences.py`. The complete saved file follows.

```python file=lease_fences.py
"""SQLite-backed lease generations and recipient high-water fencing; logical seconds."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE lease(scope TEXT PRIMARY KEY NOT NULL,token INTEGER NOT NULL,
                           owner TEXT,expires INTEGER NOT NULL);
        CREATE TABLE resource(scope TEXT PRIMARY KEY NOT NULL,fence INTEGER NOT NULL,value TEXT);
        INSERT INTO lease VALUES('acme/index',0,NULL,0);
        INSERT INTO resource VALUES('acme/index',0,'initial');
        """)


def acquire(path, scope, owner, now, duration=10):
    if not owner or type(duration) is not int or duration <= 0:
        raise ValueError("owner and positive integer duration required")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        token, current, expires = db.execute(
            "SELECT token,owner,expires FROM lease WHERE scope=?", (scope,)).fetchone()
        if current is not None and now < expires:
            return None
        token += 1
        db.execute("UPDATE lease SET token=?,owner=?,expires=? WHERE scope=?",
                   (token, owner, now + duration, scope))
        return token


def renew(path, scope, owner, token, now, duration=10):
    if type(duration) is not int or duration <= 0:
        raise ValueError("positive integer duration required")
    with closing(sqlite3.connect(path)) as db, db:
        changed = db.execute("""UPDATE lease SET expires=?
            WHERE scope=? AND owner=? AND token=? AND expires>?""",
            (now + duration, scope, owner, token, now)).rowcount
        return changed == 1


def release(path, scope, owner, token):
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute("UPDATE lease SET owner=NULL,expires=0 "
                          "WHERE scope=? AND owner=? AND token=?",
                          (scope, owner, token)).rowcount == 1


def publish(path, scope, token, value):
    if type(token) is not int or token <= 0:
        raise ValueError("positive authority generation required")
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute("UPDATE resource SET fence=?,value=? "
                          "WHERE scope=? AND fence<=?",
                          (token, value, scope, token)).rowcount == 1


def read(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT fence,value FROM resource WHERE scope='acme/index'").fetchone()


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "state.db"
        setup(path)
        old = acquire(path, "acme/index", "A", 0)
        assert old == 1 and acquire(path, "acme/index", "B", 9) is None
        new = acquire(path, "acme/index", "B", 10)
        assert new == 2
        assert not renew(path, "acme/index", "A", old, 10)
        assert not release(path, "acme/index", "A", old)
        assert publish(path, "acme/index", old, "old before new fence arrives")
        assert publish(path, "acme/index", new, "current")
        assert not publish(path, "acme/index", old, "late old")
        assert read(path) == (2, "current")
        assert publish(path, "acme/index", new, "same epoch second write")
        assert read(path) == (2, "same epoch second write")
        assert renew(path, "acme/index", "B", new, 19, 10)
        assert acquire(path, "acme/index", "C", 20) is None
        assert release(path, "acme/index", "B", new)
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as pool:
            attempts = list(pool.map(lambda i: acquire(path, "acme/index", str(i), 21), range(4)))
        assert sum(token is not None for token in attempts) == 1
        assert next(token for token in attempts if token is not None) == 3
    print("expiry equality, owner-safe renew/release, persisted high-water fencing passed")
    print("old write before new fence remains possible; same-epoch writes need more rules")
```

## 5.10.9.7 Try turning the publication into an increment

Exercise: replace the value assignment with a usage increment and retry the same token-2 command after its response is lost. Does the fence prevent a repeated increment? Then restore the resource table to fence 0 while an old token 1 still exists.

Solution: the equal-token predicate accepts both increments. A retained command identity must make the effect idempotent independently of fencing. Resetting the resource's high-water mark can accept the old token again; recovery must preserve the authority ordering or establish a new trusted incarnation. Backups are part of the correctness boundary, not just an operational detail.

The local run verifies SQL conditions and selected schedules. It does not verify real distributed leases, durable monotonicity through hardware failure, or the safety of an external destination that lacks such a condition.

Expiry lets the system move on; fencing tells a cooperating recipient which old requests to refuse. State exactly when that recipient learns the newer generation, because that is where the protection begins.

## Sources

- [The Chubby lock service for loosely-coupled distributed systems](https://storage.googleapis.com/gweb-research2023-media/pubtools/4444.pdf) — Burrows, 2006, section 2.4; sequencers, generation state, and recipient rejection of obsolete authority.
- [Redis: Distributed Locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) — Documented acquisition lifetime, unique ownership values, and compare-before-release obligations; not an executed Redis experiment.
- [SQLite Transaction Documentation](https://www.sqlite.org/lang_transaction.html) — BEGIN IMMEDIATE and local write-transaction behavior used by the actual fixture.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Connection transactions and parameterized SQL used by the saved file.

Verified on: 2026-12-17

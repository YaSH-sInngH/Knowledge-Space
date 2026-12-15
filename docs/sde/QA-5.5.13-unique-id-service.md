<a id="topic-5-5-13"></a>
# 5.5.13 Tier 2: unique-ID service

Guide's worker fleet needs many operation IDs, and calling one central allocator for every ID becomes an avoidable network dependency. Giving workers blocks seems easy until one restarts and reuses a block whose first IDs were already issued. The service must preserve uniqueness across allocation, client recovery, and restored allocator state—not merely return increasing numbers during one process lifetime.

## 5.5.13.1 Choose the guarantee before choosing the format

A unique-ID service may promise global uniqueness within a namespace, ordering, compactness, or local generation during an outage. These are different requirements. A numeric sequence is easy to store and compare but predictable; it is not a secret credential. A time-bearing identifier may leak creation information without proving causal or commit order.

[5.3.18](QA-5.3.18-id-generation.md#topic-5-3-18) developed UUIDs and a time/worker/sequence layout, including rollback and restart failures. Here we design an allocation service around recovery. For the chosen hypothetical workload, uniqueness matters, gaps are allowed, and numbers do not need to reflect global real-time order.

UUIDv4 can avoid a centralized allocation service under a probabilistic randomness model. UUIDv7 provides a different time-oriented format in RFC 9562, but its actual library support must match the runtime: Python 3.13's standard `uuid` module does not offer `uuid7()`. A centralized or block allocator is useful only if its additional contract is worth operating it.

## 5.5.13.2 Amortize coordination with permanently reserved ranges

Keep one durable high-water mark. A request for ten IDs atomically advances it from 1 to 11 and grants `[1,11)`: IDs 1 through 10. The next request starts at 11. The half-open interval makes size equal to `end-start` and avoids ambiguity at adjoining boundaries.

```text
allocator high-water: 1 -> 11 -> 21 -> 31
worker A receives:   [1,11)
worker B receives:          [11,21)
worker C receives:                  [21,31)
```

Allocated ranges are never automatically reclaimed in this design. If a worker dies after using only 1 and 2, the remaining numbers can be abandoned. Reassigning them without knowing every issued ID would risk duplicates. Gaps are the deliberate price of simpler uniqueness.

With blocks of 1,000 IDs, a hypothetical demand of one million IDs per second requires at least about 1,000 range grants per second rather than one million individual grants, before retries and uneven usage. A hot central high-water row still serializes grants; the arithmetic identifies a candidate optimization, not a measured capacity claim.

## 5.5.13.3 Make a lost grant response recoverable

A client sends its authenticated identity, allocation request key, and size. The service stores `(client, key, size, start, end)` with the high-water update. An ambiguous retry with the same meaning returns the same range; a changed size under that identity is refused.

The partial replay branch is:

```python
if prior:
    if prior[0] != size:
        raise ValueError('reservation identity conflict')
    return prior[1:]
```

The slice excludes size and returns the stored boundaries. Without a retained grant receipt, retrying after a lost reply might allocate another range. That can preserve global uniqueness by wasting the first range, but it changes the client's recovery and audit semantics. Choose rather than accidentally mix those contracts.

The grant does not authorize two client processes to issue the same range independently. A client that has already issued IDs must retain its cursor safely, coordinate exclusive range ownership, or discard the entire old range after restart and request a fresh one. Replaying an allocation response resolves uncertain granting; it does not prove uncertain local consumption never occurred.

## 5.5.13.4 Run the allocator and expose the client mistake

The complete Python 3.13 file uses a temporary SQLite database. Writer serialization and the reservation key make the local allocator decisions atomic. Its fixed maximum keeps stored values within the chosen signed-integer horizon; approaching the horizon is an explicit operational failure, not a wrap to zero.

Runnable file: [id_ranges.py](code/5.5.13/id_ranges.py). From `docs/sde`, run `python code/5.5.13/id_ranges.py`. The complete file is reproduced below.

```python file=id_ranges.py
"""Durable nonreclaimed numeric range allocation; IDs are not access tokens."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE sequence(id INTEGER PRIMARY KEY CHECK(id=1),next_value INTEGER NOT NULL);
        INSERT INTO sequence VALUES (1,1);
        CREATE TABLE reservations(client TEXT NOT NULL,key TEXT NOT NULL,size INTEGER,start INTEGER,end INTEGER,
                                  PRIMARY KEY(client,key));
        ''')


def reserve(path, client, key, size):
    if any(type(value) is not str or not value for value in (client,key)):
        raise ValueError('nonempty client and request identity required')
    if type(size) is not int or not 1 <= size <= 1000:
        raise ValueError('range size outside policy')
    with closing(sqlite3.connect(path,timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT size,start,end FROM reservations WHERE client=? AND key=?',
                               (client,key)).fetchone()
            if prior:
                if prior[0] != size:
                    raise ValueError('reservation identity conflict')
                return prior[1:]
            start = db.execute('SELECT next_value FROM sequence WHERE id=1').fetchone()[0]
            end = start+size
            if end > 2**63-1:
                raise OverflowError('allocator horizon reached')
            db.execute('UPDATE sequence SET next_value=? WHERE id=1',(end,))
            db.execute('INSERT INTO reservations VALUES (?,?,?,?,?)',(client,key,size,start,end))
            return start,end


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'ids.db'; setup(path)
        with ThreadPoolExecutor(max_workers=4) as pool:
            blocks = list(pool.map(lambda n: reserve(path,f'worker-{n}','batch-1',10),range(4)))
        assert sorted(blocks) == [(1,11),(11,21),(21,31),(31,41)]
        assert reserve(path,'worker-0','batch-1',10) == blocks[0]
        after_restart = reserve(path,'worker-0','batch-2',10)
        assert after_restart == (41,51)
        # Replaying a block is not permission for two issuers to restart its cursor.
        start, end = blocks[0]
        issuer_a, issuer_b = iter(range(start,end)),iter(range(start,end))
        assert next(issuer_a) == next(issuer_b)  # deliberately exposed misuse
    print('disjoint concurrent ranges, durable high-water mark, replay, restart misuse passed')


if __name__ == '__main__':
    main()
```


Four concurrent requests receive four disjoint ten-ID intervals. Reopening through a fresh connection preserves the high-water mark and the next grant begins at 41. A repeated worker-0 request returns its original grant, independent of which thread won the first interval.

The final assertion intentionally demonstrates misuse: two iterators restarting from the same retained range return the same first ID. This is a passing counterexample test, not a claim that shared consumption is safe. The service's grant uniqueness and the client's issue uniqueness have different responsibilities.

Execution used CPython 3.13.11 and SQLite 3.45.1. Database reopening is real; replicated failover, backup restoration, exclusive client ownership, and multi-region operation were not tested. PostgreSQL sequences document concurrent distinct allocation and allowed gaps, but the SQLite range service does not claim to implement every PostgreSQL sequence behavior.

## 5.5.13.5 Recover authority without moving backward

A restored allocator backup can contain a high-water mark lower than ranges already handed out. Starting it immediately can repeat IDs even if every local transaction is otherwise correct. Disaster recovery must preserve or safely advance beyond all prior allocations, or establish a nonreused epoch namespace that old issuers cannot collide with.

Replicating the counter asynchronously and promoting a lagging replica creates the same danger. Choose a durable authority and failover protocol whose acknowledged-grant contract fits the requirement. A majority-looking configuration is not itself proof of nonreuse. Availability during partition may need to give way to refusing new grants while existing permanently reserved blocks continue within their ownership rules.

Per-region prefixes or disjoint namespaces can reduce coordination, but prefix ownership and lifetime become part of correctness. Clock-based worker generators similarly move coordination into worker identity, time rollback, and sequence-exhaustion rules; they do not eliminate it.

Allocation order is not business commit order. Worker B can use an ID from a higher range before A uses its first lower value. If downstream needs transaction chronology, store and define that chronology separately. A globally increasing service response also does not make issued IDs suitable for authorization.

## 5.5.13.6 Try reclaiming idle ranges

A worker has not contacted the allocator for an hour. Can the service safely reassign its unused suffix just from that silence?

No. The worker may have issued IDs without reporting them, paused, or become partitioned. This design never reclaims. A reclamation protocol would need enforceable issuer fencing and complete consumption knowledge or another noncollision construction.

For another exercise, restore yesterday's SQLite file after issuing today's grants. Which test would detect the real failure? Retain previously issued/granted ranges outside the restored instance, request new grants, and check disjointness. A fresh empty test against the restored file alone cannot reveal reuse of forgotten history.

An allocator can give every range a distinct address while a recovering client still repeats the IDs inside it. A defensible service follows uniqueness through both halves of that handoff and through the history a restored authority might otherwise forget.

## Sources

- [RFC 9562: UUIDs](https://www.rfc-editor.org/rfc/rfc9562.html) — Identifier format choices and versioned uniqueness considerations; May 2024.
- [Python 3.13 uuid](https://docs.python.org/3.13/library/uuid.html) — Runtime-supported UUID generation functions.
- [PostgreSQL 18 sequence functions](https://www.postgresql.org/docs/18/functions-sequence.html) — Concurrent distinct sequence allocation and gap/nonrollback qualifications; separate from the executed range allocator.

Verified on: 2026-12-15

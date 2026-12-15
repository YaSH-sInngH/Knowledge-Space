<a id="topic-5-3-18"></a>
# 5.3.18 ID generation

Two Guide workers create ingestion attempts at the same time. If both use “current row count plus one,” they can choose the same ID. If they use the current millisecond, simultaneous work still collides. An identifier must distinguish operations under the actual concurrency and failure model; looking unique in one log is not enough.

## 5.3.18.1 Ask which property the identifier needs

An identifier names an entity or operation. Uniqueness means two distinct things do not receive the same name within the promised scope. Ordering means names can be compared according to some useful relation. Unpredictability means an observer cannot feasibly guess a value. These are separate properties.

Guide's document ID remains scoped by tenant. An ingestion attempt may use a globally generated ID for operational convenience, but a caller possessing it is not thereby authorized. A retry of the same accepted request also needs a retained logical request identity; generating a new random ID for every retry does not deduplicate anything.

A database sequence is a simple centralized allocator. PostgreSQL's `nextval` provides distinct values for concurrent calls under its sequence semantics, but rollbacks can leave gaps. Allocation order is not commit order: transaction A can obtain 10, pause, and commit after transaction B obtains and commits 11. Sequence IDs should not be treated as a perfect chronology of accepted business events.

## 5.3.18.2 Generate locally when coordination is undesirable

A universally unique identifier, or UUID, has a 128-bit format with defined variants and versions. UUID version 4 reserves some bits for format and uses 122 random bits. Under independent uniform generation, collision risk follows the birthday approximation `n(n-1)/(2*2^122)` when that quantity is small. Here n is the number generated. This is a probability model, not a proof that a faulty random generator cannot repeat values.

Python 3.13 provides `uuid4()`. UUID version 7, defined by RFC 9562, incorporates a Unix-millisecond timestamp and additional fields, making time-oriented ordering possible under its rules. Do not write `uuid.uuid7()` in code advertised for Python 3.13: that standard-library API is not available in that version. Choose an explicitly supported dependency or runtime if version 7 is required.

Random-looking IDs can reduce easy enumeration, but access control still checks tenant and object permissions. A public identifier also is not automatically a secret bearer credential. If a URL grants access merely by possession, choose and protect that credential as such.

| Candidate | Useful property | Obligation to examine |
|---|---|---|
| Database sequence | Central distinct allocation | Availability, gaps, allocation versus commit |
| UUIDv4 | Independent local generation | Randomness, probabilistic collision, storage |
| Time/worker/sequence layout | Compact locally ordered values | Clock, worker ownership, restart, exhaustion |

## 5.3.18.3 Make the hidden coordination visible in a small layout

Time/worker/sequence generators combine a timestamp, a worker identifier, and a per-time-unit counter. A timestamp separates time units; worker bits separate generators; sequence bits separate calls on one worker within a time unit. Twitter's archived Snowflake project is a documented historical example of this design family. Our deliberately tiny layout is not its production format.

```text
[ 8 time bits ][ 2 worker bits ][ 2 sequence bits ]
```

Two sequence bits encode 0 through 3. Two worker bits encode 0 through 3. Shifting the time left by four places reserves the lower four bits; shifting worker left by two reserves the sequence bits:

```python
return (now_ms << 4) | (self.worker << 2) | sequence
```

`<<` shifts bits left; `|` combines the nonoverlapping fields. At time 10, worker 2, sequence 0, the value is `160 + 8 + 0 = 168`. Further calls in that millisecond produce 169, 170, and 171. A fifth call cannot wrap to zero without repeating 168, so it must wait for a later time unit or fail explicitly.

Clock rollback creates a similar problem: returning to an already used time can repeat earlier names. Our implementation refuses it. Retaining a logical time can be another policy, but then the timestamp no longer exactly describes wall-clock time, and exhaustion and restart still need treatment.

## 5.3.18.4 Run the failure boundaries, including restart

Save this complete Python 3.13 reference as `id_layout.py` and run it directly.

Runnable file: [id_layout.py](code/5.3.18/id_layout.py). Run from `docs/sde` with `python code/5.3.18/id_layout.py`. The complete file is reproduced below.

```python file=id_layout.py
from threading import Lock
from uuid import uuid4

class ToyIDs:
    # Teaching layout: 8 time bits, 2 worker bits, 2 sequence bits.
    def __init__(self, worker):
        if type(worker) is not int or not 0 <= worker < 4:
            raise ValueError('worker outside two-bit range')
        self.worker, self.last_ms, self.sequence = worker, -1, 0
        self.lock = Lock()

    def next(self, now_ms):
        if type(now_ms) is not int or not 0 <= now_ms < 256:
            raise ValueError('time outside eight-bit epoch')
        with self.lock:
            if now_ms < self.last_ms:
                raise RuntimeError('clock rollback')
            sequence = self.sequence + 1 if now_ms == self.last_ms else 0
            if sequence >= 4:
                raise RuntimeError('sequence exhausted: wait for later time')
            self.last_ms, self.sequence = now_ms, sequence
            return (now_ms << 4) | (self.worker << 2) | sequence

def unpack(value):
    return value >> 4, (value >> 2) & 3, value & 3

worker = ToyIDs(2)
ids = [worker.next(10) for _ in range(4)]
assert ids == [168, 169, 170, 171]
assert unpack(ids[0]) == (10, 2, 0)
try:
    worker.next(10)
except RuntimeError:
    pass
else:
    raise AssertionError('sequence wrapped')
assert worker.next(11) == 184
try:
    worker.next(9)
except RuntimeError:
    pass
else:
    raise AssertionError('clock rollback accepted')
# A restart without retained state can repeat an already issued value.
assert ToyIDs(2).next(10) == ids[0]
random_id = uuid4()
assert random_id.version == 4
print('layout, sequence exhaustion, rollback, restart collision, UUIDv4 passed')
```


The tests were executed with Python 3.13.11. They check exact packed values, unpacking, sequence exhaustion, rollback refusal, and a deliberate restart collision. `& 3` in `unpack` retains just two low bits, because binary 3 is `11`; shifting first selects which field those bits represent.

A new worker object using worker 2 at time 10 emits 168 again. The lock only protects concurrent threads within one live object. It does not assign unique worker ownership or preserve history across crashes. A real allocator needs durable high-water state, nonoverlapping leased identity epochs with enforced ownership, or another strategy that prevents reuse. A process merely obtaining the same host number after restart is insufficient.

The eight-bit timestamp also ends at 255. We reject overflow rather than silently truncating. Every fixed-width layout has a horizon determined by its epoch, resolution, and time bits. Changing bit allocation trades timestamp range, worker count, and per-worker throughput; no arrangement removes those finite capacities.

This fixture is not suitable for production ID allocation. It teaches the dependencies that an established implementation or database design must actually satisfy. Keep a database uniqueness constraint at the accepted identity boundary so collisions become explicit errors rather than silent overwrites, with a documented retry policy where appropriate.

## 5.3.18.5 Try identifying the mistaken promise

An API sorts UUIDv4 values and calls the result “newest first.” What information is missing?

Random UUID ordering does not encode creation time. Store a meaningful creation or acceptance field and define tie-breaking and pagination. Even a time-bearing ID is not a universal causal order across nodes with different clocks.

For another exercise, give two independent `ToyIDs` objects worker 2 and call both at time 10. Both produce 168. Local synchronization worked exactly as implemented; the missing property is exclusive worker identity across generators.

An ID generator compresses assumptions about identity into a value. Its correctness lives in the scope, clock, randomness, ownership, and recovery rules around that value, not in the number of bits alone.

## Sources

- [RFC 9562: UUIDs](https://www.rfc-editor.org/rfc/rfc9562.html) — UUID formats, version 4 randomness, and version 7 layout; May 2024.
- [Python 3.13 uuid](https://docs.python.org/3.13/library/uuid.html) — Supported UUID generation functions for the stated runtime.
- [PostgreSQL 18 sequences](https://www.postgresql.org/docs/18/functions-sequence.html) — Concurrent sequence allocation and non-gapless behavior.
- [Twitter Snowflake archive](https://github.com/twitter-archive/snowflake) — Historical ID-generation project; the lesson’s tiny layout is original instructional code.

Verified on: 2026-12-15

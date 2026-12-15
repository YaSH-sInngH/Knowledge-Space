<a id="topic-5-6-7"></a>
# 5.6.7 Thread-safety basics

Guide has seven local request slots left. Several request threads each read the same remaining count before any writes it back. Every thread sees capacity and accepts work; the final counter can still look plausible. The error is not necessarily a corrupted integer. It is a decision made from state that stopped being exclusively ours before we used it.

## 5.6.7.1 Force the bad schedule before proposing a fix

A **thread** is an independently scheduled execution path within a process. Threads can share ordinary Python objects. A **race condition** occurs when a result depends on an unintended ordering of concurrent operations. Our count must preserve an invariant, a relationship that must remain true: each successful admission consumes one slot, and remaining capacity never becomes negative.

First isolate the smaller lost-update problem. Two increments of zero should produce two. Each worker reads the counter into its own `old` variable, waits until both have read, then writes `old + 1`. Both private variables contain zero, so both writes store one.

```text
thread A: read 0 ---- wait ---- write 1
thread B: read 0 ---- wait ---- write 1
shared:        0                    1
```

A **barrier** is a rendezvous that releases participants after a specified number arrive. `Barrier(2)` deliberately creates this schedule; it is not a fix for the counter. A five-second timeout ensures an unexpected missing participant becomes an error instead of an endless wait. No sleep-based guess is needed to expose the race.

## 5.6.7.2 Protect the decision and mutation together

A **lock** grants one thread at a time access to a protected region. That region is a **critical section** because its intermediate state must not be observed as an independent valid decision by another contender. The admission operation needs the check and decrement under the same lock:

```python
with self._lock:
    if self._remaining == 0:
        return False
    self._remaining -= 1
    return True
```

`with` enters a context manager, an object that performs entry and exit actions around a block. For this lock it acquires on entry and releases on exit, including ordinary exceptions and early returns. If one thread sees remaining 1, it decrements to 0 before releasing. The next thread then observes 0 and refuses. Protecting only the assignment would allow both threads to pass an earlier unprotected check.

The **linearization point** is the conceptual instant at which a concurrent operation takes effect as one ordered decision. Here a successful admission takes effect at the protected decrement. A rejected admission takes effect at its protected zero check. All participants must use the same lock and the same state for this argument to hold.

## 5.6.7.3 Understand what the interpreter does not promise

The global interpreter lock, or GIL, traditionally allows one thread at a time to execute Python bytecode in ordinary CPython builds. It is not a transaction around several Python operations. The forced example makes that visible even without simultaneous bytecode execution: another thread can run between a read and its later write. Python 3.13 also supports optional free-threaded builds; do not make application correctness depend on incidental interpreter scheduling.

A built-in container having protections against internal corruption does not make a sequence such as “check key, compute, insert” atomic as one business operation. An **atomic** operation is observed as an indivisible step at the relevant boundary. Choose that boundary from the invariant, not from how short the source line looks.

The `remaining` property also acquires the lock, producing a synchronized snapshot. That result can become stale immediately after return. A caller must not read remaining and then perform its own unprotected admission based on the snapshot; use `take()` to own the whole decision.

## 5.6.7.4 Keep the protected region small and complete

This critical section contains no network calls or arbitrary callbacks. Holding a lock while sending a model request would block every other admission for the duration of external work. Instead consume local admission capacity quickly, release the lock, and handle work lifecycle separately. This budget is a one-way teaching counter, not a semaphore: it does not release slots when work finishes.

When two locks are needed, inconsistent acquisition order can deadlock: A holds lock 1 and waits for lock 2 while B holds lock 2 and waits for lock 1. Prefer one clear lock for this small invariant, or establish one global order when several locks are necessary. A reentrant lock permits repeated acquisition by the same thread, but does not solve conflicting acquisition order across threads. Ordinary locks also do not promise fair admission order.

A thread lock coordinates threads sharing one process object. Separate worker processes or machines need an authority they actually share, such as a transactional database or a correctly designed shared limiter. An `asyncio` lock coordinates tasks in its event loop, and is not a substitute for thread synchronization.

## 5.6.7.5 Execute both cases

The Python 3.13 standard-library file first forces the wrong count, then issues 100 admissions against seven slots using eight worker threads. The protected case must accept exactly seven and finish at zero. It exercises real threads but does not exhaust all possible schedules or measure throughput.

Runnable file: [thread_safety.py](code/5.6.7/thread_safety.py). From `docs/sde`, run `python code/5.6.7/thread_safety.py`. The complete file is reproduced below.

```python file=thread_safety.py
"""Force a lost update, then preserve the complete invariant with a lock."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock


def lost_update():
    box, both_read = {"value": 0}, Barrier(2)
    def increment():
        old = box["value"]
        both_read.wait(timeout=5)
        box["value"] = old + 1
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: increment(), range(2)))
    return box["value"]


class Budget:
    def __init__(self, capacity):
        if type(capacity) is not int or capacity < 0:
            raise ValueError("capacity must be a nonnegative integer")
        self._remaining = capacity
        self._lock = Lock()

    def take(self):
        with self._lock:
            if self._remaining == 0:
                return False
            self._remaining -= 1
            return True

    @property
    def remaining(self):
        with self._lock:
            return self._remaining


if __name__ == "__main__":
    assert lost_update() == 1
    budget = Budget(7)
    with ThreadPoolExecutor(max_workers=8) as pool:
        accepted = list(pool.map(lambda _: budget.take(), range(100)))
    assert sum(accepted) == 7 and budget.remaining == 0
    assert Budget(0).take() is False
    print("forced lost update = 1; protected budget accepted exactly 7/100")
```

## 5.6.7.6 Try moving the check

Exercise: move `if self._remaining == 0` above `with self._lock`. Construct a two-thread schedule with one slot remaining. Would locking only `remaining` reads prevent the bug?

Solution: both threads can read one and pass the check. The first acquires the lock and decrements to zero; the second later acquires and decrements to minus one. Separately locked reads still leave a gap before mutation. Preserve the combined decision instead of trying to make individual lines look safe.

Thread safety begins by naming the relationship concurrent callers must preserve. A lock is useful when it encloses that whole relationship, and only for participants that share and respect it.

## Sources

- [Python 3.13 Threading](https://docs.python.org/3.13/library/threading.html) — Lock context management, barriers, scheduling boundaries, and optional free-threaded builds.
- [Python 3.13 Free-threading HOWTO](https://docs.python.org/3.13/howto/free-threading-python.html) — Interpreter-specific built-in protection is not a substitute for explicit application synchronization.

Verified on: 2026-12-15

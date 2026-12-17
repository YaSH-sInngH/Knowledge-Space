<a id="topic-5-10-1"></a>
# 5.10.1 Linearizability vs serializability

Acme publishes revision 2 of its manual, receives success, and asks Guide for the current revision. A replica returns revision 1. The database team replies that transactions are serializable. That answer can be correct and still fail the caller's expectation: ordering complete transactions and respecting the time at which a completed write became observable are different requirements.

## 5.10.1.1 Write down the observation before choosing the guarantee

A **history** records operation invocations, completions, and results. An invocation is the caller starting an operation; completion is its returned result. Our first history contains two complete operations on a register, an object that stores one current value. Initially the revision is 1. The write of 2 finishes before the read starts, and the read returns 1.

```text
write(2):  call ---- success
read():                         call ---- returns 1
```

**Linearizability** requires each operation on the specified object to appear to take effect at a single point between its invocation and completion. The resulting legal order must respect real-time precedence: an operation completed before another starts comes first. Here the write must precede the read, so returning 1 cannot be explained unless another permitted write intervened. None did.

If the read overlaps the write, the situation changes. Its effective point can lie before the write's point, so returning 1 can be legal. “A concurrent read must always return the newest value” is therefore the wrong rule. First identify which operations overlap and what the object's sequential behavior permits.

This extends the object-level definitions in [5.3.9](QA-5.3.9-consistency-models-and-cap.md#topic-5-3-9). The clocks in our diagram are one observer's logical event positions, not timestamps collected from unsynchronized hosts.

## 5.10.1.2 Ask a different question about complete transactions

A **transaction** groups several reads and writes into one unit of database work. **Serializability** asks whether committed transactions have a valid one-at-a-time explanation consistent with their observed data behavior. It does not, by its definition alone, require that explanation to preserve real-time precedence between different clients.

Treat the write and read above as two separate transactions. An explanation that puts the read first returns 1, then performs the write to 2. That explains the data observations even though it reverses their completed-before-started relationship. It is serializable as an abstract history, but fails the stronger time-respecting requirement.

**Strict serializability** combines serial transaction behavior with that real-time ordering constraint. For single-operation transactions on one object, this becomes the corresponding linearizability question. For multi-object transactions it additionally constrains the combined transaction as a unit. Do not infer any specific database's real-time behavior merely from the word Serializable in an isolation setting; check that system's documented transaction, read-routing, and replication semantics.

| Property | Unit being ordered | Additional requirement |
| --- | --- | --- |
| Linearizability | Operations on the specified object | Preserve real-time precedence |
| Serializability | Complete committed transactions | Explain their reads and writes serially |
| Strict serializability | Complete committed transactions | Also preserve real-time precedence |

A system can expose linearizable single-key operations without offering atomic multi-key transactions. Conversely, serial transactions alone do not establish the cross-client freshness promise in our first example. These guarantees overlap in carefully chosen scopes, rather than forming labels for an entire architecture indiscriminately.

## 5.10.1.3 Let a stable snapshot expose the multi-object problem

Guide needs at least one enabled ingestion worker. Alice and Bob are enabled. Each transaction reads both enabled flags as 1, then disables its own worker. The resulting flags are both zero. Each saw a coherent snapshot, but their decisions cannot be explained serially: whichever transaction came second would have observed the first worker disabled and should have stayed enabled.

This is **write skew**, explored with actual PostgreSQL transactions in [3.4.2](QA-3.4.2-isolation-levels.md#topic-3-4-2). A per-key freshness promise does not group these four reads and two writes into one protected business decision. Serializable isolation can reject an incompatible transaction, but callers must retry the complete decision with fresh reads, not replay only its last update.

PostgreSQL 18 documents Serializable as requiring an equivalent serial outcome for successful transactions and allows serialization failures that require retries. That is a documented engine behavior here, not a newly executed database experiment. Our saved example instead tests histories against an explicit tiny sequential specification.

## 5.10.1.4 Construct an explanation search

Represent a transaction by its name, invocation position, completion position, and actions. An action is a tuple such as `("read", "revision", 1)`: a read of the revision register observed 1. A write action records the assigned value. The initial register dictionary supplies the starting state.

For a few transactions, enumerate candidate orders with `permutations`, a standard-library iterator over all arrangements. The partial real-time guard is:

```python
a.finish < b.start and position[a.name] > position[b.name]
```

`position` maps each transaction's name to its place in the candidate order. The first comparison says A completed before B began; the second says the candidate explanation wrongly puts A after B. Our event positions are distinct when precedence matters. In a trace with ambiguous equal timestamps, treat the ordering as unknown rather than inventing precedence from equality.

After passing that guard, replay the actions into a fresh dictionary. A partial read check is:

```python
if state[key] != value:
    valid = False
    break
```

If we try write then stale read, state is already 2 when the read claims 1, so the order fails. Read then write succeeds when time constraints are disabled. Enabling them rejects that reversed order too. For overlapping operations, read then write remains available and explains the old result.

The search has factorial growth in transaction count and checks only the specified complete histories. It omits pending operations, aborts, arbitrary database predicates, and final-state observations not represented as reads. That makes it a focused learning tool, not a general serializability or distributed linearizability checker.

## 5.10.1.5 Execute the three histories

Python 3.13 standard library is sufficient. The complete script searches the stale-read history twice, checks an overlapping read, and rejects the write-skew history under either transaction order.

Runnable file: [history_orders.py](code/5.10.1/history_orders.py). From `docs/sde`, run `python code/5.10.1/history_orders.py`. The complete saved file follows.

```python file=history_orders.py
"""Exhaustive explanation search for tiny complete transaction histories."""
from dataclasses import dataclass
from itertools import permutations


@dataclass(frozen=True)
class Transaction:
    name: str
    start: int
    finish: int
    actions: tuple


def witness(initial, transactions, respect_time=False):
    transactions = tuple(transactions)
    if (len({t.name for t in transactions}) != len(transactions)
            or any(t.start >= t.finish for t in transactions)):
        raise ValueError("distinct transaction names and valid intervals required")
    for order in permutations(transactions):
        position = {transaction.name: i for i, transaction in enumerate(order)}
        if respect_time and any(
                a.finish < b.start and position[a.name] > position[b.name]
                for a in transactions for b in transactions):
            continue
        state, valid = dict(initial), True
        for transaction in order:
            for kind, key, value in transaction.actions:
                if kind == "read":
                    if state[key] != value:
                        valid = False
                        break
                elif kind == "write":
                    state[key] = value
                else:
                    raise ValueError("unknown action")
            if not valid:
                break
        if valid:
            return tuple(t.name for t in order)
    return None


if __name__ == "__main__":
    write = Transaction("write", 1, 2, (("write", "revision", 2),))
    stale = Transaction("read", 3, 4, (("read", "revision", 1),))
    assert witness({"revision": 1}, (write, stale)) == ("read", "write")
    assert witness({"revision": 1}, (write, stale), True) is None
    overlap = Transaction("overlap", 0, 3, (("read", "revision", 1),))
    assert witness({"revision": 1}, (write, overlap), True) == ("overlap", "write")
    alice = Transaction("alice-off", 1, 4, (
        ("read", "alice", 1), ("read", "bob", 1), ("write", "alice", 0)))
    bob = Transaction("bob-off", 2, 5, (
        ("read", "alice", 1), ("read", "bob", 1), ("write", "bob", 0)))
    assert witness({"alice": 1, "bob": 1}, (alice, bob)) is None
    print("stale history: serial order exists, real-time order does not")
    print("overlap permits old read; write-skew history has no serial explanation")
```

## 5.10.1.6 Try changing the operation boundary

Exercise: make “publish revision 2 and inspect its current value” one transaction whose own read returns 1. Can moving that transaction earlier in the global order explain its result? Then add a second write restoring revision 1 before the final separate read.

Solution: a transaction's own specified write has already changed its local replay state, so its later read of 1 fails regardless of its global position. In the separate-operation history, an intervening write back to 1 can make the final read legal. Results must be checked against the complete specified history, not a rule that values may only increase.

The tests establish which serial explanations exist for these inputs. They do not verify a running replica service, storage durability, or the correctness of a production history recorder.

A consistency label is useful only after its unit of work and ordering obligations are explicit. Ask separately whether the decisions fit one serial execution and whether that execution honors what callers already saw complete.

## Sources

- [Linearizability: A Correctness Condition for Concurrent Objects](https://cs.brown.edu/people/mph/HerlihyW90/p463-herlihy.pdf) — Herlihy and Wing, 1990; operation intervals, legal sequential explanations, and real-time order.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — Serializable transaction semantics, snapshot behavior, and full-transaction retry obligations.
- [etcd v3.6 API Guarantees](https://etcd.io/docs/v3.6/learning/api_guarantees/) — A concrete documented API whose KV guarantees must be distinguished from optional weaker reads and other interfaces.

Verified on: 2026-12-17

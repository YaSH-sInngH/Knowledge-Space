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

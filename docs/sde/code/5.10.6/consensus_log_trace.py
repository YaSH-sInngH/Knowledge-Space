"""Scheduled Raft-style log rule model; no transport, elections, or persistence."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    term: int
    command: str


class Node:
    def __init__(self, name, term, entries, committed=1):
        self.name, self.term = name, term
        self.log = [Entry(0, "sentinel"), *entries]
        self.commit = committed
        self.last_applied, self.applied = 0, []

    def append(self, term, previous_index, previous_term, entries, leader_commit):
        if term < self.term:
            return False
        self.term = term
        if (previous_index >= len(self.log)
                or self.log[previous_index].term != previous_term):
            return False
        entries = tuple(entries)
        for offset, entry in enumerate(entries, previous_index + 1):
            if offset < len(self.log) and self.log[offset].term != entry.term:
                assert offset > self.commit, "attempt to overwrite committed state"
                del self.log[offset:]
            if offset == len(self.log):
                self.log.append(entry)
            else:
                assert self.log[offset] == entry, "invalid same-term command conflict"
        self.commit = max(self.commit, min(leader_commit, previous_index + len(entries)))
        return True

    def apply(self):
        while self.last_applied < self.commit:
            self.last_applied += 1
            self.applied.append(self.log[self.last_applied].command)


def advance_commit(leader, members):
    members = tuple(members)
    assert len({node.name for node in members}) == len(members)
    for index in range(len(leader.log) - 1, leader.commit, -1):
        matching = sum(node.log[:index + 1] == leader.log[:index + 1]
                       for node in members)
        if leader.log[index].term == leader.term and matching > len(members) // 2:
            leader.commit = index
            break


if __name__ == "__main__":
    base = Entry(1, "revision=2")
    old = Entry(2, "revision=3 abandoned")
    new = Entry(3, "revision=4")
    a = Node("A", 2, (base, old))
    b = Node("B", 3, (base, new))  # Election is assumed, not implemented.
    c = Node("C", 3, (base,))
    advance_commit(b, (a, b, c))
    assert b.commit == 1
    assert c.append(3, 1, 1, (new,), b.commit)
    advance_commit(b, (a, b, c))
    assert b.commit == 2 and c.commit == 1
    assert c.append(3, 2, 3, (), b.commit)
    assert not a.append(3, 2, 3, (), b.commit)
    assert a.append(3, 1, 1, (new,), b.commit)
    assert not a.append(2, 1, 1, (old,), 1)
    for node in (a, b, c):
        node.apply()
        node.apply()
        assert node.applied == ["revision=2", "revision=4"]
    prior = Entry(2, "prior-term command")
    d, e, f = (Node(name, 3, (base, prior)) for name in ("D", "E", "F"))
    advance_commit(d, (d, e, f))
    assert d.commit == 1
    marker = Entry(3, "current-term marker")
    d.log.append(marker)
    assert e.append(3, 2, 2, (marker,), 1)
    advance_commit(d, (d, e, f))
    assert d.commit == 3
    print("partial old suffix replaced; current-term majority commits; application is ordered")
    print("prior-term replicas alone do not advance commit; current-term marker commits prefix")

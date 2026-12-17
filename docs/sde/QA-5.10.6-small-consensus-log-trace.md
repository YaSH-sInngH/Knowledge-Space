<a id="topic-5-10-6"></a>
# 5.10.6 Trace a small consensus log example without requiring a production consensus implementation

Guide's old leader A appended “publish revision 3” and lost contact before receiving a majority acknowledgement. B later leads and appends “publish revision 4” at the same index. When A returns, should it keep its longer-looking history, replay its abandoned command, or replace it? We can answer by tracing log matching and commitment without pretending to implement an entire consensus service.

## 5.10.6.1 Keep three positions separate

A **log entry** contains a command and its creation term. Its **index** is the position at which the command would appear in the replicated sequence. A node's **commit index** marks the highest prefix known committed under the protocol. Its **last-applied index** marks how far the state machine has actually executed that prefix. Receipt, commitment, and application are separate events.

All three nodes start with index 1, term 1, command `revision=2`, committed. A has an additional uncommitted index 2, term 2, command `revision=3 abandoned`. B, elected for term 3 under an assumed valid election, has appended `revision=4` at index 2 in term 3. C still holds only the committed base.

```text
index:       1                 2
A:        t1 rev2          t2 abandoned
B:        t1 rev2          t3 rev4
C:        t1 rev2          absent
committed prefix initially ends at index 1
```

The values are synthetic command labels. The script records application by appending these labels to a list; it does not update a search service or execute arbitrary code from a log.

## 5.10.6.2 Check the preceding entry before accepting a suffix

Raft's AppendEntries request identifies the entry immediately before the proposed suffix by index and term. That provides an anchor showing the follower and leader agree at that boundary. The partial follower check is:

```python
if (previous_index >= len(self.log)
        or self.log[previous_index].term != previous_term):
    return False
```

A matching prefix permits appending new entries. A conflict at an existing index with a different term removes that uncommitted entry and its following suffix before appending the leader's entries. A committed entry must not be overwritten in a legal execution; the model asserts if its trusted schedule attempts that forbidden transition.

B first sends C the new entry with previous index 1, term 1. C matches the base and stores index 2, term 3. If B instead sends A a heartbeat anchored at index 2, term 3, A refuses because its index 2 has term 2. B must back up to an agreed anchor, here index 1, then send the authoritative suffix. That replaces A's abandoned term-2 entry.

Do not delete a follower's entire suffix just because a heartbeat carries no entries. Only a real conflicting entry justifies truncation in this model. An old delayed request from term 2 is refused after A has learned term 3, so it cannot reinstall the abandoned command.

## 5.10.6.3 Decide commitment from evidence about a prefix

A leader storing an entry locally is not commitment. Once B and C both hold the term-3 entry at index 2, a majority of the fixed three members supports that prefix. Because the entry belongs to B's current term, the leader can advance commit to 2 under the traced rule.

The partial decision is:

```python
if leader.log[index].term == leader.term and matching > len(members) // 2:
    leader.commit = index
```

`matching` counts members whose actual stored prefix equals the leader's through this index. A real leader uses acknowledged match positions under the message protocol; our omniscient test function directly compares in-memory copies to make the evidence visible. It must never be mistaken for deployable leader code that can inspect remote disks magically.

When C first accepted the entry, B's advertised commit was still 1. C can therefore store index 2 while correctly applying only index 1. A later matching heartbeat carrying leader commit 2 lets C advance. After A's repair, A also learns the new committed prefix. B's own commit advancement and followers learning that decision need not occur simultaneously.

## 5.10.6.4 Apply committed commands in order, once per local progress record

The partial application loop is:

```python
while self.last_applied < self.commit:
    self.last_applied += 1
    self.applied.append(self.log[self.last_applied].command)
```

Starting at zero, a node applies index 1 then index 2. It never applies A's abandoned term-2 command, because that index was not committed before replacement. Calling `apply` again does nothing when last applied equals commit.

That local progress check is not universal exactly-once external execution. A durable state-machine implementation must coordinate its effects with retained application progress and handle restart. Replaying a command that emails someone needs an outbox or equivalent external-effect protocol; appending to this Python list makes no such claim.

## 5.10.6.5 Test the subtle old-term commitment rule

Now use a second miniature state: D, E, and F all store index 2 from term 2, while D is the term-3 leader and knows only index 1 committed. Raft does not let D newly declare the old term-2 entry committed merely by counting its replicas. Its direct majority-count rule commits an entry from the current leader term.

D appends a term-3 marker at index 3 and replicates it to E. The current-term marker now has a majority, so committing index 3 also commits its entire preceding prefix, including index 2. This conservative rule prevents a leader from applying an unsafe inference across term changes. The full safety argument requires the election restriction and log-matching properties from the paper, not just the line of code in isolation.

The marker in this fixture is a teaching command. Production systems may use a no-operation entry or another current-term command to establish the relevant commitment evidence. This does not mean every existing old-term entry was uncommitted; a new leader can inherit already committed entries. The distinction is what it may newly conclude from this particular majority-count rule.

## 5.10.6.6 Keep the model's assumptions reviewable

The model uses fixed unique members, trusted valid entries, sequentially scheduled message delivery, and a supplied elected leader. It omits RequestVote, message queues, storage writes, snapshots, joint membership changes, read protocols, and crash recovery. Same-index/same-term differing commands are asserted invalid under the assumed legal Raft history; the script does not try to repair Byzantine or arbitrary data corruption.

[5.10.4](QA-5.10.4-leader-election-and-consensus.md#topic-5-10-4) supplies election context, and [5.10.5](QA-5.10.5-leader-election-vs-write-safety.md#topic-5-10-5) explains why the protected log does not automatically govern an unrelated resource. The value of this trace is that each accepted or refused transition has an explanation the reader can reconstruct.

## 5.10.6.7 Run both log histories

Python 3.13 standard library is sufficient. The script checks lack of commitment before replication, follower commit lag, a mismatched anchor, suffix replacement, obsolete-term refusal, repeated local application, and the current-term commitment condition.

Runnable file: [consensus_log_trace.py](code/5.10.6/consensus_log_trace.py). From `docs/sde`, run `python code/5.10.6/consensus_log_trace.py`. The complete saved file follows.

```python file=consensus_log_trace.py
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
```

## 5.10.6.8 Try replying before the majority

Exercise: B acknowledges success to a client immediately after appending its term-3 entry locally, then loses that node before C receives it. What promise did the response claim without the necessary evidence? Then remove the current-term condition from `advance_commit` and identify the second test that fails.

Solution: the response claimed an accepted durable history that the remaining replicas might not preserve. A later operation with the same logical request identity needs retained commitment/result evidence, not blind resubmission as new work. Removing the term condition advances D to index 2 too early in the second history, violating the conservative rule the test encodes.

The run is a finite protocol-rule experiment. It is not a consensus implementation, fault-injection cluster test, durability benchmark, or proof that every possible schedule is safe.

A replicated log is useful because it distinguishes a received possibility from a committed history. Trace that distinction through leader change and application before trusting any success response built on top of it.

## Sources

- [In Search of an Understandable Consensus Algorithm](https://raft.github.io/raft.pdf) — Ongaro and Ousterhout, 2014 extended paper; Figure 2 and sections 5.3–5.4, log matching, commit/application positions, and current-term commitment.
- [Paxos Made Simple](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf) — Lamport, 2001; a chosen value and knowledge that it was chosen are distinct, with state-machine replication as the broader goal.

Verified on: 2026-12-17

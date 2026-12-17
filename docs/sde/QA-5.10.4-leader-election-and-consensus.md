<a id="topic-5-10-4"></a>
# 5.10.4 Leader election and consensus fundamentals

Guide's metadata leader stops answering. Two replicas both announce that they should take over. Choosing whichever has the smallest name would make a winner easy to describe, but the disconnected old leader might still be running, and the chosen replacement might lack committed updates. We need a coordinated decision that preserves the history, not merely a way to print one machine's name.

## 5.10.4.1 Name the failure model before promising agreement

**Consensus** is agreement on a decision under a specified model of failures and communication. A replicated state machine extends decisions into an ordered command history that replicas apply consistently. A **leader** coordinates part of that protocol; election chooses who may attempt that coordination. Electing a leader is one part of consensus, not a replacement for choosing safe log contents and deciding commitment.

We use the Raft paper's crash-failure model as a teaching reference. Participants may stop, restart with retained persistent state, or exchange delayed, lost, and reordered messages. They are not assumed to lie arbitrarily about accepted state. Such malicious or arbitrary behavior is called **Byzantine failure**, and needs a different protocol and assumptions.

**Safety** excludes forbidden outcomes, such as two different commands committed at one log position. **Liveness** concerns eventual useful progress when the required conditions hold. A timeout supplies suspicion that a leader may have failed; it does not distinguish a crashed machine from a slow or partitioned one.

## 5.10.4.2 Let a new election carry a new generation

Raft uses an increasing **term**, a numbered election generation. A participant is a follower, candidate, or leader. A candidate starts an election in a new term, asks for votes, and needs a majority of the configured voting membership. A message from an older term cannot restore old authority after a node has learned a newer one.

```text
follower --timeout--> candidate --majority--> leader
    ^                    |                     |
    +-------- higher-term message -------------+
```

The diagram simplifies other transitions. Split votes can leave no winner; a candidate can try a later term. Randomized election timeouts reduce repeated collisions under suitable communication, but they are not a mathematical guarantee of bounded completion in every network schedule.

Each voter grants at most one candidate its vote in a term. Two different majorities of the same fixed membership intersect. If the intersecting voter cannot vote for both candidates, two different leaders cannot both obtain those election majorities in one term. Count distinct authenticated members, not the number of repeated response packets.

Persistent vote and term state are essential. A voter that forgets its earlier vote after restart could support another candidate in the same term and destroy that intersection argument. Our script models retention by reconstructing a voter from a saved tuple. It does not execute disk writes or test power-loss durability.

## 5.10.4.3 Keep a stale candidate from winning just because it is long

Suppose A and B end at log term 2, index 4. C ends at term 1, index 9. C has more entries but an older last term. Raft compares the last term first, then the last index if terms tie. Under that rule C is not as up to date and cannot obtain A's or B's vote for this candidate log.

An **index** is a position in the replicated command sequence. The **entry term** identifies the leader term in which that entry was created. These are different counters. Comparing only length would let an old divergent suffix outweigh a newer authoritative history.

The partial vote decision is:

```python
current = (self.last_log_term, self.last_log_index)
proposed = (last_log_term, last_log_index)
if proposed < current or self.voted_for not in (None, candidate):
    return False
```

Python tuples compare lexicographically, first term then index. `None` represents no vote yet in this term. The same candidate can receive a repeated affirmative response; the voter has still chosen only one candidate. The caller must not count that repeated response as another member's vote.

Before this check, a higher request term updates the local term and clears the old vote. That term update occurs even if the candidate log then fails the freshness check. Learning a later generation and accepting its proposed leader are separate decisions.

## 5.10.4.4 Follow one election without inventing a complete Raft node

C requests term 2 votes with last log `(1,9)` and fails at A and B. B starts term 3 with `(2,4)`, votes for itself, and obtains A's vote. The set `{A,B}` is a majority of three. A refuses C in the same term, including after reconstruction from its snapshot. C can also recognize B's newer log and grant B a vote.

A later term can elect another leader. That does not contradict one leader per term. An old isolated leader can still believe it leads until it receives newer evidence; safe log replication and downstream authority enforcement must prevent that belief from corrupting state. [5.10.5](QA-5.10.5-leader-election-vs-write-safety.md#topic-5-10-5) develops that next boundary.

Our `request_vote` method lacks transport, authentication, timers, log replication, membership changes, and persisted storage. Its inputs are trusted fixture values. It implements only the local decision just derived. A majority count in the test is illustrative evidence about those decisions, not proof of end-to-end election safety.

## 5.10.4.5 Understand why timeouts cannot promise progress universally

The Fischer-Lynch-Paterson impossibility result shows a limitation for deterministic consensus in a fully asynchronous model with even one possible crash: there are admissible executions in which termination cannot be guaranteed. Fully asynchronous means there is no known bound that lets an observer reliably distinguish a delayed message from a failed participant.

This does not mean deployed consensus algorithms never decide. They preserve safety while relying on appropriate timing/communication conditions for progress, often described through eventual synchrony or suitable failure-detector assumptions. Tune timeouts from the operating environment, then test elections under delay and recovery; a short timeout is not more evidence of failure merely because it fires quickly.

Placement and membership matter too. A three-voter cluster spread across regions may need a cross-region round trip for a majority. Reconfiguring membership requires a safe overlap protocol, rather than each partition declaring its own smaller universe. Those costs follow from who must agree, not from the syntax of a vote RPC, a remote procedure call.

## 5.10.4.6 Run the vote rules

Python 3.13 standard library is sufficient. The script checks stale-log rejection, repeated member counting, retained same-term choice across modeled restart, old-term refusal, and a possible later-term vote.

Runnable file: [election_votes.py](code/5.10.4/election_votes.py). From `docs/sde`, run `python code/5.10.4/election_votes.py`. The complete saved file follows.

```python file=election_votes.py
"""RequestVote decision model, not a running consensus implementation."""
from dataclasses import dataclass


@dataclass
class Voter:
    term: int
    voted_for: str | None
    last_log_term: int
    last_log_index: int

    def request_vote(self, term, candidate, last_log_term, last_log_index):
        if term < self.term:
            return False
        if term > self.term:
            self.term, self.voted_for = term, None
        current = (self.last_log_term, self.last_log_index)
        proposed = (last_log_term, last_log_index)
        if proposed < current or self.voted_for not in (None, candidate):
            return False
        self.voted_for = candidate
        return True

    def snapshot(self):
        return (self.term, self.voted_for, self.last_log_term, self.last_log_index)


if __name__ == "__main__":
    a, b, c = Voter(2, None, 2, 4), Voter(2, None, 2, 4), Voter(2, None, 1, 9)
    assert not a.request_vote(2, "C", 1, 9)
    assert not b.request_vote(2, "C", 1, 9)
    assert b.request_vote(3, "B", 2, 4)
    assert a.request_vote(3, "B", 2, 4)
    votes = {"A", "B"}
    votes.add("A")
    assert len(votes) == 2
    assert not a.request_vote(3, "C", 2, 4)
    restarted_a = Voter(*a.snapshot())
    assert not restarted_a.request_vote(3, "C", 2, 4)
    assert not restarted_a.request_vote(2, "C", 9, 9)
    assert c.request_vote(3, "B", 2, 4)
    assert restarted_a.request_vote(4, "C", 2, 4)
    print("stale candidate refused; one vote per term retained across modeled restart")
    print("distinct majority votes counted; later term may elect another leader")
```

## 5.10.4.7 Try forgetting the vote on restart

Exercise: reconstruct A with its term but set `voted_for=None`. Could it now help C after already helping B in term 3? Then explain why a majority-elected B still cannot send arbitrary non-idempotent email safely.

Solution: A can vote again, defeating the at-most-one-choice premise for intersecting election majorities. Retain the vote before acknowledging it in the real protocol. Election also says nothing about duplicate external sends or recipients rejecting stale authority; those effects require additional boundaries.

These checks do not test packet loss, process crashes, persistent storage, or a running consensus cluster. They expose the state that such an implementation must preserve.

An election is safe because voters retain restrictive facts, not because a candidate announces victory confidently. Consensus then has to carry those facts forward into the history the new leader is allowed to commit.

## Sources

- [In Search of an Understandable Consensus Algorithm](https://raft.github.io/raft.pdf) — Ongaro and Ousterhout, 2014 extended paper; terms, votes, candidate log freshness, persistence, and separate replication safety rules.
- [Paxos Made Simple](https://lamport.azurewebsites.net/pubs/paxos-simple.pdf) — Lamport, 2001; agreement, proposal selection, and progress as distinct reasoning obligations.
- [Impossibility of Distributed Consensus with One Faulty Process](https://groups.csail.mit.edu/tds/papers/Lynch/jacm85.pdf) — Fischer, Lynch, and Paterson, 1985; deterministic consensus termination limits in the asynchronous crash model.

Verified on: 2026-12-17

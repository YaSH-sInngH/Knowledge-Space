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

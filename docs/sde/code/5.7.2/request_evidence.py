"""Offline telemetry reduction over synthetic, already classified request facts."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Result:
    trace: str
    outcome: str
    elapsed_ms: int
    eligible: bool = True


class Evidence:
    outcomes = frozenset(("ok", "overload", "timeout", "denied"))
    boundaries = (100, 1000, 8000)

    def __init__(self):
        self.counts = Counter()
        self.buckets = Counter()
        self.logs = []
        self._seen = set()

    def record(self, result):
        if (not result.trace or result.outcome not in self.outcomes
                or type(result.elapsed_ms) is not int or result.elapsed_ms < 0
                or type(result.eligible) is not bool):
            raise ValueError("invalid terminal result")
        if result.trace in self._seen:
            raise ValueError("duplicate terminal result")
        self._seen.add(result.trace)
        self.counts[("questions", result.outcome)] += 1
        if result.eligible:
            for upper in self.boundaries:
                if result.elapsed_ms <= upper:
                    self.buckets[(result.outcome, upper)] += 1
            self.buckets[(result.outcome, "all")] += 1
        self.logs.append({"trace": result.trace, "route": "questions",
                          "outcome": result.outcome, "elapsed_ms": result.elapsed_ms,
                          "eligible": result.eligible})

    def eligible_total(self):
        return sum(self.buckets[(outcome, "all")] for outcome in self.outcomes)

    def successful_within(self, upper):
        if upper not in self.boundaries:
            raise ValueError("threshold must be an instrumented boundary")
        return self.buckets[("ok", upper)]


if __name__ == "__main__":
    evidence = Evidence()
    inputs = (Result("cache-hit", "ok", 100),
              Result("slow-model", "ok", 9500),
              Result("queue-full", "overload", 0),
              Result("deadline", "timeout", 8000),
              Result("foreign-user", "denied", 1, False))
    for result in inputs:
        evidence.record(result)
    assert evidence.eligible_total() == 4
    assert evidence.successful_within(8000) == 1
    assert evidence.buckets[("timeout", 8000)] == 1
    assert evidence.buckets[("ok", "all")] == 2
    assert len(evidence.counts) == 4
    assert all(len(labels) == 2 for labels in evidence.counts)
    before = (dict(evidence.counts), len(evidence.logs))
    try:
        evidence.record(inputs[0])
    except ValueError:
        pass
    else:
        raise AssertionError("duplicate terminal event accepted")
    assert (dict(evidence.counts), len(evidence.logs)) == before
    for row in evidence.logs:
        assert set(row) == {"trace", "route", "outcome", "elapsed_ms", "eligible"}
    print("5 terminal facts; 4 eligible; 1 fast success; duplicate and field checks passed")

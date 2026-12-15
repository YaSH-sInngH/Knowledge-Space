"""Interchange ranking policy over an already authorized candidate set."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    key: str
    relevance: int
    revision: int


def relevant(items):
    return sorted(items, key=lambda item: (-item.relevance, item.key))


def newest(items):
    return sorted(items, key=lambda item: (-item.revision, item.key))


class Retriever:
    def __init__(self, rank):
        self.rank = rank

    def retrieve(self, candidates, limit):
        if type(limit) is not int or limit < 0:
            raise ValueError("limit must be a nonnegative integer")
        return self.rank(tuple(candidates))[:limit]


if __name__ == "__main__":
    candidates = (Candidate("handbook", 9, 2), Candidate("release", 6, 7))
    assert [c.key for c in Retriever(relevant).retrieve(candidates, 1)] == ["handbook"]
    assert [c.key for c in Retriever(newest).retrieve(candidates, 1)] == ["release"]
    assert Retriever(relevant).retrieve(candidates, 0) == []
    assert Retriever(newest).retrieve([], 5) == []
    for bad in (-1, True, 1.5):
        try:
            Retriever(relevant).retrieve(candidates, bad)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid limit accepted")
    assert candidates[0].key == "handbook"
    print("two ranking strategies, limits, and unchanged input passed")

"""Fixed-membership set intersection and a non-atomic max-version counterexample."""
from itertools import combinations


def quorums(members, count):
    members = tuple(members)
    if len(set(members)) != len(members) or not 1 <= count <= len(members):
        raise ValueError("unique members and valid quorum size required")
    return tuple(frozenset(group) for group in combinations(members, count))


def can_finish(reachable, members, required):
    return len(set(reachable) & set(members)) >= required


def read_max(replicas, selected):
    return max(replicas[node] for node in selected)


if __name__ == "__main__":
    members = ("A", "B", "C")
    writes, reads = quorums(members, 2), quorums(members, 2)
    assert all(write & read for write in writes for read in reads)
    assert not can_finish({"A"}, members, 2)
    assert can_finish({"B", "C"}, members, 2)
    replicas = {"A": 1, "B": 1, "C": 1}
    replicas["A"] = 2  # Writer stalls before a second acknowledgement.
    assert read_max(replicas, ("A", "B")) == 2
    assert read_max(replicas, ("B", "C")) == 1
    assert len({"D", "E"}) + len({"A", "B"}) > len(members)
    assert not ({"D", "E"} & {"A", "B"})
    four = quorums(("A", "B", "C", "D"), 2)
    assert any(not (left & right) for left in four for right in four)
    print("all fixed 2-of-3 read/write quorums intersect; minority cannot finish")
    print("max-version reads regress after partial write; substitute sets need not intersect")

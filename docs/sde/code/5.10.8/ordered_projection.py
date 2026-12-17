"""Sequential tenant-scoped delta projection with retained dedup and gap buffering."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    tenant: str
    document: str
    identity: str
    sequence: int
    delta: int


class Projection:
    def __init__(self, pending_limit=2):
        self.values, self.last, self.pending, self.seen = {}, {}, {}, {}
        self.pending_limit = pending_limit

    def receive(self, event):
        if (not all(isinstance(v, str) and v for v in
                    (event.tenant, event.document, event.identity))
                or type(event.sequence) is not int or event.sequence <= 0
                or type(event.delta) is not int):
            raise ValueError("invalid event")
        receipt = (event.tenant, event.identity)
        if receipt in self.seen:
            if self.seen[receipt] != event:
                raise ValueError("event identity conflict")
            return "duplicate"
        key = (event.tenant, event.document)
        last = self.last.get(key, 0)
        pending = self.pending.setdefault(key, {})
        if event.sequence <= last or event.sequence in pending:
            raise ValueError("sequence position already belongs to another event")
        if event.sequence > last + 1 and len(pending) >= self.pending_limit:
            return "gap-buffer-full"
        self.seen[receipt] = event
        pending[event.sequence] = event
        while self.last.get(key, 0) + 1 in pending:
            next_sequence = self.last.get(key, 0) + 1
            current = pending.pop(next_sequence)
            self.values[key] = self.values.get(key, 0) + current.delta
            self.last[key] = next_sequence
        return "applied" if event.sequence <= self.last.get(key, 0) else "buffered"


if __name__ == "__main__":
    projection = Projection()
    second = Event("acme", "manual", "e2", 2, 5)
    assert projection.receive(second) == "buffered"
    assert ("acme", "manual") not in projection.values
    assert projection.receive(Event("beta", "manual", "e2", 1, 4)) == "applied"
    assert projection.receive(Event("acme", "manual", "e1", 1, 3)) == "applied"
    assert projection.values[("acme", "manual")] == 8
    assert projection.receive(second) == "duplicate"
    assert projection.receive(Event("acme", "manual", "e3", 3, -2)) == "applied"
    assert projection.values[("acme", "manual")] == 6
    assert projection.values[("beta", "manual")] == 4
    try:
        projection.receive(Event("acme", "manual", "e2", 2, 99))
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting duplicate accepted")
    gap = Projection()
    assert gap.receive(Event("acme", "x", "g3", 3, 3)) == "buffered"
    assert gap.receive(Event("acme", "x", "g4", 4, 4)) == "buffered"
    assert gap.receive(Event("acme", "x", "g5", 5, 5)) == "gap-buffer-full"
    assert ("acme", "g5") not in gap.seen
    gap.receive(Event("acme", "x", "g1", 1, 1))
    gap.receive(Event("acme", "x", "g2", 2, 2))
    assert gap.values[("acme", "x")] == 10 and gap.last[("acme", "x")] == 4
    print("out-of-order deltas wait; duplicates do not repeat; tenant scopes remain separate")
    print("bounded gap buffer refuses without receipt and missing prefix repair drains it")

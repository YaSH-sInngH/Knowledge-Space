"""Dependency-closed visibility sets and a conservative session frontier."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    identity: str
    dependencies: frozenset
    payload: str


class Replica:
    def __init__(self):
        self.received, self.visible = {}, set()

    def receive(self, event):
        prior = self.received.get(event.identity)
        if prior is not None and prior != event:
            raise ValueError("event identity conflict")
        self.received[event.identity] = event
        while True:
            ready = {key for key, candidate in self.received.items()
                     if key not in self.visible and candidate.dependencies <= self.visible}
            if not ready:
                break
            self.visible.update(ready)


class Session:
    def __init__(self):
        self.required = set()

    def completed_write(self, event):
        self.required.update(event.dependencies)
        self.required.add(event.identity)

    def read(self, replica):
        if not self.required <= replica.visible:
            return None
        self.required.update(replica.visible)
        return frozenset(replica.visible)

    def next_event(self, identity, payload):
        return Event(identity, frozenset(self.required), payload)


if __name__ == "__main__":
    revision = Event("revision-2", frozenset(), "manual revision 2")
    reply = Event("reply", frozenset({"revision-2"}), "use revision 2")
    independent = Event("other", frozenset(), "unrelated public update")
    a, b = Replica(), Replica()
    b.receive(reply)
    assert not b.visible
    b.receive(independent)
    assert b.visible == {"other"}
    a.receive(revision)
    session = Session()
    session.completed_write(revision)
    assert session.read(b) is None
    b.receive(revision)
    assert b.visible == {"revision-2", "reply", "other"}
    assert session.read(b) == frozenset(b.visible)
    assert session.read(a) is None
    followup = session.next_event("followup", "approved reply")
    assert followup.dependencies == frozenset(b.visible)
    for event in (reply, independent, followup):
        a.receive(event)
    b.receive(followup)
    assert a.visible == b.visible
    before = set(b.visible)
    b.receive(reply)
    assert b.visible == before
    print("dependent reply waits; independent update proceeds; session refuses stale replica")
    print("repaired replicas converge with dependency-closed visibility")

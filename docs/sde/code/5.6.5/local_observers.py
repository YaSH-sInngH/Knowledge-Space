"""Synchronous observers with snapshot iteration and explicit error results."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Ready:
    tenant: str
    document: str
    revision: int


class Publisher:
    def __init__(self):
        self._observers = {}
        self._next = 0

    def subscribe(self, observer):
        self._next += 1
        self._observers[self._next] = observer
        return self._next

    def unsubscribe(self, token):
        self._observers.pop(token, None)

    def publish(self, event):
        failures = []
        for token, observer in tuple(self._observers.items()):
            try:
                observer(event)
            except Exception as error:
                failures.append((token, type(error).__name__))
        return failures


if __name__ == "__main__":
    publisher, seen = Publisher(), []
    def once(event):
        seen.append(("once", event.document))
        publisher.unsubscribe(first)
    first = publisher.subscribe(once)
    def broken(event):
        raise OSError("synthetic observer failure")
    failed = publisher.subscribe(broken)
    publisher.subscribe(lambda event: seen.append(("last", event.document)))
    event = Ready("acme", "guide", 2)
    assert publisher.publish(event) == [(failed, "OSError")]
    assert seen == [("once", "guide"), ("last", "guide")]
    assert publisher.publish(event) == [(failed, "OSError")]
    assert seen[-1] == ("last", "guide") and len(seen) == 3
    publisher.unsubscribe(999)
    print("snapshot delivery, self-unsubscribe, and isolated failures passed")

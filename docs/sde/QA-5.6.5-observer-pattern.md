<a id="topic-5-6-5"></a>
# 5.6.5 Observer pattern

When a Guide document becomes ready, a status panel needs updating and a local metric needs recording. Adding every reaction inside the processing method couples it to consumers that keep changing. A callback list seems enough until one callback removes itself and another raises before the remaining listeners run.

## 5.6.5.1 Let interested parties register their reactions

An **observer** is a participant that registers to be notified when another object reports a change. The **publisher** holds those registrations and invokes them. A callback is a callable passed for later invocation. Here it receives one `Ready` event containing tenant, document, and revision identity.

The event carries metadata, not document contents. A consumer that subsequently reads private content must perform the appropriate authorization check; receiving a callback is not permission. The scenario is an in-process notification mechanism. A durable message broker, an outbox, and an observer list solve different failure boundaries.

```text
ready event -> publisher -> panel callback
                       +-> metric callback
                       +-> another callback
```

All arrows run synchronously in this example: `publish` returns only after every selected callback has returned or raised. Therefore the publisher also inherits the sum of their execution times. Decoupling names does not decouple latency.

## 5.6.5.2 Give each subscription an identity

The partial subscription operation increments a counter and remembers the callable:

```python
self._next += 1
self._observers[self._next] = observer
return self._next
```

The integer is a registration token. It identifies this subscription even if the same function is registered twice. Removing by token avoids ambiguity about whether one or all matching functions should disappear. The dictionary retains a strong reference to each callback, so callers must unsubscribe when the subscription lifetime ends. A forgotten bound-method callback can keep its owning object alive.

We choose insertion-order notification for repeatability. That is a local policy, not a guarantee inherent in the Observer pattern. If reactions require a strict business sequence, encode their dependency explicitly rather than hoping subscription order remains stable across unrelated modules.

## 5.6.5.3 Decide what a change during delivery means

Iterating the live dictionary while `once` unsubscribes itself would mutate the collection being traversed. Snapshot the registrations at the start of publication:

```python
for token, observer in tuple(self._observers.items()):
    ...
```

The tuple contains the selected token/callable pairs. In the test, the first callback records `once` and removes its registration. It still completes the current call. The last callback remains in this publication's snapshot and runs. On the next publication, `once` is absent. A callback added during publication would begin receiving events on a later publication, not retroactively enter the current snapshot.

Taking a snapshot also means unsubscribing another callback during delivery does not cancel its already selected call. Choose and document this rule. It is easier to reason about than allowing each incidental mutation to reshape the current event halfway through delivery.

## 5.6.5.4 Isolate an ordinary failure without claiming durability

The partial exception path is:

```python
try:
    observer(event)
except Exception as error:
    failures.append((token, type(error).__name__))
```

The broken observer raises `OSError`; the publisher records its token and error class, then continues to the final observer. Catching `Exception` handles ordinary callback errors while leaving process-control exceptions outside this policy. A production implementation should retain useful diagnostic context without exposing private event data or secrets in logs.

Returning failures makes partial delivery visible. It does not schedule retries. If the process dies after the first callback, later callbacks may never run. Republishing can repeat an earlier successful reaction. A local snapshot does not make these side effects atomic. Use the transactional handoff and deduplicated consumers from [5.4.3](QA-5.4.3-outbox-pattern-and-enqueue-before-commit-race.md#topic-5-4-3) when losing a committed business event is unacceptable.

Reentrant publication, where a callback calls `publish` again, would produce nested synchronous delivery here. The example does not prevent cycles or bound nesting; avoid that use or introduce an explicitly bounded queue. Multiple threads also need a synchronization policy around registration and snapshot selection; copying a collection is not by itself a complete thread-safety design.

## 5.6.5.5 Run two publications

This Python 3.13 standard-library fixture checks current-publication snapshot behavior, self-unsubscription, a failing middle callback, and successful later delivery. The second call observes only the remaining two registrations.

Runnable file: [local_observers.py](code/5.6.5/local_observers.py). From `docs/sde`, run `python code/5.6.5/local_observers.py`. The complete file is reproduced below.

```python file=local_observers.py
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
```

## 5.6.5.6 Try removing a different listener

Exercise: have `once` unsubscribe the final callback instead of itself. Does that callback still run in the current publication? Would calling `publish` again retry only the failed observer?

Solution: the final callback runs once because it was captured in the snapshot; it is absent next time. A second publication invokes every then-registered observer, including prior successes. Selective durable retry would require retained per-observer progress and idempotent reactions, beyond this local mechanism.

Observer separates the decision to announce a change from the decision to react. Delivery order, failure handling, lifetime, and durability still need explicit choices; a list of callbacks cannot choose them for you.

## Sources

- [A Tour of the 23 GoF Design Patterns](https://cmu-17-214.github.io/s2023/slides/21-design-patterns-tour.pdf) — Carnegie Mellon University, 2023; pattern intent and participant relationships, supporting the distinction developed in this lesson.
- [Python 3.13 Classes](https://docs.python.org/3.13/tutorial/classes.html) — Callable objects and mutable per-instance registration state.
- [Python 3.13 Data Classes](https://docs.python.org/3.13/library/dataclasses.html) — Event record construction and frozen field assignments.
- [Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — AWS guidance on durable database-to-message handoff and duplicate handling, contrasted with local callbacks.

Verified on: 2026-12-15

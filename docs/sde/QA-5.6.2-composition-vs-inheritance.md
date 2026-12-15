<a id="topic-5-6-2"></a>
# 5.6.2 Composition vs inheritance

Guide now delivers reports to an email channel and an internal inbox. Both channels need plain and compact formatting. Starting with `EmailReport` and subclassing it into `CompactEmailReport` seems natural, until the same formatting change must also be implemented for the inbox. Two independent choices have become a growing family tree.

## 5.6.2.1 Find the two decisions hidden inside one name

Inheritance makes a new class reuse and specialize behavior from a base class. Composition builds an object out of collaborators it holds and calls. With two transports and two formats, there are four combinations but only four independently meaningful pieces: two formatters and two senders. Adding a third format should add one piece, not a new subclass beneath every transport.

The input `" A\n B "` makes the distinction visible. Plain formatting preserves the internal newline and removes only surrounding whitespace. Compact formatting turns all runs of whitespace into one space. Email and inbox placement should not affect either transformation. We can vary the formatter while keeping delivery fixed, or vary delivery while keeping formatting fixed.

```text
Delivery -> formatter(text) -> body
         -> sender(tenant, body)
```

The body is computed once and passed to a sender. There is no inheritance relationship between a formatter and a sender; their cooperation comes from an explicit call sequence.

## 5.6.2.2 Construct the cooperation in two small steps

This partial constructor stores the two decisions:

```python
def __init__(self, render, send):
    self.render = render
    self.send = send
```

Each delivery instance holds references to its collaborators. `Delivery(compact, email)` and `Delivery(plain, email)` share one sender intentionally, while using different formatters. Creating a fresh `RecordingSender()` for inbox delivery keeps its recorded state separate. A mutable class-level list would accidentally share messages across all sender instances; the list belongs in the constructor.

The partial operation is:

```python
body = self.render(text)
self.send(tenant, body)
return body
```

For compact input, `text.split()` produces `["A", "B"]`; `" ".join(...)` puts one space between these words. The sender records `("acme", "A B")`. Returning the body helps this small example demonstrate transformation, but a production API should return a durable acceptance or delivery status with explicitly defined meaning. A returned string here proves neither external acceptance nor receipt.

`RecordingSender.__call__` makes the instance usable like a function. That lets a stateful test recorder and a stateless function fill the same call position. No inheritance is needed merely to make the operations interchangeable. [5.6.1](QA-5.6.1-solid.md#topic-5-6-1) introduced the more important requirement: the substitute must preserve the expected behavior.

## 5.6.2.3 When an inherited operation is an honest promise

Inheritance can fit a stable behavioral family. A base class may supply a shared algorithm and deliberately leave one well-defined step to subclasses. The key question is whether every subclass can safely be used wherever the base is expected. A `ReadOnlyDocument` inheriting a base that promises successful `save()` is suspicious if it always raises an unsupported-operation error for valid saves.

Python's `super()` continues method lookup through the method resolution order, the order used to search participating classes. It is not simply shorthand for a hard-coded parent call in every hierarchy. Cooperative multiple inheritance can be useful, but all participating methods must agree on how arguments and delegation work. For our independent formatting and delivery axes, introducing that coordination would add work without improving the model.

Composition also has costs. Someone must wire the collaborators together, contracts can drift, and shared collaborator state may need synchronization. A wrapper that forwards every method can obscure the real operation. Choose a direct function call when it expresses the task clearly; choosing composition does not imply a deep object graph.

## 5.6.2.4 Make failure behavior part of the combination

If formatting fails, sending must not begin. If sending raises, this implementation lets the exception propagate and does not claim success. Catching every exception and returning the body would make an unavailable transport appear successful. Retrying that operation safely requires a stable logical delivery identity and a provider-specific acceptance policy, developed in [5.5.3](QA-5.5.3-notification-service.md#topic-5-5-3).

The example uses Python 3.13 standard-library behavior and records synthetic deliveries in memory. Its complete run checks three combinations, separate sender state, and a failing transport.

Runnable file: [composed_delivery.py](code/5.6.2/composed_delivery.py). From `docs/sde`, run `python code/5.6.2/composed_delivery.py`. The complete file is reproduced below.

```python file=composed_delivery.py
"""Compose independently varying formatting and transport policies."""
class Delivery:
    def __init__(self, render, send):
        self.render = render
        self.send = send

    def deliver(self, tenant, text):
        body = self.render(text)
        self.send(tenant, body)
        return body


def plain(text):
    return text.strip()


def compact(text):
    return " ".join(text.split())


class RecordingSender:
    def __init__(self):
        self.sent = []

    def __call__(self, tenant, body):
        self.sent.append((tenant, body))


if __name__ == "__main__":
    email, inbox = RecordingSender(), RecordingSender()
    assert Delivery(plain, email).deliver("acme", " A\n B ") == "A\n B"
    assert Delivery(compact, email).deliver("acme", " A\n B ") == "A B"
    assert Delivery(compact, inbox).deliver("beta", " C ") == "C"
    assert email.sent == [("acme", "A\n B"), ("acme", "A B")]
    assert inbox.sent == [("beta", "C")]
    def fail(tenant, body):
        raise OSError("transport unavailable")
    try:
        Delivery(plain, fail).deliver("acme", "x")
    except OSError:
        pass
    else:
        raise AssertionError("delivery failure must remain visible")
    print("three compositions, isolated state, and failure propagation passed")
```

## 5.6.2.5 Try adding a format without multiplying classes

Exercise: add a formatter that prefixes `Report: ` after trimming surrounding whitespace. How many delivery classes need changing? What happens if both email and inbox accidentally receive the same recording sender?

Solution: no delivery class changes; pass a new function as `render`. Sharing the recorder deliberately combines both channels' recorded messages in one list, so a test expecting separate channel histories would fail. Composition removes an inheritance dependency, but it does not remove the need to decide who owns mutable state.

These checks exercise local transformation and call ordering. They do not execute an email API, persist retries, or establish thread safety.

A family tree is useful when its descendants keep the same promises. When requirements vary independently, collaborators usually let each decision change without dragging the others along.

## Sources

- [Python 3.13 Classes](https://docs.python.org/3.13/tutorial/classes.html) — Instance attributes, inherited methods, and method resolution.
- [PEP 544: Protocols](https://peps.python.org/pep-0544/) — Structural compatibility without requiring an implementation inheritance tree.

Verified on: 2026-12-15

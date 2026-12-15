<a id="topic-5-6-6"></a>
# 5.6.6 State pattern

Guide's document processor retries a failed extraction. A misplaced status assignment also allows an uploaded document to jump directly to ready, even though no processing occurred. As conditionals spread across start, retry, and completion handlers, it becomes difficult to see which events are legal at each stage. We need the current stage to determine which operations make sense.

## 5.6.6.1 Turn a status label into a transition decision

A **state** describes the situation an object is currently in. A **transition** is an allowed change caused by an event. A state machine is the collection of these states and transitions. The State pattern puts state-dependent behavior in cooperating state objects, while a context object retains the current one. Here `Document` is that context.

Our hypothetical processor starts uploaded, enters processing on `start`, and then becomes ready on `succeed` or failed on `fail`. A failed document accepts `retry` and re-enters processing. Ready is terminal in this small lifecycle. A revised upload creates a new revision and lifecycle instead of resetting a ready document in place.

```text
uploaded --start--> processing --succeed--> ready
                       |
                      fail
                       v
                     failed
                       |
                     retry
                       +--------> processing
```

This is a reduced control model of the richer pipeline in [5.5.4](QA-5.5.4-file-upload-and-processing-pipeline.md#topic-5-5-4). It does not represent scanning, indexing, permissions, or actual extraction outputs. Its purpose is to make transition logic inspectable.

## 5.6.6.2 Give rejection one consistent meaning

The base state implements a refusal:

```python
def next(self, event):
    raise InvalidTransition(f"{self.name} cannot handle {event}")
```

`InvalidTransition` is an application-specific exception derived from `ValueError`. It tells the caller that the requested event is not valid for this current state. A default rejection is safer than silently accepting unknown events, because a typo should not turn into a successful-looking no-op.

An uploaded state overrides only its accepted event:

```python
if event == "start":
    return Processing()
return super().next(event)
```

A `start` produces a processing state object. Any other event delegates to the inherited rejection. This inheritance is a small, stable behavioral family: every state can decide a next state or reject an event. Unlike an inheritance tree combining independent formats and channels, the shared operation genuinely means the same thing across this family.

## 5.6.6.3 Change the context only after the decision succeeds

The partial context operation is:

```python
next_state = self._state.next(event)
self._state = next_state
self.history.append(next_state.name)
```

First ask the current state to decide. Only then replace the reference and append the accepted state name to history. If `next` raises, neither assignment nor history append happens. Assigning a speculative status before validation would leave inconsistent state after a rejected event.

Trace the example: `uploaded` accepts start, yielding processing; processing accepts fail, yielding failed; failed accepts retry, yielding processing; processing accepts succeed, yielding ready. History becomes `["uploaded", "processing", "failed", "processing", "ready"]`. Trying `retry` now reaches `Ready`'s inherited rejection and leaves that history unchanged.

The `status` property exposes a computed read interface through `@property`, so callers use `document.status` without calling a method. A leading underscore on `_state` signals an implementation detail by convention; it is not a security boundary that prevents arbitrary Python callers from modifying internals.

## 5.6.6.4 Choose state objects only when behavior justifies them

For a handful of label-only transitions, a mapping from `(state, event)` to next state can be shorter and clearer. An enumeration gives names to possible values but does not by itself enforce transitions. State objects help when each stage has meaningful distinct behavior, dependencies, or entry rules; creating one class per label solely to satisfy a pattern adds navigation without much understanding.

| Choice | Where the rule lives | Useful when |
| --- | --- | --- |
| Transition table | State/event mapping | Rules are mostly data |
| State objects | Per-state operations | Behavior differs substantially |
| Scattered flags | Many independent branches | Usually difficult to audit |

A table can be just as rigorous as classes. The important property is an authoritative, coherent decision about accepted transitions.

## 5.6.6.5 Do not confuse local encapsulation with durable authority

This fixture runs sequentially in one process. Two threads could both decide from the same state unless access is serialized. Two service instances do not share this object at all. A production transition needs a transaction or conditional update against the authoritative stored state, together with retained event identity when duplicate deliveries are possible.

Ready's refusal of repeated `succeed` is deliberate here. An idempotent consumer boundary could recognize a previously accepted completion and return its retained result without asking the state machine to transition again. A completion from an older processing attempt additionally needs attempt identity or a fence; a matching state name alone cannot establish current authority.

## 5.6.6.6 Run the path and the rejected shortcuts

The complete Python 3.13 standard-library file tests one failure/retry/success path, several events against the terminal state, and a direct uploaded-to-ready shortcut. No processing work or database update occurs.

Runnable file: [document_states.py](code/5.6.6/document_states.py). From `docs/sde`, run `python code/5.6.6/document_states.py`. The complete file is reproduced below.

```python file=document_states.py
"""State objects define allowed document-processing events."""
class InvalidTransition(ValueError):
    pass


class State:
    name = "abstract"

    def next(self, event):
        raise InvalidTransition(f"{self.name} cannot handle {event}")


class Uploaded(State):
    name = "uploaded"

    def next(self, event):
        if event == "start":
            return Processing()
        return super().next(event)


class Processing(State):
    name = "processing"

    def next(self, event):
        if event == "succeed":
            return Ready()
        if event == "fail":
            return Failed()
        return super().next(event)


class Failed(State):
    name = "failed"

    def next(self, event):
        if event == "retry":
            return Processing()
        return super().next(event)


class Ready(State):
    name = "ready"


class Document:
    def __init__(self):
        self._state = Uploaded()
        self.history = [self._state.name]

    @property
    def status(self):
        return self._state.name

    def apply(self, event):
        next_state = self._state.next(event)
        self._state = next_state
        self.history.append(next_state.name)
        return self.status


if __name__ == "__main__":
    document = Document()
    assert document.apply("start") == "processing"
    assert document.apply("fail") == "failed"
    assert document.apply("retry") == "processing"
    assert document.apply("succeed") == "ready"
    before = list(document.history)
    for event in ("start", "succeed", "retry", "unknown"):
        try:
            document.apply(event)
        except InvalidTransition:
            pass
        else:
            raise AssertionError("terminal state changed")
    assert document.status == "ready" and document.history == before
    fresh = Document()
    try:
        fresh.apply("succeed")
    except InvalidTransition:
        pass
    else:
        raise AssertionError("upload skipped processing")
    assert fresh.status == "uploaded"
    print("failure/retry/success path and invalid-transition preservation passed")
```

## 5.6.6.7 Try adding cancellation

Exercise: allow cancellation from uploaded and failed, but not ready. Where should the rule live, and what should happen to an already running external extraction?

Solution: those two state implementations can accept a cancellation event and return a terminal cancelled state. That state change does not stop remote work. A real worker must check current authority before publishing its result, and any external cancellation mechanism needs its own defined semantics. The local pattern organizes the decision; it cannot enforce an external resource's behavior.

A state label reports where work is; a transition rule explains what may happen next. State objects are useful when they make that rule easier to follow, and reliable only where the authority that stores the state enforces it.

## Sources

- [A Tour of the 23 GoF Design Patterns](https://cmu-17-214.github.io/s2023/slides/21-design-patterns-tour.pdf) — Carnegie Mellon University, 2023; pattern intent and participant relationships, supporting the distinction developed in this lesson.
- [Python 3.13 Classes](https://docs.python.org/3.13/tutorial/classes.html) — Method overriding, inherited behavior, and conventions for internal attributes.
- [Python 3.13 Enum](https://docs.python.org/3.13/library/enum.html) — Named state values as a simpler representation; enumerations alone do not encode this transition policy.

Verified on: 2026-12-15

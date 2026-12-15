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

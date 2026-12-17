"""Perfectly serialized attempts still repeat an external effect after lost progress."""
from threading import Lock


class SimulatedCrash(RuntimeError):
    pass


class Provider:
    def __init__(self):
        self.effects, self.receipts = [], {}

    def submit(self, identity, payload):
        if identity is not None and identity in self.receipts:
            old_payload, receipt = self.receipts[identity]
            if payload != old_payload:
                raise ValueError("provider identity conflict")
            return receipt
        receipt = f"accepted-{len(self.effects) + 1}"
        self.effects.append(payload)
        if identity is not None:
            self.receipts[identity] = (payload, receipt)
        return receipt


class Workflow:
    def __init__(self):
        self.lock, self.done = Lock(), {}

    def run(self, identity, payload, provider, stable_identity, crash=False):
        with self.lock:
            if identity in self.done:
                prior_payload, receipt = self.done[identity]
                if prior_payload != payload:
                    raise ValueError("local identity conflict")
                return receipt
            receipt = provider.submit(identity if stable_identity else None, payload)
            if crash:
                raise SimulatedCrash("accepted externally; local completion not recorded")
            self.done[identity] = (payload, receipt)
            return receipt


def first_attempt(workflow, provider, stable):
    try:
        workflow.run("export-email-7", "ready notice", provider, stable, crash=True)
    except SimulatedCrash:
        return
    raise AssertionError("fault point not reached")


if __name__ == "__main__":
    unsafe, ordinary = Workflow(), Provider()
    first_attempt(unsafe, ordinary, False)
    unsafe.run("export-email-7", "ready notice", ordinary, False)
    assert len(ordinary.effects) == 2
    safe, idempotent = Workflow(), Provider()
    first_attempt(safe, idempotent, True)
    assert "export-email-7" not in safe.done
    receipt = safe.run("export-email-7", "ready notice", idempotent, True)
    assert receipt == "accepted-1" and len(idempotent.effects) == 1
    assert safe.run("export-email-7", "ready notice", idempotent, True) == receipt
    try:
        safe.run("export-email-7", "different content", idempotent, True)
    except ValueError:
        pass
    else:
        raise AssertionError("same intent changed meaning")
    print("serialized retry without receiver dedup produced 2 effects")
    print("stable receiver identity produced 1 effect and recovered its retained receipt")

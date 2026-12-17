"""Evidence-driven recovery against a deterministic fake provider."""
from dataclasses import dataclass


@dataclass
class Operation:
    tenant: str
    identity: str
    payload: str
    replay_until: int
    attempts: int = 1
    state: str = "unknown"
    receipt: str | None = None


class Provider:
    def __init__(self, replay_supported=True):
        self.records, self.effects = {}, []
        self.available, self.hide_lookup = True, False
        self.replay_supported = replay_supported
        self.drop_response = False

    def submit(self, operation):
        if not self.available:
            raise TimeoutError("transport unavailable")
        key = (operation.tenant, operation.identity)
        if self.replay_supported and key in self.records:
            payload, receipt = self.records[key]
            if payload != operation.payload:
                raise ValueError("intent conflict")
        else:
            receipt = f"accepted-{len(self.effects) + 1}"
            self.effects.append((key, operation.payload))
            self.records[key] = (operation.payload, receipt)
        if self.drop_response:
            raise TimeoutError("accepted but response lost")
        return receipt

    def lookup(self, operation):
        if not self.available:
            return "unavailable", None
        if self.hide_lookup:
            return "not-found", None
        found = self.records.get((operation.tenant, operation.identity))
        return ("accepted", found) if found else ("not-found", None)


def recover(operation, provider, now, max_attempts=3):
    if operation.state in ("complete", "manual-conflict"):
        return operation.state
    status, evidence = provider.lookup(operation)
    if status == "accepted":
        payload, receipt = evidence
        if payload != operation.payload:
            operation.state = "manual-conflict"
            return operation.state
        operation.receipt, operation.state = receipt, "complete"
        return operation.state
    if (not provider.replay_supported or now >= operation.replay_until
            or operation.attempts >= max_attempts):
        operation.state = "manual-uncertainty"
        return operation.state
    operation.attempts += 1
    try:
        receipt = provider.submit(operation)
    except TimeoutError:
        operation.state = "unknown"
    except ValueError:
        operation.state = "manual-conflict"
    else:
        operation.receipt, operation.state = receipt, "complete"
    return operation.state


if __name__ == "__main__":
    accepted, provider = Operation("acme", "one", "ready", 100), Provider()
    provider.submit(accepted)  # Original response is deliberately not saved locally.
    assert recover(accepted, provider, 10) == "complete"
    assert len(provider.effects) == 1 and accepted.attempts == 1
    hidden, lagged = Operation("acme", "two", "ready", 100), Provider()
    lagged.submit(hidden)
    lagged.hide_lookup = True
    assert recover(hidden, lagged, 99) == "complete" and len(lagged.effects) == 1
    expired, late = Operation("acme", "three", "ready", 100), Provider()
    late.submit(expired)
    late.hide_lookup = True
    assert recover(expired, late, 100) == "manual-uncertainty"
    assert len(late.effects) == 1 and expired.attempts == 1
    late.hide_lookup = False
    assert recover(expired, late, 101) == "complete"
    outage, unavailable = Operation("beta", "one", "ready", 100), Provider()
    unavailable.available = False
    assert recover(outage, unavailable, 1) == "unknown"
    assert recover(outage, unavailable, 2) == "unknown"
    assert recover(outage, unavailable, 3) == "manual-uncertainty"
    assert not unavailable.effects
    no_key, plain = Operation("acme", "four", "ready", 100), Provider(False)
    plain.hide_lookup = True
    assert recover(no_key, plain, 1) == "manual-uncertainty" and not plain.effects
    conflict, wrong = Operation("acme", "five", "new", 100), Provider()
    wrong.records[("acme", "five")] = ("old", "accepted-old")
    assert recover(conflict, wrong, 1) == "manual-conflict"
    wrong.hide_lookup = True
    assert recover(conflict, wrong, 2) == "manual-conflict" and not wrong.effects
    lost, response_lost = Operation("acme", "six", "ready", 100), Provider()
    response_lost.hide_lookup, response_lost.drop_response = True, True
    assert recover(lost, response_lost, 1) == "unknown"
    assert len(response_lost.effects) == 1
    response_lost.hide_lookup = False
    assert recover(lost, response_lost, 2) == "complete"
    assert len(response_lost.effects) == 1
    print("positive evidence repairs completion; weak absence permits only contracted replay")
    print("retention equality, bounded outage retries, missing dedup, and conflicts handled")

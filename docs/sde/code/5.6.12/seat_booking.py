"""One-show atomic multi-seat holds and confirmation from trusted payment facts."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns


@dataclass(frozen=True)
class Hold:
    number: int
    owner: str
    seats: tuple
    expires: int
    amount: int


@dataclass(frozen=True)
class Payment:
    hold: int
    owner: str
    amount: int
    currency: str


class Show:
    def __init__(self, seats, payment_lookup, clock=monotonic_ns):
        self._seats = frozenset(seats)
        if not self._seats:
            raise ValueError("seats required")
        self._lookup, self._clock = payment_lookup, clock
        self._holds, self._current, self._requests = {}, {}, {}
        self._confirmed, self._payments = {}, {}
        self._next, self._lock = 0, Lock()

    def _expire(self, now):
        for seat, number in tuple(self._current.items()):
            if number not in self._confirmed and self._holds[number].expires <= now:
                del self._current[seat]

    def hold(self, owner, request, seats, duration_ns=10_000_000_000):
        seats = tuple(seats)
        if (not isinstance(owner, str) or not owner
                or not isinstance(request, str) or not request
                or not seats or len(set(seats)) != len(seats)
                or not set(seats) <= self._seats
                or type(duration_ns) is not int or duration_ns <= 0):
            raise ValueError("invalid hold request")
        seats = tuple(sorted(seats))
        meaning = (seats, duration_ns)
        with self._lock:
            prior = self._requests.get((owner, request))
            if prior is not None:
                previous_meaning, number = prior
                if meaning != previous_meaning:
                    raise ValueError("request identity conflict")
                return self._holds[number]
            now = self._clock()
            self._expire(now)
            if any(seat in self._current for seat in seats):
                return None
            self._next += 1
            result = Hold(self._next, owner, seats, now + duration_ns, 2000 * len(seats))
            self._holds[result.number] = result
            self._requests[(owner, request)] = (meaning, result.number)
            for seat in seats:
                self._current[seat] = result.number
            return result

    def confirm(self, owner, number, payment_reference):
        # Lookup is an injected local trusted read, never a network call under this lock.
        with self._lock:
            hold = self._holds[number]
            if hold.owner != owner:
                raise PermissionError("hold owner mismatch")
            if number in self._confirmed:
                if self._confirmed[number] != payment_reference:
                    raise ValueError("confirmation reference conflict")
                return hold
            now = self._clock()
            self._expire(now)
            if now >= hold.expires or any(self._current.get(s) != number for s in hold.seats):
                raise ValueError("hold no longer owns every seat")
            payment = self._lookup(payment_reference)
            expected = Payment(number, owner, hold.amount, "INR")
            if payment != expected:
                raise ValueError("payment evidence mismatch")
            if payment_reference in self._payments:
                raise ValueError("payment already allocated")
            self._confirmed[number] = payment_reference
            self._payments[payment_reference] = number
            return hold


if __name__ == "__main__":
    now, facts = [0], {}
    show = Show(("A1", "A2"), facts.__getitem__, lambda: now[0])
    alice = show.hold("alice", "one", ("A1",))
    assert show.hold("alice", "one", ("A1",)) == alice
    assert show.hold("bob", "both", ("A1", "A2")) is None
    carol = show.hold("carol", "two", ("A2",))
    assert carol is not None
    try:
        show.confirm("bob", alice.number, "paid")
    except PermissionError:
        pass
    else:
        raise AssertionError("foreign hold confirmed")
    facts["paid"] = Payment(alice.number, "alice", alice.amount, "INR")
    now[0] = alice.expires
    replacement = show.hold("bob", "new", ("A1",))
    assert show.hold("alice", "one", ("A1",)) == alice
    try:
        show.confirm("alice", alice.number, "paid")
    except ValueError:
        pass
    else:
        raise AssertionError("expired holder displaced replacement")
    facts["bob-paid"] = Payment(replacement.number, "bob", replacement.amount, "INR")
    assert show.confirm("bob", replacement.number, "bob-paid") == replacement
    now[0] += 100_000_000_000
    assert show.confirm("bob", replacement.number, "bob-paid") == replacement
    assert show.hold("dave", "later", ("A1",)) is None
    pair_facts = {}
    pair = Show(("A1", "A2"), pair_facts.__getitem__, lambda: 0)
    together = pair.hold("team", "pair", ("A2", "A1"))
    assert pair.hold("team", "pair", ("A1", "A2")) == together
    try:
        pair.hold("team", "pair", ("A1",))
    except ValueError:
        pass
    else:
        raise AssertionError("changed request meaning accepted")
    pair_facts["wrong"] = Payment(together.number, "team", together.amount - 1, "INR")
    try:
        pair.confirm("team", together.number, "wrong")
    except ValueError:
        pass
    else:
        raise AssertionError("wrong payment amount accepted")
    assert pair.hold("other", "steal", ("A1",)) is None
    pair_facts["right"] = Payment(together.number, "team", together.amount, "INR")
    assert pair.confirm("team", together.number, "right") == together
    try:
        pair.confirm("team", together.number, "wrong")
    except ValueError:
        pass
    else:
        raise AssertionError("confirmed payment reference changed")
    from concurrent.futures import ThreadPoolExecutor
    tiny = Show(("A1",), facts.__getitem__, lambda: 0)
    with ThreadPoolExecutor(max_workers=8) as pool:
        attempts = list(pool.map(lambda i: tiny.hold(str(i), "try", ("A1",)), range(24)))
    assert sum(item is not None for item in attempts) == 1
    print("atomic seats, scoped replay, owner/expiry checks, payment confirmation, race passed")

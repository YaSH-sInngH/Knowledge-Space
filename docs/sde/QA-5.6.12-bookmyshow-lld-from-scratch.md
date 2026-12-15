<a id="topic-5-6-12"></a>
# 5.6.12 Code BookMyShow LLD from scratch

Two colleagues try to book adjacent seats for Guide's team outing. Alice holds A1; Bob asks for A1 and A2 together. If the service reserves A2 before discovering that A1 is unavailable, Bob receives an unusable half-booking. Later Alice's payment succeeds after her hold expires and Bob acquires A1. We need objects that preserve both all-or-nothing seat selection and current confirmation authority.

This is a hypothetical cinema-booking exercise using the familiar interview title. It makes no claim about BookMyShow's internal implementation or payment contracts.

## 5.6.12.1 Put the scarce state inside a particular show

A movie title is not seat inventory. A physical screen has rows and seats; a **show** is one performance on that screen at a particular time. A1 can be sold independently for two shows. In a service, key inventory by tenant, show, and seat; this fixture constructs one `Show` object whose trusted selection supplies that scope.

A **hold** temporarily gives one owner the opportunity to confirm a set of seats. It records a number, owner, sorted seat tuple, expiry, and fixed price. Confirmation turns that temporary allocation into a lasting booking under this policy. We exclude discovery search, dynamic pricing, cancellation, refunds, and real payment calls to concentrate on the scarce-state mechanism.

[5.5.8](QA-5.5.8-booking-system.md#topic-5-5-8) developed durable single-seat booking races. Here we build the local low-level model and extend its decision to several seats atomically. A production database remains the authority when several processes serve the same show.

## 5.6.12.2 Validate a set, then allocate the entire set

Normalize requested seats into a sorted tuple after rejecting duplicates and unknown IDs. Sorting makes A1,A2 and A2,A1 the same logical selection. Duplicate A1,A1 is invalid rather than a request to buy the same seat twice. The duration must be a positive integer number of nanoseconds; ten seconds is an artificial exercise duration, not a recommended checkout window.

Within one lock, remove expired unconfirmed allocations and check every requested seat:

```python
if any(seat in self._current for seat in seats):
    return None
```

Only after that test succeeds do we create the hold and install its number for every seat. If Alice owns A1 and Bob asks for A1 plus A2, `any` detects A1 and returns `None` before either allocation changes. Carol can still hold A2. A loop that allocates each seat as it checks would need rollback on a later conflict; checking the whole set first avoids that local partial state.

```text
requested seats -> validate -> one protected availability check
                                      |
                               all free? -> install one hold
```

The critical section includes cleanup, availability, hold creation, and all seat pointers. Protecting individual seat assignments separately would not make the set atomic. A database version should lock seats in a consistent order or use another transactional authority that enforces the whole set; one Python lock cannot coordinate other processes.

## 5.6.12.3 Make request replay return history without granting new time

`_requests[(owner, request)]` retains the accepted request's meaning and hold number. Meaning includes sorted seats and duration. The same owner and request identity returns the original hold, even after expiry. Changing the selection under that identity raises a conflict. A different owner has a separate identity scope.

Returning the old hold does not extend its expiry or reacquire its seats. This distinction matters when a response was lost: Alice should recover the result of her old operation, not unexpectedly take inventory from the next buyer. The caller needs a separate current-status view; a historical receipt is not current permission. This simplified implementation retains successful holds only; an unavailable result is retryable and may succeed later under the same request key until an actual hold has been accepted.

`_expire` traverses current seat pointers. It removes an allocation only when the referenced hold is unconfirmed and `expires <= now`. At exact equality the hold is expired. Confirmed allocations remain occupied after their original hold deadline. The monotonic clock measures elapsed time inside one live process; production durable timestamps need a defined authoritative time policy.

## 5.6.12.4 Confirm only the allocation that still exists

Confirmation first checks the authenticated owner. It then recognizes an already confirmed matching payment reference, returning the retained booking without reapplying the old expiry test. Otherwise it expires stale holds and verifies both the deadline and every current seat pointer:

```python
if now >= hold.expires or any(self._current.get(s) != number for s in hold.seats):
    raise ValueError("hold no longer owns every seat")
```

A valid old ticket number is insufficient. If Bob now owns A1, Alice's number cannot displace him even when a delayed payment fact arrives. This is the same authority principle as fencing: publication must be checked where the scarce resource is allocated.

The payment lookup is a trusted local read supplied by the composition boundary. Its `Payment` record asserts verified successful payment for this hold, owner, amount, and INR currency. Price is fixed at 2000 minor units per seat, corresponding to 20 rupees; amount and currency must match. A public client must not be allowed to fabricate this record or choose a successful status flag.

The lookup does not contact a provider while holding the lock. A real integration verifies provider evidence outside the inventory lock, retains the result locally, then atomically checks current allocation and associates the evidence with the booking. `_payments` prevents allocating a retained payment reference twice within this show instance. Cross-show uniqueness must be enforced by the broader durable payment ledger; this object alone cannot supply it.

## 5.6.12.5 Preserve the external obligation when confirmation is refused

At Alice's exact expiry, Bob obtains a new hold. Alice's already successful payment fact still exists, but her confirmation raises. The correct response is a retained refund or reconciliation obligation under the payment workflow, not a second seat allocation. That financial workflow is outside this code and must not be inferred from the raised exception.

The local model keeps expired holds and receipts so identities remain meaningful. Cleanup of current occupancy is O(a) for a active seat pointers, checking and installing k selected seats is O(k), and sorting selection costs O(k log k). History grows with accepted holds; a durable service needs retention and archival rules. A background expiry index can improve cleanup cost, but must preserve the same ownership test.

## 5.6.12.6 Run the contested booking

The Python 3.13 standard-library run exercises successful multi-seat allocation, reversed-order replay, conflicting request identity, mismatched payment and confirmation references, partial-selection refusal, owner mismatch, successful-request replay after expiry, late-payment refusal, confirmed replay beyond the old deadline, and twenty-four contenders for one seat. It uses logical time and local trusted payment records; no funds move.

Runnable file: [seat_booking.py](code/5.6.12/seat_booking.py). From `docs/sde`, run `python code/5.6.12/seat_booking.py`. The complete file is reproduced below.

```python file=seat_booking.py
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
```

## 5.6.12.7 Try a delayed response and a changed order

Exercise: Bob retries a two-seat request with reversed seat order after a lost success response. What should happen? Then suppose a provider charges Alice after the hold expires; is extending Alice's old expiry an acceptable fix?

Solution: sorting produces the same tuple, so Bob gets the original hold without another allocation. Extending Alice's old expiry could overwrite Bob's later ownership and create double booking. Preserve Bob's allocation and reconcile Alice's financial outcome separately. Reliable low-level design makes that refusal understandable rather than concealing it behind a convenient status assignment.

These tests establish selected single-process rules. They do not verify multi-process transactions, database recovery, real provider signatures, payment finality, refunds, or a deployed booking service.

Booking succeeds only when one current allocation, one owner, and the right payment evidence agree at the confirmation boundary. Good objects make that decision legible; the authority that stores inventory must make it true.

## Sources

- [Python 3.13 Threading](https://docs.python.org/3.13/library/threading.html) — Lock used for the one-process multi-seat critical section.
- [Python 3.13 Time](https://docs.python.org/3.13/library/time.html#time.monotonic_ns) — Monotonic clock semantics and elapsed-time scope.
- [Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — AWS Builders Library; retained request identity and payload conflicts.
- [PostgreSQL 18 Explicit Locking](https://www.postgresql.org/docs/18/explicit-locking.html) — Row-lock behavior and deadlock considerations for the durable multi-process extension, not an executed database claim.

Verified on: 2026-12-15

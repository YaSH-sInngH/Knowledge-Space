<a id="topic-5-6-8"></a>
# 5.6.8 Code a parking lot from scratch

Guide's office opens a small car park with compact and large spaces. A car takes the only large space even though a compact one is free; the next truck cannot enter. Later, a duplicated exit scan releases a space that another car now occupies. A useful parking-lot implementation must model both suitable allocation and the identity of a particular visit.

## 5.6.8.1 Start with a visit, not just a free-space count

A count can say one space is free without saying whether a truck fits it. Model spaces by stable IDs and capacities: compact size 1, large size 2. A vehicle of size 1 can use either; size 2 requires large. These integers represent an explicit two-category compatibility rule, not physical dimensions.

A **ticket** identifies one visit. It remembers a unique number within this lot instance, plate, allocated space, and entry time. Plate alone cannot identify a visit because the same car returns tomorrow. The immutable ticket is returned to the caller; authoritative occupancy remains in the lot.

This is a hypothetical office policy. We exclude reservations, electric charging, multiple floors, payment collection, and plate recognition. The caller supplies an already normalized plate identity; whitespace and case normalization need a jurisdiction-specific rule at a real entry boundary. A ticket number is an identifier, not an authorization secret.

## 5.6.8.2 Choose the smallest compatible free space

The understandable first attempt scans for any free compatible space. Its weakness is allocation quality: a small car may consume scarce large capacity. Prefer the smallest suitable capacity, then use space ID as a deterministic tie breaker.

The partial allocation decision is:

```python
occupied = {ticket.spot for ticket in self._active.values()}
available = [(capacity, key) for key, capacity in self._spots.items()
             if capacity >= size and key not in occupied]
if not available:
    return None
_, spot = min(available)
```

The set records currently occupied space IDs. Each candidate tuple puts capacity first, so `min` prefers `(1, "C1")` to `(2, "L1")`. The underscore receives a value we no longer need. With both spaces empty, CAR size 1 takes C1, then TRUCK size 2 takes L1. A third arrival returns `None`, representing no space rather than an invalid vehicle or failed system operation.

The allocation scans O(s + v) stored spaces and active visits and creates O(s + v) temporary state in the worst case. For a small lot this is clear and adequate. A large facility can maintain free-space sets per category, but each index adds another relationship that entry and exit must update consistently.

## 5.6.8.3 Publish the ticket and occupancy as one decision

`_active` maps ticket numbers to visits; `_by_plate` prevents simultaneous duplicate entry for the same plate. After choosing a space, the partial state update is:

```python
self._next += 1
ticket = Ticket(self._next, plate, spot, self._clock())
self._active[ticket.number] = ticket
self._by_plate[plate] = ticket.number
```

The counter distinguishes a later visit by the same plate. Under the lock from [5.6.7](QA-5.6.7-thread-safety-basics.md#topic-5-6-7), checking capacity, checking the plate, and installing both mappings form one local critical section. Locking only the counter would make ticket IDs unique while still allowing two cars into one space.

```text
park -> choose free compatible space -> install visit
leave -> locate same visit -> retain fee -> remove visit
```

The allocation becomes visible to the next contender only after the protected update completes. Clients must not mutate the internal maps; Python's underscore convention communicates that boundary but does not enforce it against arbitrary code.

## 5.6.8.4 Charge for a visit and remember its exit

The fixture charges 200 integer cents per commenced hour with a one-hour minimum. At 3600 elapsed seconds the charge is 200; at 3601 it is 400. The partial calculation is:

```python
hours = max(1, (elapsed + 3599) // 3600)
cents = 200 * hours
```

Integer division rounds down; adding 3599 converts positive whole-second durations to the required upward hour count. The explicit minimum covers an immediate exit. Production billing needs a published currency, rounding rule, taxes, and authoritative timestamps; these are deliberately fixed teaching choices.

For elapsed duration, the default clock uses `monotonic_ns`, a monotonic counter expressed in nanoseconds, then converts to whole seconds. Its arbitrary origin is fine because we subtract two readings from one clock lifetime. These readings must not be persisted and interpreted after reboot as civil timestamps. Tests inject a simple logical clock so exact boundaries are reproducible without waiting an hour.

Before removing a visit, `leave` retains its fee in `_exits`. Repeating the old ticket returns that historical fee without touching occupancy. When CAR returns and receives a new ticket, scanning the old exit again cannot remove the new visit. Looking up occupancy by plate and blindly deleting it would fail this case. The receipt means the computed fee is retained in memory; no payment was taken.

## 5.6.8.5 Run the complete local model

Python 3.13 standard library is sufficient. The saved run checks best fit, exhaustion, fee boundaries, repeated exit after re-entry, unknown tickets, and twenty contenders for one space using actual threads.

Runnable file: [parking_lot.py](code/5.6.8/parking_lot.py). From `docs/sde`, run `python code/5.6.8/parking_lot.py`. The complete file is reproduced below.

```python file=parking_lot.py
"""One-process parking allocation, immutable tickets, replayable exits."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns


@dataclass(frozen=True)
class Ticket:
    number: int
    plate: str
    spot: str
    entered: int


class ParkingLot:
    def __init__(self, spots, clock=lambda: monotonic_ns() // 1_000_000_000):
        if not spots or any(type(size) is not int or size not in (1, 2)
                            for size in spots.values()):
            raise ValueError("spots require size 1 or 2")
        self._spots = dict(spots)
        self._clock = clock
        self._active = {}
        self._by_plate = {}
        self._exits = {}
        self._next = 0
        self._lock = Lock()

    def park(self, plate, size):
        if not isinstance(plate, str) or not plate.strip():
            raise ValueError("plate required")
        if type(size) is not int or size not in (1, 2):
            raise ValueError("vehicle size must be 1 or 2")
        with self._lock:
            if plate in self._by_plate:
                raise ValueError("vehicle already parked")
            occupied = {ticket.spot for ticket in self._active.values()}
            available = [(capacity, key) for key, capacity in self._spots.items()
                         if capacity >= size and key not in occupied]
            if not available:
                return None
            _, spot = min(available)
            self._next += 1
            ticket = Ticket(self._next, plate, spot, self._clock())
            self._active[ticket.number] = ticket
            self._by_plate[plate] = ticket.number
            return ticket

    def leave(self, number):
        with self._lock:
            if number in self._exits:
                return self._exits[number]
            ticket = self._active[number]
            elapsed = self._clock() - ticket.entered
            if elapsed < 0:
                raise ValueError("clock moved backwards")
            hours = max(1, (elapsed + 3599) // 3600)
            cents = 200 * hours
            self._exits[number] = cents
            del self._active[number]
            del self._by_plate[ticket.plate]
            return cents


if __name__ == "__main__":
    now = [0]
    lot = ParkingLot({"C1": 1, "L1": 2}, lambda: now[0])
    car = lot.park("CAR", 1)
    truck = lot.park("TRUCK", 2)
    assert car.spot == "C1" and truck.spot == "L1"
    assert lot.park("OTHER", 1) is None
    now[0] = 3600
    assert lot.leave(car.number) == 200
    replacement = lot.park("CAR", 1)
    assert lot.leave(car.number) == 200
    assert lot.park("OTHER", 1) is None
    now[0] = 3601
    assert lot.leave(truck.number) == 400
    assert lot.leave(replacement.number) == 200
    try:
        lot.leave(999)
    except KeyError:
        pass
    else:
        raise AssertionError("unknown ticket accepted")
    from concurrent.futures import ThreadPoolExecutor
    tiny = ParkingLot({"only": 1}, lambda: 0)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda i: tiny.park(str(i), 1), range(20)))
    assert sum(ticket is not None for ticket in results) == 1
    print("best fit, full lot, hourly boundaries, stale exit, and 20-way race passed")
```

## 5.6.8.6 Try changing the allocation rule

Exercise: allocate the lexicographically smallest free space without considering capacity first. Give space names that make a small car take the large space. Then explain why discarding exit receipts immediately weakens retry behavior.

Solution: name the large space A1 and the compact space Z1; sorting by ID alone chooses A1. Capacity-first ordering preserves it for a truck. Without a retained exit receipt, a duplicate scan cannot distinguish a previously completed exit from an unknown ticket. Choose a bounded retention policy and a durable identity scheme before moving this model beyond one process.

The tests do not establish recovery after a crash, cross-process exclusivity, payment correctness, or barrier-gate hardware behavior. Entry request replay is not deduplicated; a real lost-response retry needs its own retained operation identity.

A space is a resource, but a ticket is the identity of one claim on it. Keeping those identities separate lets the system release yesterday's visit without accidentally releasing today's occupant.

## Sources

- [Python 3.13 Data Classes](https://docs.python.org/3.13/library/dataclasses.html) — Immutable ticket record syntax.
- [Python 3.13 Time](https://docs.python.org/3.13/library/time.html#time.monotonic_ns) — Monotonic elapsed-time counter and its undefined origin.
- [Python 3.13 Threading](https://docs.python.org/3.13/library/threading.html) — One-process lock used for allocation and release.

Verified on: 2026-12-15

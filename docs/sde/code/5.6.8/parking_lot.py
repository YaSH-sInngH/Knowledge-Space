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

"""Integer-credit token bucket for one trusted local scope."""
from dataclasses import dataclass
from threading import Lock
from time import monotonic_ns

TOKEN = 1_000_000_000


@dataclass(frozen=True)
class Decision:
    allowed: bool
    retry_ns: int


class TokenBucket:
    def __init__(self, capacity, rate, clock=monotonic_ns):
        if any(type(x) is not int or x <= 0 for x in (capacity, rate)):
            raise ValueError("capacity and tokens/second rate must be positive integers")
        self._maximum = capacity * TOKEN
        self._credit = self._maximum
        self._rate = rate
        self._clock = clock
        self._last = clock()
        self._lock = Lock()

    def allow(self):
        with self._lock:
            now = self._clock()
            if now < self._last:
                raise ValueError("clock moved backwards")
            self._credit = min(self._maximum,
                               self._credit + (now - self._last) * self._rate)
            self._last = now
            if self._credit >= TOKEN:
                self._credit -= TOKEN
                return Decision(True, 0)
            deficit = TOKEN - self._credit
            retry = (deficit + self._rate - 1) // self._rate
            return Decision(False, retry)


if __name__ == "__main__":
    now = [0]
    bucket = TokenBucket(3, 2, lambda: now[0])
    assert [bucket.allow().allowed for _ in range(4)] == [True, True, True, False]
    assert bucket.allow().retry_ns == 500_000_000
    now[0] = 499_999_999
    assert bucket.allow() == Decision(False, 1)
    now[0] += 1
    assert bucket.allow() == Decision(True, 0)
    now[0] += 100 * TOKEN
    assert sum(bucket.allow().allowed for _ in range(4)) == 3
    from concurrent.futures import ThreadPoolExecutor
    shared = TokenBucket(3, 2, lambda: 0)
    with ThreadPoolExecutor(max_workers=8) as pool:
        admitted = list(pool.map(lambda _: shared.allow().allowed, range(40)))
    assert sum(admitted) == 3
    now[0] = -1
    try:
        bucket.allow()
    except ValueError:
        pass
    else:
        raise AssertionError("backward clock accepted")
    print("burst/refill/rounding/cap/backward-clock and 40-way admission checks passed")

from collections import deque
from threading import Lock

class SlidingWindow:
    def __init__(self, limit, window_ms):
        if type(limit) is not int or type(window_ms) is not int:
            raise ValueError('integer configuration required')
        if limit <= 0 or window_ms <= 0:
            raise ValueError('positive configuration required')
        self.limit, self.window = limit, window_ms
        self.events = deque()
        self.last_ms = 0
        self.lock = Lock()

    def allow(self, now_ms):
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError('nonnegative integer time required')
        with self.lock:
            if now_ms < self.last_ms:
                raise ValueError('time moved backward')
            self.last_ms = now_ms
            cutoff = now_ms - self.window
            while self.events and self.events[0] <= cutoff:
                self.events.popleft()
            if len(self.events) >= self.limit:
                return False
            self.events.append(now_ms)
            return True

limiter = SlidingWindow(3, 1000)
assert [limiter.allow(999) for _ in range(3)] == [True] * 3
assert not limiter.allow(1000)
assert not limiter.allow(1998)
assert limiter.allow(1999)
assert list(limiter.events) == [1999]
# Deterministic varied arrivals: every admitted suffix meets the contract.
limiter = SlidingWindow(4, 10)
admitted = []
for time in [0, 0, 1, 2, 2, 9, 10, 10, 11, 15, 19, 20, 21]:
    if limiter.allow(time):
        admitted.append(time)
    assert sum(time - 10 < t <= time for t in admitted) <= 4
print('boundary burst rejection, exact expiry, rolling invariant passed')

from collections import deque
from threading import Lock

class Shaper:
    def __init__(self, interval_ms, capacity):
        if type(interval_ms) is not int or type(capacity) is not int:
            raise ValueError('integer configuration required')
        if interval_ms <= 0 or capacity <= 0:
            raise ValueError('positive configuration required')
        self.interval = interval_ms
        self.capacity = capacity
        self.pending = deque()
        self.last_slot = None
        self.last_now = 0
        self.lock = Lock()

    def reserve(self, now_ms):
        if type(now_ms) is not int or now_ms < 0:
            raise ValueError('nonnegative integer time required')
        with self.lock:
            if now_ms < self.last_now:
                raise ValueError('time moved backward')
            self.last_now = now_ms
            while self.pending and self.pending[0] <= now_ms:
                self.pending.popleft()
            slot = now_ms if self.last_slot is None else max(
                now_ms, self.last_slot + self.interval)
            if slot > now_ms and len(self.pending) >= self.capacity:
                return None
            if slot > now_ms:
                self.pending.append(slot)
            self.last_slot = slot
            return slot

shaper = Shaper(interval_ms=500, capacity=2)
assert [shaper.reserve(0) for _ in range(4)] == [0, 500, 1000, None]
assert shaper.reserve(250) is None
assert shaper.reserve(500) == 1500
assert shaper.reserve(5000) == 5000
assert shaper.reserve(5000) == 5500
print('paced reservations, bounded waiting, drain, and idle restart passed')

from threading import Lock

class TokenBucket:
    def __init__(self, capacity, rate, start_ms=0):
        if any(type(x) is not int for x in (capacity, rate, start_ms)):
            raise ValueError('integer inputs required')
        if capacity <= 0 or rate <= 0 or start_ms < 0:
            raise ValueError('invalid configuration')
        self.capacity, self.rate = capacity, rate
        self.credit = capacity * 1000  # thousandths of a token
        self.last_ms = start_ms
        self.lock = Lock()

    def allow(self, now_ms, cost=1):
        if type(now_ms) is not int or type(cost) is not int:
            raise ValueError('integer inputs required')
        if not 1 <= cost <= self.capacity:
            raise ValueError('cost outside bucket capacity')
        with self.lock:
            if now_ms < self.last_ms:
                raise ValueError('time moved backward')
            elapsed = now_ms - self.last_ms
            self.credit = min(self.capacity * 1000,
                              self.credit + elapsed * self.rate)
            self.last_ms = now_ms
            required = cost * 1000
            if self.credit < required:
                return False
            self.credit -= required
            return True

bucket = TokenBucket(3, 2)
assert [bucket.allow(0) for _ in range(4)] == [True, True, True, False]
assert not bucket.allow(250) and bucket.credit == 500
assert bucket.allow(500) and bucket.credit == 0
assert bucket.allow(100_000, cost=3) and bucket.credit == 0
try:
    bucket.allow(99_999)
except ValueError:
    pass
else:
    raise AssertionError('backward time accepted')
print('burst, partial refill, cap, weighted cost, backward time passed')

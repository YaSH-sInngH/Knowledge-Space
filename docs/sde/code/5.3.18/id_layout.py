from threading import Lock
from uuid import uuid4

class ToyIDs:
    # Teaching layout: 8 time bits, 2 worker bits, 2 sequence bits.
    def __init__(self, worker):
        if type(worker) is not int or not 0 <= worker < 4:
            raise ValueError('worker outside two-bit range')
        self.worker, self.last_ms, self.sequence = worker, -1, 0
        self.lock = Lock()

    def next(self, now_ms):
        if type(now_ms) is not int or not 0 <= now_ms < 256:
            raise ValueError('time outside eight-bit epoch')
        with self.lock:
            if now_ms < self.last_ms:
                raise RuntimeError('clock rollback')
            sequence = self.sequence + 1 if now_ms == self.last_ms else 0
            if sequence >= 4:
                raise RuntimeError('sequence exhausted: wait for later time')
            self.last_ms, self.sequence = now_ms, sequence
            return (now_ms << 4) | (self.worker << 2) | sequence

def unpack(value):
    return value >> 4, (value >> 2) & 3, value & 3

worker = ToyIDs(2)
ids = [worker.next(10) for _ in range(4)]
assert ids == [168, 169, 170, 171]
assert unpack(ids[0]) == (10, 2, 0)
try:
    worker.next(10)
except RuntimeError:
    pass
else:
    raise AssertionError('sequence wrapped')
assert worker.next(11) == 184
try:
    worker.next(9)
except RuntimeError:
    pass
else:
    raise AssertionError('clock rollback accepted')
# A restart without retained state can repeat an already issued value.
assert ToyIDs(2).next(10) == ids[0]
random_id = uuid4()
assert random_id.version == 4
print('layout, sequence exhaustion, rollback, restart collision, UUIDv4 passed')

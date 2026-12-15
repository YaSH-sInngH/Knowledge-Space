"""Force a lost update, then preserve the complete invariant with a lock."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock


def lost_update():
    box, both_read = {"value": 0}, Barrier(2)
    def increment():
        old = box["value"]
        both_read.wait(timeout=5)
        box["value"] = old + 1
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: increment(), range(2)))
    return box["value"]


class Budget:
    def __init__(self, capacity):
        if type(capacity) is not int or capacity < 0:
            raise ValueError("capacity must be a nonnegative integer")
        self._remaining = capacity
        self._lock = Lock()

    def take(self):
        with self._lock:
            if self._remaining == 0:
                return False
            self._remaining -= 1
            return True

    @property
    def remaining(self):
        with self._lock:
            return self._remaining


if __name__ == "__main__":
    assert lost_update() == 1
    budget = Budget(7)
    with ThreadPoolExecutor(max_workers=8) as pool:
        accepted = list(pool.map(lambda _: budget.take(), range(100)))
    assert sum(accepted) == 7 and budget.remaining == 0
    assert Budget(0).take() is False
    print("forced lost update = 1; protected budget accepted exactly 7/100")

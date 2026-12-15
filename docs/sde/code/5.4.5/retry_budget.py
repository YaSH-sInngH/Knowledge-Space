"""Deterministic policy fixture; logical milliseconds, no real HTTP requests."""
from dataclasses import dataclass
import random


@dataclass(frozen=True)
class Reply:
    status: int
    retry_after_ms: int = 0


class RetryStopped(RuntimeError):
    pass


class Clock:
    def __init__(self):
        self.now = 0
        self.sleeps = []

    def sleep(self, delay):
        self.sleeps.append(delay)
        self.now += delay


def call_with_retry(operation, key, clock, deadline_ms, *, attempts=4,
                    base_ms=100, cap_ms=1000, jitter=None):
    if attempts <= 0 or base_ms <= 0 or cap_ms <= 0:
        raise ValueError('positive policy values required')
    jitter = jitter or random.Random().randrange
    for index in range(attempts):
        remaining = deadline_ms - clock.now
        if remaining <= 0:
            raise RetryStopped('deadline exhausted')
        reply = operation(key, remaining)
        if clock.now >= deadline_ms:
            raise RetryStopped('response missed deadline; reconcile outcome')
        if 200 <= reply.status < 300:
            return reply
        if reply.status not in {429, 503}:
            raise RetryStopped('non-retryable response')
        if index + 1 == attempts:
            raise RetryStopped('attempt budget exhausted')
        ceiling = min(cap_ms, base_ms * 2**index)
        delay = max(jitter(ceiling + 1), reply.retry_after_ms)
        if delay >= deadline_ms - clock.now:
            raise RetryStopped('next attempt cannot fit after required wait')
        clock.sleep(delay)
    raise AssertionError('unreachable')


def scenario(deadline):
    clock = Clock()
    replies = iter([Reply(503), Reply(429, 300), Reply(200)])
    keys = []
    def operation(key, remaining):
        keys.append(key)
        assert remaining >= 100
        clock.now += 100
        return next(replies)
    return clock, keys, operation


def main():
    clock, keys, operation = scenario(1200)
    reply = call_with_retry(operation, 'Acme:question7', clock, 1200,
                            jitter=lambda stop: (stop - 1)//2)
    assert reply.status == 200 and keys == ['Acme:question7'] * 3
    assert clock.sleeps == [50, 300] and clock.now == 650
    clock, keys, operation = scenario(400)
    try:
        call_with_retry(operation, 'Acme:question7', clock, 400,
                        jitter=lambda stop: (stop - 1)//2)
    except RetryStopped:
        pass
    else:
        raise AssertionError('insufficient budget accepted')
    assert len(keys) == 2 and clock.sleeps == [50]
    calls = []
    try:
        call_with_retry(lambda key, remaining: calls.append(key) or Reply(401),
                        'same-key', Clock(), 1000)
    except RetryStopped:
        pass
    assert calls == ['same-key']
    rng = random.Random(7)
    samples = [rng.randrange(101) for _ in range(20)]
    assert len(set(samples)) > 1 and all(0 <= value <= 100 for value in samples)
    print('stable identity, full-jitter bounds, server wait, deadline, and no auth retry passed')


if __name__ == '__main__':
    main()

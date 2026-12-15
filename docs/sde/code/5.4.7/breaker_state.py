"""Serialized policy model; no network client, thread safety, or durable state."""
from dataclasses import dataclass


class CircuitOpen(RuntimeError):
    pass


@dataclass(frozen=True)
class Permit:
    generation: int
    probe: bool


class Breaker:
    def __init__(self, threshold=2, cooldown_ms=100):
        if threshold <= 0 or cooldown_ms <= 0:
            raise ValueError('positive policy required')
        self.threshold, self.cooldown = threshold, cooldown_ms
        self.state, self.failures, self.generation = 'closed', 0, 0
        self.opened_at, self.last_now = None, 0

    def observe_time(self, now_ms):
        if now_ms < self.last_now:
            raise ValueError('time moved backward')
        self.last_now = now_ms

    def before(self, now_ms):
        self.observe_time(now_ms)
        if self.state == 'open':
            if now_ms - self.opened_at < self.cooldown:
                raise CircuitOpen('cooldown')
            self.state = 'half_open'
            return Permit(self.generation, True)
        if self.state == 'half_open':
            raise CircuitOpen('probe already active')
        return Permit(self.generation, False)

    def complete(self, permit, ok, now_ms):
        self.observe_time(now_ms)
        if permit.generation != self.generation:
            return False  # late completion cannot reset a later generation
        if permit.probe:
            if self.state != 'half_open':
                return False
            if ok:
                self.state, self.failures = 'closed', 0
                self.generation += 1
            else:
                self.trip(now_ms)
        elif self.state == 'closed':
            self.failures = 0 if ok else self.failures + 1
            if self.failures >= self.threshold:
                self.trip(now_ms)
        else:
            return False
        return True

    def trip(self, now_ms):
        self.state, self.opened_at = 'open', now_ms
        self.generation += 1


def expect_blocked(breaker, now):
    try:
        breaker.before(now)
    except CircuitOpen:
        return
    raise AssertionError('call was admitted')


def main():
    breaker = Breaker()
    breaker.complete(breaker.before(0), False, 0)
    second, late = breaker.before(1), breaker.before(1)
    breaker.complete(second, False, 1)
    assert breaker.state == 'open'
    assert not breaker.complete(late, True, 2)
    expect_blocked(breaker, 50)
    probe = breaker.before(101)
    assert probe.probe and breaker.state == 'half_open'
    expect_blocked(breaker, 101)
    breaker.complete(probe, False, 101)
    assert breaker.state == 'open'
    probe = breaker.before(201)
    breaker.complete(probe, True, 201)
    assert breaker.state == 'closed' and breaker.failures == 0
    print('trip, cooldown, one probe, failed recovery, success, late completion passed')


if __name__ == '__main__':
    main()

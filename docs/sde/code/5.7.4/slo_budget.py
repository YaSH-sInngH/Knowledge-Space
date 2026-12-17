"""Exact event-ratio budget arithmetic over synthetic complete counts."""
from dataclasses import dataclass
from fractions import Fraction as F


@dataclass(frozen=True)
class Counts:
    total: int
    good: int

    def __post_init__(self):
        if (type(self.total) is not int or type(self.good) is not int
                or not 0 <= self.good <= self.total):
            raise ValueError("counts require 0 <= good <= total")

    @property
    def bad(self):
        return self.total - self.good


def check_target(target):
    if not isinstance(target, F) or not 0 < target < 1:
        raise ValueError("target must be a Fraction strictly between zero and one")


def report(counts, target):
    check_target(target)
    if counts.total == 0:
        return None
    allowance = counts.total * (1 - target)
    return {"sli": F(counts.good, counts.total),
            "allowed_bad": allowance,
            "remaining": allowance - counts.bad,
            "burn": F(counts.bad, counts.total) / (1 - target)}


def combine(groups):
    groups = tuple(groups)
    return Counts(sum(group.total for group in groups),
                  sum(group.good for group in groups))


def fast_page(long_counts, short_counts, target, threshold=F(72, 5)):
    # Callers provide one-hour and five-minute counts with the same end time.
    long, short = report(long_counts, target), report(short_counts, target)
    if long is None or short is None:
        return None
    return long["burn"] > threshold and short["burn"] > threshold


if __name__ == "__main__":
    target = F(999, 1000)
    window = report(Counts(100_000, 99_880), target)
    assert window["allowed_bad"] == 100
    assert window["remaining"] == -20 and window["burn"] == F(6, 5)
    assert window["sli"] == F(2497, 2500)
    fast = report(Counts(100_000, 95_000), F(95, 100))
    assert fast["sli"] == F(95, 100) and fast["remaining"] == 0
    acme, beta = Counts(99_900, 99_890), Counts(100, 90)
    aggregate = report(combine((acme, beta)), target)
    assert combine(iter((acme, beta))) == combine((acme, beta))
    assert aggregate["sli"] == F(4999, 5000) and aggregate["sli"] >= target
    assert report(beta, target)["sli"] == F(9, 10)
    hour, recent = Counts(10_000, 9850), Counts(1000, 980)
    assert fast_page(hour, recent, target) is True
    assert fast_page(hour, Counts(1000, 1000), target) is False
    assert fast_page(hour, Counts(0, 0), target) is None
    assert report(Counts(0, 0), target) is None
    assert fast_page(Counts(10_000, 9856), recent, target) is False
    for total, good in ((1, 2), (-1, 0), (1, True)):
        try:
            Counts(total, good)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid counts accepted")
    print("100000 events: 120 bad; allowance 100; remaining -20; burn 1.2x")
    print("weighted cohorts, paired windows, exact threshold, and unknown-data checks passed")

"""Exact arithmetic over hypothetical workloads; no live load generation."""
from dataclasses import dataclass
from fractions import Fraction as F

MB = 1_000_000


@dataclass(frozen=True)
class Load:
    operations: int
    seconds: int
    peak_factor: F
    peak_seconds: int

    def __post_init__(self):
        if (type(self.operations) is not int or self.operations <= 0
                or type(self.seconds) is not int or self.seconds <= 0
                or not isinstance(self.peak_factor, F) or self.peak_factor < 1
                or type(self.peak_seconds) is not int
                or not 0 < self.peak_seconds <= self.seconds):
            raise ValueError("invalid timed load")
        if self.peak_factor * self.peak_seconds > self.seconds:
            raise ValueError("declared sustained peak exceeds interval volume")

    @property
    def mean_rate(self):
        return F(self.operations, self.seconds)

    @property
    def peak_rate(self):
        return self.mean_rate * self.peak_factor


def mean_payload(classes):
    classes = tuple(classes)
    if (not classes or any(not isinstance(share, F) or share <= 0
                          or type(size) is not int or size <= 0 for share, size in classes)
            or sum((share for share, size in classes), F(0)) != 1):
        raise ValueError("positive payloads and shares summing to one required")
    return sum((share * size for share, size in classes), F(0))


def percentile(values, numerator, denominator=100):
    values = sorted(values)
    if (not values or type(numerator) is not int or type(denominator) is not int
            or not 0 < numerator <= denominator):
        raise ValueError("nonempty sample and valid percentile required")
    rank = (numerator * len(values) + denominator - 1) // denominator
    return values[rank - 1]


def question_reads(questions, metadata_hit_fraction):
    if (not isinstance(metadata_hit_fraction, F) or not 0 <= metadata_hit_fraction <= 1):
        raise ValueError("hit fraction must be between zero and one")
    return questions * (1 + 3 * (1 - metadata_hit_fraction))


if __name__ == "__main__":
    questions = Load(80_000, 86_400, F(10), 300)
    assert questions.mean_rate == F(25, 27)
    assert questions.peak_rate == F(250, 27)
    required_slots = questions.peak_rate * 4
    assert required_slots == F(1000, 27) and required_slots > 32
    classes = ((F(90, 100), MB), (F(9, 100), 10 * MB), (F(1, 100), 20 * MB))
    assert mean_payload(classes) == 2 * MB
    sample = [MB] * 90 + [10 * MB] * 9 + [20 * MB]
    assert percentile(sample, 95) == 10 * MB
    assert percentile(sample, 99) == 10 * MB and max(sample) == 20 * MB
    daily_bytes = 500 * mean_payload(classes)
    assert daily_bytes == 1_000_000_000
    import_bytes = 400 * mean_payload(classes)
    assert import_bytes == 800_000_000
    assert F(import_bytes, 60) * 8 == F(320_000_000, 3)
    assert F(400, 60) / F(500, 86_400) == 1152
    assert question_reads(80_000, F(4, 5)) == 128_000
    assert question_reads(80_000, F(0)) == 320_000
    assert 80_000 * 2 + 500 * 5 == 162_500
    skewed_daily_bytes = 400 * 20 * MB + 100 * MB
    assert F(skewed_daily_bytes, 500) == F(81, 5) * MB
    assert F(400 * 20 * MB, 60) == F(400_000_000, 3)
    try:
        Load(0, 60, F(1), 10)
    except ValueError:
        pass
    else:
        raise AssertionError("peak ratio for an empty workload accepted")
    try:
        Load(100, 60, F(10), 10)
    except ValueError:
        pass
    else:
        raise AssertionError("impossible sustained peak accepted")
    try:
        mean_payload(((F(1, 2), MB),))
    except ValueError:
        pass
    else:
        raise AssertionError("incomplete distribution accepted")
    print("questions: 0.926/s mean, 9.259/s sustained peak, 37.037 required mean model slots")
    print("uploads: 2MB mean, 10MB p99, 20MB maximum; import 800MB/minute")
    print("warm/cold question reads: 128000/320000; total modeled write transactions: 162500/day")

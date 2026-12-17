"""Reproducible one-million-question scenarios; arithmetic, not a load test."""
from dataclasses import dataclass, replace
from fractions import Fraction as F


@dataclass(frozen=True)
class Scenario:
    name: str
    questions: int
    interval_seconds: int
    peak_factor: F
    peak_seconds: int
    answer_hit_fraction: F = F(0)
    attempts_per_miss: F = F(1)
    mean_slot_seconds: F = F(4)
    provider_slots: int = 32

    def __post_init__(self):
        if (not isinstance(self.name, str) or not self.name
                or type(self.questions) is not int or self.questions <= 0
                or type(self.interval_seconds) is not int or self.interval_seconds <= 0
                or type(self.peak_seconds) is not int
                or not 0 < self.peak_seconds <= self.interval_seconds
                or type(self.provider_slots) is not int or self.provider_slots <= 0):
            raise ValueError("invalid identity, count, time, or capacity")
        if (not all(isinstance(value, F) for value in (
                self.peak_factor, self.answer_hit_fraction,
                self.attempts_per_miss, self.mean_slot_seconds))
                or self.peak_factor < 1 or not 0 <= self.answer_hit_fraction <= 1
                or self.attempts_per_miss < 1 or self.mean_slot_seconds <= 0):
            raise ValueError("invalid exact workload assumption")
        if self.peak_factor * self.peak_seconds > self.interval_seconds:
            raise ValueError("sustained peak volume exceeds interval count")


def forecast(scenario):
    mean = F(scenario.questions, scenario.interval_seconds)
    peak = mean * scenario.peak_factor
    model_attempts = peak * (1 - scenario.answer_hit_fraction) * scenario.attempts_per_miss
    required = model_attempts * scenario.mean_slot_seconds
    uncached_required = peak * scenario.attempts_per_miss * scenario.mean_slot_seconds
    necessary_hit = max(F(0), 1 - F(scenario.provider_slots) / uncached_required)
    return {"mean_qps": mean, "peak_qps": peak,
            "peak_model_attempts": model_attempts,
            "required_mean_slots": required,
            "mean_capacity_insufficient": required > scenario.provider_slots,
            "hit_boundary_for_mean_capacity": necessary_hit}


def fixed_user_rate(users, mean_iteration_seconds):
    if (type(users) is not int or users <= 0
            or not isinstance(mean_iteration_seconds, F) or mean_iteration_seconds <= 0):
        raise ValueError("positive users and exact mean iteration time required")
    return F(users) / mean_iteration_seconds


if __name__ == "__main__":
    day = Scenario("one million per day", 1_000_000, 86_400, F(10), 300)
    minute = Scenario("one million per minute", 1_000_000, 60, F(2), 5)
    month = Scenario("one million per 30 days", 1_000_000, 30 * 86_400, F(20), 3600)
    cached_day = replace(day, name="day with 80% safe reuse and retries",
                         answer_hit_fraction=F(4, 5), attempts_per_miss=F(21, 20))
    mean_body_bytes = F(90, 100) * 1000 + F(9, 100) * 10_000 + F(1, 100) * 64_000
    assert mean_body_bytes == 2440
    assert forecast(day)["peak_qps"] * mean_body_bytes == F(7_625_000, 27)
    assert forecast(day)["required_mean_slots"] == F(12_500, 27)
    assert forecast(minute)["required_mean_slots"] == F(400_000, 3)
    assert forecast(month)["required_mean_slots"] == F(2500, 81)
    assert forecast(cached_day)["required_mean_slots"] == F(875, 9)
    assert forecast(day)["hit_boundary_for_mean_capacity"] == F(2909, 3125)
    assert forecast(cached_day)["hit_boundary_for_mean_capacity"] == F(4087, 4375)
    assert forecast(day)["mean_capacity_insufficient"]
    assert not forecast(month)["mean_capacity_insufficient"]
    assert forecast(cached_day)["mean_capacity_insufficient"]
    assert fixed_user_rate(40, F(4)) == 10
    assert fixed_user_rate(40, F(8)) == 5
    for changes in ({"interval_seconds": 0}, {"peak_seconds": 10, "peak_factor": F(10),
                                            "interval_seconds": 60},
                    {"answer_hit_fraction": F(11, 10)}):
        try:
            replace(day, **changes)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid scenario accepted")
    for scenario in (day, minute, month, cached_day):
        result = forecast(scenario)
        print(f"{scenario.name}: peak {float(result['peak_qps']):.3f}/s; "
              f"required mean slots {float(result['required_mean_slots']):.3f}")
    print("closed population of 40: 10/s at 4s, only 5/s at 8s; no live traffic generated")

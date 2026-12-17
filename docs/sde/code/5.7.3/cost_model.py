"""Fictional USD forecast and sequential local reservation accounting."""
from dataclasses import dataclass
from decimal import Decimal as D


def money(value):
    if not isinstance(value, D) or not value.is_finite() or value < 0:
        raise ValueError("finite nonnegative Decimal required")
    return value


@dataclass(frozen=True)
class Estimate:
    attempts: D
    model_usd: D
    total_usd: D
    per_good_usd: D | None


def forecast(requests, good, hit_fraction, attempt_multiplier,
             input_tokens=1500, output_tokens=300,
             input_per_million=D("0.20"), output_per_million=D("0.80"),
             other_daily=D("39")):
    if (type(requests) is not int or type(good) is not int
            or requests < 0 or not 0 <= good <= requests
            or any(type(n) is not int or n < 0 for n in (input_tokens, output_tokens))):
        raise ValueError("invalid workload")
    for value in (hit_fraction, attempt_multiplier, input_per_million,
                  output_per_million, other_daily):
        money(value)
    if hit_fraction > 1 or attempt_multiplier < 1:
        raise ValueError("invalid reuse or retry assumption")
    attempts = D(requests) * (1 - hit_fraction) * attempt_multiplier
    per_attempt = (input_tokens * input_per_million
                   + output_tokens * output_per_million) / D(1_000_000)
    model = attempts * per_attempt
    total = model + other_daily
    return Estimate(attempts, model, total, total / good if good else None)


class Budget:
    def __init__(self, limit):
        self.limit = money(limit)
        self.spent = D(0)
        self.pending, self.receipts = {}, {}

    def reserve(self, identity, upper):
        money(upper)
        if not isinstance(identity, str) or not identity:
            raise ValueError("attempt identity required")
        if identity in self.receipts:
            if self.receipts[identity][0] != upper:
                raise ValueError("reservation identity conflict")
            return True
        if identity in self.pending:
            if self.pending[identity] != upper:
                raise ValueError("reservation identity conflict")
            return True
        if self.spent + sum(self.pending.values(), D(0)) + upper > self.limit:
            return False
        self.pending[identity] = upper
        return True

    def reconcile(self, identity, actual):
        money(actual)
        if identity in self.receipts:
            if self.receipts[identity][1] != actual:
                raise ValueError("receipt conflict")
            return self.receipts[identity]
        upper = self.pending[identity]
        if actual > upper:
            raise ValueError("bound exceeded; retain reservation for investigation")
        self.spent += actual
        del self.pending[identity]
        self.receipts[identity] = (upper, actual)
        return self.receipts[identity]


if __name__ == "__main__":
    plan = forecast(80_000, 78_400, D("0.25"), D("1.10"))
    assert plan.attempts == D("66000")
    assert plan.model_usd == D("35.64") and plan.total_usd == D("74.64")
    no_reuse = forecast(80_000, 78_400, D(0), D("1.10"))
    assert no_reuse.model_usd == D("47.52")
    assert forecast(0, 0, D(0), D(1)).per_good_usd is None
    assert D("50") / 50_000 > plan.per_good_usd
    budget = Budget(D("0.005"))
    assert budget.reserve("a", D("0.002"))
    assert budget.reserve("a", D("0.002"))
    assert budget.reserve("b", D("0.002"))
    assert not budget.reserve("c", D("0.002"))
    receipt = budget.reconcile("a", D("0.001"))
    assert budget.reconcile("a", D("0.001")) == receipt
    assert budget.reserve("c", D("0.002"))
    before = (budget.spent, dict(budget.pending))
    try:
        budget.reconcile("b", D("0.003"))
    except ValueError:
        pass
    else:
        raise AssertionError("false bound accepted")
    assert (budget.spent, budget.pending) == before
    print("fictional plan: 66000 attempts; model $35.64; total $74.64")
    print("reuse sensitivity, zero-good case, reservation/replay/bound checks passed")

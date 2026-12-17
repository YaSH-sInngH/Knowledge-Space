<a id="topic-5-7-3"></a>
# 5.7.3 Cost

Guide's team halves the advertised price per model token and expects its bill to halve. The next invoice barely moves: most spending is elsewhere, and retries still generate billable work. A cheaper model also answers fewer questions acceptably. We need to explain which work creates cost, what useful outcome it buys, and where the design can actually control it.

## 5.7.3.1 Attach the budget to an outcome and a time interval

Return to the workload from [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1): 80,000 questions per day. This lesson uses a new hypothetical daily worksheet with 25% safe complete-answer reuse, 1.10 provider attempts per uncached question on average, 1,500 input tokens and 300 output tokens per attempt. A **token** is a model's text-processing unit; these counts are assumptions pending measurement with the selected tokenizer and prompts.

Every monetary figure in this lesson is fictional US dollars, abbreviated USD. The assumed input price is $0.20 per million tokens and output price $0.80 per million. They are arithmetic inputs, not current provider prices or quotations. The purpose is to make the cost mechanism reconstructable without embedding a rapidly changing price sheet.

A **unit cost** divides a defined cost total by a defined amount of work or useful output. Cost per provider attempt diagnoses model spending. Cost per eligible question includes failures. Cost per good completed question connects spending with the result users need. **Unit economics** examines such relationships between technology expenditure and value; it does not imply that a low unit cost alone makes a product worthwhile.

## 5.7.3.2 Derive the call count before multiplying a price

An answer-cache hit avoids generation entirely only when reuse is semantically valid and currently authorized. Provider prompt-prefix caching can instead reduce some input processing while still generating output. These are different mechanisms; [5.5.16](QA-5.5.16-high-volume-chatbot.md#topic-5-5-16) explains their safety and capacity boundaries.

Our worksheet uses complete-answer reuse. Its partial calculation is:

```python
attempts = D(requests) * (1 - hit_fraction) * attempt_multiplier
```

`D` is a short import name for `Decimal`, Python's decimal arithmetic type. Construct rates from strings so the intended decimal values are represented directly, without first introducing binary floating-point rounding. The request count is 80,000. After the 25% hits, 60,000 questions need generation. Multiplying by 1.10 gives 66,000 expected attempts, including 6,000 retry attempts.

The multiplier is a forecast average, so fractional expected attempt totals are permitted for other inputs; it is not a record of an actual partial provider call. It also assumes similar billable token usage across attempts. If failures consume different tokens, separate successful and failed attempt classes instead of applying one shared price mechanically.

Per attempt, input costs `1500 * 0.20 / 1,000,000 = $0.00030`; output costs `300 * 0.80 / 1,000,000 = $0.00024`. Together that is $0.00054, and 66,000 attempts cost $35.64. With no answer reuse, 88,000 attempts cost $47.52. Thus the modeled reuse saves $11.88 of model work per day before paying for the cache itself.

```text
eligible questions -> safe reuse? -> cache cost
                          |
                         miss -> provider attempts -> token cost
```

The diagram separates an operation's path from how a provider meters it. A failed client response does not necessarily undo accepted provider work. Record usage evidence and reconcile charges rather than inferring cost only from successful HTTP responses.

## 5.7.3.3 Add the costs the first calculation omitted

The fictional daily non-model allowance is $39: $24 application/database capacity, $4 retained storage, $6 ingestion/indexing work, $2 telemetry, and $3 network movement. Adding model cost gives $74.64. These are worksheet categories, not measured invoice line items, and they exclude taxes and organizational labor. A separate ownership comparison should include implementation, incident response, and maintenance effort rather than treating engineer time as free.

Storage must account for originals, extracted text, indexes, replicas, generated artifacts, backups, and retention. Network cost depends on placement and actual billed transfers, not just document size. Telemetry grows with event volume and label choices. A retry storm can increase model calls, database work, logs, and egress together. Keep the categories separate so a forecast can be reconciled with real evidence later.

**Marginal cost** is the added cost of more work near the current operating point. **Average cost** includes the shared baseline divided across all work. Doubling questions does not necessarily double the fixed $24 capacity line immediately, but reaching a memory or quota boundary may require a discrete capacity increase. A linear forecast is a local approximation, not a universal scaling law.

## 5.7.3.4 Compare plans using the same useful-work denominator

Assume 78,400 of the day's 80,000 questions meet the agreed acceptance and timeliness criteria. Cost per good question is `$74.64 / 78,400`, approximately $0.000952. This is an illustrative outcome count, not a measured quality score or a claim that the service satisfies an SLO.

A supposedly cheaper plan costing $50 but delivering only 50,000 good results costs $0.001 per good result, worse on this measure. Its lower total also leaves more users without the needed outcome. Compare plans on the same workload, evaluation set, and failure policy; a change that skips hard questions cannot be credited as equivalent service at a lower cost.

Quality is not fully reducible to one Boolean. Define what counts as an accepted answer, include abstention where appropriate, and examine important cohorts. The worksheet only consumes an externally supplied good count. It neither grades answers nor validates source support.

Shared spending also needs an allocation rule. Directly attribute model usage by trusted tenant and operation identities; allocate genuinely shared baseline by an explicit driver such as reserved capacity or agreed usage weights. **Showback** reports attributed spending to owners; **chargeback** actually bills or transfers responsibility under an agreement. Neither an allocation weight nor a customer price is evidence of the provider's actual invoice cost.

## 5.7.3.5 Control spending before uncertain work starts

A billing alert often arrives after work has already been consumed. For expensive jobs, reserve a conservative upper charge before admission, reconcile trusted actual usage afterward, and release only the unused reservation. The local accounting relationship is spent plus outstanding reservations at or below the allowance.

The partial admission check is:

```python
if self.spent + sum(self.pending.values(), D(0)) + upper > self.limit:
    return False
self.pending[identity] = upper
```

With an allowance of $0.005 and reservations of $0.002 each, attempts A and B fit; C would bring committed exposure to $0.006 and is refused. After A settles at $0.001, spent plus B's reservation is $0.003; C can now fit exactly. Replaying A's reservation or receipt does not consume it again. `reserve` returning true for a retained identity means its original reservation was accepted; it does not authorize dispatching the same external work again. The workflow must recover the retained execution state before deciding whether to send anything. A new provider attempt needs a new identity and its own reservation.

The fixture is sequential and in memory. A real shared allowance requires transactional admission across replicas, authenticated tenant scope, bounded request/response usage, and a reconciliation path for uncertain provider acceptance. Do not release a reservation merely because the HTTP caller timed out: provider work may still be billable. If actual cost exceeds the assumed bound, rejecting that local reconciliation cannot undo the spend. The script retains the reservation and raises; operations must record and resolve the discrepancy without pretending the cap held externally.

## 5.7.3.6 Run the worksheet and its boundary cases

Python 3.13 standard library is sufficient. Decimal arithmetic uses the runtime's default precision of 28 significant digits; the finite worksheet totals fit exactly here, while division for cost per good outcome is rounded at that precision. No invoice, pricing API, or model is contacted.

Runnable file: [cost_model.py](code/5.7.3/cost_model.py). From `docs/sde`, run `python code/5.7.3/cost_model.py`. The complete saved file follows.

```python file=cost_model.py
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
```

## 5.7.3.7 Try doubling only the workload

Exercise: double requests and good outcomes, retain the same reuse and retry assumptions, and initially hold the $39 allowance fixed. Predict model cost, total cost, and the direction of average unit cost. Then identify what must be verified before trusting that forecast.

Solution: model cost doubles to $71.28 and total becomes $110.28. Cost per good result falls because the same shared allowance is spread across more results. Verify that application capacity, storage growth, indexing, network transfers, model quotas, and quality remain compatible; a required capacity step or a lower hit rate changes that answer.

For a control exercise, reconcile B after its caller times out but before provider usage is known. The correct next state is an unresolved reservation with an owner and deadline for investigation, not a zero-cost receipt. The local checks establish arithmetic and retained identity behavior; they do not prove invoice accuracy, enforce a provider spending cap, or test concurrent budget admission.

A cost estimate becomes useful when each term corresponds to work the design actually performs and each denominator corresponds to value the user receives. Spending controls must then act before that work becomes an external obligation.

## Sources

- [FinOps Foundation: Unit Economics](https://www.finops.org/framework/capabilities/unit-economics/) — Relating technology costs to defined work and business outcomes; live framework guidance checked on the verification date.
- [FinOps Foundation: Allocation](https://www.finops.org/framework/capabilities/allocation/) — Direct and shared cost attribution, ownership, and explicit allocation strategy.
- [Python 3.13 Decimal](https://docs.python.org/3.13/library/decimal.html) — String construction, decimal representation, and context-controlled arithmetic precision.

Verified on: 2026-12-17

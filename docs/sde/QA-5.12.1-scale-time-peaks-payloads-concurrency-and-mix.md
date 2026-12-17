<a id="topic-5-12-1"></a>
# 5.12.1 give scale a time unit, peak factor, payload distribution, concurrency, and read/write mix

Guide's reviewer sees “fewer than ten questions per second” and approves a small deployment. During onboarding, 400 manuals arrive in one minute, and a few large files occupy the workers while questions wait for model slots. The quoted number described one operation over one interval. The architecture was exposed to several different workloads at once.

[5.2.1](QA-5.2.1-dau-to-qps-storage-bandwidth-and-cache-size.md#topic-5-2-1) developed the capacity arithmetic. Here we turn that arithmetic into a precise scenario another engineer can reproduce, challenge, and use as a test input. Every workload and service-time value below is hypothetical unless explicitly described as a unit definition or an executed calculation.

## 5.12.1.1 Attach each count to an operation and an interval

A **workload** describes the operations offered to a system and the conditions under which they arrive. Scale includes rate, volume, work per operation, resource occupancy, and variation. “80,000 requests” needs an interval and a boundary before it can constrain anything.

Keep Guide's original scenario: 80,000 new question attempts and 500 accepted source revisions per planning day of 86,400 seconds. Question attempts are measured at the application boundary before admission, not only after a worker or provider accepts them. Revision counts describe accepted business operations; assume one complete successful upload attempt per acceptance for the initial bandwidth calculation. Retries, failed validation, and abandoned staging require additional traffic terms when introduced.

Dividing gives about 0.926 question attempts per second and 0.00579 accepted revisions per second on average. These are different streams. They cannot share an unspecified “peak QPS,” and adding them does not mean a revision and a question consume equal work. **QPS**, queries per second, names a rate only after “query” is defined: API calls, database statements, and provider calls are not interchangeable units.

The runnable `Load` record retains operation count, interval seconds, peak factor, and sustained peak duration. Keeping these values together prevents an estimate from retaining the impressive multiplier while losing the interval that made it meaningful.

## 5.12.1.2 Give a peak a width and a volume

A **peak factor** is the ratio of a specified busy-window rate to the interval's mean rate. Assume questions sustain ten times their daily mean for five minutes, or 300 seconds. The forecast is about 9.259 attempts per second during that window, containing about 2,778 expected attempts. Remaining daily volume occurs outside it.

A tenfold peak lasting all day would contradict the stated daily count. The partial validation is:

```python
if self.peak_factor * self.peak_seconds > self.seconds:
    raise ValueError("declared sustained peak exceeds interval volume")
```

For a nonzero workload, multiplying the sustained peak rate by its duration cannot exceed the entire interval's volume. This is a necessary feasibility check for this particular constant-plateau interpretation, not a rule for every metric called a peak. A maximum observed one-second sample, a percentile of rates, and an instantaneous burst are different descriptions and should not be forced into this record without changing its meaning.

Now specify uploads independently: 400 of the day's 500 accepted revisions arrive during a 60-second onboarding window. That is about 6.67 per second, or 1,152 times the daily revision mean. Applying the question stream's factor ten would miss the import by more than two orders of magnitude. Assume the question plateau and import can coincide when evaluating shared resources; if they are mutually exclusive, retain evidence for that restriction.

```text
questions: normal -> 5-minute busy plateau -> normal
uploads:              60-second import
                      shared-resource overlap matters
```

Even a precise window rate can hide sub-window bunching. Ten arrivals together and ten evenly spaced within a second impose different immediate contention. Retain the arrival timeline or finer-window distribution when it affects the queue or admission decision.

## 5.12.1.3 Replace the average file with a distribution

A **payload distribution** describes how sizes vary across operations. Preserve Guide's earlier two-decimal-megabyte mean and 20-megabyte maximum, but now make the assumed mixture explicit: 90% of originals are 1 MB, 9% are 10 MB, and 1% are 20 MB. MB means 1,000,000 bytes here. One byte is eight bits; binary MiB means 1,048,576 bytes and must not be substituted silently.

The weighted mean is `0.90*1 + 0.09*10 + 0.01*20 = 2 MB`. In a representative 100-item synthetic sample with exactly those proportions, the nearest-rank p95 and p99 are both 10 MB, while the maximum is 20 MB. A **percentile** identifies a threshold containing a specified fraction of observations; p99 is not the maximum and says nothing by itself about the size of observations beyond it.

The partial mean calculation is:

```python
return sum((share * size for share, size in classes), F(0))
```

`F` is the imported short name for `Fraction`, an exact rational number. Each `share` is a count fraction and each `size` is bytes per original. Their product contributes bytes per average original. Shares must sum to one; otherwise the worksheet silently loses or invents part of the population.

A 400-revision import with exactly 360 small, 36 medium, and four large objects contains 800 MB. That equals the mean-based forecast only because this exercise fixes the same proportions in the import window. If the importer preferentially selects the largest documents, the daily mean is no longer the import mean. Correlation between size, tenant, time, and retry behavior can dominate the capacity decision.

File bytes also need not be proportional to extraction time. A plain-text file, a compressed file, and a scanned image of equal byte length can require very different work. Guide's original release accepts plain-text exports; adding image recognition changes the operation classes and needs new processing measurements rather than another blanket size multiplier.

## 5.12.1.4 Keep transferred bytes separate from retained memory

The import's raw-original traffic is `800,000,000 / 60`, about 13.33 MB per second, or 106.67 megabits per second. This excludes protocol overhead, retransmission, replication, and internal copies. It is a required payload rate at the stated boundary, not a claim that a nominally labelled link can carry it without margin.

The daily originals total is one decimal gigabyte under the same mixture. Its mean ingress is tiny compared with the import minute. Likewise, a queue retaining only small object references has different memory needs from one retaining all 800 MB of bodies. Streaming and staging can reduce simultaneous in-memory payload, but introduce their own buffering and lifecycle decisions.

State the representation whenever estimating storage or bandwidth: original bytes, extracted text, index entries, model tokens, generated output, and backups each need their own count and expansion model. A token is a model's text-processing unit, not a fixed number of bytes across languages or tokenizers. Do not use the 20-MB upload limit as the average or infer token cost from it without measurement.

## 5.12.1.5 Name the population counted as concurrent

**Concurrency** is the number of operations present at the same time within a chosen boundary. Open sockets, active HTTP requests, queued questions, model calls, and database transactions are different populations. An idle connection does not necessarily occupy a model slot; an abandoned caller may still leave accepted provider work active.

For the hypothetical uncached question path, assume one provider attempt per question and four seconds of mean model-slot occupancy. To serve the offered plateau as a stable flow, the required mean active population is approximately `9.259 * 4 = 37.037`. This uses the same rate/time/population boundary as Little's Law. The 32-slot provider limit therefore cannot sustain the full offered flow under these inputs.

This is a failed mean-capacity check, not a prediction that the limiter actually permits 37 active calls. At most 32 run; other work queues, is refused, or times out. Nor can a latency percentile be multiplied by the mean arrival rate to obtain a corresponding concurrency percentile. Variation, overlapping stages, burstiness, and retry behavior need their own model or measured trace.

The partial calculation is:

```python
required_slots = questions.peak_rate * 4
```

The four is seconds per active provider attempt; the question rate equals attempt rate only under the explicitly stated one-attempt, no-response-reuse assumption. A metadata-cache hit does not remove model demand. A legitimate response cache, shorter generation, or verified quota increase changes that equation, while adding API processes alone does not.

## 5.12.1.6 Trace logical operations into database work

The customer-facing question-to-revision ratio is 160 to one. It is not the database's read/write ratio. Retain the operation ledger from 5.2.1: each new successful question needs one authoritative eligibility read, three display-metadata lookups, and two SQL write transactions for attempt/result retention. At 80% metadata hits, the question path requires `1 + 3*0.20 = 1.6` database reads on average, or 128,000 per day. Cold metadata produces four reads per question, or 320,000 per day.

The same 80,000 questions require 160,000 write transactions even when every metadata lookup hits. Under the earlier five-transaction normal revision path, 500 balanced accepted-and-processed revisions add 2,500, making 162,500 modeled SQL write transactions per day. These are logical transaction counts, not disk writes, row mutations, or storage input/output operations. Failed attempts, receipt replays, maintenance, and backlog imbalance need separate ledger rows.

At the question plateau, the modeled warm read demand is about 14.81 per second, cold read demand 37.04, and question write demand 18.52. Revision stages may follow either upload arrival or worker completion rate, so multiplying the entire daily revision ledger by its import factor can also be wrong. Use the stage-specific overlap calculation in 5.2.1 before sizing a shared database.

This ledger makes the architectural consequence visible: a service can be predominantly question-oriented to its users and still perform substantial database writes. A label such as “read heavy” must name the boundary, request classes, and observation window.

## 5.12.1.7 Run the dimension checks

Python 3.13 standard library is sufficient. The script validates a feasible sustained plateau, exact weighted payloads, the chosen nearest-rank sample percentiles, upload-volume/link conversion, the uncached model-slot demand, and warm/cold question read counts. It also verifies the changed import mix in the exercise, and rejects an empty workload with an undefined peak ratio, an impossible plateau, and an incomplete payload distribution. It performs arithmetic on synthetic inputs and does not generate traffic or measure infrastructure performance.

Runnable file: [workload_dimensions.py](code/5.12.1/workload_dimensions.py). From `docs/sde`, run `python code/5.12.1/workload_dimensions.py`. The complete saved file follows.

```python file=workload_dimensions.py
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
```

## 5.12.1.8 Try changing the busy population

Exercise: keep 500 revisions per day, but make all 400 import-window objects 20 MB while leaving the remaining 100 at 1 MB. Recompute the day's actual mean and import payload rate. Then explain whether the original two-MB mean still applies.

Solution: the day contains 8,100 MB, so its mean is 16.2 MB. The import contains 8,000 MB, or about 133.33 MB per second over 60 seconds, ten times the earlier import payload rate. The old daily mixture was changed, not merely scheduled differently. If instead the global mixture must stay fixed, the scenario cannot contain 400 maximum-size objects among only 500 daily originals.

For a second exercise, define an eight-second end-to-end request boundary containing four seconds of active model work and four of waiting/other work. Explain why model-slot occupancy uses four seconds while total requests present would use eight only under the matching stable-flow assumptions. A useful estimate always preserves the population that its time measurement describes.

A precise scenario tells another engineer what arrives, when it arrives, what work it creates, and which resource it occupies. Once those dimensions are explicit, the architecture can be challenged with a reproducible workload instead of defended with an impressive count.

## Sources

- [NIST: Prefixes for Binary Multiples](https://physics.nist.gov/cuu/Units/binary.html) — Decimal versus binary byte units and byte/bit relationships used in the payload worksheet.
- [A Proof for the Queuing Formula: L = λW](https://bpb-us-e1.wpmucdn.com/sites.mit.edu/dist/9/2055/files/2020/05/ContentServer.pdf) — John D. C. Little, 1961; mean population, arrival rate, and time within a consistently defined system under the theorem’s assumptions.
- [Google SRE: Handling Overload](https://sre.google/sre-book/handling-overload/) — Google SRE book, 2016; resource limits, offered versus accepted traffic, and retry-related load.
- [Python 3.13 Fractions](https://docs.python.org/3.13/library/fractions.html) — Exact rational representation used by the executable dimensional calculations.

Verified on: 2026-12-17

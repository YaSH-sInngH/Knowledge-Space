<a id="topic-5-2-2"></a>
# 5.2.2 Latency and size reference numbers; powers of two

Guide's team agrees that an upload contains “20 megabytes.” One worksheet divides by a link's megabits per second without converting bytes. Another treats a GiB memory allocation as one billion bytes. A third assumes that a cached Python object occupies exactly as much memory as its JSON text. All three can produce tidy arithmetic and an incorrect capacity decision.

This lesson calibrates the units and reference values used in [5.2.1](QA-5.2.1-dau-to-qps-storage-bandwidth-and-cache-size.md#topic-5-2-1). We will follow the same document payload and answer path, first making size comparisons exact, then examining what a latency number actually describes. Unit conversions are documented definitions. The application timings and resource budgets we choose for examples are hypothetical; the explicitly dated hardware table is historical source material, not a measurement of our service.

## 5.2.2.1 Let repeated doubling explain the binary prefixes

A bit has two possible values. Doubling a capacity once multiplies it by two; doing so ten times gives `2**10 = 1,024`, where Python's `**` operator means exponentiation. Twenty doublings give `2**20 = 1,048,576`. These values occur often in binary addressing and data capacities, so they are worth recognizing without pretending that they equal decimal units.

The International System of Units, abbreviated SI, uses powers of ten for prefixes such as kilo, mega, and giga. Binary prefixes distinguish powers of 1,024. A byte, written B, contains eight bits. The following quantities therefore have different exact definitions:

| Decimal quantity | Bytes | Binary quantity | Bytes |
|---|---:|---|---:|
| 1 kilobyte, kB | 1,000 | 1 kibibyte, KiB | 1,024 |
| 1 megabyte, MB | 1,000,000 | 1 mebibyte, MiB | 1,048,576 |
| 1 gigabyte, GB | 1,000,000,000 | 1 gibibyte, GiB | 1,073,741,824 |
| 1 terabyte, TB | 1,000,000,000,000 | 1 tebibyte, TiB | 1,099,511,627,776 |

For an initial mental estimate, `2**10` is close to one thousand and `2**30` is close to one billion. For a fit decision, retain the exact unit: one GiB is about 1.074 GB, so exchanging the labels is not merely changing notation. The discrepancy compounds as the exponent grows. Guide's maximum original in the scenario is explicitly 20 decimal MB, or 20,000,000 bytes, not 20 MiB.

Memory product labels and operating-system displays do not automatically resolve every ambiguity. Record bytes or an explicitly defined prefix in the worksheet. Do not infer that every storage provider, command-line tool, or configuration language uses the same interpretation of a bare “MB” string.

Now apply the distinction to an illustrative numeric payload: one million vectors, 768 components each, in a chosen four-byte-per-component representation. That is 3,072,000,000 bytes, or 3.072 GB, about 2.861 GiB. The number of components is not the number of bytes, and this raw payload still excludes an index, keys, allocator overhead, or a runtime's object representation.

Suppose a deliberately simplified data budget offers one GiB per partition, of which only 75% is available for these components. Three partitions provide 2.25 GiB of usable aggregate space, too little for the payload; four provide three GiB. Four is therefore the idealized aggregate lower bound under these assumptions, not a deployment recommendation. Uneven partitioning and omitted structures may require more. Four replicas, each storing the entire same payload, would not combine into four GiB of unique capacity: each would need to fit a complete copy independently.

## 5.2.2.2 Count the representation that crosses the boundary

The 1,500-byte metadata value in the previous lesson was an assumed serialized size. To replace such an assumption, choose an encoding and inspect its bytes. Python's string length is a count of Unicode code points, the numbered elements used to represent text, rather than a count of UTF-8 bytes or necessarily the user's perceived visible characters.

Take the label `Guide` followed by a space and a check-mark character. The Python literal below writes that character as a Unicode escape so the code itself stays easy to reproduce:

```python
label = 'Guide \u2713'
len(label)                 # 7 code points
len(label.encode('utf-8')) # 9 bytes
```

UTF-8 is the encoding that converts this text to bytes. The five letters and space use six bytes in this example; the check mark uses three. The resulting nine bytes are a property of this exact string and encoding, not a rule that every seven-character string occupies nine bytes. A model token, the text-processing unit from 5.1.1, is another representation again; byte count alone does not establish token count for an unspecified tokenizer.

Now put the label into a JSON object with field `q`. JSON is a text format used for structured values. With compact separators and literal Unicode text encoded as UTF-8, the complete object occupies 17 bytes. With non-ASCII characters escaped into ASCII, the object occupies 20 bytes. Both decode to the same application value, but their byte sequences differ.

This partial fragment from the complete reference makes those choices explicit:

```python
utf8 = json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8')
escaped = json.dumps(payload,ensure_ascii=True,separators=(',',':')).encode('ascii')
```

`json.dumps` produces text. `ensure_ascii` chooses whether to escape non-ASCII characters; the separator tuple removes optional spaces between JSON elements. The final `encode` produces the bytes whose length we count. Braces, field names, quotes, and escape sequences belong in a serialized-size estimate, even though they are not part of the manual's natural-language content.

None of these lengths is a Python object's full memory footprint or a Redis process's memory consumption. An in-memory representation can include object headers, references, keys, and allocation costs. Encoded JSON bytes also omit transport framing and encryption records. Use the 17-byte result for that particular application payload; measure other boundaries separately rather than reusing it as a universal size.

## 5.2.2.3 Convert a transfer rate before estimating transfer time

Guide's twenty-MB original contains 160 million bits. An ideal dedicated link carrying one billion bits per second could serialize that payload in 0.16 seconds, or 160 milliseconds. Serialization here means putting the payload's bits onto the link; it is a lower-bound component of delivery time, not JSON serialization and not the entire upload's elapsed duration.

```text
payload seconds = payload bytes * 8 / available bits per second
                = 20,000,000 * 8 / 1,000,000,000
                = 0.16 seconds
```

A millisecond, ms, is one thousandth of a second. At 100 million bits per second, the same ideal payload term becomes 1.6 seconds. A 12,000-byte answer at one billion bits per second has a payload term of 96 microseconds, where a microsecond, us, is one millionth of a second. These rates are illustrative available-link assumptions; no network was measured.

Actual completion also depends on propagation, connection and protocol behavior, shared capacity, retransmission, and queueing. A round trip measures a signal or request going out and returning; it is not the same quantity as the serialization time of one outbound payload. A small answer can therefore have a tiny bandwidth term and still take seconds because generation or waiting dominates. Conversely, uploading a large document can make payload transfer significant even when individual request headers are small.

Use the exact encoded payload when possible. If compression changes the transmitted byte count, recompute that term for the compressed bytes and account separately for compression work. Multiplying a raw document size by a link rate, or dividing bytes by bits per second without converting units, cannot produce a correctly dimensioned duration.

## 5.2.2.4 Use historical latency references as scale markers

The next useful skill is recognizing whether a proposed duration belongs to the scale of a CPU operation, a device access, a network round trip, or a model call. A nanosecond, ns, is one billionth of a second. Therefore 1,000 ns equals one microsecond, 1,000 microseconds equals one millisecond, and 1,000 milliseconds equals one second.

Jeff Dean's April 26, 2007 lecture, *Software Engineering Advice from Building Large-Scale Distributed Systems*, contains the following illustrative reference values on PDF page 3. They are reproduced as historical scale markers with converted units, not as current hardware specifications, percentile measurements, or promises about a Python application:

| Operation described by the historical slide | Listed duration, expressed in useful units |
|---|---:|
| Closest CPU cache access, called L1 | 0.5 ns |
| Main-memory access | 100 ns |
| A round trip inside one data center | 0.5 ms |
| Mechanical disk seek | 10 ms |
| California-to-Netherlands-and-back packet trip | 150 ms |

L1 is the first-level cache close to a processor's execution hardware. Main memory is a different level of storage. A mechanical seek positions a spinning disk's head; that operation does not describe a solid-state device, which has no moving head. Contemporary implementations, locations, loads, and devices need their own measurements. The value of the old table is the separation of scales, not the idea that all memory accesses in 2026 take 100 ns.

For example, the table's half-millisecond network round trip is 500,000 ns, five thousand times its 100-ns memory reference. A remote cache lookup therefore cannot be assigned the local memory-access number just because the cache server stores data in memory. Transport, server work, and waiting still exist. Similarly, a Python dictionary lookup is an interpreter-level operation; the hardware reference is not a benchmark of that lookup.

Guide's assumed four-second model call is another scale again. It is a planning input carried from 5.1.1, not a value taken from Dean's table and not a verified latency of a selected provider. Keep a column for provenance in a real worksheet: documented definition, dated historical reference, explicit assumption, or measured observation with its environment and workload. A number without that context is difficult to challenge when it drives the wrong design.

## 5.2.2.5 Follow the critical path rather than summing a shopping list

Assume one synthetic question has the following fixed durations, with no waiting for capacity: two milliseconds for initial authorization work, six for search, three for revision eligibility, source fetches taking four, six, and five milliseconds, four thousand for generation, and one for constructing the response. These are invented per-stage trace values to reason about scheduling, not measured means or percentiles.

```text
authorize 2 ms -> search 6 ms -> eligibility 3 ms
    -> source fetches 4, 6, 5 ms -> generation 4,000 ms
    -> response construction 1 ms
```

If all three source fetches run sequentially, their total is 15 ms and the full trace takes 4,027 ms. If they are independent, all three can start together, and capacity permits three simultaneous fetches with no added overhead, that stage takes the slowest fetch's six milliseconds. The full trace becomes 4,018 ms. The critical path is the chain of dependent work that determines when the answer can finish.

The nine-millisecond saving follows from those assumptions. It does not mean parallelism always reduces a stage to the maximum of its component means: waiting for a connection, constrained concurrency, and variable durations can change the result. Nor should authorization and eligibility simply be moved after generation to make the diagram shorter. The dependency order protects which passages may leave the service.

At the sustained question peak and 32-call provider limit, 5.1.1 already showed that the no-queue assumption fails under its four-second mean. A fast trace for one isolated question does not establish the peak workload's latency. The result tells us where work could overlap; load experiments must establish whether the assumed capacity exists and whether waiting dominates.

## 5.2.2.6 Do not add component percentiles as if they were one trace

A percentile describes a position in a collection of observations, not an ordinary time component. To see why addition can fail, build 100 synthetic requests, each passing through stages A and B in sequence. A takes 100 ms on requests 0 through 4 and one ms on the others. B takes 100 ms on requests 5 through 9 and one ms on the others. The slow observations belong to different requests.

For this example, define the empirical 95th percentile, p95, by the nearest-rank method: sort the observations and take rank `ceil(0.95 * count)`, with ranks starting at one. Each stage has 95 observations at one millisecond, so each stage's p95 is one millisecond. Their summed p95 values equal two milliseconds.

But 90 complete requests take two milliseconds and ten take 101 milliseconds. The complete request's p95 is 101 ms, not two. Per-stage percentiles discarded the pairing between stages, so adding them could not reconstruct the end-to-end distribution. By contrast, adding the means is valid for the serial sum of these paired stage durations: each stage has a mean of 5.95 ms and the complete mean is 11.9 ms. Even that mean says little about the 101-ms tail.

The complete reference computes the rank explicitly. In this partial fragment, `ordered` is a sorted copy of the observed durations:

```python
rank = ceil(Fraction(len(ordered)*percentile,100))
return ordered[rank-1]
```

`ceil` rounds upward to the next integer rank, and subtracting one converts the human rank to Python's zero-based list index. There are other percentile conventions, especially interpolation methods, so a measurement report should name its method and sample population. The synthetic example uses an integer percentile from 1 through 100 and a nonempty sample. It demonstrates an aggregation mistake; it does not estimate a deployed service's p95.

## 5.2.2.7 Reproduce the conversions and trace calculations

Save the following complete implementation as `reference_numbers.py` and run `python reference_numbers.py` with Python 3.13 and its standard library. It is independent of the scripts in 5.2.1. The checks compare byte counts, exact ratios, partition arithmetic, and synthetic trace results to fixed expected values.

```python file=reference_numbers.py
"""Exact conversions and synthetic latency traces, not a benchmark."""
from fractions import Fraction
from math import ceil
import json


def nearest_rank(values, percentile):
    if not values or type(percentile) is not int or not 1 <= percentile <= 100:
        raise ValueError('use a nonempty sample and an integer percentile 1..100')
    ordered = sorted(values)
    rank = ceil(Fraction(len(ordered)*percentile,100))
    return ordered[rank-1]


def results():
    mib = 2**20
    gib = 2**30
    label = 'Guide \u2713'
    payload = {'q':label}
    utf8 = json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    escaped = json.dumps(payload,ensure_ascii=True,separators=(',',':')).encode('ascii')

    vector_bytes = 1_000_000 * 768 * 4
    usable_per_shard = gib * Fraction(3,4)
    ideal_shards = ceil(Fraction(vector_bytes,1)/usable_per_shard)
    transfer_seconds = Fraction(20_000_000*8,1_000_000_000)

    source_ms = [4,6,5]
    serial_ms = 2+6+3+sum(source_ms)+4_000+1
    parallel_ms = 2+6+3+max(source_ms)+4_000+1
    # The two stages' five slow observations belong to different requests.
    stage_a = [100 if i < 5 else 1 for i in range(100)]
    stage_b = [100 if 5 <= i < 10 else 1 for i in range(100)]
    total = [a+b for a,b in zip(stage_a,stage_b)]
    return {
        'mib_bytes': mib,
        'gib_bytes': gib,
        'label_code_points': len(label),
        'label_utf8_bytes': len(label.encode('utf-8')),
        'json_utf8_bytes': len(utf8),
        'json_escaped_bytes': len(escaped),
        'vector_bytes': vector_bytes,
        'ideal_shards': ideal_shards,
        'transfer_seconds': transfer_seconds,
        'serial_ms': serial_ms,
        'parallel_ms': parallel_ms,
        'sum_stage_p95_ms': nearest_rank(stage_a,95)+nearest_rank(stage_b,95),
        'request_p95_ms': nearest_rank(total,95),
        'request_mean_ms': Fraction(sum(total),len(total)),
    }


def main():
    actual = results()
    assert actual == {
        'mib_bytes':1_048_576, 'gib_bytes':1_073_741_824,
        'label_code_points':7, 'label_utf8_bytes':9,
        'json_utf8_bytes':17, 'json_escaped_bytes':20,
        'vector_bytes':3_072_000_000, 'ideal_shards':4,
        'transfer_seconds':Fraction(4,25),
        'serial_ms':4_027, 'parallel_ms':4_018,
        'sum_stage_p95_ms':2, 'request_p95_ms':101,
        'request_mean_ms':Fraction(119,10),
    }
    assert nearest_rank([3,1,2],100) == 3
    assert nearest_rank([3,1,2],1) == 1
    print('label: 7 code points, 9 UTF-8 bytes')
    print('JSON: 17 UTF-8 bytes or 20 ASCII-escaped bytes')
    print('20 MB at 1 Gbit/s: 160 ms payload serialization')
    print('synthetic request p95: 101 ms; summed stage p95: 2 ms')
    print('reference-number checks passed')


if __name__ == '__main__':
    main()
```

The saved reference was executed successfully with Python 3.13.11 and produced:

```text
label: 7 code points, 9 UTF-8 bytes
JSON: 17 UTF-8 bytes or 20 ASCII-escaped bytes
20 MB at 1 Gbit/s: 160 ms payload serialization
synthetic request p95: 101 ms; summed stage p95: 2 ms
reference-number checks passed
```

The byte lengths were obtained from the actual Python encoders on the fixed fixture. Every latency result is arithmetic on hypothetical durations or rates; the program does not read a clock or benchmark memory, disks, networking, caches, or a language model. The historical table was checked against the original lecture PDF. It has not been updated into a claim about today's hardware performance.

## 5.2.2.8 Try repairing a misleading estimate

A colleague claims that 3.072 GB of raw vectors fits into three one-GiB partitions because three GiB is more than three GB. The plan also reserves 25% of each partition's data budget. What is wrong, and what remains unproven after correcting it?

The raw payload is indeed smaller than three GiB, but the usable aggregate is only 2.25 GiB after that reservation. Four ideal one-GiB partitions are needed to clear this arithmetic limit. Even then, actual fit requires accounting for index and representation overheads, partition skew, and the meaning of the deployment's memory limit. The calculation cannot promise that four instances are sufficient for a real vector store.

For a second exercise, halve the model stage in the synthetic question from 4,000 to 2,000 ms while keeping the fully parallel six-ms source stage. What is the new trace total, and can this establish the eight-second deadline objective from 5.1.1?

The total becomes 2,018 ms. That is the result for the assumed fixed trace without queueing; it supplies no end-to-end latency distribution or success count under peak traffic. The deadline objective needs the agreed eligible population, its failure outcomes, and load conditions. A plausible component budget is a hypothesis for that experiment, not its result.

Finally, change the percentile fixture so stages A and B are slow on the same five requests. The request p95 becomes two milliseconds under the declared nearest-rank method, while its slowest five requests take 200 ms. The equality with the summed component p95 in that variation does not create a general addition rule; it shows how the pairing and the chosen percentile affect what is visible.

Reference numbers help us reject impossible claims quickly. They become useful engineering evidence only when their units, representation, observation boundary, and provenance survive the trip from a familiar table to the system we are designing.

## Sources

- [NIST: Metric SI Prefixes](https://www.nist.gov/pml/owm/metric-si-prefixes) — decimal magnitude prefixes, including milli, micro, nano, mega, and giga.
- [NIST: Prefixes for binary multiples](https://physics.nist.gov/cuu/Units/binary.html) — exact KiB, MiB, GiB, and TiB definitions and their distinction from decimal units.
- [Jeff Dean: Software Engineering Advice from Building Large-Scale Distributed Systems](https://web.stanford.edu/class/archive/cs/cs295/cs295.1086/lectures/jd.pdf#page=3) — the original historical latency table, PDF page 3; April 26, 2007. Values are not presented as current performance guarantees.
- [Python 3.13: Unicode HOWTO](https://docs.python.org/3.13/howto/unicode.html) — code points, encodings, and the difference between string contents and encoded bytes.
- [Python 3.13: json](https://docs.python.org/3.13/library/json.html#json.dumps) — JSON text production, compact separators, and `ensure_ascii` behavior used by the executable size fixture.
- [Google SRE: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/) — user-relevant observation boundaries, means and latency distributions, and the need to identify what a service metric measures; the percentile counterexample is our synthetic construction.

Verified on: 2026-12-13

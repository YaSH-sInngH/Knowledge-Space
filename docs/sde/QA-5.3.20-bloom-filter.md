<a id="topic-5-3-20"></a>
# 5.3.20 Bloom filter

Guide repeatedly asks whether a revision exists in a large retained catalog. Many requests refer to nonexistent IDs, and checking the authoritative store for each miss is expensive. Keeping the full catalog in every process would consume too much memory. Could a much smaller structure safely rule out some misses, while sending uncertain cases to the real catalog?

## 5.3.20.1 Remember evidence of insertion, not the items

A **Bloom filter** is an approximate set-membership structure. It holds an array of bits, initially zero. A bit has two states, 0 and 1. Hash functions map each item to several array positions. Insertion sets those positions to 1; a query checks the same positions.

Use an illustrative eight-bit filter with three positions per item. Acme revision 1 maps to positions 1, 3, and 6. Set them. Another item maps to 3, 4, and 7, so some evidence overlaps. If a query includes position 2, which is still zero, that exact item was not inserted under these hash rules: inserting it would have set position 2.

```text
position: 0 1 2 3 4 5 6 7
bits:     0 1 0 1 1 0 1 1
query [1, 3, 7] -> all set -> maybe present
query [1, 2, 7] -> bit 2=0 -> not inserted
```

The first query may be absent even though every checked bit is 1. Other items could have set those bits collectively. This is a **false positive**: the filter says “maybe” for an absent item. A **false negative** would mean an inserted item tests absent. The ordinary insertion-only structure avoids false negatives if all insertions are represented, bits are preserved, and the same encoding and hashes are used.

Those qualifications become important as soon as the filter is copied or rebuilt. “Not inserted into this filter” and “does not exist anywhere in the current application” are different statements.

## 5.3.20.2 Follow a bit into a byte

The implementation packs eight bits into each byte of a `bytearray`. A position p uses byte `p // 8`, and its bit inside that byte is `p % 8`. The mask `1 << (p % 8)` places a 1 in the selected bit.

```python
self.data[position // 8] |= 1 << (position % 8)
```

The bitwise OR assignment preserves existing set bits while setting the chosen one. Replacing the byte with the mask would erase other items' evidence and create false negatives. Querying uses bitwise AND to check whether the selected bit is set.

We generate k positions by hashing a two-byte function index followed by the item's stable bytes. This deterministic domain separation gives different hash inputs. Treating those outputs as independent uniform positions is a modeling assumption for the usual probability estimate, not a mathematical proof about SHA-256 or adversarial inputs.

## 5.3.20.3 Derive what the saved memory costs

Let m be the number of bits, n the number of inserted distinct items, and k the number of hash positions per item. Under independent uniform placement, one position remains zero with probability approximately `exp(-kn/m)`. Therefore an absent query's k positions are all set with approximate probability:

`p = (1 - exp(-kn/m))^k`

As more items are inserted into the same m bits, more positions become 1, and p rises. More hashes initially help reject absent items, but too many also set the array faster. Minimizing the approximation gives `k ≈ (m/n) * ln(2)`. For a target p, the corresponding approximation is `m ≈ -n*ln(p)/(ln(2)^2)` bits. Here `ln` means natural logarithm; round sizes and hash counts to usable integers and verify behavior.

For 1,000 inserted items, 10,000 bits, and seven positions, the model predicts about 0.82% false positives among absent queries. This is not the fraction of all positive answers that are wrong: that fraction also depends on how often real queries are for present items. A filter's error setting does not erase the workload's base rate.

## 5.3.20.4 Execute a bounded membership experiment

Save the complete Python 3.13 reference as `bloom_check.py` and run it directly. It allocates 1,250 payload bytes; Python object overhead is additional.

Runnable file: [bloom_check.py](code/5.3.20/bloom_check.py). Run from `docs/sde` with `python code/5.3.20/bloom_check.py`. The complete file is reproduced below.

```python file=bloom_check.py
import hashlib
import math

class Bloom:
    def __init__(self, bits, hashes):
        if type(bits) is not int or type(hashes) is not int:
            raise ValueError('integer sizes required')
        if bits <= 0 or not 1 <= hashes <= 256:
            raise ValueError('invalid size')
        self.m, self.k = bits, hashes
        self.data = bytearray((bits + 7) // 8)

    def positions(self, item):
        if not isinstance(item, bytes):
            raise TypeError('stable byte encoding required')
        for i in range(self.k):
            digest = hashlib.sha256(i.to_bytes(2, 'big') + item).digest()
            yield int.from_bytes(digest, 'big') % self.m

    def add(self, item):
        for position in self.positions(item):
            self.data[position // 8] |= 1 << (position % 8)

    def maybe_contains(self, item):
        return all(self.data[p // 8] & (1 << (p % 8))
                   for p in self.positions(item))

bloom = Bloom(10_000, 7)
inserted = [f'Acme/7/r{n}'.encode() for n in range(1000)]
for item in inserted:
    bloom.add(item)
assert all(bloom.maybe_contains(item) for item in inserted)
absent = [f'Beta/7/r{n}'.encode() for n in range(10_000)]
false_positives = sum(bloom.maybe_contains(item) for item in absent)
assert 0 < false_positives < len(absent)
estimate = (1 - math.exp(-7 * 1000 / 10_000)) ** 7
print(f'payload bytes: {len(bloom.data)}')
print(f'false positives: {false_positives}/10000; model estimate: {estimate:.4%}')
# Stale coverage can produce application-level false absence.
new_item = next(item for item in absent if not bloom.maybe_contains(item))
authoritative = set(inserted) | {new_item}
assert new_item in authoritative and not bloom.maybe_contains(new_item)
print('inserted membership and stale-coverage counterexample passed')
```


The executed experiment checks every inserted item, counts false positives across 10,000 disjoint absent keys, and prints the observed count beside the probability estimate. The observed count was 75 false positives out of 10,000 absent queries, or 0.75%, beside the model estimate of about 0.8194%. The fixed keysets make the observation reproducible. It is not a throughput benchmark or proof of the target error rate for every workload, capacity, or hash family.

The last assertion deliberately inserts an item only into the authoritative catalog. A filter that has not received that insertion still says absent. No internal Bloom guarantee was violated, yet trusting that negative as current application truth would be wrong. A production negative-lookup shortcut needs a coverage protocol: for example, an immutable catalog generation with a matching complete filter, or coordinated updates and a fallback while coverage is uncertain.

For Guide, use the filter only to avoid safe-to-skip expensive lookups under a verified coverage rule. Never use a positive answer to suppress an ingestion job as “already processed.” A false positive could discard required work. The transactional inbox in [5.3.11](QA-5.3.11-queue-stream-ordering-acknowledgement-redelivery-and-dlq.md#topic-5-3-11) provides the authoritative identity check.

## 5.3.20.5 Deletion and access control expose the limits

Clearing an item's bits can erase evidence shared with another item. Ordinary Bloom filters therefore do not support safe arbitrary deletion by simply reversing insertion. A counting variant stores counters, with additional space and correctness obligations; rebuilding a filter for a new immutable generation is another option.

If an object is deleted but its bits remain, the filter may continue saying “maybe.” Confirm at the authority. If membership is revoked, a filter of document existence still says nothing about the caller's permission. Approximate set membership is not authorization, a uniqueness constraint, or a durable acceptance ledger.

Redis documents a Bloom-filter implementation with its own capacity and scaling options. Our fixed Python array does not reproduce those options or their deployed persistence behavior. The original Bloom paper explicitly develops the trade of saved space for an allowable class of membership errors; that restricted error direction is what makes a secondary exact check useful.

## 5.3.20.6 Try using the wrong answer as proof

A filter says an incoming event ID may already exist. A worker drops the event without checking SQL. What can be lost?

A genuinely new event can collide with bits set by other events and be discarded. A positive needs confirmation when false acceptance of membership would lose work. The safe shortcut is usually to avoid an expensive negative lookup only when filter coverage is trustworthy.

For another exercise, clear position 3 in the illustrative diagram to delete the second item. Acme revision 1 also uses position 3 and can now test absent. Shared evidence explains why a compact structure cannot generally identify which insertion owned a bit.

A Bloom filter saves space by remembering enough to rule some candidates out, not enough to prove others in. Its usefulness depends on preserving that direction of uncertainty all the way into the application's decisions.

## Sources

- [Bloom: Space/Time Trade-offs in Hash Coding with Allowable Errors](https://paper-notes.zhjwpku.com/assets/pdfs/bloom_filter_1970.pdf) — Original July 1970 paper, reproduced PDF; membership-error tradeoff and secondary verification.
- [Redis Bloom filter documentation](https://redis.io/docs/latest/develop/data-types/probabilistic/bloom-filter/) — Documented approximate membership and implementation capacity considerations; no Redis module executed.

- [Broder and Mitzenmacher: Network Applications of Bloom Filters](https://www.eecs.harvard.edu/~michaelm/postscripts/im2005b.pdf) — author-hosted survey, mathematical preliminaries: false-positive approximation and optimal hash count.

Verified on: 2026-12-15

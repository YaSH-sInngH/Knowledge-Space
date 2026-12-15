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

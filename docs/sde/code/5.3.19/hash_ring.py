from bisect import bisect_left
from hashlib import sha256

def hash_value(text):
    return int.from_bytes(sha256(text.encode('utf-8')).digest()[:8], 'big')

class Ring:
    def __init__(self, nodes, replicas=32):
        if not nodes or len(set(nodes)) != len(nodes):
            raise ValueError('distinct nonempty node list required')
        if type(replicas) is not int or replicas <= 0:
            raise ValueError('positive virtual-node count required')
        self.points = sorted((hash_value(f'{node}:{i}'), node)
                             for node in nodes for i in range(replicas))
        self.positions = [position for position, _ in self.points]
        if len(set(self.positions)) != len(self.positions):
            raise ValueError('ring-position collision: choose another salt')

    def owner(self, key):
        i = bisect_left(self.positions, hash_value(key))
        return self.points[i % len(self.points)][1]

keys = [f'Acme/document/{n}/r1' for n in range(1000)]
old = Ring(['A', 'B', 'C'])
new = Ring(['A', 'B', 'C', 'D'])
changed = [key for key in keys if old.owner(key) != new.owner(key)]
assert changed and len(changed) < len(keys)
assert all(new.owner(key) == 'D' for key in changed)
assert all(old.owner(key) == new.owner(key) for key in keys if new.owner(key) != 'D')
# Membership order must not change the result.
reordered = Ring(['C', 'A', 'B'])
assert all(old.owner(key) == reordered.owner(key) for key in keys)
# A forced-position trace makes wrap-around visible independently of hashes.
assert [20, 60, 90][bisect_left([20, 60, 90], 95) % 3] == 20
print(f'changed keys: {len(changed)}/{len(keys)}; all moved to D')
print('stable owners, membership order, and wrap-around passed')

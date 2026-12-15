<a id="topic-5-3-19"></a>
# 5.3.19 Consistent hashing

Guide spreads immutable revision-cache entries over three machines. The obvious owner rule is `hash(key) % 3`. Adding a fourth machine changes the divisor, so many existing keys now point somewhere else and miss even though their bytes still exist. We want a membership change to disturb a smaller part of the cache.

## 5.3.19.1 Preserve positions when membership grows

A **hash function** maps a key to a fixed numeric space. Modulo assignment divides that number by the machine count and uses the remainder. The machine count participates in every assignment, so changing it can remap keys throughout the space.

**Consistent hashing** aims to limit reassignment when the set of destinations changes. In the ring construction, hash both keys and node positions into one ordered numeric space and imagine the largest position wrapping back to zero. Assign each key to the first node position at or after its position, continuing around the ring if necessary.

Use an illustrative ring numbered 0 through 99, with node positions A=20, B=60, C=90:

```text
0 ---- A20 -------- B60 ------- C90 ---- 99
^                                       |
+--------------- wrap around -----------+
key 55 -> B
key 95 -> A
```

Add D at 40. Keys after 20 through 40 now go to D instead of B. The other intervals keep their owners. Adding a destination inserts positions without moving the old ones; that is the mechanism behind the limited reassignment, rather than a special property of taking a modulus.

## 5.3.19.2 One position per machine is rarely balanced enough

Randomly placed nodes can own very unequal intervals. A **virtual node** is an additional ring position assigned to a physical machine. Giving each machine many positions spreads its ownership over several intervals and can reduce imbalance statistically. It does not guarantee identical load, and heterogeneous machines may need different weights.

A hot key still maps to one owner in this single-owner design. More virtual nodes divide the keyspace more finely, not the requests for that one key. Replicating hot immutable data or adding an application-level fanout policy may be needed. Likewise, equal key counts do not imply equal bytes or equal request rates.

All callers need compatible membership and hashing rules. If one proxy uses A/B/C and another uses A/B/C/D, a key can have different expected owners. For a disposable cache that may be a temporary miss or duplication cost. For authoritative writes it can become conflicting ownership. The [5.3.7 routing and migration lesson](QA-5.3.7-sharding-and-partitioning.md#topic-5-3-7) explains why placement alone does not fence an obsolete owner.

## 5.3.19.3 Find a successor with an ordered search

The implementation stores sorted `(position, node)` pairs and a parallel sorted position list. `bisect_left` returns the insertion point of the key's hash: the first position greater than or equal to it.

```python
i = bisect_left(self.positions, hash_value(key))
return self.points[i % len(self.points)][1]
```

If the key is beyond the largest position, `i` equals the number of positions. Taking its remainder wraps the index to zero. In the miniature ring, searching for 95 yields insertion index 3; `3 % 3` selects A20. Using the previous position instead would implement a different ownership convention and change interval boundaries.

A stable hash matters. Python's built-in string `hash` is unsuitable for a persistent cross-process placement contract because its values can vary across processes. Here SHA-256 supplies deterministic bytes, and the first eight bytes form a 64-bit unsigned position. This is a design choice for the fixture, not a universal ring standard. Every participant must use the same encoding and truncation.

## 5.3.19.4 Execute a membership change

Save this complete Python 3.13 example as `hash_ring.py` and run directly. It compares 1,000 synthetic immutable revision keys before and after adding D, with 32 positions per node.

Runnable file: [hash_ring.py](code/5.3.19/hash_ring.py). Run from `docs/sde` with `python code/5.3.19/hash_ring.py`. The complete file is reproduced below.

```python file=hash_ring.py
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
```


The executed tests assert more than a changed-key count: every moved key ends at D, and every key not assigned to D retains its previous owner. Reordering the same input membership also preserves assignments because the ring is sorted. The final miniature test exercises wrap-around without depending on where SHA-256 happens to place a particular key.

Ring-position collisions are rejected explicitly rather than silently producing ambiguous tie behavior. A production implementation could use a documented collision rule or regenerate with a salt. The code assumes trusted nonempty string node names and string keys; it is an instructional placement function, not a membership service.

The reported count is a deterministic observation for this keyset and ring, not proof of a universal movement fraction or production load balance. Lookup searches O(V) stored positions in O(log V) comparisons, where V is the number of virtual positions; building and sorting takes O(V log V) comparison work. These bounds describe placement computation, not network retrieval latency.

## 5.3.19.5 Placement is not replication or migration

When D first becomes responsible for a cached revision, it may not hold the bytes. Guide can fetch from the authority on a miss and refill, with the eligibility rules already established for caches. A durable store needs a transfer protocol, progress tracking, recovery, and a safe ownership cutover. Merely computing D's name moves no bytes.

A replicated ring can choose several distinct physical owners, but walking to the next three virtual positions may select the same machine repeatedly. Failure-domain placement must deliberately choose distinct suitable owners. Quorum and consistency behavior are additional protocols, not consequences of a circle diagram.

Dynamo's original paper documents virtual-node partitioning and replication as parts of a larger system. Karger and colleagues' original work establishes the consistent-hashing motivation and construction. Neither supports claiming this small implementation provides consensus, health detection, or production recovery guarantees.

## 5.3.19.6 Try changing membership rather than adding it

Remove B from the old ring. Which keys should change under the unchanged-position successor rule?

Only keys previously assigned to B need a new owner; they continue to the next remaining position. The exact distribution depends on B's virtual positions. Explain the interval argument before writing the corresponding test.

For a second exercise, leave placement unchanged but send a million requests for one key. Will raising the virtual-node count spread that key's requests? No. They still choose the same single owner. Distribution across many keys and load distribution for one hot key are different problems.

Consistent hashing keeps most placement decisions stable while membership changes. It becomes a storage design only when byte movement, ownership, replication, and failure handling are built around that placement rule.

## Sources

- [Karger et al.: Consistent Hashing and Random Trees](https://people.csail.mit.edu/karger/Papers/web.pdf) — Original 1997 paper on limited reassignment and distributed caching.
- [Dynamo: Amazon’s Highly Available Key-value Store](https://www.allthingsdistributed.com/files/amazon-dynamo-sosp2007.pdf) — Virtual-node partitioning and replication within a larger system; 2007.
- [Python 3.13 bisect](https://docs.python.org/3.13/library/bisect.html) — Insertion-point semantics used for successor lookup.

- [Python 3.13 data model: object hashing](https://docs.python.org/3.13/reference/datamodel.html#object.__hash__) — process-dependent string hashing and the need for an explicit stable placement hash.

Verified on: 2026-12-15

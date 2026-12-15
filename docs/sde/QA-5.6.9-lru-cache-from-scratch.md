<a id="topic-5-6-9"></a>
# 5.6.9 Code an LRU cache from scratch

Guide keeps recently used document metadata in a small memory cache. A plain dictionary answers lookups quickly, but when the cache fills it cannot tell us which entry has gone unused longest. Keeping a separate Python list seems enough until every cache hit must search that list and move an entry. We need fast lookup and fast changes to recency at the same time.

## 5.6.9.1 Let one structure find an entry and another order it

**Least recently used**, abbreviated LRU, evicts the entry whose most recent successful access is oldest. This fixture treats both a successful `get` and any `put` as access. A miss leaves recency unchanged. Capacity counts entries, not bytes; keys must be stable hashable values, suitable for dictionary lookup.

At capacity two, insert A then B: A is oldest. Read A: B becomes oldest. Insert C: evict B. We want `get` and `put` to require a constant number of recency pointer changes rather than a scan through every entry.

A dictionary maps key to node. A **doubly linked list** stores nodes with references to the preceding and following nodes. Once we have a node, those two references let us remove it without searching. The dictionary supplies that direct node reference.

```text
map: A -> node A, B -> node B

head <-> A <-> B <-> tail
        oldest   newest
```

Head and tail are **sentinels**, fixed boundary nodes without cache entries. Their presence means an ordinary entry always has both neighbors. An empty cache still has `head <-> tail`, avoiding special-case removal logic for the first or last real node.

## 5.6.9.2 Unlink a known node before moving it

The partial removal primitive is:

```python
node.prev.next = node.next
node.next.prev = node.prev
```

If the chain is `head <-> A <-> B <-> tail`, removing A sets `head.next` to B and `B.prev` to head. A is no longer reachable from the list traversal. The dictionary still points to A because we intend to reuse it on a hit; removal from recency is distinct from eviction from the cache.

Appending uses the current last node as `previous`:

```python
previous = self._tail.prev
previous.next = node
node.prev, node.next = previous, self._tail
self._tail.prev = node
```

After detaching A, previous is B. Linking A after B gives `head <-> B <-> A <-> tail`. The tuple assignment installs both of A's neighbor references, and the last assignment closes the backward link from tail. Appending without first detaching a node already in the list can create cycles or contradictory links.

## 5.6.9.3 Connect lookup, updates, and eviction

`get(key)` obtains the node through `_nodes[key]`, detaches it, appends it at the newest end, and returns its value. An absent key raises `KeyError`; cached `None` is an ordinary successful value. Returning `None` for every miss would make these two situations indistinguishable.

`put` has three meaningful paths. Zero capacity retains nothing. An existing key updates its current node and moves it to newest, without increasing entry count. A new key creates one node, installs its dictionary mapping, and appends it. If the count now exceeds capacity, evict `_head.next`, the oldest real node, from both the list and dictionary.

Trace the test: A=1 then B=2 gives `[A,B]`. Reading A gives `[B,A]`. Inserting C=None briefly creates `[B,A,C]`, then removes B, leaving `[A,C]`. Reading C returns a real `None` value while keeping `[A,C]`. Updating A to 9 moves A to the end, giving `[C,A]`.

Keeping both representations consistent is the central invariant: every dictionary entry names exactly one linked node, and every real linked node has exactly one matching dictionary entry. Updating only one structure can cause forgotten entries, invalid eviction, or unbounded retained memory.

## 5.6.9.4 State the cost without hiding the assumptions

Under normal dictionary hashing assumptions, lookup and update take expected O(1) time; each list change uses a fixed number of pointer assignments. Space is O(c) for capacity c. This is not a worst-case constant-time guarantee for malicious key hashing or expensive equality methods. The diagnostic `keys()` and `check()` traverse the list and take O(c), so they are not on the intended hot path.

Python's `OrderedDict` already provides reordering operations suitable for an LRU implementation. We build the links ourselves to understand the mechanism, then use `OrderedDict` as an independent behavioral reference in tests. In ordinary application code, prefer a tested standard implementation when its semantics fit.

An LRU policy is not a freshness policy. This cache has no time expiry, invalidation, byte budget, or authorization. Guide would use tenant/document/revision keys and still check current access before returning private content. [5.3.4](QA-5.3.4-caching-layers-eviction-and-invalidation.md#topic-5-3-4) explains those separate decisions. A one-time scan through many unique documents can also displace a frequently useful working set; recency alone does not predict all future reuse.

## 5.6.9.5 Run pointer checks against a reference

Python 3.13 standard library is sufficient. After the short trace, a fixed-seed experiment performs 500 operations at each of capacities zero, one, and four. After every operation it compares order with `OrderedDict` and checks forward/backward linkage, node membership, uniqueness, and capacity.

Runnable file: [lru_cache.py](code/5.6.9/lru_cache.py). From `docs/sde`, run `python code/5.6.9/lru_cache.py`. The complete file is reproduced below.

```python file=lru_cache.py
"""Dictionary plus hand-built doubly linked recency list; sequential API."""
class Node:
    def __init__(self, key=None, value=None):
        self.key, self.value = key, value
        self.prev = self.next = None


class LRU:
    def __init__(self, capacity):
        if type(capacity) is not int or capacity < 0:
            raise ValueError("capacity must be a nonnegative integer")
        self.capacity = capacity
        self._nodes = {}
        self._head, self._tail = Node(), Node()
        self._head.next, self._tail.prev = self._tail, self._head

    def _detach(self, node):
        node.prev.next = node.next
        node.next.prev = node.prev

    def _append(self, node):
        previous = self._tail.prev
        previous.next = node
        node.prev, node.next = previous, self._tail
        self._tail.prev = node

    def get(self, key):
        node = self._nodes[key]
        self._detach(node)
        self._append(node)
        return node.value

    def put(self, key, value):
        if self.capacity == 0:
            return
        if key in self._nodes:
            node = self._nodes[key]
            node.value = value
            self._detach(node)
            self._append(node)
            return
        node = Node(key, value)
        self._nodes[key] = node
        self._append(node)
        if len(self._nodes) > self.capacity:
            oldest = self._head.next
            self._detach(oldest)
            del self._nodes[oldest.key]

    def keys(self):
        result, node = [], self._head.next
        while node is not self._tail:
            result.append(node.key)
            node = node.next
        return result

    def check(self):
        seen, previous, node = [], self._head, self._head.next
        while node is not self._tail:
            assert node.prev is previous and self._nodes[node.key] is node
            seen.append(node.key)
            assert len(seen) <= len(self._nodes)
            previous, node = node, node.next
        assert self._tail.prev is previous
        assert len(seen) == len(self._nodes) <= self.capacity
        assert len(set(seen)) == len(seen)


if __name__ == "__main__":
    from collections import OrderedDict
    from random import Random
    cache = LRU(2)
    cache.put("A", 1)
    cache.put("B", 2)
    assert cache.get("A") == 1 and cache.keys() == ["B", "A"]
    cache.put("C", None)
    assert cache.keys() == ["A", "C"] and cache.get("C") is None
    cache.put("A", 9)
    assert cache.get("A") == 9
    random = Random(56)
    for capacity in (0, 1, 4):
        cache, reference = LRU(capacity), OrderedDict()
        for _ in range(500):
            key = random.randrange(7)
            if random.randrange(2):
                value = random.randrange(100)
                cache.put(key, value)
                if capacity:
                    reference[key] = value
                    reference.move_to_end(key)
                    if len(reference) > capacity:
                        reference.popitem(last=False)
            else:
                if key in reference:
                    assert cache.get(key) == reference[key]
                    reference.move_to_end(key)
                else:
                    try:
                        cache.get(key)
                    except KeyError:
                        pass
                    else:
                        raise AssertionError("miss accepted")
            assert cache.keys() == list(reference)
            cache.check()
    print("worked recency trace and 1500 reference-checked operations passed")
```

## 5.6.9.6 Try breaking one pointer update

Exercise: remove `node.next.prev = node.prev` from `_detach`. Draw the result of reading A from `[A,B]`. Why can a forward traversal initially look plausible even though the structure is broken?

Solution: head's forward pointer skips A, but B's backward pointer still names A. Appending A after B then leaves contradictory neighbor relationships. The next removal can splice the wrong node. Checking both directions catches the error earlier than checking returned values alone.

The 1,500 operations provide reproducible evidence across these selected inputs, not a proof over every key type. The implementation is sequential and is not thread-safe: a production shared cache must protect map and list updates together. Even a thread-safe cache can compute the same missing value concurrently unless it separately coordinates in-flight loads.

The dictionary answers where an entry is; the linked list answers which entry is oldest. Constant-time recency comes from making both answers point to the same node and preserving that agreement on every operation.

## Sources

- [Python 3.13 OrderedDict](https://docs.python.org/3.13/library/collections.html#collections.OrderedDict) — Reordering and oldest-item removal used only by the independent test reference.
- [Python 3.13 functools.lru_cache](https://docs.python.org/3.13/library/functools.html#functools.lru_cache) — Standard function-cache alternative and its distinction between coherent shared state and duplicate concurrent computation.

Verified on: 2026-12-15

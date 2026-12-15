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

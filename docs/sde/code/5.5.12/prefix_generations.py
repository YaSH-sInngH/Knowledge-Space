"""Tenant-approved weighted prefixes; serialized generation publication."""
from dataclasses import dataclass, field
import unicodedata


def normalized(text):
    return unicodedata.normalize('NFC', text.casefold())


@dataclass
class Node:
    children: dict = field(default_factory=dict)
    best: list = field(default_factory=list)


class Suggestions:
    def __init__(self, capacity=3):
        self.capacity, self.generations = capacity, {}

    def build(self, tenant, generation, entries):
        root, active, seen = Node(), set(), set()
        for identity, label, weight in entries:
            if identity in seen:
                raise ValueError('duplicate suggestion identity')
            seen.add(identity); active.add(identity)
            rank = (-weight, normalized(label), identity, label)
            node = root
            for char in normalized(label):
                node = node.children.setdefault(char,Node())
                node.best = sorted(node.best+[rank])[:self.capacity]
        self.generations[tenant] = (generation,root,active)

    def suggest(self, tenant, prefix):
        prefix = normalized(prefix)
        if not 2 <= len(prefix) <= 64:
            return []
        _, node, active = self.generations[tenant]
        for char in prefix:
            node = node.children.get(char)
            if node is None:
                return []
        return [label for _,_,identity,label in node.best if identity in active]

    def suppress(self, tenant, identity):
        self.generations[tenant][2].discard(identity)


def main():
    index = Suggestions()
    entries = [('a','cache eviction',10),('b','cache aside',9),
               ('c','cache invalidation',8),('d','cache warming',7)]
    index.build('Acme',1,entries)
    index.build('Beta',1,[('p','cache payroll',50)])
    assert index.suggest('Acme','CA') == ['cache eviction','cache aside','cache invalidation']
    index.suppress('Acme','a')
    assert index.suggest('Acme','ca') == ['cache aside','cache invalidation']
    index.build('Acme',2,entries[1:])
    assert index.suggest('Acme','ca') == ['cache aside','cache invalidation','cache warming']
    assert index.suggest('Beta','ca') == ['cache payroll']
    assert index.suggest('Acme','x') == []
    assert normalized('CAFE\u0301') == normalized('café')
    print('prefix traversal, ranked bounds, suppression, rebuild, tenant scope, normalization passed')


if __name__ == '__main__':
    main()

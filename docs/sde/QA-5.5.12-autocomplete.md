<a id="topic-5-5-12"></a>
# 5.5.12 Tier 2: autocomplete

Alice types “ca” into Guide search and expects useful completions before she finishes the word. Scanning every title on each keystroke repeats work, and a popularity cache accidentally suggests Beta's private payroll query to Acme. We need a fast prefix path whose candidates were approved for the right audience before optimization makes them easy to expose.

## 5.5.12.1 Decide what a suggestion represents

Autocomplete predicts a useful completion of a prefix, while spell correction proposes alternatives to possibly incorrect input. They can cooperate but need different matching rules. Begin with a tenant-approved vocabulary of document topics or curated queries, not an indiscriminate dump of raw user searches.

A suggestion has stable identity, display label, normalized matching form, weight, and eligibility scope. The response includes at most a small number of candidates and may identify the vocabulary generation for diagnostics. Query normalization and indexed normalization must agree; otherwise identical-looking text can follow different paths.

Our normalization applies Unicode case folding and canonical composition. It does not remove accents, implement language-specific segmentation, or equate every visually similar character. “cafe” and “café” remain different unless the product explicitly chooses an accent policy. Prefix length and input-byte limits belong at the serving boundary to bound resource use.

```text
approved phrases -> build generation -> prefix index
                                           ^
keystroke -> trusted tenant -> normalize ---+
                                           |
                                 ranked eligible candidates
```

## 5.5.12.2 Walk the shared prefix once

A **trie** stores strings along character paths. Common prefixes share nodes, so all labels beginning with `cache` traverse the same c-a-c-h-e path. Reaching the node for `ca` costs work proportional to the normalized prefix length rather than scanning every label.

Finding that node is only half the problem. Enumerating its entire subtree can still be expensive for a common prefix. Store a bounded top-k list at each node, ranked by a defined score and deterministic tie-breakers. The build spends memory and update work to make lookup cheap.

The partial build step is:

```python
node = node.children.setdefault(char, Node())
node.best = sorted(node.best + [rank])[:self.capacity]
```

`children` maps the next character to its node. `setdefault` returns the existing child or stores the supplied new node when absent; the default expression is constructed eagerly in Python, a readability tradeoff here. `rank` begins with negative weight so ascending sort puts larger weights first, then normalized label and identity resolve ties.

At `ca`, entries with weights 10, 9, 8, and 7 leave the first three in `best` when capacity is three. Every path remembers enough candidates for a quick bounded answer. In this small builder, maintaining each list sorts at most k+1 elements per character; the design trades roughly prefix-node count times k retained references against query-time enumeration.

## 5.5.12.3 Separate immediate suppression from complete rebuilding

A dangerous suggestion must stop appearing before the next full rebuild if the product requires immediate suppression. The serving filter consults the current active identity set. Removing the weight-10 suggestion from a cached top three yields only two suggestions; the fourth was not retained at that node.

That underfill is a real consequence, not a reason to leak the suppressed label. Rebuilding from currently approved entries fills the list with weights 9, 8, and 7. A larger candidate budget or a fallback search can reduce underfill, but completeness under arbitrary per-user permissions may require audience-specific indexes or a more involved authorized retrieval design.

Do not cache a global top-k and assume removing unauthorized items afterward always produces the correct authorized top-k. It can miss every useful allowed label beneath the truncated list. The model fixes tenant-approved vocabulary plus suppression, not arbitrary object-level permission combinations.

Runnable file: [prefix_generations.py](code/5.5.12/prefix_generations.py). From `docs/sde`, run `python code/5.5.12/prefix_generations.py`. The complete file is reproduced below.

```python file=prefix_generations.py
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
```


The executed tests traverse an uppercase prefix, return ranked bounded candidates, suppress a high-weight entry, rebuild to refill the list, keep Beta's label separate, and verify canonical equivalence for a composed accent. Execution used CPython 3.13.11. There is no deployed search engine, browser request race, persistence, or multilingual relevance benchmark in this fixture.

A generation is a complete built index version. The example publishes it through one serialized dictionary assignment. A production implementation needs a safe snapshot/publication mechanism for concurrent readers and retained source data for rebuilding. A partial in-place rebuild can expose inconsistent top lists across prefixes.

## 5.5.12.4 Choose the index from vocabulary size and update rate

For a small curated vocabulary, a trie or sorted list with prefix bounds can be sufficient. A compressed finite-state representation can reduce memory for a large static vocabulary; a search engine's completion feature may provide that engineering. Elasticsearch 8.19 documents distinct completion, term, and phrase suggesters with their own constraints. Our trie is not an implementation of those internals or a current-version client example.

Assume 10,000 active search sessions emit five keystroke requests per second: 50,000 suggestion requests per second before client cancellation or debouncing. **Debouncing** waits briefly after input activity before sending, reducing abandoned prefixes; it changes UI timing, not server authorization. Client responses also need a request generation so an old “ca” response does not overwrite the newer “cach” result.

Caching popular prefixes helps only when the key includes the audience and index/ranking generation required by the policy. Raw query logs can contain secrets or personal data; collection and vocabulary promotion need explicit access and retention rules. Popularity is also attackable: accepting unlimited user-submitted phrases lets an attacker poison high-ranked suggestions.

## 5.5.12.5 Evaluate usefulness and recovery separately

Measure acceptance or click-through carefully alongside bad-suggestion rate, latency by prefix length, underfill after filtering, and vocabulary freshness. A fast top-k that surfaces private or misleading text is not successful. Held-out prefix/completion pairs can test ranking changes before publication, with separate cases for rare terms and normalization.

If a new generation is defective, routing back to an older one may restore relevance but also resurrect suppressed labels unless the current suppression/eligibility gate remains independent. Keep the authoritative approved vocabulary and generation metadata so rebuilding is reproducible; a memory snapshot alone should not become the only source.

## 5.5.12.6 Try truncating before authorization

A global node keeps only Beta's three highest-weight suggestions, while Acme has lower-weight allowed labels. Filtering those three for Acme returns nothing. Does a faster filter fix the result?

No. The allowed candidates were discarded earlier. Partition by authorized audience, retain enough candidates with a correct fallback, or use a query method that evaluates permission while finding the answer.

For another exercise, update only the full-word node after a weight change. The `ca` ancestor still carries its old top list. Either update every affected ancestor under a safe protocol or publish a complete rebuilt generation.

Autocomplete is fast because it remembers work before the user asks. The remembered candidates must still belong to the right audience and generation, or the shortcut becomes a very efficient way to reveal the wrong words.

## Sources

- [Python 3.13 Unicode database](https://docs.python.org/3.13/library/unicodedata.html) — Canonical normalization APIs used in the executed fixture.
- [Elasticsearch 8.19 suggesters](https://www.elastic.co/guide/en/elasticsearch/reference/8.19/search-suggesters.html) — Version-pinned distinctions between completion, term, and phrase suggestions; no Elasticsearch deployment tested.
- [OWASP Multi Tenant Security](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) — Audience isolation and preventing derived-data/cache leakage.

Verified on: 2026-12-15

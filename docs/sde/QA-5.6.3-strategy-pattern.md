<a id="topic-5-6-3"></a>
# 5.6.3 Strategy pattern

An employee asks Guide how annual leave works; the most relevant handbook passage should come first. A release engineer asks what changed today; the latest revision may matter more. If retrieval embeds both policies in a growing chain of mode checks, every new ranking idea edits the same orchestration. We need to change how candidates are ordered while keeping the surrounding operation stable.

## 5.6.3.1 Separate policy from the work around it

A **strategy** is a replaceable algorithm for one decision in an operation. Here that decision is candidate ordering. A **candidate** is a document result eligible for consideration, with a key, a relevance score, and a revision number. Scores and revisions are illustrative integers in this fixture, not measured model quality or wall-clock dates.

We start after authorization has produced an eligible set. Strategies may reorder that set; they must not broaden it or fetch arbitrary private documents. Tenant and revision eligibility remain the responsibility of the boundary described in [5.5.15](QA-5.5.15-enterprise-assistant.md#topic-5-5-15). Making an algorithm replaceable must not make a security decision optional.

For two candidates, handbook has relevance 9 and revision 2; release has relevance 6 and revision 7. A request for one relevance-ranked result should produce handbook. The same request with a newest-first policy should produce release. These different outputs are the required behavior, not evidence that either policy is universally better.

## 5.6.3.2 Derive each ordering before wiring it in

The partial relevance strategy is:

```python
def relevant(items):
    return sorted(items, key=lambda item: (-item.relevance, item.key))
```

`sorted` produces a new list, leaving the input ordering untouched. Its `key` function computes a comparison value for each item. The anonymous function introduced by `lambda` yields a tuple: negative score first, document key second. Since smaller tuple values sort first, score 9 becomes -9 and precedes -6. The key breaks score ties deterministically. Without that tie rule, source order could change a tied result across runs.

The newest strategy replaces only the first comparison component with `-item.revision`. Revision 7 becomes -7 and wins over -2. In a real multi-document corpus, per-document revision counters are not necessarily comparable freshness measures. This hypothetical fixture deliberately treats the numbers as a common release sequence; use a defined publication instant or global version when the product requires cross-document recency.

## 5.6.3.3 Keep shared validation outside the strategy

The surrounding operation is developed by this partial method:

```python
if type(limit) is not int or limit < 0:
    raise ValueError("limit must be a nonnegative integer")
return self.rank(tuple(candidates))[:limit]
```

A negative slice would silently mean “all but the last few results,” so rejecting negative limits prevents a misleading success. The exact type test also rejects booleans, which Python otherwise treats as integers. Converting input to a tuple gives the supplied policy a stable sequence container. It does not deeply freeze arbitrary contained objects; the `Candidate` data class separately prevents ordinary attribute assignment to its fields.

The final `[:limit]` keeps the first requested results. At zero it yields an empty list; a limit larger than the candidate count simply returns all available candidates. Sorting costs O(n log n) comparisons for n candidates in the usual bound, while materializing candidates and results costs O(n) space. For a huge corpus and small result count, retrieval-side filtering and a bounded top-k algorithm may be a better boundary than sorting everything in application memory.

## 5.6.3.4 Choose the policy at an understandable boundary

```text
authorized candidates -> selected ranker -> result limit
```

Construct `Retriever(relevant)` for one operation and `Retriever(newest)` for the other. Reusing one mutable retriever and changing its policy field between concurrent requests would create a new race; separate request-scoped configuration avoids that ambiguity here. A stateless function is sufficient for each algorithm. A strategy object becomes useful when the algorithm has validated configuration or an explicit resource lifetime.

An ordinary `if` is also reasonable for two stable local choices. Strategy earns its place when the algorithm varies independently, needs isolated tests, or is selected by trusted configuration. Do not build a plugin framework merely to avoid one conditional.

## 5.6.3.5 Run the two requests

Python 3.13 standard library is sufficient. The saved file checks both orderings, empty inputs, zero limits, invalid limits, and the original input order. It does not call a vector database or assess retrieval quality.

Runnable file: [retrieval_strategy.py](code/5.6.3/retrieval_strategy.py). From `docs/sde`, run `python code/5.6.3/retrieval_strategy.py`. The complete file is reproduced below.

```python file=retrieval_strategy.py
"""Interchange ranking policy over an already authorized candidate set."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    key: str
    relevance: int
    revision: int


def relevant(items):
    return sorted(items, key=lambda item: (-item.relevance, item.key))


def newest(items):
    return sorted(items, key=lambda item: (-item.revision, item.key))


class Retriever:
    def __init__(self, rank):
        self.rank = rank

    def retrieve(self, candidates, limit):
        if type(limit) is not int or limit < 0:
            raise ValueError("limit must be a nonnegative integer")
        return self.rank(tuple(candidates))[:limit]


if __name__ == "__main__":
    candidates = (Candidate("handbook", 9, 2), Candidate("release", 6, 7))
    assert [c.key for c in Retriever(relevant).retrieve(candidates, 1)] == ["handbook"]
    assert [c.key for c in Retriever(newest).retrieve(candidates, 1)] == ["release"]
    assert Retriever(relevant).retrieve(candidates, 0) == []
    assert Retriever(newest).retrieve([], 5) == []
    for bad in (-1, True, 1.5):
        try:
            Retriever(relevant).retrieve(candidates, bad)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid limit accepted")
    assert candidates[0].key == "handbook"
    print("two ranking strategies, limits, and unchanged input passed")
```

## 5.6.3.6 Try changing the tie rule

Exercise: add a second handbook-like candidate with relevance 9 and key `archive`. Predict the relevance winner at limit one. Then explain why a ranking strategy that inserts an unrelated high-scoring document violates its intended role.

Solution: `archive` sorts before `handbook` because the scores tie and the string key is ascending. Inserting an unrelated document changes the authorized candidate set rather than merely ranking it. Keep access filtering outside this variation point, and test each strategy for preserved membership when introducing third-party implementations.

A strategy makes one algorithmic choice explicit. Its value comes from preserving everything the surrounding operation must still guarantee while that choice changes.

## Sources

- [A Tour of the 23 GoF Design Patterns](https://cmu-17-214.github.io/s2023/slides/21-design-patterns-tour.pdf) — Carnegie Mellon University, 2023; pattern intent and participant relationships, supporting the distinction developed in this lesson.
- [Python 3.13 Classes](https://docs.python.org/3.13/tutorial/classes.html) — Objects holding replaceable collaborators; this example chooses functions instead of an inheritance tree.
- [Python 3.13 Data Classes](https://docs.python.org/3.13/library/dataclasses.html) — Generated record initialization and frozen field-assignment behavior.

Verified on: 2026-12-15

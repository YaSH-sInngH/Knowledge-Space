<a id="topic-5-3-14"></a>
# 5.3.14 Inverted-index search (concept)

A Guide user remembers that a document discussed “cache eviction” but does not know its title. Looking up a document ID through a B-tree cannot answer that question directly. Scanning every document's bytes can, but repeats nearly the same word-finding work for every search. We can perform that work once when a revision is indexed, then keep a route from a word to the revisions containing it.

## 5.3.14.1 Reverse the direction of lookup

The ordinary document view maps a document to its text. An **inverted index** maps a term to the documents containing it. A **term** is an indexed unit produced by text analysis; a **posting** records a document occurrence for that term. A postings list collects those occurrences, often in document-ID order.

Guide's tiny corpus has three internal IDs. ID 1 means Acme document 7 revision 1, containing “cache eviction.” ID 2 means Acme document 7 revision 2, containing “cache invalidation.” ID 3 means Beta document 7 revision 1, containing “cache eviction.” Internal IDs are index addresses, not substitutes for tenant-qualified revision identity.

```text
cache        -> [1, 2, 3]
eviction     -> [1, 3]
invalidation -> [2]
```

A query requiring both `cache` and `eviction` asks for the intersection: IDs appearing in both lists. The index avoids reopening all three documents to discover those words. It does not yet rank the matches or decide whether a user may read them.

Text analysis must match between indexing and querying. Lowercasing “Cache” to `cache` is one simple normalization. Language-aware tokenization, stemming, accents, punctuation, and identifiers such as `HTTP/2` require deliberate rules. Our example uses ASCII letters and digits only; it is not a multilingual analyzer.

## 5.3.14.2 Walk the two lists rather than restarting searches

Keep a pointer `i` into the first sorted list and `j` into the second. Compare the pointed-to IDs. If equal, retain the ID and advance both. If the left ID is smaller, advance only the left pointer: that smaller value cannot match the right list's current or later values. The symmetric argument advances the right pointer when it is smaller.

For `[1, 2, 3]` and `[1, 3]`, the first comparison retains 1 and moves both pointers. Now 2 is less than 3, so only the first pointer moves. The next comparison retains 3. Both pointers have made progress, and one list is exhausted. The result is `[1, 3]`.

The core loop is:

```python
if left[i] == right[j]:
    result.append(left[i])
    i += 1
    j += 1
elif left[i] < right[j]:
    i += 1
else:
    j += 1
```

Every path advances at least one pointer, which explains termination. Advancing both pointers on every mismatch would skip possible matches: with `[1, 3]` and `[2, 3]`, discarding both first elements happens to work, but `[1, 2]` and `[2, 3]` would lose 2. The safe move follows from which sorted value is smaller.

With lists of lengths m and n, there are at most m+n pointer advances, so this merge takes linear time in their combined lengths. For a multi-term AND query, intersecting shorter lists first can reduce intermediate results. OR queries use a union instead; a phrase query needs positions because containing both words does not prove they are adjacent.

## 5.3.14.3 A match is still only a candidate

Save the complete Python 3.13 concept model as `inverted_search.py`. It builds postings in sorted internal-ID order, intersects them, then applies the modeled serving gate.

Runnable file: [inverted_search.py](code/5.3.14/inverted_search.py). Run from `docs/sde` with `python code/5.3.14/inverted_search.py`. The complete file is reproduced below.

```python file=inverted_search.py
import re
from collections import defaultdict

def terms(text):
    return set(re.findall(r'[a-z0-9]+', text.lower()))

def intersect(left, right):
    i = j = 0
    result = []
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            result.append(left[i])
            i += 1
            j += 1
        elif left[i] < right[j]:
            i += 1
        else:
            j += 1
    return result

# Internal integer IDs map to full, immutable document identities.
docs = {1: (('Acme', 7, 1), 'cache eviction'),
        2: (('Acme', 7, 2), 'cache invalidation'),
        3: (('Beta', 7, 1), 'cache eviction')}
postings = defaultdict(list)
for internal_id, (_, text) in sorted(docs.items()):
    for term in terms(text):
        postings[term].append(internal_id)
assert postings['cache'] == [1, 2, 3]
assert postings['eviction'] == [1, 3]
assert intersect([1, 2, 3], [1, 3]) == [1, 3]
assert intersect([1, 3], [2, 3]) == [3]
assert intersect([], [1]) == []
# Eligibility is a model of an authoritative final gate, not index metadata.
eligible = {('Acme', 7, 2), ('Beta', 7, 1)}
candidates = intersect(postings['cache'], postings['eviction'])
allowed = [docs[n][0] for n in candidates
           if docs[n][0][0] == 'Acme' and docs[n][0] in eligible]
assert candidates == [1, 3] and allowed == []
assert not postings.get('unknown', [])
print('postings, pointer intersection, tenant and revision filtering passed')
```


`defaultdict(list)` creates an empty list when a term first appears. Converting each document's terms to a set prevents repeated words from appending the same document twice in this Boolean-presence model. `sorted(docs.items())` ensures the postings are ordered before pointer intersection relies on that property.

The raw result `[1, 3]` contains Acme's superseded revision and Beta's current revision. Neither is an eligible Acme result: ID 1 fails current revision eligibility and ID 3 fails tenant scope. The final allowed list is empty. This is a useful outcome, not an indexing bug. Returning a relevant forbidden source would be worse than returning no result.

All assertions were executed with Python 3.13.11. Eligibility is represented by a set to expose the decision, not by a claim that an asynchronously updated search index is authoritative. In Guide, check current eligibility before content enters model context; stale index entries can remain candidates without becoming allowed sources.

## 5.3.14.4 Grow the index without pretending it is the authority

Large engines compress postings and organize updates so indexing does not rewrite the entire corpus for each document. Deletions and revisions can take time to become absent from search results. Treat refresh timing as a documented product behavior, and retain the final authorization boundary independently.

Ranking asks another question: which eligible candidates are most useful? Term frequency, rarity across the corpus, and document length can inform lexical scoring; this lesson's Boolean index does not implement ranking. Semantic vector retrieval can find related wording without exact term overlap, but has its own representation and evaluation issues. Combining retrieval methods still requires current source permission and a way to measure answer usefulness.

PostgreSQL's generalized inverted index, GIN, is one documented implementation family used for full-text search. Its existence does not mean our Python dictionary reproduces GIN's storage, concurrency, or ranking. [5.3.8](QA-5.3.8-indexing.md#topic-5-3-8) supplied the broader principle: choose an access structure for the actual query and verify its use.

## 5.3.14.5 Try the query that needs more information

Add “eviction cache” as a document and search for the phrase “cache eviction.” Would our intersection exclude it?

No. Presence lists contain no order or position. Store term positions and verify adjacent offsets, or use a search engine's documented phrase mechanism. The current structure answers AND, not phrase order.

For a second exercise, delete Acme revision 1 from the eligibility set while leaving its postings. The search candidates remain unchanged but the allowed result stays empty. This separation explains how a stale index can coexist with a correct serving gate, provided the gate actually runs before private bytes are used.

An inverted index turns a repeated scan into a path from words to candidates. Search becomes safe and useful only when candidate discovery is followed by the current identity, eligibility, and relevance decisions the index alone cannot supply.

Verification limitation: the Stanford chapter’s indexed primary-source excerpts were available and support the merge algorithm, but direct HTML and PDF retrieval failed from this environment. PostgreSQL documentation was retrieved directly.

## Sources

- [Introduction to Information Retrieval: Boolean retrieval](https://nlp.stanford.edu/IR-book/pdf/01bool.pdf) — Manning, Raghavan, and Schütze’s account of postings and merge intersection; original textbook chapter.
- [PostgreSQL 18 text-search indexes](https://www.postgresql.org/docs/18/textsearch-indexes.html) — GIN as an inverted-index implementation for full-text search; distinct from this Python model.

Verified on: 2026-12-15

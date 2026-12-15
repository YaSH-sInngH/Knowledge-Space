<a id="topic-5-3-4"></a>
# 5.3.4 Caching layers, eviction, and invalidation

Guide reads Acme document 7 repeatedly. Retaining its text avoids fetching the same bytes, so the first cache looks easy. Then an editor publishes revision 2 while a slow reader is still fetching revision 1. The editor deletes the cached entry; the slow reader finishes afterward and puts the old text back. We need to understand what the cache remembers before choosing where to place it.

## 5.3.4.1 Separate the copy from the fact it represents

A cache stores a reusable result so a later operation can avoid work. Its **key** identifies which question that result answers. `document:7` is already insufficient: Acme and Beta can both own document 7. `(tenant, document, revision)` identifies immutable content more precisely, while “which revision is current?” remains a separate mutable question.

[4.5.1](QA-4.5.1-cache-aside.md#topic-4-5-1) developed cache-aside: look in the cache, fetch from the authority on a miss, then fill the cache. Our new problem concerns the interaction between layers and concurrent fills. A process-local cache avoids a network hop but each process has its own copy. A shared cache lets processes reuse one another's fills but adds a service dependency. An edge cache can avoid the application entirely, making its identity and authorization rules especially consequential.

```text
request -> process cache -> shared cache -> authoritative data
            local copy      shared copy      current facts
```

That diagram is a possible lookup path, not a requirement to install three caches. Every layer adds another place where old results can survive. Cache only work whose avoided cost and reuse justify that extra state.

## 5.3.4.2 Follow the late fill

Trace a naïve mutable key, `('Acme', 7)`. Reader R misses and starts fetching revision 1. Writer W commits revision 2 and deletes the key. R then stores revision 1. Deleting after the database write was sensible, but it did not cancel R's earlier read. A database commit and a cache deletion are not one transaction merely because the application executes them consecutively.

One response is to give immutable content immutable identity. The reader remembers which revision it fetched and fills that revision's key. It must still obtain an authoritative current revision and current permission before choosing the content it may use. A late revision-1 fill can then waste space without answering a revision-2 lookup.

The consequential lookup becomes:

```python
revision = current[tenant, document]
key = (tenant, document, revision)
```

`current` models the authoritative selection of a revision. `key` remembers that selection, so a later change cannot silently turn old bytes into the new revision. If `current` itself is cached, its freshness becomes an additional contract. Versioned content keys do not magically make a stale “current revision” pointer fresh.

Here is a complete interleaving model for Python 3.13. Save it as `cache_race.py`. The comments mark simulated operations, not actual concurrent threads or a deployed cache.

Runnable file: [cache_race.py](code/5.3.4/cache_race.py). Run from `docs/sde` with `python code/5.3.4/cache_race.py`. The complete file is reproduced below.

```python file=cache_race.py
current = {('Acme', 7): 1}
cache = {}
immutable = {('Acme', 7, 1): 'old text', ('Acme', 7, 2): 'new text'}

def read_content(tenant, document):
    # Model an authoritative current-revision read, not cached permission.
    revision = current[tenant, document]
    key = (tenant, document, revision)
    if key not in cache:
        cache[key] = immutable[key]
    return cache[key]

captured_revision = current['Acme', 7]  # slow reader begins
current['Acme', 7] = 2                # writer commits
cache.pop(('Acme', 7, 1), None)       # invalidation
cache['Acme', 7, captured_revision] = immutable['Acme', 7, captured_revision]
assert ('Acme', 7, 1) in cache        # late fill happened
assert read_content('Acme', 7) == 'new text'
assert ('Beta', 7, 2) not in cache
print('late old fill cannot satisfy current revision lookup')
```


The executed assertion confirms that an old fill survives but does not satisfy the current revision lookup. It does not establish production ordering, replication freshness, or deletion enforcement. Guide must still check authoritative source eligibility before giving text to a model; otherwise a cached deleted revision could be used despite correct byte identity.

## 5.3.4.3 Running out of space is a different problem

An **eviction** removes entries to recover capacity. An **invalidation** removes or supersedes entries because their answers are no longer usable. A **time to live**, or TTL, bounds how long an entry may remain eligible under an expiry rule. Eviction is about space; invalidation is about meaning; TTL can bound some stale reuse but cannot make a wrong key safe.

| Decision | Question answered | Guide example |
|---|---|---|
| Eviction | What should leave under memory pressure? | Discard cold revision text |
| Expiry | Has this entry exceeded its lifetime? | Refresh a five-second pointer |
| Invalidation | Did a relevant fact change? | Stop selecting revision 1 |

Least recently used, or LRU, favors entries accessed recently. Least frequently used, or LFU, favors entries used often. These are estimates of future usefulness, not correctness mechanisms. Redis documents approximate implementations of these policies; an exact ordered Python list should not be presented as Redis's implementation. Entry count also differs from memory size: a thousand tiny pointers can cost less than one large document.

A cache hit means a reusable entry was found. A high hit ratio can still hide a terrible design if the cached answers are unauthorized or if misses overload the authority. Instrument hit and miss latency, bytes retained, evictions, and origin load together.

## 5.3.4.4 A cold cache changes the load, not just the latency

Suppose a process restart removes a hot entry. A hundred simultaneous misses may all start the same fetch. This **cache stampede** is duplicated origin work caused by concurrent misses or synchronized expiry. A single-flight mechanism lets one fetch proceed while other callers wait for its result. That introduces a new question: how long may they wait if the fetch fails?

Use bounded waiting and an explicit failure policy. Adding random variation to TTLs can spread expirations, but cannot coordinate all misses for one hot key. Serving an old answer during refresh may be acceptable for a public help page. It may be unacceptable for revoked tenant content. Name which data may be stale before applying a generic stale-serving policy.

For HTTP caches, the protocol directives also differ: `no-store` prohibits storing the response, while `no-cache` requires validation before reuse. They are not interchangeable synonyms for disabling caching. Shared-cache rules for authenticated responses need deliberate configuration rather than an assumption that a URL uniquely identifies all users' results.

## 5.3.4.5 Try a second cache layer

Add a process-local dictionary keyed only by `(tenant, document)` above the versioned shared cache. After one read, publish revision 2. Will the versioned shared cache prevent old text from being returned?

No. The local layer can return before the current revision is consulted. Every serving layer must preserve the relevant identity and eligibility rules. Either version the local lookup after choosing the current revision, invalidate it with a reliable bound, or explicitly accept its stale behavior for data where that is allowed.

As a follow-up, predict what happens if eviction deletes every cached entry. Correct answers should still be reconstructible from the authority. If removal loses the only copy of an accepted revision or job, that component is storing primary state and requires a durability design rather than a cache label.

Caching makes repeated work cheap by keeping another answer nearby. The engineering task is deciding exactly which question that answer still answers after the world changes.

## Sources

- [Redis key eviction](https://redis.io/docs/latest/develop/reference/eviction/) — Memory pressure, eviction policies, and approximate LRU/LFU behavior.
- [HTTP Caching, RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html) — HTTP cache reuse and directive semantics; June 2022.

Verified on: 2026-12-15

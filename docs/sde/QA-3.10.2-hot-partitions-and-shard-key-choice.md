<a id="topic-3-10-2"></a>
# 3.10.2 Hot partitions and shard-key choice

The document service distributes roughly the same number of rows to four database placements. Three are quiet while the fourth queues requests. The largest customer owns no more stored documents than many others, but generates most of the activity. Balancing bytes solved a different problem from balancing work.

This hypothetical service needs a placement key that accounts for its busiest operations. We will first route whole tenants together, then distribute their documents, and finally make one document hot enough to expose the limit of hashing.

## 3.10.2.1 Count demand at the boundary that can saturate

A hot partition or shard receives more work than its assigned resources can comfortably serve. The cause can be request frequency, expensive operations, write contention, large objects, or an uneven data footprint. A shard key is the field or field tuple the routing/placement design uses to assign data to a shard.

Our model has 101 tenants with 100 documents each. A simple stable integer rule assigns tenant `t` to placement `t % 4`. Stored row counts are 2,600, 2,500, 2,500, and 2,500—close enough to appear balanced.

In the simulated observation window, tenant 0 makes 8,000 requests across its 100 documents. Each of the other 100 tenants makes 20 requests. That is 10,000 requests total. Tenant routing puts 8,500 on placement 0 and only 500 on each other placement.

| Placement | Stored rows | Tenant-routed requests |
|---|---|---|
| 0 | 2,600 | 8,500 |
| 1 | 2,500 | 500 |
| 2 | 2,500 | 500 |
| 3 | 2,500 | 500 |

For a purely hypothetical capacity of 3,000 equal-cost request units per placement per window, total capacity would be 12,000, above demand. Placement 0 still exceeds its individual budget. Idle capacity elsewhere does not help unless work can actually reach it.

These units are modeling assumptions, not measured database throughput. Real requests have unequal cost, and a hot row's lock contention can dominate even when aggregate CPU looks available. Inspect per-key and per-placement request cost, queueing, bytes, and contention alongside row counts.

## 3.10.2.2 Preserve locality when it carries important operations

Tenant placement has a real benefit. Documents, jobs, and a tenant's account can be colocated: stored on the same database placement. A tenant-scoped join or credit-and-job transaction can then remain local if the related tables follow the same routing rule.

A tenant key also matches many authorization and request shapes. A caller specifying the tenant can find the placement without searching every shard. That is routing convenience, not authorization; the database query and application must still enforce the caller's permitted tenant and document.

The weakness appears when one tenant's demand exceeds one placement's practical capacity. Moving that whole tenant can isolate it from neighbors, but cannot divide its own workload among several placements. A single exceptionally large customer may need a different key granularity or a dedicated capacity strategy.

High cardinality means many distinct key values. It creates more possible distribution units but does not prove equal demand. One of a million keys can still dominate traffic. Conversely, a low-cardinality state such as `ready/failed/processing` is often a poor sole distribution key in a design that routes each such value to one placement.

## 3.10.2.3 Split the tenant's documents with a stable calculation

Suppose most requests fetch or update a known document. We can route by `(tenant_id,document_id)` instead of tenant alone. The fixture uses a fixed SHA-256 digest and maps its first eight bytes to one of four placements:

```python
key=f'{tenant}:{document}'.encode('ascii')
return int.from_bytes(sha256(key).digest()[:8],'big')%NODES
```

This is the core fragment of `document_route` below. The byte encoding is unambiguous for our nonnegative integer fixture IDs. `digest` returns bytes; `int.from_bytes(...,'big')` interprets the selected bytes in a consistent order. Modulo maps the resulting integer to a placement index.

Do not substitute Python's ordinary string `hash` as a persistent cross-process placement contract: string/byte hashes are randomized across normal interpreter runs. A routing function needs a versioned, agreed encoding, hash, bucket interpretation, and key scope. The example's digest is used for deterministic routing, not authentication.

With this mapping, request counts become 2,335, 2,184, 2,815, and 2,666. All fit the hypothetical 3,000-unit budget for this particular equal-cost model. Hashing did not guarantee perfect balance; it made this document-distributed workload sufficiently spread in the simulation.

```text
tenant-only:     tenant 0 -> placement 0

per document:    tenant 0/doc 1 -> one placement
                 tenant 0/doc 2 -> another possible placement
                 ...          -> several placements
```

The exact mapping is intentionally left to the executed function. The diagram shows the changed distribution unit, not a promise that adjacent IDs land on different nodes.

## 3.10.2.4 Pay for the operations that no longer stay local

A point lookup that knows tenant and document can calculate one placement. A query listing every document in tenant 0 now needs several placements or a separately maintained index/projection. The simulation confirms that tenant 0's documents span all four.

This is fan-out: one logical operation sends work to multiple destinations. The caller must combine results, bound concurrency, handle partial failure, and preserve pagination/order semantics. A tenant-wide count cannot be assumed current and atomic merely because each shard returns a local count.

A related job should usually follow the document's key if local document/job operations are important. A tenant-wide credit balance cannot simply be copied into every shard and independently decremented without changing the invariant. [3.10.3](QA-3.10.3-cross-shard-operations.md#topic-3-10-3) develops the consequences when related operations cross the new boundary.

Calculated suffixes or buckets can split a logical time/tenant key when the suffix is reconstructible from a known item. Random suffixes can spread writes too, but a later point lookup needs the suffix or a directory. Reading the entire original logical group often requires querying all relevant suffixes and merging results. AWS documents these trade-offs for DynamoDB; our Python mapping is a separate teaching model, not a DynamoDB implementation.

Time-range placement has a similar trap. If every new write falls into the current time range, historical partitions can be balanced while the newest one stays hot. Combining time with a bucket can spread current writes, but changes the lookup and retention design. Choose the full workload, not the one query easiest to optimize.

## 3.10.2.5 Make one document hot and watch hashing stop helping

Now all 8,000 high-volume requests target tenant 0/document 7. Every deterministic point-key route sends that key to the same placement. The test confirms one node still receives all 8,000 requests, regardless of the uniform-looking hash function.

Adding placements does not split one indivisible authoritative key automatically. For read-heavy immutable or tolerably stale content, caching or read replicas may help, with the freshness rules from Chapter 3.9. For appendable work, spreading independent events across subkeys can help if the aggregate's consistency contract permits it. A contended single balance or ordered mutation stream needs a design for that serialized authority.

This separates a hot shard caused by many movable keys from a hot key caused by one shared object. Rebalancing may improve the former. The latter may require changing the operation, sharing reads, batching, or redesigning the invariant rather than merely choosing a more fashionable hash algorithm.

Changing the routing function itself also requires moving data and coordinating readers/writers. Replacing modulo four with modulo five is not an online migration procedure. [3.10.4](QA-3.10.4-rebalancing.md#topic-3-10-4) will preserve ownership while placements change.

## 3.10.2.6 Execute the distribution model

This standard-library-only script was executed with CPython 3.13.11. It creates no database, sends no network requests, and measures no throughput. Save as `hot_key_check.py`, then run `python3.13 hot_key_check.py`.

`rows` models stored entities; `requests` models equal-cost demand in one window. `loads` counts assignments separately so storage balance cannot masquerade as workload balance. The final hot-object test changes only which document receives the whale tenant's activity.

```python file=hot_key_check.py
from collections import Counter
from hashlib import sha256

NODES=4

def tenant_route(tenant,document):
    return tenant%NODES


def document_route(tenant,document):
    key=f'{tenant}:{document}'.encode('ascii')
    return int.from_bytes(sha256(key).digest()[:8],'big')%NODES


def loads(items,route):
    counted=Counter(route(tenant,document) for tenant,document in items)
    return [counted[n] for n in range(NODES)]


rows=[(tenant,doc) for tenant in range(101) for doc in range(100)]
requests=[(0,i%100) for i in range(8000)]
requests += [(tenant,i) for tenant in range(1,101) for i in range(20)]
assert len(requests)==10000
row_load=loads(rows,tenant_route)
tenant_load=loads(requests,tenant_route)
document_load=loads(requests,document_route)
assert row_load==[2600,2500,2500,2500]
assert tenant_load==[8500,500,500,500]
assert sum(document_load)==10000 and max(document_load)<3000
hot_object=[(0,7)]*8000
assert max(loads(hot_object,document_route))==8000
whale_locations={document_route(0,doc) for doc in range(100)}
assert len(whale_locations)==4
assert tenant_route(0,1)==tenant_route(0,99)
print('row counts by tenant placement',row_load)
print('request counts tenant/document placement',tenant_load,document_load)
print('same hot document still routes 8000 requests to one node; whale tenant spans4 nodes after document hashing')
```

The executed calculations confirmed nearly balanced storage, tenant-routed demand 8,500/500/500/500, and document-routed demand 2,335/2,184/2,815/2,666. Tenant 0 spanned four placements under document routing, while one hot document still concentrated 8,000 requests.

No database saturation, provider adaptive capacity, network cost, cache hit rate, transaction contention, or actual DynamoDB/Citus cluster was tested. The illustrative 3,000-unit budget is not a provider limit or benchmark result.

## 3.10.2.7 Try deciding what should move together

The service usually edits a document and creates its processing job atomically. It only occasionally produces a cross-tenant report. Which relationship should carry more weight in the initial placement key?

The frequent correctness-sensitive operation is strong evidence for colocating document and job. The occasional report can be a deliberate fan-out or analytical projection, with its freshness and operating budget defined. This is a workload argument, not a universal rule that reports never matter.

For an investigation variation, keep row counts fixed but assign ten times the request cost to one tenant's document updates. Recompute demand using weighted cost rather than request count. Explain why balanced calls can still overload a placement and which measurement would reveal the difference in a real service.

A useful shard key makes the operations that must stay together local while exposing enough independent work to distribute. Balance is a property of demand and invariants over time, not a property of row counts or hash names alone.

## Sources

- [Amazon DynamoDB: Partition Key Design](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-design.html) — access-pattern and workload distribution considerations; no provider quota is adopted by this simulation.
- [Amazon DynamoDB: Write Sharding](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/bp-partition-key-sharding.html) — random/calculated suffixes and read fan-out trade-offs.
- [Citus 13.0: Choosing Distribution Column](https://docs.citusdata.com/en/stable/sharding/data_modeling.html) — tenant/entity locality and colocated operations; documentation inspected, not cluster-executed.
- [Python 3.13: hashlib](https://docs.python.org/3.13/library/hashlib.html) — deterministic SHA-256 digest API used by the model.
- [Python 3.13: object.__hash__](https://docs.python.org/3.13/reference/datamodel.html#object.__hash__) — randomized string/byte hashing and process-stability caveats.

Verified on: 2026-12-12

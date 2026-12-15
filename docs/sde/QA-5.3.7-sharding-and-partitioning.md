<a id="topic-5-3-7"></a>
# 5.3.7 Sharding and partitioning

Guide's read replicas help with reads, but every revision write still reaches one primary. Suppose investigation now shows that the primary's write and storage capacity, rather than a missing index, is the limiting resource. Copying the same history again does not divide that work. We need a way to divide ownership—and a way to find the owner afterward.

## 5.3.7.1 Divide rows without losing their relationships

**Partitioning** divides a logical dataset into pieces. In PostgreSQL, declarative table partitions can remain within one database server; partitioning does not imply multiple machines. **Sharding** commonly means distributing pieces across independently served database nodes. Both require a partitioning key, but they create different operating burdens.

For Guide, start with the queries. A question retrieves one tenant's eligible revisions; an editor updates one tenant's document; a worker records one tenant's ingestion progress. Choosing `tenant_id` as the distribution key can keep those related records together. This is **colocation**: placing data that must cooperate on the same node so the common operation remains local.

```text
request includes tenant
          |
          v
routing directory
    |          |
    v          v
shard 1     shard 2
Acme        Beta
```

A **routing directory** maps a tenant to its current shard. The application still includes tenant predicates within that shard. Knowing the correct machine does not authorize every row on it. Acme and Beta may share a machine while remaining separate security domains.

Hash partitioning assigns ownership using a hash of the key, spreading keys without preserving their natural order. Range partitioning assigns intervals, such as dates, making some range operations and retention changes convenient but potentially concentrating recent writes. Directory routing makes exceptional placement, such as moving a large tenant, explicit at the cost of maintaining that directory.

## 5.3.7.2 Find the tradeoff in a large tenant

Tenant-based distribution makes ordinary Guide operations local. But if Acme becomes half the workload, adding many small tenants to other shards does not split Acme's pressure. This is **skew**: unequal data or traffic distribution. Hashing tenant names does not fix a hot tenant because all its requests still share one key.

Dividing Acme by document can distribute those writes. Now a tenant-wide search or quota check spans multiple owners. A query sent to every shard is **scatter-gather**: dispatch work to several nodes, then combine the results. Its latency depends on the slow participants and its result needs a defined snapshot and merge policy. The extra parallelism is not free.

Cross-shard constraints also become explicit design questions. A uniqueness constraint enforced locally cannot establish global uniqueness if equal keys can land on different owners. A transaction that updates records on two shards needs a documented distributed transaction mechanism or a workflow that tolerates partial progress. Do not call two local commits atomic because one application function issued them.

## 5.3.7.3 Moving a tenant changes more than a map

A directory entry contains both owner and **epoch**, a generation identifying the ownership decision. In the model below, Acme initially belongs to `s1` at epoch 1. We copy its row to `s2`, then publish epoch 2. A caller holding epoch 1 is rejected rather than silently using an obsolete route.

```python
node, epoch = directory[tenant]
if expected_epoch != epoch:
    raise RuntimeError('stale routing epoch')
```

`expected_epoch` represents the routing generation the caller believes it is using. The check makes staleness visible. It does not itself fence an independent old database: a production system must enforce the ownership generation on every relevant write path, including workers and delayed retries.

Here is the complete Python 3.13 routing model. Save as `shard_route.py` and run it directly.

Runnable file: [shard_route.py](code/5.3.7/shard_route.py). Run from `docs/sde` with `python code/5.3.7/shard_route.py`. The complete file is reproduced below.

```python file=shard_route.py
# Directory version changes only after the destination copy is ready.
directory = {'Acme': ('s1', 1), 'Beta': ('s2', 1)}
stores = {'s1': {('Acme', 7): 2}, 's2': {('Beta', 7): 1}}

def read(tenant, document, expected_epoch):
    node, epoch = directory[tenant]
    if expected_epoch != epoch:
        raise RuntimeError('stale routing epoch')
    return stores[node][tenant, document]

assert read('Acme', 7, 1) == 2
# Offline, single-threaded migration: no writes occur during this copy.
stores['s2']['Acme', 7] = stores['s1']['Acme', 7]
directory['Acme'] = ('s2', 2)
try:
    read('Acme', 7, 1)
except RuntimeError:
    pass
else:
    raise AssertionError('stale routing was accepted')
assert read('Acme', 7, 2) == 2
assert read('Beta', 7, 1) == 1
print('tenant-qualified routing and stale epoch rejection passed')
```


The executed fixture proves the specified dictionary routing decisions and epoch rejection. Its migration is intentionally offline and single-threaded, with no writes during copying. It is not a live resharding implementation or evidence of distributed fencing.

Why is that restriction necessary? If Acme changes revision 2 to revision 3 after the copy but before directory publication, `s2` still contains revision 2. A live move needs a consistent starting copy, capture and replay of intervening changes, a controlled cutover, and a way to stop the old owner accepting new writes. Retries must reach the rightful owner without creating duplicate accepted operations. Deleting the old copy belongs after a recovery and retention decision, not immediately after changing one dictionary entry.

## 5.3.7.4 Partition pruning answers a smaller question

A time-partitioned audit table within one PostgreSQL database can avoid reading irrelevant partitions when a query restricts the partition key. This is **partition pruning**. It helps only when the query and bounds let the database exclude pieces. It neither distributes all traffic across machines nor replaces useful indexes inside the selected partition.

Similarly, a sharded deployment can still suffer a slow local query. Verify query plans and capacity first; sharding adds routing, migrations, cross-node failure, and operational complexity that cannot repair an unbounded query by itself. Citus's distribution-column guidance illustrates the same cause-and-effect choice: a tenant key helps when queries and related tables actually follow that tenant boundary.

## 5.3.7.5 Try breaking the locality assumption

An interviewer asks for a globally sorted list of the newest 100 documents across all tenants. Can each shard simply return one newest document?

No. One shard may own all 100 newest documents. Returning up to 100 candidates per shard and merging them can answer a simple static top-100 query, but pagination, concurrent changes, permission filtering, and slow shards still need contracts. The original tenant-local design did not promise this global operation was cheap.

As a second exercise, identify the missing step if a migration copies Acme and immediately updates the directory while writes continue. The destination can miss writes that occurred after the copy. Capturing and applying that interval, plus fencing the former owner at cutover, is what makes the move a consistency problem rather than a file-copy task.

Sharding buys capacity by dividing responsibility. A good key keeps the work that must agree close together, while the routing and migration design explains how that responsibility can safely move.

## Sources

- [PostgreSQL 18 table partitioning](https://www.postgresql.org/docs/18/ddl-partitioning.html) — Range/hash partitioning and pruning within PostgreSQL.
- [Citus distribution-column guidance](https://docs.citusdata.com/en/stable/sharding/data_modeling.html) — Tenant distribution, colocation, and the dependence on query locality; documentation identified as Citus 13.0.

Verified on: 2026-12-15

<a id="topic-5-4-10"></a>
# 5.4.10 Monolith-to-microservices migration: strangler pattern and shared-data dependencies

Guide's document processing and billing live in one application. Ingestion needs different scaling and release timing, so the team moves its HTTP routes into a new service. The cutover appears successful until an old nightly SQL job updates the shared revision table directly. Two applications now disagree about who owns the data. Moving endpoints was the visible change; moving authority was the actual migration.

## 5.4.10.1 Extract for a concrete responsibility

A **monolith** deploys substantial application behavior as one unit. **Microservices** separate selected responsibilities into independently deployed services communicating across process boundaries. Neither term guarantees good module boundaries, operational maturity, or reliability. A well-structured monolith can be easier to operate than a network of tightly coupled services.

Guide's reason for extraction is specific: ingestion needs independent scaling and deployment while preserving accepted revision and authorization semantics. Start by identifying that boundary inside the existing application. If every ingestion change still requires billing-table edits and coordinated releases, introducing HTTP between the modules has not removed the coupling.

The **strangler fig pattern** replaces legacy behavior incrementally behind a stable entry point. A routing layer sends selected traffic to the new implementation while the old one continues serving the remainder. It is a migration strategy, not a requirement to adopt microservices; a replacement module or deployment can also be introduced gradually.

```text
clients -> stable API facade
                |
          +-----+------+
          v            v
      legacy Guide   new ingestion service
```

A **facade** presents the stable external interface and hides which implementation serves it. Keep identity, tenant authorization, idempotency, error contracts, and trace context compatible across both paths. A routing percentage alone cannot preserve those semantics.

## 5.4.10.2 Inventory the data paths the diagram omits

Before routing Acme to the new service, list every reader and writer of its revision and job state. HTTP handlers are only part of that inventory. Workers, scheduled SQL, administrative tools, database triggers, reports, and backfill scripts can all depend on the shared schema.

| Existing dependency | Migration question |
|---|---|
| API acceptance transaction | Where do revision, receipt, job, and outbox now commit? |
| Legacy ingestion worker | Who rejects its delayed writes after cutover? |
| Nightly SQL job | Can it bypass the new service's ownership rule? |
| Tenant membership lookup | Which source decides current permission? |
| Billing/report join | Does extraction require a new query or retained projection? |

Choose one authoritative writer for the data being migrated during each phase. A transitional shared database can be practical, but direct writes by both services create a coordination contract that must be enforced and eventually retired. “Both write the same schema” is not a substitute for ownership.

Moving a former local transaction across service databases also breaks its old atomicity. Guide must not separately commit a receipt in billing and a job in ingestion while continuing to advertise their former all-or-nothing behavior. Preserve the acceptance boundary where possible; otherwise redesign the workflow with the outbox and explicit compensation/reconciliation rules from earlier lessons.

## 5.4.10.3 Copy for comparison before switching authority

Begin with the legacy implementation authoritative. Backfill Acme's data into the new service, then capture committed changes after a known starting boundary. A real backfill needs a snapshot and change position that avoid losing the interval between copying and continuous replication. Re-copying “most rows” and hoping the event stream fills the gaps is not a recovery protocol.

**Shadow reads** evaluate the new implementation without making its result authoritative for the caller. Compare meaningful outputs, latency, and errors while excluding nondeterministic fields appropriately. Do not shadow side-effecting operations as though they were harmless reads: calling two model providers, sending two emails, or issuing two receipts is a real duplicate effect.

Authorization must also remain on the serving path. A correct-looking shadow search result may contain a superseded or forbidden revision. Compare the full eligibility contract, not only the number of returned IDs. Restrict diagnostic capture so private document content does not become migration log data by accident.

## 5.4.10.4 Make the cutover generation explicit

In the model, the owner directory starts as `Acme -> (legacy, 0)` and `Beta -> (legacy, 0)`. A write carries the owner and generation it believes valid:

```python
if self.owner[tenant] != (owner, generation):
    raise RuntimeError('obsolete ownership')
```

The generation remembers a particular authority decision. After Acme moves to `(new, 1)`, an old worker carrying `(legacy, 0)` is rejected. This is the same authority problem developed in [5.3.7](QA-5.3.7-sharding-and-partitioning.md#topic-5-3-7) and [5.3.21](QA-5.3.21-distributed-locks.md#topic-5-3-21), now exposed by service extraction.

The cutover is allowed only after bypass writers are migrated, the pending change list is drained, and the destination projection matches the source. In an online system, those checks and write fencing require a protocol preventing a new write from slipping between “caught up” and ownership publication. The serialized model makes that transition atomic only inside its own local state; it is not proof that independent databases switch atomically.

## 5.4.10.5 Execute the missed-writer and stale-copy cases

Save and run the Python 3.13 model below. It uses deterministic dictionaries, not services or a deployed router. The pending list represents an outbox; an actual implementation must commit publication intent with the authoritative write as in [5.4.3](QA-5.4.3-outbox-pattern-and-enqueue-before-commit-race.md#topic-5-4-3).

Runnable file: [ownership_cutover.py](code/5.4.10/ownership_cutover.py). From `docs/sde`, run `python code/5.4.10/ownership_cutover.py`. The complete file is reproduced below.

```python file=ownership_cutover.py
"""Serialized ownership model, not a live distributed migration."""

class Migration:
    def __init__(self):
        self.owner = {'Acme': ('legacy', 0), 'Beta': ('legacy', 0)}
        self.stores = {'legacy': {('Acme', 7): 1, ('Beta', 7): 1}, 'new': {}}
        self.pending = []
        self.unmigrated_writers = {'nightly_sql_job'}
        self.phase = 'shadow'

    def backfill(self):
        self.stores['new'].update({key: value for key, value in self.stores['legacy'].items()
                                  if key[0] == 'Acme'})

    def write(self, tenant, document, revision, owner, generation):
        if self.owner[tenant] != (owner, generation):
            raise RuntimeError('obsolete ownership')
        self.stores[owner][tenant, document] = revision
        if tenant == 'Acme' and owner == 'legacy':
            # This append models a transactional outbox with the write.
            self.pending.append(((tenant, document), revision))

    def replicate(self):
        for key, revision in self.pending:
            self.stores['new'][key] = revision
        self.pending.clear()

    def cutover(self):
        if self.phase != 'shadow':
            raise RuntimeError('invalid migration phase')
        if self.unmigrated_writers:
            raise RuntimeError('shared-data writers still bypass ownership')
        if self.pending:
            raise RuntimeError('destination is behind')
        source = {k: v for k, v in self.stores['legacy'].items() if k[0] == 'Acme'}
        if self.stores['new'] != source:
            raise RuntimeError('projection differs')
        # One serialized model transition, not a two-system atomic commit.
        self.owner['Acme'] = ('new', 1)
        self.phase = 'cutover'

    def read(self, tenant, document):
        owner, _ = self.owner[tenant]
        return self.stores[owner][tenant, document]


def main():
    migration = Migration()
    migration.backfill()
    migration.write('Acme', 7, 2, 'legacy', 0)
    for remove_dependency in (False, True):
        if remove_dependency:
            migration.unmigrated_writers.clear()  # after the modeled dependency audit
        try:
            migration.cutover()
        except RuntimeError:
            pass
        else:
            raise AssertionError('unsafe early cutover')
    migration.replicate()
    migration.cutover()
    assert migration.read('Acme', 7) == 2
    assert migration.read('Beta', 7) == 1
    try:
        migration.write('Acme', 7, 99, 'legacy', 0)
    except RuntimeError:
        pass
    else:
        raise AssertionError('stale owner wrote after cutover')
    migration.write('Acme', 7, 3, 'new', 1)
    assert migration.read('Acme', 7) == 3
    assert migration.stores['legacy']['Acme', 7] == 2  # blind route rollback is stale
    print('dependency gate, catch-up, tenant cutover, obsolete writer, rollback divergence passed')


if __name__ == '__main__':
    main()
```


Backfill first copies Acme revision 1. A subsequent legacy write advances it to revision 2 and retains a pending change. Cutover initially fails because the nightly bypass writer remains. Removing that dependency is still insufficient: the destination is behind. Replication catches it up; only then does the model switch Acme while Beta remains legacy-owned.

An obsolete legacy write after cutover fails. A new-service write advances Acme to revision 3, leaving the legacy copy at revision 2. This last assertion exposes why a traffic flag is not a complete rollback plan. Redirecting Acme back immediately would serve stale data and could lose new-authority writes.

The file was executed with CPython 3.13.11. It verifies the declared dependency, projection, and ownership decisions. It does not implement live snapshot/CDC coordination, durable distributed fencing, independent writer authentication, or a real traffic rollback. The public dictionaries are inspectable model state, not access-controlled service storage.

## 5.4.10.6 Plan rollback after new writes, not only before them

Before new-authority writes, routing back can be relatively simple if the old implementation remains current and compatible. After new writes, rollback needs reverse replication, replay, a controlled forward recovery, or another verified reconciliation path. Otherwise “rollback” is a data-loss operation disguised as a configuration change.

Deploy schemas and message formats in compatible stages. Old and new readers may coexist, so adding a required field or changing the meaning of a state can break delayed jobs even after HTTP traffic moves. Preserve the relevant event and idempotency identities through the migration; route switching must not make old keys look new.

Use gradual cohorts, such as one tenant, when that matches data ownership. Define stop conditions around correctness, denied unauthorized access, pending-work age, error rate, and resource/cost changes—not merely a green health endpoint. A tenant cutover can still affect shared database locks or connection pools used by other tenants.

Retire the legacy path only after readers, writers, delayed deliveries, recovery tools, and operational ownership have been addressed. Keeping compatibility forever has costs too; name a retirement condition and retain the data needed for recovery under the agreed retention policy.

## 5.4.10.7 Try the apparently reversible feature flag

Acme has written revision 3 through the new service. Someone flips the routing flag back to legacy, whose last replicated revision is 2. Which promise fails even if both services are healthy?

The caller can move backward and later writes may overwrite or ignore revision 3. Health checks show processes respond, not that data authority and recovery are correct. Catch up the chosen destination and enforce a safe ownership transfer before sending writes there.

For another exercise, the nightly SQL job still holds a database credential that can update Acme's rows directly. Does changing every public API route establish single ownership? No. Migrate or restrict that write path at the storage authority. Every path capable of accepting a mutation participates in the ownership contract.

A service boundary becomes real when responsibility for accepting state changes moves with it. The safest migration can explain who owns each write today, how delayed work is refused tomorrow, and how new data survives a decision to change direction.

## Sources

- [AWS: Strangler fig pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/strangler-fig.html) — Incremental routing, coexistence, facade, and migration considerations.
- [Martin Fowler: Strangler Fig](https://martinfowler.com/bliki/StranglerFigApplication.html) — Original author’s explanation of gradual legacy modernization; page dated August 22, 2024.
- [AWS: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — Retaining change publication with local authoritative state; relevant to the modeled replication obligation.

Verified on: 2026-12-15

<a id="topic-5-11-4"></a>
# 5.11.4 write a migration path when constraints change

Guide's first metadata representation no longer supports a required normalized-title lookup efficiently enough. The team builds a new projection and plans to switch reads after copying the rows. During that copy, Acme edits a title and deletes another document. The old copy finishes last and overwrites newer state. “Backfill, then flip a flag” was a list of actions, not yet a safe migration path.

## 5.11.4.1 State what changed and what must remain true

A **migration** changes a representation, implementation, or ownership boundary while existing obligations continue. A **projection** is a derived read representation of authoritative data. **Backfill** builds that representation for historical records; ongoing changes must also reach it. **Cutover** changes which path serves the chosen traffic.

The changed constraint here is a hypothetical requirement for a normalized metadata lookup, with earlier investigation motivating a new read representation. We do not claim the new table is faster: no query-plan or performance comparison is executed in this lesson. The experiment tests the transition protocol that would be needed if the representation were justified.

The invariant remains that a reader must not publish a title from an older source generation or resurrect a logically deleted document. Scope includes tenant plus document; Acme and Beta both have `manual`. These `version` numbers represent metadata changes in this fixture, not a replacement for Guide's immutable content-revision identities.

Keep one authoritative source during the transition. The new projection initially derives from it and cannot independently accept customer edits. Separating reads from ownership transfer makes the first move smaller. Extracting that projection into an independently owned service would add the authority and handoff protocol examined in [5.4.10](QA-5.4.10-monolith-to-microservices-migration-strangler-pattern-and-shared-data-dependencies.md#topic-5-4-10).

## 5.11.4.2 Expand compatibility before redirecting callers

**Expand and contract**, also called parallel change, adds compatibility first, migrates consumers, and removes obsolete paths only after they are no longer needed. For Guide, expand the schema with a projection table and deploy writer generation 2 that updates source and projection together. Existing readers continue using the source.

The two representations in this fixture share one SQLite transaction. Updating both inside that transaction is safe local coordination, not an instruction to make two unrelated network writes and hope both succeed. If the destination later lives in another database, commit source plus outgoing intent atomically, then make destination application idempotent and version-aware.

A **compatibility window** is the period during which old and new software versions must coexist. Writer generation 1 knows only the source table. Writer generation 2 knows both. Old writers can continue changing source during early backfill, but they cannot remain enabled after cutover unless a database-level capture mechanism supplies their missing projection changes. Inventory API servers, workers, importers, support scripts, and delayed jobs before claiming all writers are compatible.

```text
expand schema -> deploy compatible writers -> backfill
                                              |
                            fence bypass writers + reconcile
                                              |
                                 canary reads -> broad reads
                                              |
                                  later contract old paths
```

Each arrow needs entry evidence and a stop condition. One successful copy command does not prove the projection is current, and one canary request does not establish a sustained workload objective.

## 5.11.4.3 Keep an old backfill batch from winning a race

The saved source row contains tenant, document, version, title, and deleted flag. The projection retains the same facts plus `normalized`, produced by `title.casefold()`. That method supports case-insensitive text matching; it is not accent removal or a complete language-independent search design.

Imagine a snapshot captures Acme version 1. A compatible live writer updates Acme to version 2 and projects that new state. When the version-1 batch arrives later, a plain upsert would overwrite version 2. The partial correction is:

```sql
WHERE excluded.version>projection.version
```

SQLite's `excluded` names the proposed inserted row in an upsert. The condition updates the conflicting row only when the incoming version is greater. Equal versions with different meaning raise through an explicit earlier check; an identical equal-version replay changes nothing. This guard is about a trusted per-object version, not an arbitrary client timestamp.

The `wanted` tuple holds the target version, original title, normalized title, and deletion flag. In the complete SQL binding, `*wanted` unpacks those four values after tenant and document, matching the six table columns.

The same rule applies to deletion. A **tombstone** retains the fact that an object was logically deleted. After a version-3 deletion, a late version-1 live row cannot replace it. Physically deleting the projection row too early would remove the version evidence and let an old insert resurrect the object. Tombstone retention must cover the relevant replay and backfill horizon.

## 5.11.4.4 Fence obsolete writers before treating the copy as complete

Beta receives an old-writer update after its version-1 snapshot was copied. Source advances to version 2 while its projection stays at 1. The migration first raises the accepted writer generation to 2, then reconciles current source rows into the projection. Requests from generation 1 now fail before mutation.

`binary_version` is trusted internal deployment metadata in the fixture, not a client-authorized request parameter. A production writer fence must be enforceable for every write path through permissions, an ownership gateway, database mechanisms, or another actual authority. A forgotten script with unrestricted table access can bypass a convention in application code.

The source version and projection write are committed together for compatible writers. This prevents a new accepted change from slipping between a caught-up check and routing publication in the local model. The cutover function also begins a write transaction before checking and switching; it is not a separate optimistic “looks caught up” query followed much later by a flag update.

## 5.11.4.5 Make cutover conditional on semantic equality

For one tenant, the migration compares source and projected keys, versions, titles, normalized values, and deletion flags. It also requires the minimum writer generation to be 2. Counts alone would miss a wrong title or a missing row balanced by an extra row; a maximum copied version can similarly conceal gaps in other objects.

The partial gate is:

```python
if minimum < 2 or actual != expected:
    raise ValueError("writers or projection not ready")
```

Acme can cut over while Beta is still being repaired, which models a tenant-scoped canary. A **canary** is a limited rollout evaluated against a control path before broader exposure. In production, select representative tenants and traffic, compare correctness and useful latency, watch failure/cost changes, and set a bounded observation period. This script toggles deterministic test tenants; it does not run a production canary or collect performance distributions.

Tenant selection is trusted fixture input; a real serving adapter must authenticate the caller and authorize its tenant/object access before this read. The serving path still checks current source availability and compares the selected projection with current source in one read snapshot. This intentionally conservative guard prevents stale private serving in the fixture. It also means the new path has not removed all source reads. If source-read elimination is the performance goal, a later design must provide an equivalent eligibility authority instead of dropping the check casually.

## 5.11.4.6 Write rollback as a data statement, not just a traffic switch

A rollback is safe only if the destination receiving traffic still has all accepted state and can interpret it. In this stage, source remains authoritative and every generation-2 write still updates both tables transactionally. Switching reads back to source therefore preserves edits accepted after cutover. The fixture checks another update after rollback and a later successful recutover.

That does not justify redeploying writer generation 1: it remains fenced because it would stop maintaining compatibility. Nor does the read flag transfer write ownership to the projection. After a future service takes independent writes, routing back to an old stale database needs replay/reconciliation or another planned state transfer, not merely changing a load-balancer rule.

Specify the rollback horizon before destructive cleanup. Keep source representation and compatible code until usage evidence shows no required old readers, delayed jobs, imports, or retained request receipts depend on them. Once schema or authoritative history is removed, recovery may require restoration or forward repair. An honest plan names that point rather than claiming rollback is always instant.

## 5.11.4.7 Define the contract phase and its evidence

For this migration, contract can remove old reader code after all supported readers use the new interface and the observation window passes. Removing source storage is a separate architectural decision: the fixture still uses it as the authoritative write and eligibility boundary. Do not drop it merely because its read traffic is low.

A concrete plan assigns an owner to expansion, compatible deployment, backfill, reconciliation, tenant rollout, rollback, and later cleanup. It records the source snapshot/cursor, failed batches, parity checks, writer inventory, and time-bounded completion criteria. Throttle migration work so copying does not exhaust the production database pool or consume the question latency budget.

If a constraint changes again—perhaps a separate compliance region or independently owned ingestion service—the retained source versions and explicit publication boundary make the next step discussable. They do not make it free. Re-evaluate data residency, authority, retained identity, deletion, backups, and recovery at the new boundary.

## 5.11.4.8 Execute stale copy, deletion, and rollback

Python 3.13 and standard-library SQLite support are sufficient. The saved file creates temporary tables, captures an old copy, writes newer live state, backfills stale rows, refuses Beta's incomplete cutover, fences old writers, repairs and switches, preserves a tombstone, and rolls reads back without losing a later write. It also refuses cutover before old writers are fenced, equal-version conflicting content, and stale expected-version edits. It executes actual local SQL transactions, not independent databases or network routing. The observed runtime was CPython 3.13.11 with SQLite 3.45.1.

Runnable file: [projection_migration.py](code/5.11.4/projection_migration.py). From `docs/sde`, run `python code/5.11.4/projection_migration.py`. The complete saved file follows.

```python file=projection_migration.py
"""Actual local expand/backfill/read-cutover with version guards and reversible routing."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE source(tenant TEXT NOT NULL,document TEXT NOT NULL,version INTEGER NOT NULL,
            title TEXT NOT NULL,deleted INTEGER NOT NULL,PRIMARY KEY(tenant,document));
        CREATE TABLE control(tenant TEXT PRIMARY KEY NOT NULL,
            minimum_writer INTEGER NOT NULL,use_projection INTEGER NOT NULL);
        INSERT INTO source VALUES('acme','manual',1,'Manual',0),
                                 ('beta','manual',1,'Beta manual',0);
        INSERT INTO control VALUES('acme',1,0),('beta',1,0);
        """)


def expand(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TABLE projection(tenant TEXT NOT NULL,document TEXT NOT NULL,
            version INTEGER NOT NULL,title TEXT NOT NULL,normalized TEXT NOT NULL,
            deleted INTEGER NOT NULL,PRIMARY KEY(tenant,document))""")


def snapshot(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT tenant,document,version,title,deleted FROM source").fetchall()


def merge(db, row):
    tenant, document, version, title, deleted = row
    wanted = (version, title, title.casefold(), deleted)
    prior = db.execute("SELECT version,title,normalized,deleted FROM projection "
                       "WHERE tenant=? AND document=?", (tenant, document)).fetchone()
    if prior is not None and prior[0] == version and prior != wanted:
        raise ValueError("same version with different projection meaning")
    db.execute("""INSERT INTO projection VALUES(?,?,?,?,?,?)
        ON CONFLICT(tenant,document) DO UPDATE SET version=excluded.version,
        title=excluded.title,normalized=excluded.normalized,deleted=excluded.deleted
        WHERE excluded.version>projection.version""", (tenant, document, *wanted))


def backfill(path, rows):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for row in rows:
            merge(db, row)


def write(path, tenant, document, title, deleted, binary_version, expected_version):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        minimum = db.execute("SELECT minimum_writer FROM control WHERE tenant=?", (tenant,)).fetchone()[0]
        if binary_version < minimum:
            raise PermissionError("legacy writer fenced")
        changed = db.execute("UPDATE source SET version=version+1,title=?,deleted=? "
                             "WHERE tenant=? AND document=? AND version=?",
                             (title, int(deleted), tenant, document, expected_version)).rowcount
        if changed != 1:
            raise ValueError("source version conflict")
        if binary_version >= 2:
            merge(db, (tenant, document, expected_version + 1, title, int(deleted)))


def fence_legacy(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE control SET minimum_writer=2")


def switch_reads(path, tenant, use_projection):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        minimum = db.execute("SELECT minimum_writer FROM control WHERE tenant=?", (tenant,)).fetchone()[0]
        if use_projection:
            source = db.execute("SELECT document,version,title,deleted FROM source WHERE tenant=?",
                                (tenant,)).fetchall()
            expected = {document: (version, title, title.casefold(), deleted)
                        for document, version, title, deleted in source}
            actual = {row[0]: row[1:] for row in db.execute(
                "SELECT document,version,title,normalized,deleted FROM projection WHERE tenant=?", (tenant,))}
            if minimum < 2 or actual != expected:
                raise ValueError("writers or projection not ready")
        db.execute("UPDATE control SET use_projection=? WHERE tenant=?", (int(use_projection), tenant))


def read(path, tenant, document):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN")
        enabled = db.execute("SELECT use_projection FROM control WHERE tenant=?", (tenant,)).fetchone()[0]
        source = db.execute("SELECT version,title,deleted FROM source WHERE tenant=? AND document=?",
                            (tenant, document)).fetchone()
        if source is None or source[2]:
            raise LookupError("current source unavailable")
        if not enabled:
            return source[1]
        projected = db.execute("SELECT version,title,deleted FROM projection WHERE tenant=? AND document=?",
                               (tenant, document)).fetchone()
        if projected != source:
            raise RuntimeError("projection not current")
        return projected[1]


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "migration.db"
        setup(path)
        expand(path)
        old_copy = snapshot(path)
        write(path, "acme", "manual", "Updated", False, 2, 1)
        backfill(path, old_copy)
        assert read(path, "acme", "manual") == "Updated"
        try:
            switch_reads(path, "acme", True)
        except ValueError:
            pass
        else:
            raise AssertionError("cutover allowed unfenced old writers")
        write(path, "beta", "manual", "Legacy update", False, 1, 1)
        fence_legacy(path)
        switch_reads(path, "acme", True)
        try:
            switch_reads(path, "beta", True)
        except ValueError:
            pass
        else:
            raise AssertionError("stale projection accepted for cutover")
        backfill(path, snapshot(path))
        switch_reads(path, "beta", True)
        assert read(path, "beta", "manual") == "Legacy update"
        write(path, "acme", "manual", "Deleted", True, 2, 2)
        backfill(path, old_copy)
        try:
            read(path, "acme", "manual")
        except LookupError:
            pass
        else:
            raise AssertionError("deleted source resurrected")
        try:
            write(path, "beta", "manual", "Old binary", False, 1, 2)
        except PermissionError:
            pass
        else:
            raise AssertionError("legacy writer survived fence")
        switch_reads(path, "beta", False)
        write(path, "beta", "manual", "After rollback", False, 2, 2)
        assert read(path, "beta", "manual") == "After rollback"
        switch_reads(path, "beta", True)
        assert read(path, "beta", "manual") == "After rollback"
        try:
            backfill(path, [("beta", "manual", 3, "Conflicting same version", 0)])
        except ValueError:
            pass
        else:
            raise AssertionError("equal-version conflicting meaning accepted")
        try:
            write(path, "beta", "manual", "Stale edit", False, 2, 2)
        except ValueError:
            pass
        else:
            raise AssertionError("stale expected version accepted")
        assert read(path, "beta", "manual") == "After rollback"
    print("stale backfill cannot overwrite live state or tombstone; incomplete cutover refused")
    print("legacy writer fenced; read-route rollback and recutover preserve new writes")
```

## 5.11.4.9 Try dropping the old source at the first successful canary

Exercise: Acme's canary succeeds while Beta still has a stale projection. What fails if the source table is immediately removed? Then replace the shared transaction with independent writes to two databases and stop after only the source commits.

Solution: Beta loses both its correct read path and the authoritative repair input; Acme's source eligibility and rollback path also disappear. Independent commits create a fresh projection gap even when the old code was locally correct. Retain transactional publication intent or another verified change-capture protocol, make replay version-aware, and require a new cutover proof under those changed conditions.

The tests cover the local compatibility and data-transition rules. They do not establish online migration performance, cross-database atomicity, infrastructure rollback time, or a deployed service-extraction result.

A migration path explains how every intermediate state keeps the promises the final design needs. Preserve authority, compatibility, and repair evidence long enough that switching traffic is the consequence of a safe transition rather than a hopeful guess.

## Sources

- [Python 3.13 str.casefold](https://docs.python.org/3.13/library/stdtypes.html#str.casefold) — Case-folded text for caseless matching; not a general accent or search-normalization policy.
- [Parallel Change](https://martinfowler.com/bliki/ParallelChange.html) — Danilo Sato, 2014; expand, migrate, and contract as distinct compatibility phases.
- [AWS Strangler Fig Pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/strangler-fig.html) — Incremental routing/extraction, interacting consumers, and transition risks.
- [Google SRE: Canarying Releases](https://sre.google/workbook/canarying-releases/) — Google SRE workbook, 2018; partial time-bounded rollout, control comparison, and evaluation.
- [SQLite UPSERT](https://www.sqlite.org/lang_upsert.html) — Official excluded-row and conditional update semantics used by the actual version guard.

Verified on: 2026-12-17

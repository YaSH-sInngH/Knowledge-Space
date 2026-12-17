<a id="topic-5-11-1"></a>
# 5.11.1 define business invariants and consistency boundaries

Acme has room for 1,000 more bytes of accepted source material in a tiny Guide test account. Two uploads of 700 bytes arrive together. Each request reads “1,000 available,” each looks valid, and together they retain 1,400 bytes. An architecture diagram with separate upload and billing services does not tell us who was supposed to prevent that outcome. We need the business rule before choosing the component boundary.

## 5.11.1.1 Turn an undesirable outcome into a precise rule

A **business invariant** is a relationship the system must preserve at the relevant committed states. “Quota should be checked” describes an activity. “For every tenant, accepted original bytes never exceed its allowance” describes a property we can falsify.

For this hypothetical exercise, each accepted upload intent retains one nonempty byte string. All retained intents count toward the quota, even if they name the same document or contain equal bytes. This is a deliberately small intake model: it neither allocates document revisions nor changes the revision API taught in [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1). The 1,000-byte allowance and 700-byte bodies are teaching inputs, not production file limits.

Let U be a tenant's recorded used bytes, Q its allowance, and B the sum of the retained accepted bodies' byte lengths. The invariant has two parts: `0 <= U <= Q` and `U = B`. Checking only the range can still leave lost accounting: U might say 700 while B is 1,400. Checking only equality can leave both at an over-quota 1,400.

Define the promise at acceptance. A successful result means the body and its quota charge are retained together. It does not mean extraction or search readiness. The full upload API must additionally retain its processing obligation at acceptance; this focused intake example omits that job lifecycle and does not implement the complete upload contract. If quota is advisory instead of strict, the business may permit a bounded temporary excess with reconciliation; that is a different contract, not a faster implementation of this invariant.

## 5.11.1.2 Find the facts that must change together

A **consistency boundary** groups facts that must be observed or changed together to preserve the rule. Here acceptance changes both tenant accounting and the retained source intent. A **transaction boundary** is the storage mechanism that can commit those changes atomically. A **service boundary** determines ownership and deployment; it does not automatically align with either of the first two.

The first attempt checks quota in the request handler, then stores content elsewhere. Two handlers can pass the same check. Moving the quota check into a separate service merely moves the race if its reservation and acceptance protocol remains undefined.

```text
wrong: read allowance -> independent accepts -> over quota

chosen local boundary:
  conditional charge + accepted bytes + request receipt
                         one commit
```

Choose an authoritative owner for the quota decision. Keeping these small intake facts in one transactional store makes the immediate invariant straightforward. If original content lives in object storage, stage and verify the blob first, then atomically reserve quota and publish an accepted manifest referencing that immutable object. Unreferenced staged objects need cleanup; a failed metadata commit must not be reported as accepted. That extension has additional lifecycle obligations we deliberately exclude from the runnable slice.

## 5.11.1.3 Replace a remembered check with a guarded mutation

The partial SQL decision is:

```sql
UPDATE quota SET used=used+?
WHERE tenant=? AND used+?<=maximum
```

Bind the upload length for both size parameters. If U=0, Q=1,000, and size=700, one transaction changes U to 700. The next contender evaluates 700+700 against 1,000 and changes zero rows. The decision uses the value at the authoritative update, rather than a stale U remembered by an earlier query.

The saved SQLite example begins `BEGIN IMMEDIATE` before examining receipts or quota. SQLite permits one write transaction at a time; obtaining that boundary before the read-and-write sequence serializes the actual local contenders. Other engines have their own locking and isolation rules. [3.4.3](QA-3.4.3-row-locks-and-select-for-update.md#topic-3-4-3) and [3.4.5](QA-3.4.5-optimistic-locking.md#topic-3-4-5) develop alternatives rather than assuming the SQLite mechanism is universal.

After the guarded charge succeeds, insert the body and receipt in the same transaction. If an exception occurs between them, rollback restores the old U. A committed charge without a body would violate equality; a body without its charge would do the same in the opposite direction.

## 5.11.1.4 Decide whether the request is new before charging it

A **logical request identity** names one accepted intent across uncertain retries. We scope it by tenant. The accepted row holds document selector, content digest, and actual body, so a repeated key must match the original meaning before its result is replayed.

The partial comparison is:

```python
if prior != (document, digest, body):
    raise ValueError("request identity conflict")
return tenant, request
```

`prior` comes from the retained row. A digest is a compact content fingerprint; this small fixture also compares the full bytes, avoiding any need to treat hash equality as mathematical identity. A 700-byte body of `a` is different from a 700-byte body of `b`, even though the same capacity is needed. Length-only fingerprints would mistake that conflict for a retry.

The receipt check precedes the quota charge. After Acme has retained 700 bytes, its retry must still return the original result even though another new 700-byte upload would fail. A new request identity means a new accepted intent and a new charge under this exercise's policy. Content equality is not proof that two customer actions are the same intent.

## 5.11.1.5 Separate local constraints from cross-row invariants

A row-level `CHECK` enforces the quota row's nonnegative/range relationship. A composite primary key enforces uniqueness of `(tenant, request)`. A foreign key prevents a retained intent from referring to a nonexistent tenant account. These checks protect specific relationships; none independently proves that U equals the sum of all bodies.

Our transaction protocol maintains that cross-row equality, and the focused `check` function recomputes it after important transitions. All writers must follow the same authority boundary. A maintenance script that inserts bodies directly, or an administrator that edits U independently, can bypass the intended protocol even while individual row constraints pass. Limit write privileges and include bulk import, deletion, restore, and repair paths in the ownership design.

PostgreSQL's constraint documentation explicitly distinguishes row checks from relationships requiring other mechanisms, such as uniqueness or referential constraints. Do not hide an aggregate sum across rows in a presumed universal `CHECK` guarantee. The executed engine here is SQLite; the PostgreSQL reference informs the design distinction rather than claiming a PostgreSQL lab ran.

## 5.11.1.6 Extend the reasoning to Guide's other boundaries

“Only current ready source revisions may enter new model context” is another invariant, but its enforcement point is the current eligibility decision before disclosure. “At least 95% become searchable within five minutes” is a timed service objective, not a row invariant. A service may preserve quota while missing readiness; a fast worker may meet readiness while leaking a revoked document. Write each property at its actual boundary.

A delayed index projection may be eventually consistent if current-source checks prevent it from becoming authorization truth. An external notification can be an asynchronous obligation after local acceptance if its intent is retained. These choices allow different consistency strengths without pretending every component participates in one global transaction.

Deletion needs an equally explicit accounting rule. Removing bytes from the accepted-intent ledger, marking them logically deleted, and physically reclaiming all copies are different events. Decide which event releases this quota and coordinate it with accounting. The fixture intentionally has no deletion API, so its invariant never depends on an unimplemented reclamation promise.

## 5.11.1.7 Run the race and the failed middle step

Python 3.13 and its standard-library SQLite support are sufficient. The observed run used CPython 3.13.11 and SQLite 3.45.1. The test uses a temporary file, separate connections, and two worker threads. Exactly one 700-byte Acme contender succeeds. It then checks replay without another charge, equal-size changed content, rollback after a charge but before insertion, and Beta's independent tenant scope.

Runnable file: [quota_invariant.py](code/5.11.1/quota_invariant.py). From `docs/sde`, run `python code/5.11.1/quota_invariant.py`. The complete saved file follows.

```python file=quota_invariant.py
"""Atomic tenant byte accounting, accepted content, and replay identity in SQLite."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


class QuotaExceeded(ValueError):
    pass


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE quota(tenant TEXT PRIMARY KEY NOT NULL,
            used INTEGER NOT NULL CHECK(used>=0),
            maximum INTEGER NOT NULL CHECK(maximum>=used));
        CREATE TABLE accepted(tenant TEXT NOT NULL,request TEXT NOT NULL,
            document TEXT NOT NULL,digest TEXT NOT NULL,body BLOB NOT NULL,
            PRIMARY KEY(tenant,request),FOREIGN KEY(tenant) REFERENCES quota(tenant));
        INSERT INTO quota VALUES('acme',0,1000),('beta',0,1000);
        """)


def accept(path, tenant, request, document, body, fail=False):
    if (not all(isinstance(value, str) and value for value in (tenant, request, document))
            or not isinstance(body, bytes) or not body):
        raise ValueError("scoped identities and nonempty bytes required")
    digest = sha256(body).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT document,digest,body FROM accepted WHERE tenant=? AND request=?",
                           (tenant, request)).fetchone()
        if prior is not None:
            if prior != (document, digest, body):
                raise ValueError("request identity conflict")
            return tenant, request
        changed = db.execute("UPDATE quota SET used=used+? "
                             "WHERE tenant=? AND used+?<=maximum",
                             (len(body), tenant, len(body))).rowcount
        if changed != 1:
            raise QuotaExceeded("unknown tenant or insufficient quota")
        if fail:
            raise RuntimeError("injected failure after reservation")
        db.execute("INSERT INTO accepted VALUES(?,?,?,?,?)",
                   (tenant, request, document, digest, body))
        return tenant, request


def check(path):
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("""SELECT q.tenant,q.used,q.maximum,COALESCE(SUM(length(a.body)),0)
            FROM quota q LEFT JOIN accepted a ON a.tenant=q.tenant
            GROUP BY q.tenant,q.used,q.maximum""").fetchall()
        assert all(0 <= used <= maximum and used == stored
                   for tenant, used, maximum, stored in rows)
        return {tenant: used for tenant, used, maximum, stored in rows}


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "quota.db"
        setup(path)
        def contender(number):
            try:
                return accept(path, "acme", str(number), f"doc-{number}", b"a" * 700)
            except QuotaExceeded:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(contender, range(2)))
        assert sum(result is not None for result in results) == 1
        winner = next(result[1] for result in results if result is not None)
        assert accept(path, "acme", winner, f"doc-{winner}", b"a" * 700) == ("acme", winner)
        assert check(path)["acme"] == 700
        try:
            accept(path, "acme", winner, f"doc-{winner}", b"b" * 700)
        except ValueError:
            pass
        else:
            raise AssertionError("equal-size changed content accepted as replay")
        try:
            accept(path, "acme", "failed", "other", b"x" * 100, fail=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError("injected failure missing")
        assert check(path)["acme"] == 700
        accept(path, "beta", winner, "same-local-name", b"z" * 900)
        assert check(path) == {"acme": 700, "beta": 900}
    print("two 700-byte contenders: one accepted; replay, conflict, rollback, tenant checks passed")
```

## 5.11.1.8 Try splitting the invariant across two authorities

Exercise: move quota to one database and accepted rows to another, then keep the same two calls without a coordination protocol. Name the crash that leaves each equality direction broken. What alternative preserves progress if a global transaction is unavailable?

Solution: crashing after quota reservation but before accepted storage can over-reserve; storing first and crashing before charging can undercount. A reservation state machine can retain ownership, expiry/recovery rules, and an idempotent finalization boundary, but must define what acceptance means during uncertainty. Compensation is not instantaneous atomicity. The simplest strict solution may be to keep the authoritative metadata together until an actual requirement justifies separating it.

The local checks cover the intake invariant, not authentication, revision concurrency, distributed storage durability, or file-system capacity. Those need their own boundaries and evidence.

A service boundary is a deployment choice; an invariant identifies facts the business cannot allow to disagree. Find the authority that can preserve those facts before distributing the work around it.

## Sources

- [SQLite Transaction Documentation](https://www.sqlite.org/lang_transaction.html) — BEGIN IMMEDIATE and local write transaction behavior used by the actual contention test.
- [Python 3.13 sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — Parameterized statements and connection transaction context management.
- [PostgreSQL 18 Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — Scope of CHECK, uniqueness, and foreign-key guarantees; not an executed PostgreSQL experiment.

Verified on: 2026-12-17

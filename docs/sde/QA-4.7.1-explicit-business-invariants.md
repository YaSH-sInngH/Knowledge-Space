<a id="topic-4-7-1"></a>
# 4.7.1 Explicit business invariants

Acme has ten processing credits. Two requests each ask to process a document for seven credits. Each handler reads ten, decides the work is affordable, and accepts it. The API can return two perfectly formatted success responses while the business has promised fourteen credits of work against ten credits of funds.

This hypothetical document service carries [4.7.1](README.md#topic-4-7-1). An invariant is a condition that must remain true at the boundaries where other operations can observe committed state. Start with [3.4.1 ACID](QA-3.4.1-acid.md#topic-3-4-1) and [3.4.6 uniqueness](QA-3.4.6-unique-constraints-for-race-prevention.md#topic-3-4-6). Here we ask which conditions the business actually needs, which component enforces each one, and how an API preserves them through failure.

## 4.7.1.1 Turn an appealing sentence into a testable rule

“Billing should be correct” does not tell the engineer what to protect. Follow one acceptance instead. If Acme buys a seven-credit job, its available balance must decrease by seven and the job must remember that reservation. Other tenants' balances must stay unchanged. A document owned only by Beta must never become Acme's processing input merely because its identifier is known.

For this small model, the opening ten credits are fixed: no top-ups, refunds, job deletion, or reservation release occur. Let B mean Acme's current available balance and R mean the sum of its retained job costs. The observations we want are B >= 0 and B + R = 10. Initially B=10 and R=0. After one acceptance B=3 and R=7. The equality explains why storing the job without deducting, or deducting without storing the job, is wrong even if neither row contains a negative number.

That equation is deliberately tied to this model. Once top-ups or refunds exist, replace ten with an auditable accounting relation that includes those movements. Do not paste the old assertion into a changed domain and interpret legitimate credits as corruption.

## 4.7.1.2 Find where the naive precheck loses its premise

Two independent reads can each see ten:

```text
A reads 10 -> decides 7 fits
B reads 10 -> decides 7 fits
A accepts -> records a seven-credit job
B accepts -> records another seven-credit job
```

Subtracting seven twice can make the balance negative. Writing the computed value three twice instead can leave a nonnegative balance alongside fourteen reserved credits. Therefore a nonnegative column check is necessary protection but does not by itself prove conservation across accounts and jobs.

Move the affordability decision into the write. This partial SQL is the core of `reserve` below:

```sql
UPDATE accounts SET balance=balance-?
WHERE tenant=? AND balance>=?
```

The parameters for our first request are `(7, 'acme', 7)`. One affected row means the database found an account satisfying the premise and applied the subtraction. With balance three, the next seven-credit request affects zero rows. The result of the modifying statement, not an earlier read, decides whether a reservation may be created.

## 4.7.1.3 Protect related facts together

The subtraction and job insertion belong in one transaction. A transaction commits both or rolls them back together; an injected failure between them must not leave a stranded deduction. In the local SQLite experiment, `BEGIN IMMEDIATE` obtains the write transaction before the decision. SQLite allows one writer at a time; this is a compact coordination mechanism, not a claim that PostgreSQL globally serializes all writers.

The Python control flow develops from that decision:

```python
changed = db.execute('UPDATE accounts SET balance=balance-? '
                     'WHERE tenant=? AND balance>=?',
                     (approved_cost, tenant, approved_cost)).rowcount
if changed != 1:
    return None
```

`rowcount` is the number of modified rows. Returning `None` means no job was accepted; the handler must not turn it into a queued response. If one row changed, insert the job with the same tenant, authorized document, and approved cost. `lastrowid` then names the new job. The complete helper returns that ID only after the transaction context exits successfully.

The name `approved_cost` matters. A positive integer supplied by a caller is not proof that seven is the right price. The real adapter must authenticate the tenant, authorize the document, and derive or validate a server-controlled quote before calling this core. The code's exact-type check also rejects `True`: Python booleans behave like integers in some contexts, but they are not meaningful credit prices here.

## 4.7.1.4 Make invalid rows difficult to store through another path

An API handler is not the only writer. Repair scripts, imports, and workers also touch data. The example adds `NOT NULL`, a nonnegative balance check, positive job cost, and a composite foreign key. A composite key uses multiple columns as one identity. Here `(tenant, document)` must match an existing `(tenant, id)` document pair; matching just the document ID would lose the ownership relation.

SQLite foreign-key enforcement is enabled on every connection before transactions begin. Its STRICT tables constrain stored types; boundary validation remains necessary because storage typing is not the complete request contract. PostgreSQL 18 supports analogous constraint mechanisms, but its documentation specifically warns against using CHECK as a cross-row consistency mechanism. Our conservation equation spans tables and is maintained by the transactional write protocol, not by an invented cross-table CHECK.

| Rule | Enforcement in this model | What it does not establish |
|---|---|---|
| Balance is nonnegative | Column CHECK and guarded subtraction | Correct relationship to every historical ledger entry |
| Job references a tenant-owned document | Composite foreign key plus scoped lookup | The current user's permission to use that document |
| Deduction and reservation survive together | One transaction | Atomicity with an external model or payment service |
| All ten credits are accounted for | Acceptance protocol and reconciliation assertion | Safety if another writer bypasses the protocol |

The distinction guides code review: ask where every writer enters the protocol. An unrestricted script could set balance to nine without adding a movement. Every row would still satisfy its local constraints while the accounting equation fails.

## 4.7.1.5 Run the competing reservations

Save `invariants.py` and run `python invariants.py`. This self-contained standard-library experiment was executed with CPython 3.13.11 and SQLite 3.45.1. Every connection is closed explicitly; `with db` controls a transaction and does not itself close a SQLite connection. The temporary database is deleted afterward. The five-second SQLite timeout bounds lock waiting for this fixture, not an HTTP deadline.

```python file=invariants.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile


def connect(path):
    db = sqlite3.connect(path, timeout=5)
    db.execute('PRAGMA foreign_keys=ON')
    return db


def setup(path):
    with closing(connect(path)) as db:
        db.executescript('''
            CREATE TABLE accounts(tenant TEXT PRIMARY KEY NOT NULL,
                balance INTEGER NOT NULL CHECK(balance>=0)) STRICT;
            CREATE TABLE documents(tenant TEXT NOT NULL,id TEXT NOT NULL,
                PRIMARY KEY(tenant,id),FOREIGN KEY(tenant) REFERENCES accounts(tenant)) STRICT;
            CREATE TABLE jobs(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,
                document TEXT NOT NULL,cost INTEGER NOT NULL CHECK(cost>0),
                FOREIGN KEY(tenant,document) REFERENCES documents(tenant,id)) STRICT;
            INSERT INTO accounts VALUES ('acme',10),('beta',10);
            INSERT INTO documents VALUES ('acme','guide'),('beta','private');
        ''')


def reserve(path, tenant, document, approved_cost, fail=False):
    # Identity, document permission, and server-side pricing precede this core.
    if type(approved_cost) is not int or not 1 <= approved_cost <= 100:
        raise ValueError('invalid approved cost')
    with closing(connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM documents WHERE tenant=? AND id=?',
                          (tenant, document)).fetchone() is None:
                raise PermissionError('document unavailable')
            changed = db.execute('UPDATE accounts SET balance=balance-? '
                                 'WHERE tenant=? AND balance>=?',
                                 (approved_cost, tenant, approved_cost)).rowcount
            if changed != 1:
                return None
            result = db.execute('INSERT INTO jobs(tenant,document,cost) VALUES (?,?,?)',
                                (tenant, document, approved_cost))
            if fail:
                raise RuntimeError('injected before commit')
            job_id = result.lastrowid
        return job_id


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'credits.db'
        setup(path)
        for cost in (True, 0, -1, 1.5):
            try:
                reserve(path, 'acme', 'guide', cost)
            except ValueError:
                pass
            else:
                raise AssertionError('invalid cost accepted')
        try:
            reserve(path, 'acme', 'private', 7)
        except PermissionError:
            pass
        else:
            raise AssertionError('foreign document accepted')
        try:
            reserve(path, 'acme', 'guide', 7, fail=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError('failure missing')
        with closing(connect(path)) as db:
            assert db.execute("SELECT balance FROM accounts WHERE tenant='acme'").fetchone() == (10,)
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (0,)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: reserve(path, 'acme', 'guide', 7), range(2)))
        assert sum(result is not None for result in results) == 1
        with closing(connect(path)) as db:
            assert db.execute("SELECT balance FROM accounts WHERE tenant='acme'").fetchone() == (3,)
            assert db.execute("SELECT sum(cost) FROM jobs WHERE tenant='acme'").fetchone() == (7,)
            assert db.execute("SELECT balance FROM accounts WHERE tenant='beta'").fetchone() == (10,)
            for sql in ("UPDATE accounts SET balance=-1 WHERE tenant='acme'",
                        "INSERT INTO jobs(tenant,document,cost) VALUES ('acme','private',1)"):
                try:
                    with db:
                        db.execute(sql)
                except sqlite3.IntegrityError:
                    pass
                else:
                    raise AssertionError('constraint did not reject write')
    print('PASS: validation, scope, rollback, concurrent reservation, constraints')


if __name__ == '__main__':
    main()
```

The executed output was `PASS: validation, scope, rollback, concurrent reservation, constraints`. The test first rejects invalid costs and an Acme request for Beta's document. After an injected failure, the retained state is still balance ten and zero jobs. Two connections then compete for seven-credit reservations: exactly one gets a job ID, balance becomes three, and the reserved-cost sum is seven. Direct negative-balance and foreign-document writes demonstrate storage constraint rejection.

These observations establish the local protocol under the tested schedule. They do not simulate power loss, PostgreSQL isolation behavior, an HTTP authentication layer, external charging, or durable background dispatch. Nor does this helper recognize two calls as retries of one purchase; [4.1.2](QA-4.1.2-http-idempotency.md#topic-4-1-2) introduces that distinction. The upcoming 4.7.3 examines how long such recognition remains valid.

## 4.7.1.6 Try changing what must be conserved

**Exercise:** A completed job should consume its reserved credits permanently. Someone proposes deleting its job row after completion to save space. What happens to B + R = 10?

**Solution:** With B=3, deleting the only seven-credit job leaves R=0 and a total of three. The model lost evidence of consumption; the missing seven are not available credits. Retain an accounting entry independent of temporary execution records, then express the equation using available, reserved, and consumed movements. Deleting operational history cannot double as a refund policy.

**Implementation variation:** Add a refund operation, and decide what happens if its response is lost and the client retries.

**Worked solution:** Name a refund identity tied to the original reservation, enforce its allowed amount and tenant, and retain one refund movement under a unique identity. Increase available credits and insert the refund movement in one transaction. Repeating that identity must return its retained result rather than add credits again. For a single full refund of our seven-credit job, available becomes ten, retained consumption/reservation evidence still explains seven out and seven back, and a second identical refund changes nothing. Partial refunds need an aggregate bound that total refunds cannot exceed the original charge; independent unique refund IDs alone do not enforce that bound.

The useful invariant is the one that makes an impossible business outcome concrete. Once its state and enforcement boundary are explicit, a failing request, a competing writer, and a repair script can all be judged by the same rule.

## Sources

- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — CHECK, NOT NULL, unique and foreign-key constraints, including limits of cross-row CHECK assumptions; documented PostgreSQL behavior, not an executed PostgreSQL experiment here.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) and [Foreign Key Support](https://www.sqlite.org/foreignkeys.html) — write-transaction coordination and per-connection foreign-key enforcement used in the fixture.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — parameter binding, transaction contexts, row counts, connection lifecycle, and insertion IDs.
- [SQLite: STRICT Tables](https://www.sqlite.org/stricttables.html) — stored-type restrictions used by the schema; checked against the executed SQLite 3.45.1 runtime.

Verified on: 2026-12-13

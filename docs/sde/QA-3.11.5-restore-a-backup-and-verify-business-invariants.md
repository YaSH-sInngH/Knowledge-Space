<a id="topic-3-11-5"></a>
# 3.11.5 Restore a backup and verify business invariants

A repair script reports success. Every table still has the same number of rows, yet one customer has nine unearned credits and another customer's job disagrees with its charge. The replica shows the same discrepancies. A backup tool reports that its files are intact. Which of these observations tells you that customers can safely resume work?

This hypothetical incident completes [3.11.5](README.md#topic-3-11-5). Build on [3.9.4 backups and point-in-time recovery](QA-3.9.4-backups-and-point-in-time-recovery.md#topic-3-9-4): a base backup plus the required write-ahead log, or WAL, can recover to a chosen point. This drill adds evidence that the recovered business state is both internally valid and the intended historical state.

## 3.11.5.1 Define success before selecting recovery material

Attempt the verification design first. An account has opening credits and current balance. A charge records a request's cost; a job records the work accepted for that charge. Each request belongs to a tenant, the customer boundary. Require current balance to equal opening credits minus that tenant's charges, and require each charge to have exactly one job of the same cost.

The fixture uses `(tenant,request)` as the identity in both charge and job tables. Primary keys prevent duplicate identities. A composite foreign key prevents a job from referring to a charge belonging to another identity or tenant. It does not require a charge to have a job, and it does not enforce equality between their separately stored cost columns. Those remaining business relationships are the audit's responsibility in this deliberately simplified schema.

In a production model, consider eliminating duplicated cost or adding enforceable relationships rather than relying solely on periodic auditing. Here duplication makes a plausible logical error observable without disabling database constraints. There are no refunds, other credit adjustments, cancellations, or external payments; the reconciliation equation would need to include those events if the model admitted them.

The expected target begins with Acme's 20 credits and Beta's 50. Acme purchases a 5-credit job before the backup. After the backup, Acme purchases a 7-credit job and Beta purchases a 4-credit job. Valid target balances are therefore 8 and 46, with three charge/job pairs.

## 3.11.5.2 Make an audit that notices wrong values

A count of two accounts, three charges, and three jobs cannot detect an altered amount. Instead group charges by tenant, sum their costs, and compare the derived balance with the stored balance. A left join retains an account with no charges; `coalesce(sum(...),0)` supplies zero for that case rather than SQL NULL.

The first part of the audit has this shape:

```sql
SELECT a.tenant
FROM accounts a LEFT JOIN charges c USING(tenant)
GROUP BY a.tenant,a.opening,a.balance
HAVING a.balance<>a.opening-coalesce(sum(c.cost),0);
```

`HAVING` filters groups after their sums have been computed. For Acme after the faulty repair, opening 20 minus charges 12 yields expected 8, while the stored value is 17. The query returns Acme as a violation even though 17 satisfies the database's nonnegative CHECK.

The balance equation cannot tell whether accepted work matches a charge. Develop that second question separately. Here is a construction query that exposes both sides before deciding which rows are wrong:

```sql
SELECT c.tenant AS charge_tenant, c.request AS charge_request,
       c.cost AS charge_cost, j.tenant AS job_tenant,
       j.request AS job_request, j.cost AS job_cost
FROM charges c FULL JOIN jobs j USING(tenant,request)
ORDER BY coalesce(c.tenant,j.tenant),
         coalesce(c.request,j.request);
```

`c` and `j` are short names for the two tables. USING matches rows only when both tenant and request agree. A FULL JOIN retains unmatched rows from either table and supplies NULL for the absent side's columns. An INNER JOIN would hide unmatched rows, precisely the evidence this audit needs. The primary keys ensure that a present request field cannot itself be NULL, so a NULL request after this join reliably marks an absent side.

Follow three possible rows. For Acme's `after_backup` request, costs 7 and 7 match and both request fields are present: it is healthy. For Beta's damaged `beta_request`, the charge is 4 and the job is 5: the pair is present but inconsistent. If Acme's `before_backup` job is deleted, the charge remains at 5 while all `j` fields become NULL. That charge has no corresponding work even though the balance still reconciles.

The filter is now a direct translation of those failures:

```sql
SELECT 'job' AS reason,
       coalesce(c.tenant,j.tenant) AS tenant,
       coalesce(c.request,j.request) AS request
FROM charges c FULL JOIN jobs j USING(tenant,request)
WHERE c.request IS NULL OR j.request IS NULL OR c.cost<>j.cost;
```

`coalesce` returns the first non-NULL argument. It reports the charge's identity when that side exists, and the job's identity otherwise. For the missing-job case it therefore still names Acme's request. SQL comparisons with NULL produce an unknown result, so `c.cost<>j.cost` alone would not select an unmatched row. The explicit `IS NULL` terms supply that missing test. A job without a charge is prohibited by this fixture's enforced foreign key; the symmetric check also makes the audit's intent clear if it is later applied to imported or separately staged data.

The final `violations` function below gives the balance query the same three output columns: reason `balance`, tenant, and an empty request string because that error concerns the account as a whole. UNION ALL appends the job violations without discarding any reported rows. `ORDER BY 1,2,3` orders by those three output positions so the checker can compare a deterministic result list. Healthy rows disappear through the HAVING or WHERE conditions; the function returns an empty list only when both checks find nothing wrong.

One statement evaluates the combined audit against one statement snapshot. When comparing several separately queried tables, the reference uses a read-only Repeatable Read transaction to keep their view consistent. Otherwise a concurrent valid purchase could fall between the account query and the charge query, producing an inconsistent report.

An empty audit is necessary but insufficient. Yesterday's perfectly reconciled backup might omit today's valid purchases. Keep a target manifest—here, exact ordered fixture rows—to prove that post-backup purchases are present too. This small in-memory manifest is experimental evidence, not a proposal to fetch an entire production database into Python. Real acceptance evidence might combine authoritative request records, bounded samples, tenant totals, and independent reconciliation.

## 3.11.5.3 Select a boundary before the damaging transaction

Take and verify a physical base backup after Acme's first purchase. Commit the two later purchases, record their expected rows, and create a named restore point. Only then run the bad repair: add nine credits to Acme and increase Beta's job cost by one without changing its charge.

```text
Acme charge 5 -> base backup -> Acme 7 + Beta 4
                                      |
                              named restore point
                                      |
                         wrong balances / job cost
                                      |
                      primary and replica both wrong

base + archived WAL -> isolated restore at named point
                     -> balances 8 / 46; matching jobs
```

The backup manifest checks file integrity; it does not identify the business state you want. The named point identifies a WAL position after all wanted transactions and before the unwanted repair. Archived WAL supplies the later valid purchases missing from the base backup. These three forms of evidence answer different questions and cannot substitute for one another.

The helper completes archival of the segment containing the target before restoring. It creates a separate recovered directory and starts a server on a different local port, configured to pause at the target. The restored copy remains in recovery and read-only while examined. The bad primary stays untouched, so inspection cannot silently become a replacement deployment.

In a real incident you may discover the error after it happened and lack a convenient named point. Identify and test an appropriate time, transaction, or log-position target from trustworthy incident evidence, with the target's inclusion semantics understood. Choosing a boundary also chooses which later legitimate transactions to exclude. Selective repair from an isolated copy can be safer than replacing an entire current cluster with historical state.

## 3.11.5.4 Execute the restore and its negative controls

Save the exact `recovery_lab.py` block from [3.9.1](QA-3.9.1-synchronous-vs-asynchronous-replication.md#topic-3-9-1) and `backup_tools.py` block from [3.9.4](QA-3.9.4-backups-and-point-in-time-recovery.md#topic-3-9-4) beside `restore_drill.py` below. Those are the only local helper dependencies; `scale_lab.py` is not used in this drill. Use local Docker, CPython 3.13.11, Psycopg 3.3.10, and the local PostgreSQL 18 image, which reported 18.1 in the executed run. Run `python restore_drill.py`.

The inherited fixture creates a primary, its streaming standby, a base backup, an archive, and a recovered server entirely inside one disposable container with temporary local socket access. It removes them at exit. These files are intentionally temporary teaching data; they are not an operational backup repository or copies protected against loss of the host.

Construct the program in three pieces. `purchase` performs the guarded deduction and inserts both records in one transaction, following the decision learned in [3.11.2](QA-3.11.2-compare-isolation-and-locking-fixes.md#topic-3-11-2). `violations` asks the independent business questions; it must not simply call the implementation being checked and accept its answer. `manifest` captures the small fixture's exact rows in identity order so a correct but outdated restore cannot pass unnoticed.

The final orchestration first proves that the healthy state passes, then that the damaged state fails without any row-count change. Waiting for the standby to catch up shows that replication preserved the logical mistake. After archive recovery, it checks both the absence of business violations and equality with the intended target rows. Checking the live primary again confirms that this was an isolated recovery experiment.

```python file=restore_drill.py
from recovery_lab import RecoveryLab, scalar
from backup_tools import take_backup, archive_current_segment, restore_point

SCHEMA = """
CREATE TABLE accounts(
 tenant text PRIMARY KEY, opening integer NOT NULL,
 balance integer NOT NULL CHECK(balance>=0));
CREATE TABLE charges(
 tenant text REFERENCES accounts(tenant), request text,
 cost integer NOT NULL CHECK(cost>0), PRIMARY KEY(tenant,request));
CREATE TABLE jobs(
 tenant text, request text, cost integer NOT NULL CHECK(cost>0),
 PRIMARY KEY(tenant,request),
 FOREIGN KEY(tenant,request) REFERENCES charges(tenant,request));
INSERT INTO accounts VALUES('acme',20,20),('beta',50,50);
"""


def purchase(db,tenant,request,cost):
    with db.transaction():
        row = db.execute('UPDATE accounts SET balance=balance-%s WHERE tenant=%s AND balance>=%s RETURNING balance', (cost,tenant,cost)).fetchone()
        assert row is not None
        db.execute('INSERT INTO charges VALUES(%s,%s,%s)', (tenant,request,cost))
        db.execute('INSERT INTO jobs VALUES(%s,%s,%s)', (tenant,request,cost))


def violations(db):
    # One statement sees one consistent snapshot across the checks.
    return db.execute("""
      SELECT 'balance' AS reason,a.tenant AS tenant,''::text AS request
      FROM accounts a LEFT JOIN charges c USING(tenant)
      GROUP BY a.tenant,a.opening,a.balance
      HAVING a.balance<>a.opening-coalesce(sum(c.cost),0)
      UNION ALL
      SELECT 'job',coalesce(c.tenant,j.tenant),coalesce(c.request,j.request)
      FROM charges c FULL JOIN jobs j USING(tenant,request)
      WHERE c.request IS NULL OR j.request IS NULL OR c.cost<>j.cost
      ORDER BY 1,2,3
    """).fetchall()


def manifest(db):
    return {
        'accounts':db.execute('SELECT * FROM accounts ORDER BY tenant').fetchall(),
        'charges':db.execute('SELECT * FROM charges ORDER BY tenant,request').fetchall(),
        'jobs':db.execute('SELECT * FROM jobs ORDER BY tenant,request').fetchall(),
    }


with RecoveryLab() as lab:
    db = lab.primary
    db.execute(SCHEMA)
    purchase(db,'acme','before_backup',5)
    assert violations(db) == []
    take_backup(lab)
    purchase(db,'acme','after_backup',7)
    purchase(db,'beta','beta_request',4)
    with db.transaction():
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        expected = manifest(db)
        assert violations(db) == []
    scalar(db,"SELECT pg_create_restore_point('before_bad_repair')")
    # Simulate a logically wrong repair which passes existing constraints.
    with db.transaction():
        db.execute("UPDATE accounts SET balance=balance+9 WHERE tenant='acme'")
        db.execute("UPDATE jobs SET cost=cost+1 WHERE tenant='beta'")
    bad = violations(db)
    assert bad == [('balance','acme',''),('job','beta','beta_request')]
    live = manifest(db)
    assert {k:len(v) for k,v in live.items()} == {k:len(v) for k,v in expected.items()}
    lab.catch_up()
    assert violations(lab.standby) == bad
    archive_current_segment(lab)
    restored = restore_point(lab,'before_bad_repair')
    assert scalar(restored,'SELECT pg_get_wal_replay_pause_state()') == 'paused'
    with restored.transaction():
        restored.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        assert violations(restored) == []
        assert manifest(restored) == expected
    assert scalar(restored,"SELECT balance FROM accounts WHERE tenant='acme'") == 8
    assert scalar(restored,"SELECT balance FROM accounts WHERE tenant='beta'") == 46
    assert violations(db) == bad
    print('live and replica violations:',bad)
    print('unchanged counts: accounts=2 charges=3 jobs=3')
    print('isolated paused restore: zero violations; exact target rows; balances 8 and 46')
```

The executed run found `('balance','acme','')` and `('job','beta','beta_request')` on both the primary and its caught-up standby. Counts remained two accounts, three charges, and three jobs. The paused restore had zero violations, exact target rows, and balances 8 and 46. Its target contained the purchases committed after the base backup; the original primary still had both violations.

The underlying helper also ran `pg_verifybackup` successfully before the restore. That success supports backup-file integrity. The actual startup, recovery pause, target-row comparison, and business checks supply the separate evidence that those files and archived log can reconstruct this intended state.

## 3.11.5.5 Reject a plausible but insufficient recovery report

Before reading the explanation, evaluate this report: “All restored balances reconcile and the database starts.” Would restoring only the base backup satisfy it? Would that make the recovery acceptable?

**Explanation:** the base contains Acme's first 5-credit purchase and balance 15; Beta still has 50. That state can reconcile perfectly while omitting two wanted purchases. It fails the target manifest and expected balances. An invariant says a state is allowed; target evidence says it is the state you meant to recover.

For an independent extension, delete a job without deleting its charge in another disposable run. Predict which checks fail and why the current foreign-key direction permits that deletion. Then design a report that identifies the affected tenant and request without exposing another tenant's records through an application endpoint.

**Solution reasoning:** deleting only Acme's `before_backup` job leaves the account balance and charges unchanged, so the balance check still passes. The job check returns `('job','acme','before_backup')`. The foreign key points from jobs to charges: it requires each remaining job to have a charge, but does not require a charge to retain a referencing job. Test that deletion in a transaction that you roll back afterward so the original restore experiment remains intact.

Keep the full audit as a privileged operational task. An application-facing report must first establish the authenticated caller's authorized tenant and restrict its data to that tenant; do not accept an arbitrary tenant string as authorization. Report the affected request within that scope, and exercise the same request name under two tenants to check that composite identity is preserved. The expected result is one authorized tenant's violation, with no rows or identifiers from the other tenant.


For a larger operational rehearsal, recover from an independently stored repository on a separate machine, with the actual encryption keys, roles, extensions, configuration, and application startup path. Record elapsed recovery time and compare it with the team's recovery-time objective, the longest acceptable time to restore service. Compare the last recoverable accepted request with the recovery-point objective, the acceptable amount of lost work. This local exercise verified neither objective, host-loss recovery, a promotion/cutover procedure, nor external payment reconciliation.

A usable restore must answer two questions: does this state make business sense, and is it the state we intended to recover? Keeping those questions separate prevents a healthy old database from masquerading as a successful recovery.

## Sources

- [PostgreSQL 18: Continuous Archiving and Point-in-Time Recovery](https://www.postgresql.org/docs/18/continuous-archiving.html) — base backups, required WAL, recovery boundaries, and isolated archive recovery.
- [PostgreSQL 18: pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html) — backup-manifest checks and the explicit need for actual test restores and data verification.
- [PostgreSQL 18: System Administration Functions](https://www.postgresql.org/docs/18/functions-admin.html) — named restore points, log switching, and recovery-pause observation used by the helpers.
- [PostgreSQL 18: Table Expressions](https://www.postgresql.org/docs/18/queries-table-expressions.html) — FULL JOIN matching and NULL-extended unmatched rows used to construct the independent charge/job audit.
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — composite keys and foreign keys; distinction between row-level validity and the cross-table business checks exercised here.

Verified on: 2026-12-12

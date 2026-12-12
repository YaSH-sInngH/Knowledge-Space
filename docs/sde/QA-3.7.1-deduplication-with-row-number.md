<a id="topic-3-7-1"></a>
# 3.7.1 Deduplication with ROW_NUMBER

The document service receives one extraction result four times. One delivery is a correction, one repeats that correction, and the last is an old version retried after a network delay. The dashboard counts four completed extractions, and its “latest result” sometimes restores the obsolete content.

This hypothetical reporting problem needs more than removing identical rows. We must identify which deliveries describe the same logical event and decide which version represents it. The result becomes a reliable input for the analytics patterns that follow.

## 3.7.1.1 Decide what one row is supposed to mean

The raw table has one row per delivery attempt. The report wants one row per logical extraction event. That change in grain—the entity or occurrence represented by one row—is the actual purpose of deduplication.

The event's identity is `(tenant_id,event_key)`. Delivery ID identifies one stored attempt inside a tenant. Source version describes the producer's revision of that event. Arrival time describes when our system received the attempt. These are different facts: a later arrival can carry an earlier source version.

For tenant `acme`, event A has these deliveries. All timestamps are on January 1, 2026, in Coordinated Universal Time, abbreviated UTC.

| delivery_id | source_version | arrived_at | payload |
|---|---|---|---|
| 1 | 1 | 10:00 | original |
| 2 | 2 | 10:05 | corrected |
| 3 | 2 | 10:05 | corrected |
| 4 | 1 | 10:09 | original |

Event B has its own delivery 5. Another tenant has an unrelated event also called A. Reusing A across tenants must not combine their results.

A plain `SELECT DISTINCT event_key,payload` retains both `A,original` and `A,corrected`. DISTINCT compares the projected values, not the product's event identity or revision policy. Adding arrival time or delivery ID makes even more attempts distinct. Conversely, selecting only DISTINCT event keys discards the payload we need.

## 3.7.1.2 Turn the survivor rule into an order

We choose the highest source version. Among equivalent version deliveries, choose the latest arrival, then the greatest delivery ID to break a remaining tie. This policy assumes versions increase within one event and equal versions have equivalent meaning. It is a fixture contract, not a property PostgreSQL can infer from integer values.

```sql
ROW_NUMBER() OVER (
    PARTITION BY tenant_id,event_key
    ORDER BY source_version DESC,arrived_at DESC,delivery_id DESC
) AS choice
```

This expression is a fragment of the complete query below. [3.1.5's window lesson](QA-3.1.5-window-functions.md#topic-3-1-5) introduced how OVER relates rows without collapsing them. Here PARTITION BY gives each event its own competition, and ROW_NUMBER assigns positions beginning at 1 in that competition.

For A, versions 2 come before versions 1. Delivery 3 precedes 2 because their arrival times tie and 3 is greater than 2. Among version 1 attempts, delivery 4 precedes 1. Their resulting choices are therefore:

```text
A: delivery 3 -> choice 1 -> keep
   delivery 2 -> choice 2
   delivery 4 -> choice 3
   delivery 1 -> choice 4

B: delivery 5 -> choice 1 -> keep
```

This diagram describes the calculated order, not physical storage order. An arrival-only ordering would choose delivery 4 and lose the correction. An ordering with no final tie-breaker could choose either delivery 2 or 3. Identical payloads hide that instability today, but a survivor's lineage still changes unpredictably.

A stable tie-breaker makes selection reproducible for a fixed input. It does not resolve contradictory equal-version payloads. Such contradictions need a producer contract, a conflict audit, or quarantine rather than an arbitrary declaration that the greater delivery ID is more correct.

## 3.7.1.3 Filter after numbering, and scope before it

The ranking query retains every attempt and adds `choice`. To keep only winners, name that intermediate result in a common table expression, or CTE, then filter it from an outer query. A CTE is a statement-local named query; its role here is to make the two logical stages explicit.

```sql
WITH ranked AS (
    SELECT tenant_id,delivery_id,event_key,source_version,payload,
           ROW_NUMBER() OVER (
               PARTITION BY tenant_id,event_key
               ORDER BY source_version DESC,
                        arrived_at DESC,delivery_id DESC
           ) AS choice
    FROM deliveries WHERE tenant_id='acme'
)
SELECT event_key,delivery_id,source_version,payload
FROM ranked WHERE choice=1 ORDER BY event_key;
```

This executable SQL uses a literal tenant for the walkthrough. The Python reference binds the tenant as a query parameter. The inner WHERE selects the authorized report's input population; the outer WHERE chooses one representative from each event. Window output cannot be filtered in the same query level's WHERE because that filtering precedes window evaluation.

The result is A from delivery 3 and B from delivery 5. A request for the other tenant selects only that tenant's A. Partitioning by tenant prevents mathematical mixing, but does not itself authorize a cross-tenant report. Our fixture assumes the caller has already been authorized for the bound tenant.

Missing event identities are rejected with NOT NULL. Otherwise unrelated missing identifiers could fall into one partition and be treated as duplicates. If the source permits missing keys, establish a separate fallback identity or quarantine policy; grouping all unknown events together is rarely a meaningful repair.

## 3.7.1.4 A cleaned report is not a cleaned write path

The query creates a canonical view of a fixed dataset: one chosen representation per event. It does not prevent another raw attempt arriving, and it does not guarantee the producer's effects happened only once. Deduplicating a report after sending two payments cannot undo the second payment.

Keep raw deliveries when replay and audit require them, and build a separate canonical table with a key matching the intended identity. If canonical state permits only one row per event, enforce that rule with database uniqueness and an explicit version-aware update policy. [3.4.6](QA-3.4.6-unique-constraints-for-race-prevention.md#topic-3-4-6) explains why a query observing absence cannot replace the constraint.

Deleting losers is a stronger action than selecting winners. The reference demonstrates a scoped DELETE joined to the ranked identities inside a transaction, checks that exactly deliveries 1, 2, and 4 would be removed, and rolls the experiment back. Joining on both tenant and delivery ID prevents deleting another tenant's equally numbered attempt.

That serial fixture does not establish a safe cleanup during concurrent ingestion. A live cleanup needs a reviewed write protocol, snapshot or cutoff policy, foreign-key and audit-retention decisions, bounded transactions, and a way to enforce the desired future invariant. Do not commit a report-derived DELETE merely because the preview looks reasonable.

A late higher source version can legitimately change yesterday's canonical result and every downstream aggregate built from it. Record report cutoffs and lineage when reproducibility matters. The final ID tie-breaker stabilizes fixed input; it cannot freeze a changing source.

## 3.7.1.5 Reproduce the choice and the mistaken alternatives

The examples were executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10, the Python PostgreSQL driver. All tables in this section are temporary, private to a connection, and disappear when it closes. Use an isolated disposable database, not a production connection.

A local setup is:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install 'psycopg[binary]==3.3.10'
mkdir -m 777 analytics-socket
docker run --rm -d --network none --name analytics-postgres \
  --tmpfs /var/lib/postgresql \
  -v "$PWD/analytics-socket:/var/run/postgresql" \
  -e POSTGRES_HOST_AUTH_METHOD=trust postgres:18
export LESSON_DSN="host=$PWD/analytics-socket user=postgres dbname=postgres"
```

Wait for PostgreSQL to report readiness in the container logs. This fixture disables container networking, uses a local socket, and keeps database storage temporary. Trust authentication and the writable socket directory are local teaching conveniences. Record the actual server version because the image's major-version tag can resolve to a newer patch. Stop it afterward with `docker stop analytics-postgres`.

Save the following helper as `analytics_lab.py`. Autocommit keeps individual statements outside an accidental long transaction; the cleanup demonstration explicitly begins and rolls back its transaction. The timeouts keep unexpected waits bounded in this lab.

```python file=analytics_lab.py
import os
import psycopg

def connect():
    return psycopg.connect(
        os.environ['LESSON_DSN'], autocommit=True,
        connect_timeout=3,
        options='-c statement_timeout=6000 -c lock_timeout=4000',
    )

def scalar(connection, statement, parameters=()):
    return connection.execute(statement, parameters).fetchone()[0]
```

Save the next block beside it as `dedup_check.py`, and run `.venv/bin/python dedup_check.py`. `RANKED` is the reusable inner query; `WINNERS` supplies its outer filter. Python f-string composition inserts a fixed SQL fragment, while the tenant remains a bound `%s` parameter. It does not interpolate caller-supplied SQL.

```python file=dedup_check.py
from analytics_lab import connect
from psycopg import errors

RANKED = '''
SELECT tenant_id,delivery_id,event_key,source_version,payload,
       ROW_NUMBER() OVER (
           PARTITION BY tenant_id,event_key
           ORDER BY source_version DESC,arrived_at DESC,delivery_id DESC
       ) AS choice
FROM deliveries WHERE tenant_id=%s
'''
WINNERS = f'''WITH ranked AS ({RANKED})
SELECT event_key,delivery_id,source_version,payload
FROM ranked WHERE choice=1 ORDER BY event_key'''

with connect() as db:
    print('PostgreSQL',db.execute('SHOW server_version').fetchone()[0])
    db.execute('''CREATE TEMP TABLE deliveries(
        tenant_id text NOT NULL,delivery_id integer NOT NULL,
        event_key text NOT NULL,source_version integer NOT NULL,
        arrived_at timestamptz NOT NULL,payload text NOT NULL,
        PRIMARY KEY(tenant_id,delivery_id))''')
    rows = [
        ('acme',1,'A',1,'2026-01-01 10:00Z','original'),
        ('acme',2,'A',2,'2026-01-01 10:05Z','corrected'),
        ('acme',3,'A',2,'2026-01-01 10:05Z','corrected'),
        ('acme',4,'A',1,'2026-01-01 10:09Z','original'),
        ('acme',5,'B',1,'2026-01-01 10:01Z','separate'),
        ('other',1,'A',50,'2026-01-01 10:10Z','private'),
    ]
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO deliveries VALUES(%s,%s,%s,%s,%s,%s)',rows)
    expected = [('A',3,2,'corrected'),('B',5,1,'separate')]
    assert db.execute(WINNERS,('acme',)).fetchall() == expected
    assert db.execute(WINNERS,('other',)).fetchall() == [('A',1,50,'private')]
    assert db.execute(WINNERS,('absent',)).fetchall() == []
    wrong = db.execute('''SELECT delivery_id FROM deliveries
        WHERE tenant_id='acme' AND event_key='A'
        ORDER BY arrived_at DESC,delivery_id DESC LIMIT 1''').fetchone()[0]
    assert wrong == 4
    alternatives = db.execute('''SELECT DISTINCT event_key,payload FROM deliveries
        WHERE tenant_id='acme' ORDER BY event_key,payload''').fetchall()
    assert len(alternatives) == 3
    try:
        db.execute("INSERT INTO deliveries VALUES('acme',6,NULL,1,now(),'missing')")
    except errors.NotNullViolation:
        pass
    else:
        raise AssertionError('missing identity accepted')
    db.execute('BEGIN')
    deleted = db.execute(f'''WITH ranked AS ({RANKED})
        DELETE FROM deliveries d USING ranked r
        WHERE d.tenant_id=r.tenant_id AND d.delivery_id=r.delivery_id
          AND r.choice>1 RETURNING d.delivery_id''',('acme',)).fetchall()
    assert sorted(x[0] for x in deleted) == [1,2,4]
    assert db.execute(WINNERS,('acme',)).fetchall() == expected
    db.execute('ROLLBACK')
    assert db.execute('SELECT count(*) FROM deliveries').fetchone()[0] == 6
    assert db.execute(WINNERS,('acme',)).fetchall() == expected
    print('winners A=3/B=5; arrival-only chose obsolete 4; DISTINCT kept 3 variants; scoped delete rolled back; rerun stable')
```

The executed assertions selected deliveries 3 and 5, kept the other tenant separate, and returned no rows for an absent tenant. They reproduced the obsolete arrival-only winner, the extra DISTINCT variant, rejection of a missing key, and a rolled-back deletion preview. Repeating the query over unchanged input returned the same winners.

No production sort cost, concurrent cleanup, ingestion recovery, or source-version conflict policy was tested. A supporting index on scope and ordering columns may help particular workloads; inspect representative execution plans rather than assuming that retaining few winners means processing few attempts.

## 3.7.1.6 Try challenging the identity

Two extraction runs on the same document use different model versions and both need to remain in the evaluation report. A teammate partitions only by document ID and keeps the latest run. What is lost?

The partition merges distinct evaluation observations. If the report requires one result per document/model/run, that full identity must define the partition, and retries of the same observation are the duplicates. A survivor rule cannot repair an incorrectly chosen grain.

For an implementation variation, change delivery 2's version-2 payload to disagree with delivery 3. Add an audit grouping by tenant, event key, and source version with `HAVING COUNT(DISTINCT payload)>1`. Explain why this should trigger investigation even though ROW_NUMBER can still produce a deterministic answer. The deterministic answer solves selection; the audit questions whether selection is legitimate.

Deduplication is a decision about identity followed by a decision about evidence. ROW_NUMBER makes the survivor rule executable, but the rule deserves as much scrutiny as the SQL that applies it.

## Sources

- [PostgreSQL 18: Window Functions](https://www.postgresql.org/docs/18/functions-window.html) — ROW_NUMBER and ordering within partitions.
- [PostgreSQL 18: Window Functions Tutorial](https://www.postgresql.org/docs/18/tutorial-window.html) — row-preserving calculations and filtering through an outer query.
- [PostgreSQL 18: SELECT](https://www.postgresql.org/docs/18/sql-select.html) — DISTINCT, ordering, and query-stage behavior.
- [PostgreSQL 18: DELETE](https://www.postgresql.org/docs/18/sql-delete.html) — USING and RETURNING in the rolled-back cleanup experiment.

Verified on: 2026-12-12

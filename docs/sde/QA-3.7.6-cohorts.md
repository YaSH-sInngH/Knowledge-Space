<a id="topic-3-7-6"></a>
# 3.7.6 Cohorts

The dashboard's active-user count rises every month, and the team concludes that people keep returning. Then someone separates newly registered users from earlier users: most of the growth came from new accounts, while many previous users disappeared. A rising total concealed the question the team meant to ask.

Our hypothetical document service needs to follow groups of users from a shared starting period. A cohort is a population sharing a defined starting characteristic; here it is the calendar month of account acquisition. We will measure how many members open a document in each later calendar month, keeping the denominator and the observation window visible.

## 3.7.6.1 Define a metric that a query can actually answer

An account's `acquired_at` timestamp comes from the authoritative account table, not the first event remaining in a filtered log. Cohort month is that timestamp's UTC calendar month. The analysis includes acquisitions from January 1, 2026, through a supplied observation cutoff.

The return event is `document_open`. A heartbeat or background request does not count. A user counts at most once per cohort/activity month, regardless of how many documents they open. Activity before acquisition is excluded and would warrant a data-quality investigation outside this calculation.

Month 0 means the acquisition calendar month; month 1 is the next calendar month. A January 31 acquisition and a February 1 opening therefore contribute to month 1 despite being only one day apart. This is a calendar-period metric, not a rolling 30-day or exact elapsed-month metric. A different product question needs different time boundaries.

For each cohort and relative month, the numerator is distinct acquired users with qualifying activity in that calendar month. The denominator is all acquired users in the cohort, including users with no activity. Retention percentage is `100 * active_users / cohort_size`.

That metric measures activity in a particular period. It does not require uninterrupted return every month, and it is not “returned at any time on or after this month.” A user can disappear and return later. If the product uses another retention definition, make it explicit rather than comparing unlike percentages under one label.

## 3.7.6.2 Keep inactive people in the denominator

The fixture has January users a and b, February users c and d, and March user e. Their cohort sizes are 2, 2, and 1. Another tenant also has a user called a; composite tenant/user identity keeps that account separate.

User a opens a document in January, twice in February, and once in March. User b opens one in February. User c opens in February and March, and user d opens in March. User e has only a heartbeat and therefore no qualifying activity.

For the January cohort, month 0 has one active user out of two, month 1 has two out of two, and month 2 has one out of two: 50%, 100%, and 50%. Counting February's event rows instead of users would produce three events divided by two users, an impossible 150% for this user-retention definition.

Start the sizes query from accounts:

```sql
SELECT cohort_month,COUNT(*) AS cohort_size
FROM members GROUP BY cohort_month;
```

This fragment consumes `members`, the account population established in the complete query. Deriving sizes from an inner join to activity would discard users who never opened anything. The March cohort would disappear entirely and the denominator of other cohorts could shrink. A metric cannot reveal inactivity after removing inactive people from its population.

Month 0 need not be 100% under this definition. Acquisition and document opening are different events, and not every acquired user opens a document that month. If the cohort were defined by first qualifying document opening instead, month-0 activity would be built into membership. That would be another valid question, with another population.

## 3.7.6.3 Reduce events to one user-period observation

The next stage joins each member to their own tenant's events, restricts the kind and cutoff, and derives UTC activity month:

```sql
SELECT DISTINCT m.cohort_month,m.user_id,
    date_trunc('month',e.occurred_at AT TIME ZONE 'UTC')::date
        AS activity_month
```

This is the projection fragment from `user_months`. `date_trunc` moves the timestamp to its month's beginning; converting to date gives a stable month label. Explicit UTC conversion makes the calendar independent of the connection's session time zone.

DISTINCT here is legitimate because the intended grain is one member active in one month. It is not selecting a canonical event payload as in [3.7.1](QA-3.7.1-deduplication-with-row-number.md#topic-3-7-1). Both February openings by a reduce to one user-month row. Summing charges or counting distinct processing jobs would require a different grain and deduplication rule.

Then group these rows by cohort month and activity month and count them. Every row now contributes one active member, so the count is the numerator we defined. The account primary key and scoped join prevent duplicated membership or another tenant's activity from inflating it.

```text
accounts -> cohort members -> cohort sizes
                    |
                    +-> qualifying events
                              |
                         unique user-months
                              |
                        active-user counts
```

The two branches deliberately preserve different information. Sizes remember everyone acquired. User-months remember who was active. Combining them only after each is at its proper grain prevents event multiplicity from changing membership size.

## 3.7.6.4 Distinguish a measured zero from a future period

Set the observation cutoff to April 1, 2026, at 00:00 UTC, exclusive. January, February, and March are complete calendar months under this policy. April is not observed.

The query generates month ages 0, 1, and 2 for every existing cohort and computes each corresponding activity month. It left joins active counts onto that grid. A missing numerator in a fully observed month becomes zero. A month whose end exceeds the cutoff stays NULL, meaning not yet fully observed.

| acquisition cohort | size | month 0 | month 1 | month 2 |
|---|---|---|---|---|
| January | 2 | 50% | 100% | 50% |
| February | 2 | 50% | 100% | unobserved |
| March | 1 | 0% | unobserved | unobserved |

March month 0 is a measured zero because the completed month has no document opening by e. February month 2 corresponds to April and has not completed. Filling both with zero would falsely claim the newer cohort had a chance to return and failed.

This limitation of follow-up is often called right-censoring: observation ends before the future outcome can be measured. Our policy reports only fully completed calendar months. If the cutoff moves to March 15, even March month 0 is withheld, because comparing a partial March with complete January would mix observation lengths.

“Complete” here means the time interval has elapsed under the chosen cutoff. It does not guarantee every event has arrived from the collection pipeline. That is a separate completeness issue we will address next.

## 3.7.6.5 Build the grid and the guarded ratio

`generate_series(0,2)` produces the three relative ages. Adding `age * interval '1 month'` to the cohort month yields its activity-month label. We use first-of-month labels, avoiding ambiguity about adding a month to January 31.

A period is mature for this report when the beginning of its next month is no later than the cutoff expressed in UTC. The `observed` stage records that Boolean decision for each grid row. The final selection uses CASE:

```sql
CASE WHEN mature THEN COALESCE(users,0) END AS active_users,
CASE WHEN mature THEN
    ROUND(100.0*COALESCE(users,0)/cohort_size,2)
END AS percent
```

With no ELSE, CASE returns NULL for immature periods. COALESCE supplies zero only inside the mature branch. `100.0` requests numeric arithmetic rather than integer division truncating a fraction, and ROUND formats the numeric percentage to two decimal places. The result is a PostgreSQL numeric value, adapted to Python Decimal in the assertions.

Every generated cohort has at least one account, so its size is positive. A calendar report that manufactures empty acquisition cohorts would need an explicit zero-denominator policy. An absent tenant in this fixture returns no cohort rows rather than inventing a rate.

The full query binds tenant and cutoff in a one-row parameters CTE. It does not rely on today's date or mutate output silently as wall-clock time advances. That parameter makes the intended time horizon reviewable, although reproducibility also depends on which source events were known at execution time.

## 3.7.6.6 Connect the report to Chapter 9's pipeline responsibilities

This query is an analytical read over many account/event rows, contrasting with the small transactional writes that create accounts or record activity. [9.1.2 OLTP vs OLAP](README.md#topic-9-1-2) develops that workload distinction. OLTP means online transaction processing; OLAP means online analytical processing. A correct query can still consume too much capacity if run repeatedly on a busy transactional database without a workload plan.

[9.2.2 Facts, dimensions, and grain](README.md#topic-9-2-2) describes the modeling decisions already visible here: activity events are occurrences we analyze, accounts describe membership and acquisition, and user-month rows are a deliberate derived grain. If locations or subscription plans change, decide whether cohort segmentation uses the value at acquisition or the value now. [9.2.3 Slowly changing dimensions](README.md#topic-9-2-3) addresses preserving that historical meaning.

A late event can revise a past cell. After the initial run, the fixture inserts an opening by b that occurred on March 25. With the same April 1 event-time cutoff, January month 2 rises from one active user to two, changing 50% to 100%. The query is not nondeterministic: its input changed. Event time says when the action happened; ingestion time says when the analysis system learned about it. [9.6.1 Late-arriving data](README.md#topic-9-6-1) makes the recovery policy explicit.

A reproducible export may need an ingestion cutoff or a stored source snapshot in addition to an event-time cutoff. An incremental summary needs a bounded recomputation or correction policy for late data and changed acquisition facts. [9.5.2 Idempotent tasks and retries](README.md#topic-9-5-2) and [9.5.3 Backfills](README.md#topic-9-5-3) explain how to rerun that work without duplicating its derived results. Idempotent means repeating the operation has the same intended effect as applying it once.

Finally [9.6.4 Data-quality checks](README.md#topic-9-6-4) should test unique membership, scoped relationships, pre-acquisition events, event-kind validity, denominator preservation, and `0<=active_users<=cohort_size`. A plausible percentage is not evidence the underlying population is correct. A before/after difference between cohorts also does not prove a product change caused it; acquisition mix, seasonality, and observation policy can differ.

## 3.7.6.7 Run the complete cohort calculation

Reuse `analytics_lab.py` and the disposable PostgreSQL setup from 3.7.1. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Save the following as `cohort_check.py` and run `.venv/bin/python cohort_check.py`.

The accounts and events are temporary tables with a composite relationship. `COHORTS` implements the named stages already derived: params, members, sizes, user_months, active, grid, and observed. The tests compare the entire nine-row output, move the cutoff into a partial month, and insert the late event as a separate experiment.

```python file=cohort_check.py
from analytics_lab import connect
from datetime import date
from decimal import Decimal

COHORTS = '''WITH params AS (
    SELECT %s::text AS tenant_id,%s::timestamptz AS as_of
), members AS (
    SELECT u.user_id,u.acquired_at,
        date_trunc('month',u.acquired_at AT TIME ZONE 'UTC')::date AS cohort_month
    FROM accounts u JOIN params p ON u.tenant_id=p.tenant_id
    WHERE u.acquired_at>='2026-01-01 00:00Z'::timestamptz AND u.acquired_at<p.as_of
), sizes AS (
    SELECT cohort_month,COUNT(*) AS cohort_size FROM members GROUP BY cohort_month
), user_months AS (
    SELECT DISTINCT m.cohort_month,m.user_id,
        date_trunc('month',e.occurred_at AT TIME ZONE 'UTC')::date AS activity_month
    FROM members m JOIN params p ON true
    JOIN activity_events e ON e.tenant_id=p.tenant_id AND e.user_id=m.user_id
    WHERE e.kind='document_open' AND e.occurred_at>=m.acquired_at AND e.occurred_at<p.as_of
), active AS (
    SELECT cohort_month,activity_month,COUNT(*) AS users
    FROM user_months GROUP BY cohort_month,activity_month
), grid AS (
    SELECT s.*,g.age,(cohort_month+g.age*interval '1 month')::date AS activity_month
    FROM sizes s CROSS JOIN generate_series(0,2) AS g(age)
), observed AS (
    SELECT g.*,a.users,
        g.activity_month+interval '1 month'<=p.as_of AT TIME ZONE 'UTC' AS mature
    FROM grid g CROSS JOIN params p
    LEFT JOIN active a USING(cohort_month,activity_month)
)
SELECT cohort_month,age,cohort_size,
    CASE WHEN mature THEN COALESCE(users,0) END AS active_users,
    CASE WHEN mature THEN ROUND(100.0*COALESCE(users,0)/cohort_size,2) END AS percent
FROM observed ORDER BY cohort_month,age'''

with connect() as db:
    db.execute('''CREATE TEMP TABLE accounts(tenant_id text,user_id text,
        acquired_at timestamptz NOT NULL,PRIMARY KEY(tenant_id,user_id))''')
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO accounts VALUES(%s,%s,%s)',[
            ('acme','a','2026-01-05Z'),('acme','b','2026-01-20Z'),
            ('acme','c','2026-02-03Z'),('acme','d','2026-02-28Z'),
            ('acme','e','2026-03-12Z'),('other','a','2026-01-05Z')])
    db.execute('''CREATE TEMP TABLE activity_events(tenant_id text,event_id integer,
        user_id text,occurred_at timestamptz NOT NULL,kind text NOT NULL,
        PRIMARY KEY(tenant_id,event_id),
        FOREIGN KEY(tenant_id,user_id) REFERENCES accounts)''')
    records = [('acme',1,'a','2026-01-06Z','document_open'),
        ('acme',2,'a','2026-02-02Z','document_open'),
        ('acme',3,'a','2026-02-09Z','document_open'),
        ('acme',4,'b','2026-02-20Z','document_open'),
        ('acme',5,'a','2026-03-02Z','document_open'),
        ('acme',6,'c','2026-02-07Z','document_open'),
        ('acme',7,'c','2026-03-07Z','document_open'),
        ('acme',8,'d','2026-03-20Z','document_open'),
        ('acme',9,'c','2026-04-01Z','document_open'),
        ('acme',10,'c','2026-02-01Z','document_open'),
        ('acme',11,'e','2026-03-15Z','heartbeat'),
        ('other',1,'a','2026-03-02Z','document_open')]
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO activity_events VALUES(%s,%s,%s,%s,%s)',records)
    args = ('acme','2026-04-01 00:00Z')
    eligible = db.execute("""SELECT e.event_id FROM activity_events e
        JOIN accounts u ON (e.tenant_id,e.user_id)=(u.tenant_id,u.user_id)
        WHERE e.tenant_id=%s AND e.kind='document_open'
          AND e.occurred_at>=u.acquired_at AND e.occurred_at<%s
        ORDER BY e.event_id""",args).fetchall()
    assert eligible == [(i,) for i in range(1,9)]
    actual = db.execute(COHORTS,args).fetchall()
    expected = [
        (date(2026,1,1),0,2,1,Decimal('50.00')),
        (date(2026,1,1),1,2,2,Decimal('100.00')),
        (date(2026,1,1),2,2,1,Decimal('50.00')),
        (date(2026,2,1),0,2,1,Decimal('50.00')),
        (date(2026,2,1),1,2,2,Decimal('100.00')),
        (date(2026,2,1),2,2,None,None),
        (date(2026,3,1),0,1,0,Decimal('0.00')),
        (date(2026,3,1),1,1,None,None),
        (date(2026,3,1),2,1,None,None)]
    assert actual == expected
    assert db.execute(COHORTS,('absent',args[1])).fetchall() == []
    partial = db.execute(COHORTS,('acme','2026-03-15Z')).fetchall()
    assert all(r[3] is None for r in partial if r[0]==date(2026,3,1))
    # Simulate learning about an earlier event only after the original report.
    db.execute("INSERT INTO activity_events VALUES('acme',12,'b','2026-03-25Z','document_open')")
    revised = db.execute(COHORTS,args).fetchall()
    assert revised[2] == (date(2026,1,1),2,2,2,Decimal('100.00'))
    assert all(r[3] is None or 0<=r[3]<=r[2] for r in revised)
    print('January 50/100/50; February 50/100/unobserved; March 0/unobserved/unobserved; repeated user counted once; late event revises January month2 to100')
```

The executed assertions confirmed all nine cells, including measured March zero and three unobserved cells. They checked repeated activity counting once, exclusion of a pre-acquisition event and the nonqualifying heartbeat, the exclusive April boundary, tenant isolation, an absent population, withholding partial March, and revision after a late historical event. The final invariant bounded each observed numerator by its cohort size.

No warehouse materialization, ingestion-time snapshot, identity merging, pipeline retry, production query cost, or causal experiment was executed. Those Chapter 9 connections identify the operational work needed to maintain the metric, rather than claiming it has been implemented here.

## 3.7.6.8 Try defending the denominator

A teammate computes cohort size as the number of people who opened a document in month 0, then divides month-1 users by that number. Is that always wrong?

It answers a different question: follow users activated by that event in the acquisition month. It is not our retention of all acquired accounts. If month-1 numerators still include users who were not in that activated denominator, the ratio mixes populations and can exceed 100%. Define membership once, then restrict every numerator to that same population.

For a substantial variation, measure calendar-month retention of users first opening a document, instead of account-acquisition cohorts. Derive first qualifying activity from full appropriate history before applying a displayed cohort-date filter; otherwise older users with earlier events outside the filter can look newly activated. Rebuild the denominator from those first-open memberships and explain why month 0 should now be 100% for complete, consistently defined data.

A cohort table is a comparison of populations given comparable chances to act. The hardest part is preserving who belongs, what counts, and what has actually been observed; the SQL becomes trustworthy when those choices remain visible in every cell.

## Sources

- [PostgreSQL 18: Table Expressions](https://www.postgresql.org/docs/18/queries-table-expressions.html) — grouping, scoped joins, and preserving rows through outer joins.
- [PostgreSQL 18: Date/Time Functions and Operators](https://www.postgresql.org/docs/18/functions-datetime.html) — UTC conversion, month truncation, and month-interval arithmetic.
- [PostgreSQL 18: Set Returning Functions](https://www.postgresql.org/docs/18/functions-srf.html) — generating the relative-month grid.
- [PostgreSQL 18: Conditional Expressions](https://www.postgresql.org/docs/18/functions-conditional.html) — CASE and COALESCE used to distinguish observed zero from unobserved periods.

Verified on: 2026-12-12

<a id="topic-3-7-4"></a>
# 3.7.4 Gaps-and-islands

A customer asks how long each person kept using the document service on consecutive days. Alice opened documents on January 1, 2, 4, 5, and 8. The customer expects streak lengths 2, 2, and 1. Counting five active days loses the breaks; grouping by user loses them too.

This hypothetical report needs groups defined by continuity in an order, rather than by an existing category. A gap breaks that continuity. An island is a maximal run that remains connected under the chosen rule. We will derive the groups from neighboring observations, then change the rule to identify browsing sessions.

## 3.7.4.1 Establish the sequence before looking for breaks

The raw activity fixture contains two entries for Alice on January 2. A daily streak counts distinct active days, not event deliveries or document opens. First reduce to one `(user_id,active_day)` row within the selected tenant and exclude missing dates.

```sql
SELECT DISTINCT user_id,active_day FROM activity
WHERE tenant_id='acme' AND active_day IS NOT NULL;
```

Now Alice's ordered sequence is January 1, 2, 4, 5, 8. Bob has a separate January 2. Another tenant's Alice has January 3, which must not bridge acme's gap. Scope selection precedes all window calculations.

`active_day` is already a date in the agreed reporting calendar. When deriving it from timestamps, choose the business time zone explicitly before converting to a date. One elapsed 24-hour interval and two consecutive local calendar dates are not identical concepts, especially around daylight-saving changes. A missing or incorrectly normalized timestamp cannot be repaired by clever grouping.

The absence of a day means no qualifying activity was observed. It does not prove the person was inactive if collection failed. Interpret a streak alongside data completeness, rather than giving absent logs a stronger meaning than they support.

## 3.7.4.2 Remember the previous day, then mark a new beginning

For each user, LAG retrieves the preceding row's date in date order:

```sql
LAG(active_day) OVER (
    PARTITION BY user_id ORDER BY active_day
) AS previous_day
```

This expression is a fragment of the `neighbors` stage in the complete query. The first row has no predecessor, so LAG returns NULL. Later rows compare their date with `previous_day+1`, which is the next calendar date in PostgreSQL's date-plus-integer arithmetic.

If no predecessor exists, start an island. If the current date is later than the expected next date, start another island. Otherwise continue the existing one. After deduplication, a later ordered date cannot equal its predecessor, so the remaining contiguous case is exactly the following day.

| active_day | previous_day | starts_island | island |
|---|---|---|---|
| Jan 1 | NULL | 1 | 1 |
| Jan 2 | Jan 1 | 0 | 1 |
| Jan 4 | Jan 2 | 1 | 2 |
| Jan 5 | Jan 4 | 0 | 2 |
| Jan 8 | Jan 5 | 1 | 3 |

The boundary marker is a CASE expression returning integer 1 or 0. Its cumulative sum becomes the island label. Every new beginning increments the label once; continuation leaves it unchanged. SUM uses an explicit ROWS frame from the partition's beginning through the current row, making the prefix calculation visible.

```text
days:       1   2   |   4   5   |   8
new start:  1   0   |   1   0   |   1
sum:        1   1   |   2   2   |   3
```

Group by user and this calculated label. MIN gives the start date, MAX the end date, and COUNT the number of active days. Alice produces January 1–2 with two days, January 4–5 with two, and January 8 with one. Bob's label 1 belongs to Bob's partition and is unrelated to Alice's label 1.

## 3.7.4.3 Why the query needs several stages

The complete `DAYS` query has four named stages: days establishes the sequence, neighbors computes LAG, boundaries interprets the gap, and labeled accumulates starts. The final grouping consumes the label.

We cannot place LAG directly inside SUM's window call at the same query level. Window expressions cannot be arbitrarily nested that way. Staging also makes the reasoning inspectable: before labeling, we can print each row's predecessor and boundary decision. A correct final count is weaker evidence than being able to explain why each boundary exists.

A compact alternative subtracts the sequence number from each date:

```sql
active_day-(ROW_NUMBER() OVER (
    PARTITION BY user_id ORDER BY active_day
))::integer AS anchor
```

`::integer` casts ROW_NUMBER's bigint result to the integer type accepted for date subtraction. For January 1 at position 1 and January 2 at position 2, the anchor is the same date. At January 4/position 3, the date advanced two days while the position advanced one, so the anchor changes. Consecutive dates keep the anchor constant again.

That derivation depends on distinct dates and a fixed one-day step. Duplicate January 2 rows would advance the row number without advancing the date, corrupting the anchor. The explicit boundary method is easier to adapt when “connected” means something other than exactly adjacent days. The reference verifies both methods on the same deduplicated day fixture.

## 3.7.4.4 Change continuity from days to sessions

Now the UI team asks for browsing sessions: consecutive events remain in the same session while the gap is at most 30 minutes. More than 30 minutes begins a new one. This is a chosen product definition, not a universal session standard.

Alice's events occur at 09:00, 09:20, 09:50, 10:21, 10:21, and 11:00 UTC. Their gaps are absent, 20 minutes, 30 minutes, 31 minutes, zero, and 39 minutes. Session sizes become 3, 2, and 1.

The mechanism remains the same: LAG gets `previous_at`, CASE marks a new beginning, and a running sum labels the group. The condition changes to `occurred_at-previous_at>interval '30 minutes'`. Equality stays in the existing session; using >= would split 09:50 from the earlier events.

Equal timestamps need a stable event-ID tie-breaker for a deterministic ordered trace. They are not automatically duplicate events: two distinct interactions can occur at the same recorded instant. Canonicalize retry deliveries by their logical identity first, but do not discard genuine simultaneous events just because their timestamps match.

A session can last longer than 30 minutes in total. The rule compares adjacent events, not each event to the first event of the session. Continuous activity every 20 minutes can keep a session open for hours. If the product needs a maximum overall duration, this adjacent-gap rule does not encode it.

Late-arriving events can also merge groups. An event at 10:10 would connect 09:50 to 10:21 because both neighboring gaps fall below the threshold. A previously assigned session number is therefore a calculated label, not necessarily a durable business identifier. Incremental pipelines need a lateness and recomputation policy.

## 3.7.4.5 Do not confuse the previous row with all previous coverage

The same pattern appears when merging overlapping processing intervals, but the state needed changes. Consider ranges `[1,10]`, `[2,3]`, and `[9,12]`. The first range already covers through 10. Looking only at the immediately preceding end, 3, falsely suggests a break before 9.

To detect a true uncovered break, remember the maximum endpoint across **all** preceding ranges, not merely the previous row's endpoint. The reference computes a running MAX ending at `1 PRECEDING`. Before the third range it returns 10, whereas LAG(end) returns 3.

Then define the boundary comparison according to endpoint semantics. If touching ranges should merge, a start equal to previous coverage's end continues. If half-open ranges must overlap by a positive amount, touching is not overlap and the comparison changes. Fixed-step day anchors, adjacent-event sessions, and overlapping coverage share a pattern but require different state and continuity rules.

## 3.7.4.6 Execute the boundaries and counterexamples

Reuse `analytics_lab.py` and the disposable setup from [3.7.1](QA-3.7.1-deduplication-with-row-number.md#topic-3-7-1). Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Save the following as `islands_check.py` and run `.venv/bin/python islands_check.py`.

The tables are temporary and private to this connection. `DAYS` implements the staged derivation, `SESSIONS` changes its boundary rule, and the final compact query exposes the nested-range counterexample. The Python expected dates use `datetime.date`, matching Psycopg's adaptation of SQL dates.

```python file=islands_check.py
from analytics_lab import connect
from datetime import date

DAYS = '''WITH days AS (
    SELECT DISTINCT user_id,active_day FROM activity
    WHERE tenant_id=%s AND active_day IS NOT NULL
), neighbors AS (
    SELECT *,LAG(active_day) OVER(PARTITION BY user_id ORDER BY active_day) AS previous_day
    FROM days
), boundaries AS (
    SELECT *,CASE WHEN previous_day IS NULL OR active_day>previous_day+1
        THEN 1 ELSE 0 END AS starts_island FROM neighbors
), labeled AS (
    SELECT *,SUM(starts_island) OVER(PARTITION BY user_id ORDER BY active_day
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS island
    FROM boundaries
)
SELECT user_id,MIN(active_day),MAX(active_day),COUNT(*)
FROM labeled GROUP BY user_id,island ORDER BY user_id,MIN(active_day)'''
SESSIONS = '''WITH neighbors AS (
    SELECT *,LAG(occurred_at) OVER(
        PARTITION BY user_id ORDER BY occurred_at,event_id) AS previous_at
    FROM clicks WHERE tenant_id=%s
), boundaries AS (
    SELECT *,CASE WHEN previous_at IS NULL
        OR occurred_at-previous_at>interval '30 minutes' THEN 1 ELSE 0 END AS starts_session
    FROM neighbors
), labeled AS (
    SELECT *,SUM(starts_session) OVER(PARTITION BY user_id ORDER BY occurred_at,event_id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS session_no
    FROM boundaries
)
SELECT user_id,session_no,COUNT(*) FROM labeled
GROUP BY user_id,session_no ORDER BY user_id,session_no'''

with connect() as db:
    db.execute('CREATE TEMP TABLE activity(tenant_id text,user_id text,active_day date)')
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO activity VALUES(%s,%s,%s)',[
            ('acme','alice','2026-01-01'),('acme','alice','2026-01-02'),
            ('acme','alice','2026-01-02'),('acme','alice','2026-01-04'),
            ('acme','alice','2026-01-05'),('acme','alice','2026-01-08'),
            ('acme','alice',None),('acme','bob','2026-01-02'),
            ('other','alice','2026-01-03')])
    actual = db.execute(DAYS,('acme',)).fetchall()
    expected = [('alice',date(2026,1,1),date(2026,1,2),2),
                ('alice',date(2026,1,4),date(2026,1,5),2),
                ('alice',date(2026,1,8),date(2026,1,8),1),
                ('bob',date(2026,1,2),date(2026,1,2),1)]
    assert actual == expected
    alternative = db.execute('''WITH days AS (
        SELECT DISTINCT user_id,active_day FROM activity
        WHERE tenant_id=%s AND active_day IS NOT NULL
    ), keyed AS (
        SELECT *,active_day-(ROW_NUMBER() OVER(
            PARTITION BY user_id ORDER BY active_day))::integer AS anchor FROM days
    ) SELECT user_id,MIN(active_day),MAX(active_day),COUNT(*)
      FROM keyed GROUP BY user_id,anchor ORDER BY user_id,MIN(active_day)''',('acme',)).fetchall()
    assert alternative == expected
    assert db.execute(DAYS,('absent',)).fetchall() == []
    db.execute('''CREATE TEMP TABLE clicks(tenant_id text,user_id text,
        event_id integer,occurred_at timestamptz NOT NULL,
        PRIMARY KEY(tenant_id,event_id))''')
    times = ['09:00','09:20','09:50','10:21','10:21','11:00']
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO clicks VALUES(%s,%s,%s,%s)',[
            ('acme','alice',i,f'2026-01-01 {t}Z') for i,t in enumerate(times,1)])
    assert db.execute(SESSIONS,('acme',)).fetchall() == [('alice',1,3),('alice',2,2),('alice',3,1)]
    overlap = db.execute('''WITH ranges(start_at,end_at) AS(VALUES(1,10),(2,3),(9,12)),
        previous AS(SELECT *,LAG(end_at) OVER(ORDER BY start_at) AS immediate_end,
            MAX(end_at) OVER(ORDER BY start_at ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS covered_end
            FROM ranges)
        SELECT start_at,immediate_end,covered_end FROM previous ORDER BY start_at''').fetchall()
    assert overlap == [(1,None,None),(2,10,10),(9,3,10)]
    print('day islands lengths 2/2/1 plus bob1; duplicate day removed; 30-minute equality stays; sessions 3/2/1; running max handles nested ranges')
```

The executed checks confirmed Alice's day-island lengths 2/2/1, Bob's independent one-day island, removal of a duplicate date, and exclusion of a missing date and another tenant. Both daily methods agreed. Session counts were 3/2/1, including the exact 30-minute boundary and equal timestamps. The interval test showed preceding coverage 10 despite the immediately previous end being 3.

No ingestion-time recomputation, daylight-saving transition fixture, distributed stream watermark, or full interval-merging implementation was executed. The range experiment verifies the state distinction needed before constructing that extension.

## 3.7.4.7 Try allowing a missed day

The customer changes a streak rule: one missing day is allowed, so adjacent observed dates up to two days apart remain connected. What changes, and does the date-minus-row-number anchor still work?

Change the boundary condition from `active_day>previous_day+1` to `active_day>previous_day+2`. Alice's January 1, 2, 4, and 5 become one island; January 8 starts the next because its gap is three days. The old anchor no longer represents this rule: a tolerated two-day jump still changes date-minus-position. The explicit boundary model adapts directly.

For a substantial variation, add the late event at 10:10, predict the session labels, and run the query again. It connects the first two sessions into a five-event chain plus the new event, giving six events in the merged session and one at 11:00. Explain why persisting only the previous session numbers would now require correction rather than appending a new immutable session row.

A continuity query is a small state machine expressed through neighboring rows and accumulated boundaries. Its reliability comes from choosing the state that remembers enough history for the exact meaning of “connected.”

## Sources

- [PostgreSQL 18: Window Functions](https://www.postgresql.org/docs/18/functions-window.html) — LAG, ROW_NUMBER, and aggregate windows.
- [PostgreSQL 18: Window Function Calls](https://www.postgresql.org/docs/18/sql-expressions.html#SYNTAX-WINDOW-FUNCTIONS) — frames, preceding boundaries, and expression restrictions.
- [PostgreSQL 18: Date/Time Functions and Operators](https://www.postgresql.org/docs/18/functions-datetime.html) — date arithmetic, timestamp differences, and time-zone conversion.

Verified on: 2026-12-12

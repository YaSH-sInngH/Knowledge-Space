<a id="topic-3-7-5"></a>
# 3.7.5 Running totals

A January usage report says the customer has minus 40 processing credits. The account actually has 60. The report correctly added January's debits and refunds, but it discarded a 100-credit purchase made in December before calculating the balance.

The arithmetic is easy. The harder question is which history each displayed row must remember. This hypothetical ledger will expose the difference between period movement and account balance, then between event-by-event totals, daily totals, and calendar-based rolling windows.

## 3.7.5.1 Follow one balance through its events

A ledger records signed changes: a positive delta adds credits and a negative delta consumes them. We store integer credits with no fractional unit in this fixture. This avoids floating-point rounding and keeps the unit explicit; a real billing model must define its own precision and rounding policy.

The input is already one row per distinct business event. If the upstream source has duplicate deliveries, canonicalize those first using [3.7.1](QA-3.7.1-deduplication-with-row-number.md#topic-3-7-1). Repeated delivery is not automatically additional usage.

| event_id | occurred_at UTC | delta | balance after event |
|---|---|---|---|
| 1 | Dec 31, 09:00 | +100 | 100 |
| 2 | Jan 1, 09:00 | -20 | 80 |
| 3 | Jan 1, 09:00 | -10 | 70 |
| 4 | Jan 3, 10:00 | +5 | 75 |
| 5 | Jan 4, 09:00 | -15 | 60 |

The first balance is 100. Adding -20 gives 80, then -10 gives 70. A refund of 5 raises it to 75; another debit of 15 leaves 60. Running totals need not increase: they accumulate signed contributions.

For each event, the required frame is all events from the beginning of the selected account history through that event:

```sql
SUM(delta) OVER (
    ORDER BY occurred_at,event_id
    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
) AS balance
```

This window expression is a fragment of the runnable query. The fixture selects one tenant before computing it. For a report intentionally spanning accounts, use the full account key in PARTITION BY so each balance has its own history. A tenant with several credit accounts needs more than tenant ID as that key.

## 3.7.5.2 Give equal timestamps a deliberate interpretation

Events 2 and 3 share a timestamp. The product wants a reproducible row-by-row trace, so event ID supplies a tie-breaker. It defines display and calculation order within that timestamp; it does not prove the events happened causally in that order.

The explicit ROWS frame adds one ordered event at a time: 80 after event 2 and 70 after event 3. Omitting a frame from an ordered SUM ordinarily uses the default RANGE framing, which includes peers through the current ordering value. With only timestamp in that ordering, both January 1 rows see both same-time deltas and show 70.

```text
same timestamp, ROWS + ID:   100 -> 80 -> 70
same timestamp, peer frame:  100 -> 70 -> 70
```

Neither shape is inherently wrong. A timestamp-level cumulative report may want both peers to share the completed timestamp's total. A transaction trace may want each row's intermediate prefix. State the requirement, then specify ordering and frame accordingly. A final ORDER BY cannot repair a frame already calculated with another meaning.

## 3.7.5.3 Keep history in the calculation even when hiding it from view

January's movement is -20-10+5-15=-40. The January ending balance is the opening 100 plus that movement, or 60. Filtering source rows to January and then applying SUM computes the first question, not the second.

There are two useful constructions. One calculates the cumulative balance over the needed history in an inner stage and applies the display-period filter outside. December's event contributes without appearing in the final January table. The reference checks this against the mistaken early filter.

Another computes an opening balance from events strictly before the report start, then adds a running total of events within the half-open report interval. Half-open means the start is included and the end excluded, written `occurred_at>=start AND occurred_at<until`. Adjacent reports then avoid both counting and omitting the boundary event.

The daily query uses that second construction with January 1 inclusive and January 5 exclusive. Opening SUM over no prior rows becomes NULL, so COALESCE supplies zero **because this fixture defines no prior events as an opening balance of zero**. If history is incomplete or an imported opening balance exists elsewhere, that assumption is wrong. A missing history is not evidence of a zero balance.

This is a reporting calculation, not enforcement that an account never overspends. Concurrent spending must use the transaction, locking, version, or constraint mechanism required by the business invariant. A dashboard showing a correct prefix does not make a separate read-then-debit write path safe.

## 3.7.5.4 Fill the calendar before asking a calendar question

The daily event totals are January 1: -30, January 3: +5, and January 4: -15. January 2 has no ledger events. If the report should show every day, construct a calendar and left join those daily aggregates.

```sql
SELECT first_day+n AS day FROM params
CROSS JOIN LATERAL
    generate_series(0,until_day-first_day-1) AS g(n)
```

This fragment creates integer offsets from zero through the number of report days minus one. Adding each integer to the start date produces a date without depending on a timestamp session time zone. LATERAL allows the series arguments to use the current parameters row. The complete query uses one params row.

After joining, COALESCE changes the missing daily delta to zero because no events means no change in this complete ledger fixture. The resulting deltas are -30, 0, +5, -15. Adding their prefix totals to opening 100 gives daily balances 70, 70, 75, and 60.

Now a three-row frame over this filled calendar means three calendar dates, including the current one. On January 4 the sum is January 2's 0, January 3's +5, and January 4's -15, totaling -10. Without filling the calendar, the last three observed daily rows would include January 1's -30 and total -40 instead.

A three-row frame over raw events means three events. A time RANGE frame means a distance in the ordering value under the engine's supported syntax. These are different questions. Filling daily grain first makes the intended calendar-day question reconstructible from the rows.

The query derives each event's date with `AT TIME ZONE 'UTC'` before converting to date. A business-local report should use its named business time zone consistently for bucketing and interval boundaries. Around daylight-saving changes, a local day is not always 24 elapsed hours; select calendar or elapsed-time semantics deliberately.

## 3.7.5.5 Do not turn unknown amounts into zero change

Our ledger's delta is NOT NULL, so every stored event has a known signed contribution. In less constrained telemetry, an amount may be missing. PostgreSQL SUM ignores NULL inputs. The test sums 10, NULL, and -3 and gets 7, but COUNT(amount) is 2 while COUNT(*) is 3.

That 7 is the sum of known measurements, not necessarily the full true total. Reporting it as an exact total without a completeness indicator hides uncertainty. COALESCE is justified for an absent day's **known lack of events** under the fixture contract, not for an observed event whose amount failed to be measured.

Late events and corrections can change historical prefixes. If event time and ingestion time differ, decide whether an export is “events that occurred before cutoff” or “events known to the system by cutoff.” A reproducible historical report may need both cutoffs, immutable source versions, or snapshotting. The order column, temporal policy, and data-completeness claim must agree.

## 3.7.5.6 Execute balances, peers, and the missing day

Reuse `analytics_lab.py` and the disposable PostgreSQL setup from 3.7.1. Executed with PostgreSQL 18.1, CPython 3.13.11, and Psycopg 3.3.10. Save the complete reference as `totals_check.py` and run `.venv/bin/python totals_check.py`.

`RUNNING` implements the event prefix. `DAILY` contains the bounded period, opening balance, UTC daily grouping, calendar filling, and two explicit frames. The outer tests compare the interpretations on the same temporary ledger so changing populations cannot masquerade as a frame difference.

```python file=totals_check.py
from analytics_lab import connect
from datetime import date

RUNNING = '''SELECT event_id,occurred_at,delta,
    SUM(delta) OVER(ORDER BY occurred_at,event_id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS balance
FROM ledger WHERE tenant_id=%s'''
DAILY = '''WITH params AS (
    SELECT date '2026-01-01' AS first_day,date '2026-01-05' AS until_day
), daily AS (
    SELECT (occurred_at AT TIME ZONE 'UTC')::date AS day,SUM(delta) AS delta
    FROM ledger,params WHERE tenant_id=%s
      AND occurred_at>=first_day::timestamp AT TIME ZONE 'UTC'
      AND occurred_at<until_day::timestamp AT TIME ZONE 'UTC'
    GROUP BY (occurred_at AT TIME ZONE 'UTC')::date
), opening AS (
    SELECT COALESCE(SUM(delta),0) AS balance FROM ledger,params
    WHERE tenant_id=%s AND occurred_at<first_day::timestamp AT TIME ZONE 'UTC'
), calendar AS (
    SELECT first_day+n AS day FROM params
    CROSS JOIN LATERAL generate_series(0,until_day-first_day-1) AS g(n)
), filled AS (
    SELECT c.day,COALESCE(d.delta,0) AS delta FROM calendar c LEFT JOIN daily d USING(day)
)
SELECT day,delta,opening.balance+SUM(delta) OVER(
    ORDER BY day ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS balance,
    SUM(delta) OVER(ORDER BY day ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS last_three_days
FROM filled CROSS JOIN opening ORDER BY day'''

with connect() as db:
    db.execute('''CREATE TEMP TABLE ledger(tenant_id text,event_id integer,
        occurred_at timestamptz NOT NULL,delta integer NOT NULL,
        PRIMARY KEY(tenant_id,event_id))''')
    with db.cursor() as cursor:
        cursor.executemany('INSERT INTO ledger VALUES(%s,%s,%s,%s)',[
            ('acme',1,'2025-12-31 09:00Z',100),
            ('acme',2,'2026-01-01 09:00Z',-20),('acme',3,'2026-01-01 09:00Z',-10),
            ('acme',4,'2026-01-03 10:00Z',5),('acme',5,'2026-01-04 09:00Z',-15),
            ('other',1,'2026-01-01 09:00Z',999)])
    rowwise = db.execute(RUNNING,('acme',)).fetchall()
    assert [r[3] for r in rowwise] == [100,80,70,75,60]
    peers = db.execute('''SELECT event_id,SUM(delta) OVER(ORDER BY occurred_at)
        FROM ledger WHERE tenant_id='acme' ORDER BY occurred_at,event_id''').fetchall()
    assert peers[1:3] == [(2,70),(3,70)]
    right = db.execute(f'''WITH calculated AS ({RUNNING})
        SELECT event_id,balance FROM calculated
        WHERE occurred_at>='2026-01-01Z'::timestamptz ORDER BY occurred_at,event_id''',('acme',)).fetchall()
    wrong = db.execute('''SELECT event_id,SUM(delta) OVER(ORDER BY occurred_at,event_id
        ROWS UNBOUNDED PRECEDING) FROM ledger
        WHERE tenant_id='acme' AND occurred_at>='2026-01-01Z'::timestamptz
        ORDER BY occurred_at,event_id''').fetchall()
    assert right == [(2,80),(3,70),(4,75),(5,60)]
    assert wrong == [(2,-20),(3,-30),(4,-25),(5,-40)]
    days = db.execute(DAILY,('acme','acme')).fetchall()
    assert days == [(date(2026,1,1),-30,70,-30),(date(2026,1,2),0,70,-30),
                    (date(2026,1,3),5,75,-25),(date(2026,1,4),-15,60,-10)]
    missing = db.execute('''SELECT SUM(x),COUNT(x),COUNT(*)
        FROM(VALUES(10),(NULL),(-3)) AS amounts(x)''').fetchone()
    assert missing == (7,2,3)
    assert db.execute(RUNNING,('absent',)).fetchall() == []
    print('row balances 100/80/70/75/60; default peers jump to70; early filter loses100; filled days preserve balance; last3 calendar days=-10; unknown measurement counted')
```

The executed checks confirmed event balances 100/80/70/75/60, a default peer jump to 70 on both tied timestamps, and the 100-credit error from filtering history too early. The filled calendar retained January 2 at balance 70, and the last-three-calendar-day movement ended at -10. A separate check exposed the unknown amount through differing counts. Another tenant's 999 did not enter the calculations.

The test does not enforce spending invariants, measure large-history query cost, test daylight-saving transitions, or implement incremental correction of persisted daily summaries. For large ledgers, examine the sort and scan plan, account selectivity, and whether validated opening snapshots can reduce the required history without losing reconciliation evidence.

## 3.7.5.7 Try reconciling two totals

A report shows January movement -40 and ending balance 60. The reviewer says the numbers contradict each other. What question should you ask before changing SQL?

Ask for the opening balance and the exact period. An opening balance of 100 reconciles the report: `100 + (-40) = 60`. A movement and a balance are different metrics. If they still fail to reconcile after matching scope and cutoffs, investigate missing events, duplicates, corrections, units, and opening-snapshot lineage.

For an implementation variation, add a known zero-credit event on January 2 and an unknown amount in a separate telemetry table. The ledger's daily balances should remain unchanged; the zero event is real but contributes no movement. The telemetry's completeness count should change when an unknown measurement is present. Explain why both cases may have the same known sum but deserve different reporting language.

A running total is a promise about remembered history. Make its scope, order, frame, opening state, and completeness explicit, and every displayed balance becomes something the reader can reconcile.

## Sources

- [PostgreSQL 18: Window Function Calls](https://www.postgresql.org/docs/18/sql-expressions.html#SYNTAX-WINDOW-FUNCTIONS) — ROWS, peer-aware defaults, and frame boundaries.
- [PostgreSQL 18: Aggregate Functions](https://www.postgresql.org/docs/18/functions-aggregate.html) — SUM and COUNT behavior, including NULL and empty inputs.
- [PostgreSQL 18: Set Returning Functions](https://www.postgresql.org/docs/18/functions-srf.html) — generate_series and boundary behavior.
- [PostgreSQL 18: Date/Time Functions and Operators](https://www.postgresql.org/docs/18/functions-datetime.html) — date arithmetic and explicit time-zone conversions.

Verified on: 2026-12-12

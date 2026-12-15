<a id="topic-5-5-8"></a>
# 5.5.8 Tier 2: booking system (double booking, seat locking)

Alice and Bob both see seat A1 as available. Each clicks reserve before either screen updates. Later, Alice's payment succeeds just after her hold expires and Carol acquires the seat. A booking system must explain both races: who can hold the seat now, and what a late payment permits the service to confirm.

## 5.5.8.1 Make availability a projection, not a promise

A displayed seat map is a possibly stale read. The authoritative reservation transaction decides ownership. Define a seat by event plus seat identity, scoped to the owning tenant or venue. Two different performances can both have A1; uniqueness on the bare seat label would be wrong.

A **hold** grants temporary exclusive opportunity to confirm a booking. A **confirmed booking** is a durable allocation under the product's rules. A hold expiry releases that opportunity at a specified boundary; it does not reverse an external payment or stop a paused checkout process.

Expose create hold, inspect current hold state, confirm, and cancel. The create operation has a retained caller identity. A replay of an expired hold returns its historical identity rather than silently granting a new hold; an authorized status lookup must distinguish that receipt from current permission. Current permission is a state decision, not a property of having a receipt.

```text
seat map -> create hold -> pay/authorize outside SQL
                 |                    |
             expires? <----- confirm under current hold
                 |                    |
           another holder        booking committed
```

## 5.5.8.2 Serialize the scarce object, not every visitor

Start with one authoritative row for each event seat. A transaction locks or conditionally updates that row, checks its current hold, and assigns a new hold only if the existing one is absent or expired. The claim and seat pointer must commit together. A cache lock without authoritative enforcement can let two independent application instances both accept a reservation.

For a numbered seat, a unique seat allocation or conditional seat row is natural. For an arbitrary room time interval, uniqueness on `(room, start)` does not prevent overlapping bookings with different starts. PostgreSQL range exclusion constraints can enforce non-overlap for appropriately modeled room/time ranges. Use half-open intervals such as `[start,end)` when adjacent reservations should be allowed; define the local-time-to-instant policy before comparing times.

[5.4.9](QA-5.4.9-unique-constraints-row-locks-and-optimistic-locking-for-concurrent-registrations.md#topic-5-4-9) compared identity constraints, existing-row locks, and optimistic versions. Booking combines them: caller intent is unique, scarce capacity has one current owner, and a stale holder cannot confirm after ownership changes.

## 5.5.8.3 Keep payment outside the lock but inside the workflow

Never keep a database row lock open while a user completes payment authentication. That could block contenders for minutes and exhaust connections. Commit the hold, perform external payment work, then condition booking confirmation on the still-valid hold and its correlated payment facts.

The partial confirmation guard is:

```sql
AND until_time>?
AND EXISTS(SELECT 1 FROM seats
WHERE tenant=holds.tenant AND seat=holds.seat
AND current_hold=holds.id)
```

At expiry equality, an unconfirmed hold is invalid under this policy. A previously committed confirmation is replayable while that booking remains the current allocation; its original hold expiry does not cancel the booking. Even an unexpired timestamp is insufficient if the seat pointer no longer names that hold. The confirmation authority must also validate the authenticated holder and the expected event/price/payment state in a complete application.

Payment authorization and capture can sometimes support a useful staged workflow, but capabilities and lifetimes depend on the payment method and provider. If funds are captured after the seat is lost, retain a refund or reconciliation obligation. Do not grant the same seat twice to make a financial callback appear successful. A late provider event is not authority to bypass current allocation.

## 5.5.8.4 Execute the exact expiry boundary

The self-contained Python 3.13 file uses SQLite to serialize two real concurrent hold attempts. Ten logical seconds is the teaching hold interval, not a recommended checkout duration. Tenant/event/seat are fixed trusted fixture inputs so the scarce-state transition stays visible.

Runnable file: [seat_holds.py](code/5.5.8/seat_holds.py). From `docs/sde`, run `python code/5.5.8/seat_holds.py`. The complete file is reproduced below.

```python file=seat_holds.py
"""One-seat transactional hold/confirmation fixture with logical seconds."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE seats(tenant TEXT NOT NULL,seat TEXT,current_hold INTEGER,PRIMARY KEY(tenant,seat));
        INSERT INTO seats VALUES ('Acme','show7:A1',NULL);
        CREATE TABLE holds(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,key TEXT NOT NULL,seat TEXT,user TEXT NOT NULL,
                           until_time INTEGER,state TEXT,UNIQUE(tenant,key));
        ''')


def hold(path, key, user, now):
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT id,user FROM holds WHERE tenant=? AND key=?', ('Acme',key)).fetchone()
            if prior:
                if prior[1] != user:
                    raise ValueError('hold identity conflict')
                return prior[0]
            current = db.execute('SELECT h.id,h.until_time,h.state FROM seats s LEFT JOIN holds h '
                                 'ON h.id=s.current_hold WHERE s.tenant=? AND s.seat=?',
                                 ('Acme','show7:A1')).fetchone()
            old_id, until, state = current
            if state == 'confirmed' or (state == 'held' and now < until):
                return None
            if state == 'held':
                db.execute("UPDATE holds SET state='expired' WHERE id=?", (old_id,))
            token = db.execute('INSERT INTO holds(tenant,key,seat,user,until_time,state) VALUES (?,?,?,?,?,?)',
                               ('Acme',key,'show7:A1',user,now+10,'held')).lastrowid
            db.execute('UPDATE seats SET current_hold=? WHERE tenant=? AND seat=?', (token,'Acme','show7:A1'))
            return token


def confirm(path, token, user, now):
    with closing(sqlite3.connect(path)) as db:
        with db:
            return db.execute("UPDATE holds SET state='confirmed' WHERE id=? AND user=? "
                "AND (state='confirmed' OR (state='held' AND until_time>?)) AND EXISTS(SELECT 1 FROM seats WHERE tenant=holds.tenant "
                'AND seat=holds.seat AND current_hold=holds.id)', (token,user,now)).rowcount == 1


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'booking.db'; setup(path)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda user: (user,hold(path,user,user,0)), ['alice','bob']))
        winners = [(user,token) for user,token in results if token is not None]
        assert len(winners) == 1
        user, token = winners[0]
        assert not confirm(path, token, user, 10)
        replacement = hold(path, 'replacement', 'carol', 10)
        assert replacement != token
        assert not confirm(path, token, user, 11)
        assert confirm(path, replacement, 'carol', 11)
        assert confirm(path, replacement, 'carol', 100)  # replay of committed booking
        assert hold(path, 'another', 'dave', 101) is None
        assert hold(path, user, user, 101) == token  # historical receipt, not new permission
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT state FROM holds ORDER BY id').fetchall() == [('expired',),('confirmed',)]
    print('competing holds, exact expiry, obsolete confirmation, and confirmed-seat exclusion passed')


if __name__ == '__main__':
    main()
```


Exactly one contender obtains a hold at time zero. At time 10, confirmation is refused. Carol then receives a different hold identity; the former holder's time-11 confirmation is still refused, while Carol succeeds. Replaying Carol’s committed confirmation after the old hold deadline still succeeds. A fourth visitor cannot obtain a confirmed seat. Replaying the old request returns the expired hold ID rather than allocating another seat.

Execution used CPython 3.13.11 and SQLite 3.45.1. It checks local transactions, concurrency, expiry equality, ownership replacement, and a single confirmed allocation. It does not implement payment, HTTP authorization, PostgreSQL exclusion constraints, multiple venues, or distributed failure recovery. A fresh request adapter must validate identifiers and obtain trusted time; the callable fixture is not a public booking API.

## 5.5.8.5 Let hot events dictate admission and observability

Assume a hypothetical release of 10,000 seats with 100,000 visitors arriving in ten seconds. That is about 10,000 incoming attempts per second, but a single popular seat is still one serialized decision. More frontend replicas cannot make two owners of that seat valid. A waiting room or admission queue can protect the reservation database, while the final transaction still arbitrates availability.

A stale seat map can be acceptable if the UI explains that selection is not confirmation. A cached “available” value must never override the database's refusal. Hold creation needs abuse controls so bots cannot reserve every seat repeatedly; expiry, per-principal limits, and recovery of abandoned sessions are product and fairness decisions.

A cleanup job is useful for updating displayed state and storage, but confirmation must enforce expiry even if that job is delayed. Otherwise a stopped cleanup worker extends holds silently. Cancellation should release only its own current allocation and make financial follow-up explicit. Operational tools that forcibly reassign seats need the same audit and ownership conditions as customer routes.

Measure contention refusals, lock waits, holds-to-bookings conversion, expired holds, late payment facts, and pending refund/reconciliation age. Fast successful seat-map reads do not prove the authoritative write path is healthy.

## 5.5.8.6 Try trusting the callback too much

A payment-paid callback names Alice's expired hold. Carol now has the confirmed seat. Should the callback mark Alice confirmed too?

No. Validate the hold and allocation state, retain the financial fact, and schedule the appropriate refund or investigation if necessary. Current seat authority and payment evidence must both be respected; neither can erase the other.

For another exercise, enforce uniqueness only on `(room, start_time)` for room reservations. A 10:00–11:00 meeting and a 10:30–11:30 meeting have different start times but overlap. Model interval conflict explicitly instead of assuming one unique timestamp captures capacity.

A reservation is a current claim on something scarce, not a lasting promise created by a stale screen or a successful payment alone. A correct booking workflow preserves both allocation authority and the obligations left by payments that arrive too late.

## Sources

- [PostgreSQL 18 explicit locking](https://www.postgresql.org/docs/18/explicit-locking.html) — Existing-row coordination and lock lifetime.
- [PostgreSQL 18 range constraints](https://www.postgresql.org/docs/18/rangetypes.html#RANGETYPES-CONSTRAINT) — Documented exclusion constraints for overlapping reservations; not executed by the SQLite fixture.
- [PostgreSQL 18 constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — Unique/exclusion distinctions and constraint scope.

Verified on: 2026-12-15

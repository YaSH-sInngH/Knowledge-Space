<a id="topic-5-5-7"></a>
# 5.5.7 Tier 2: payments/wallet/fund transfer (ledger, idempotency)

Acme gives Alice a prepaid wallet for Guide purchases. Alice transfers 80 cents to Bob while another request tries to spend the same 80 cents. Both requests read a balance of 100 cents before either finishes. A display balance is not enough to decide which spending can be accepted. We need an authoritative posting boundary, a reconstructible history, and a separate account of what an external payment provider has actually settled.

## 5.5.7.1 Start with a closed transfer before adding a payment network

A **ledger** records financial movements with identities and accounting meaning. A wallet balance is a projection of those movements plus an opening state. In a closed internal transfer, the sender decreases by an amount and the receiver increases by the same amount in the same currency. That preserves total value within the modeled boundary.

Double-entry accounting balances debits and credits across accounts; debit does not universally mean subtraction, because account types and accounting perspective matter. Our code uses signed wallet movements, not a complete chart of accounts. The two entries `-80` and `+80` form a balanced internal transfer projection, while the prose's accounting source explains the broader model.

Use integer minor units with explicit currency and currency-specific scale. The example fixes USD cents; it does not imply every currency has two decimal places. Reject booleans, negative values, self-transfer under this policy, unsupported currencies, and amounts outside declared limits before creating effects. Avoid binary floating-point for stored monetary quantities.

```text
trusted transfer request -> one posting transaction
                            |       |        |
                       source    target    journal
                        -80       +80      -80,+80
```

The fixture begins from a trusted opening snapshot of Alice=100 and Bob=0. It journals subsequent transfers only; it does not invent an unbalanced “funding event” as a complete accounting record. Reconstruction therefore means opening balance plus retained movements.

## 5.5.7.2 Tie authorization, intent, and available funds together

Authenticate the caller, authorize the source wallet and permitted transfer, and derive tenant scope from trusted context. Knowing Bob's wallet ID is not permission to debit Alice. A tenant-qualified database identity prevents equal local names in another tenant from accidentally matching the transfer.

A request key names the intended transfer. Store source, target, amount, and currency alongside it. A repeated matching key returns its accepted receipt; changed meaning is a conflict. A new key means a new spending attempt even if the amount is identical.

Do not read balance in one transaction and debit unconditionally in another. The decisive partial statement is:

```sql
UPDATE wallets SET balance=balance-?
WHERE tenant=? AND id=? AND balance>=?;
```

Only an update that finds sufficient current balance can proceed to credit and journal insertion. All those changes commit together. If the target does not exist or journal insertion fails, rollback must restore the source debit too. The example verifies both wallets and currency before mutation and serializes local writers in SQLite.

At Alice=100, one 80-cent transfer leaves 20. The next 80-cent debit changes zero rows and is refused. A `CHECK(balance>=0)` is useful defense, but the conditional statement also makes insufficient funds an explicit domain outcome rather than an undifferentiated database error.

## 5.5.7.3 Keep posted history stable while correcting mistakes

A posted entry should not be edited away to hide an error. A correction records a new linked reversal or adjustment under its own authorized identity and accounts for any already consumed funds. Repeating a reversal must not reverse twice. Available balance and posted balance may differ when holds reserve funds for work not yet settled.

A **hold** reserves capacity to spend without necessarily making the final accounting movement. Its expiry, capture, and release need a state machine. Capturing after a released hold or releasing twice can manufacture purchasing power if those transitions are not conditional and idempotent.

The local fixture deliberately implements immediate closed transfers only. It excludes holds, fees, foreign exchange, interest, chargebacks, external funding, and regulatory workflows. Those extensions require additional account types and rules rather than extra nullable columns with unclear meaning.

Runnable file: [wallet_journal.py](code/5.5.7/wallet_journal.py). From `docs/sde`, run `python code/5.5.7/wallet_journal.py`. The complete file is reproduced below.

```python file=wallet_journal.py
"""Closed two-wallet USD-cent transfer fixture; no payment network integration."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE wallets(tenant TEXT NOT NULL,id TEXT,opening INTEGER,balance INTEGER CHECK(balance>=0),
                             currency TEXT,PRIMARY KEY(tenant,id));
        INSERT INTO wallets VALUES ('Acme','alice',100,100,'USD'),('Acme','bob',0,0,'USD');
        CREATE TABLE transfers(tenant TEXT NOT NULL,key TEXT NOT NULL,source TEXT NOT NULL,target TEXT,amount INTEGER,currency TEXT,
                               PRIMARY KEY(tenant,key));
        CREATE TABLE entries(tenant TEXT NOT NULL,key TEXT NOT NULL,wallet TEXT,delta INTEGER,
                             PRIMARY KEY(tenant,key,wallet));
        ''')


def transfer(path, tenant, key, source, target, amount, fail=False):
    if type(amount) is not int or not 0 < amount <= 1_000_000 or source == target:
        raise ValueError('invalid amount or self-transfer')
    meaning = (source, target, amount, 'USD')
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT source,target,amount,currency FROM transfers WHERE tenant=? AND key=?',
                               (tenant, key)).fetchone()
            if prior:
                if prior != meaning:
                    raise ValueError('transfer identity conflict')
                return 'replay'
            found = db.execute('SELECT id FROM wallets WHERE tenant=? AND id IN (?,?) AND currency=?',
                               (tenant, source, target, 'USD')).fetchall()
            if len(found) != 2:
                raise ValueError('wallet or currency mismatch')
            if not db.execute('UPDATE wallets SET balance=balance-? WHERE tenant=? AND id=? AND balance>=?',
                              (amount, tenant, source, amount)).rowcount:
                return 'insufficient'
            db.execute('UPDATE wallets SET balance=balance+? WHERE tenant=? AND id=?', (amount, tenant, target))
            db.execute('INSERT INTO transfers VALUES (?,?,?,?,?,?)', (tenant, key, *meaning))
            db.executemany('INSERT INTO entries VALUES (?,?,?,?)',
                           [(tenant, key, source, -amount), (tenant, key, target, amount)])
            if fail:
                raise RuntimeError('before transfer commit')
        return 'posted'


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'wallet.db'; setup(path)
        try:
            transfer(path, 'Acme', 'failed', 'alice', 'bob', 20, fail=True)
        except RuntimeError:
            pass
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda key: transfer(path, 'Acme', key, 'alice', 'bob', 80), ['t1','t2']))
        assert sorted(outcomes) == ['insufficient', 'posted']
        with closing(sqlite3.connect(path)) as db:
            key = db.execute('SELECT key FROM transfers').fetchone()[0]
            assert db.execute('SELECT id,balance FROM wallets ORDER BY id').fetchall() == [('alice',20),('bob',80)]
            assert db.execute('SELECT sum(delta) FROM entries').fetchone() == (0,)
            for wallet, opening, balance in db.execute('SELECT id,opening,balance FROM wallets'):
                movement = db.execute('SELECT coalesce(sum(delta),0) FROM entries WHERE wallet=?', (wallet,)).fetchone()[0]
                assert opening+movement == balance
        assert transfer(path, 'Acme', key, 'alice', 'bob', 80) == 'replay'
    print('balanced postings, competing debits, rollback, replay, and balance reconstruction passed')


if __name__ == '__main__':
    main()
```


The file was executed with CPython 3.13.11 and SQLite 3.45.1. A forced exception before commit leaves no failed transfer posting. Two concurrent calls then compete for the same funds: one posts, the other reports insufficient balance. Assertions require Alice=20, Bob=80, zero net journal movement, and per-wallet reconstruction from the opening snapshot. Replaying the winning identity makes no new posting.

These are real local transactions but not a tested banking system or a PostgreSQL deadlock/failover experiment. In a PostgreSQL design with multiple account locks, acquire locks in a consistent order and handle transaction retries under the retained request identity. For higher throughput, partition by the transaction locality actually required; moving the two wallets onto different authorities changes the atomicity problem.

## 5.5.7.4 Add the provider without treating its reply as settlement

Taking an external payment is not the same as moving money between two internal projections. Retain payment intent and provider operation identity, verify callback authenticity, and reconcile with the provider's authoritative records. A timeout after provider acceptance creates an ambiguous operation; [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4) explains the recovery choices.

Provider accepted, authorized, captured, available, refunded, and disputed are different facts under provider contracts. Stripe's balance-transaction documentation, for example, distinguishes pending and available balances and exposes sources for reconciliation. No universal settlement interval or guarantee is assumed here.

Posting a local credit from an unverified browser success page can grant value without a confirmed payment. A signed webhook still needs account, object, amount, currency, and transition checks; duplicate event IDs and duplicate business effects need separate identities. Reconciliation should find both missing local postings and unexplained provider movements, with explicit investigation states rather than silently forcing totals to agree.

## 5.5.7.5 Estimate contention and choose the unit of serial work

Assume 100 transfers per second touching one shared tenant wallet. Even if total database capacity is higher, every update to that wallet competes on the same authoritative balance. More API instances cannot remove that dependency. A ledger optimized for account transfers or a redesigned reservation structure may help, but it must preserve ordering and balance limits.

Audit latency, rejected debits, ambiguous provider operations, reconciliation lag, and journal/projection disagreement independently. Backups and restoration must preserve operation identities and the history needed to reconstruct balances. Deleting dedupe rows before possible provider replay can turn an old payment event into a new local credit.

## 5.5.7.6 Try a refund that erases history

A colleague proposes changing the original transfer amount from 80 to zero to reverse it. Why is that unsafe as the normal correction mechanism?

It destroys the original accepted fact and can invalidate receipts and reconciliation. Record an authorized linked reversal or adjustment, then reconstruct the resulting balance with both facts visible.

For another exercise, make debit and credit separate commits. A crash between them can remove funds without crediting Bob. Keep the internal posting atomic, or explicitly redesign the cross-authority workflow and its compensation/reconciliation rules before distributing the accounts.

A balance is a useful answer only when its accepted movements can explain it. Payment design becomes defensible when internal posting, external settlement evidence, and recovery identities each retain their own precise meaning.

## Sources

- [TigerBeetle: Financial Accounting](https://docs.tigerbeetle.com/coding/financial-accounting/) — Primary ledger-system explanation of accounting perspective and balanced debit/credit concepts; no TigerBeetle deployment tested.
- [Stripe balance transaction types](https://docs.stripe.com/reports/balance-transaction-types) — Pending/available provider balance evidence and transaction-source reconciliation.
- [PostgreSQL 18 transaction isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — Concurrent conditional-update behavior when adapting the local transfer to PostgreSQL.

Verified on: 2026-12-15

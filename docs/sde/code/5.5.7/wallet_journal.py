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

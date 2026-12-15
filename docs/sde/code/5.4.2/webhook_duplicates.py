"""Starts AFTER signature verification; synthetic trusted event envelopes."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE expected (
          account TEXT, invoice TEXT, tenant TEXT, amount INTEGER,
          PRIMARY KEY(account,invoice));
        INSERT INTO expected VALUES ('acct-A','inv-7','Acme',500);
        INSERT INTO expected VALUES ('acct-B','inv-7','Beta',800);
        INSERT INTO expected VALUES ('acct-A','inv-8','Acme',500);
        CREATE TABLE inbox (
          account TEXT, event TEXT, invoice TEXT, kind TEXT, amount INTEGER,
          PRIMARY KEY(account,event));
        CREATE TABLE receipts (
          account TEXT, invoice TEXT, tenant TEXT, amount INTEGER,
          PRIMARY KEY(account,invoice));
        ''')


def receive_verified(path, account, event, invoice, kind, amount):
    if any(type(x) is not str or not x for x in (account, event, invoice, kind)):
        raise ValueError('invalid envelope identity')
    if kind != 'invoice.paid' or type(amount) is not int or amount <= 0:
        raise ValueError('unsupported or malformed event')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            expected = db.execute('SELECT tenant,amount FROM expected '
                                  'WHERE account=? AND invoice=?', (account, invoice)).fetchone()
            if expected is None or expected[1] != amount:
                raise ValueError('unknown invoice or mismatched amount')
            meaning = (invoice, kind, amount)
            prior = db.execute('SELECT invoice,kind,amount FROM inbox '
                               'WHERE account=? AND event=?', (account, event)).fetchone()
            if prior is not None:
                if prior != meaning:
                    raise ValueError('event identity conflict')
                return 'acknowledge'
            db.execute('INSERT INTO inbox VALUES (?,?,?,?,?)', (account, event, *meaning))
            db.execute('INSERT INTO receipts VALUES (?,?,?,?) '
                       'ON CONFLICT(account,invoice) DO NOTHING',
                       (account, invoice, expected[0], amount))
        return 'acknowledge'


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'webhooks.db'
        setup(path)
        for event in ['evt-1', 'evt-1', 'evt-2']:
            assert receive_verified(path, 'acct-A', event, 'inv-7', 'invoice.paid', 500) == 'acknowledge'
        assert receive_verified(path, 'acct-B', 'evt-1', 'inv-7', 'invoice.paid', 800) == 'acknowledge'
        for args in [('acct-A', 'bad', 'inv-7', 'invoice.paid', 499),
                     ('acct-X', 'bad', 'inv-7', 'invoice.paid', 500),
                     ('acct-A', 'bad', 'inv-7', 'invoice.paid', True),
                     ('acct-A', 'evt-1', 'inv-8', 'invoice.paid', 500)]:
            try:
                receive_verified(path, *args)
            except ValueError:
                pass
            else:
                raise AssertionError('invalid event accepted')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM inbox').fetchone() == (3,)
            assert db.execute('SELECT tenant,amount FROM receipts ORDER BY tenant').fetchall() == [
                ('Acme', 500), ('Beta', 800)]
    print('same-event replay, distinct-event duplicate, account scope, invalid inputs passed')


if __name__ == '__main__':
    main()

"""One-SKU local order and late-payment recovery fixture."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE stock(sku TEXT PRIMARY KEY,available INTEGER CHECK(available>=0),price INTEGER);
        INSERT INTO stock VALUES ('book',1,500);
        CREATE TABLE orders(tenant TEXT NOT NULL,key TEXT NOT NULL,sku TEXT,quantity INTEGER,unit_price INTEGER,state TEXT,
                            PRIMARY KEY(tenant,key));
        CREATE TABLE events(event TEXT PRIMARY KEY,tenant TEXT NOT NULL,key TEXT NOT NULL,amount INTEGER);
        CREATE TABLE outbox(tenant TEXT NOT NULL,key TEXT NOT NULL,action TEXT,PRIMARY KEY(tenant,key,action));
        ''')


def place(path, tenant, key, sku, quantity):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError('invalid quantity')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT sku,quantity FROM orders WHERE tenant=? AND key=?', (tenant,key)).fetchone()
            if old:
                if old != (sku,quantity):
                    raise ValueError('order identity conflict')
                return 'replay'
            price = db.execute('SELECT price FROM stock WHERE sku=?', (sku,)).fetchone()
            if price is None:
                raise ValueError('unknown SKU')
            if not db.execute('UPDATE stock SET available=available-? WHERE sku=? AND available>=?',
                              (quantity,sku,quantity)).rowcount:
                return 'unavailable'
            db.execute('INSERT INTO orders VALUES (?,?,?,?,?,?)', (tenant,key,sku,quantity,price[0],'awaiting'))
            db.execute('INSERT INTO outbox VALUES (?,?,?)', (tenant,key,'request_payment'))
        return 'accepted'


def cancel(path, tenant, key):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT sku,quantity,state FROM orders WHERE tenant=? AND key=?', (tenant,key)).fetchone()
            if row[2] != 'awaiting':
                return False
            db.execute("UPDATE orders SET state='cancelled' WHERE tenant=? AND key=?", (tenant,key))
            db.execute('UPDATE stock SET available=available+? WHERE sku=?', (row[1],row[0]))
        return True


def paid_verified(path, event, tenant, key, amount):
    if type(amount) is not int or amount <= 0:
        raise ValueError('invalid verified payment amount')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            quantity, price, state = db.execute('SELECT quantity,unit_price,state FROM orders '
                                               'WHERE tenant=? AND key=?', (tenant,key)).fetchone()
            if amount != quantity*price:
                raise ValueError('payment does not match accepted quote')
            prior = db.execute('SELECT tenant,key,amount FROM events WHERE event=?', (event,)).fetchone()
            if prior:
                if prior != (tenant,key,amount):
                    raise ValueError('event identity conflict')
                return
            db.execute('INSERT INTO events VALUES (?,?,?,?)', (event,tenant,key,amount))
            if state == 'awaiting':
                next_state, action = 'paid', 'fulfill'
            elif state == 'cancelled':
                next_state, action = 'refund_pending', 'refund'
            else:
                return
            db.execute('UPDATE orders SET state=? WHERE tenant=? AND key=?', (next_state,tenant,key))
            db.execute('INSERT INTO outbox VALUES (?,?,?) ON CONFLICT DO NOTHING', (tenant,key,action))


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'orders.db'; setup(path)
        assert place(path,'Acme','o1','book',1) == 'accepted'
        assert place(path,'Acme','o1','book',1) == 'replay'
        assert place(path,'Beta','o2','book',1) == 'unavailable'
        assert cancel(path,'Acme','o1')
        assert not cancel(path,'Acme','o1')
        assert place(path,'Beta','o2','book',1) == 'accepted'
        paid_verified(path,'payment-A','Acme','o1',500)
        paid_verified(path,'payment-A','Acme','o1',500)
        paid_verified(path,'payment-B','Beta','o2',500)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT tenant,state FROM orders ORDER BY tenant').fetchall() == [
                ('Acme','refund_pending'),('Beta','paid')]
            assert db.execute('SELECT available FROM stock').fetchone() == (0,)
            assert db.execute("SELECT count(*) FROM outbox WHERE action='refund'").fetchone() == (1,)
            assert db.execute("SELECT count(*) FROM outbox WHERE action='fulfill'").fetchone() == (1,)
    print('quote retention, reservation replay, cancel release, late payment refund, fulfillment passed')


if __name__ == '__main__':
    main()

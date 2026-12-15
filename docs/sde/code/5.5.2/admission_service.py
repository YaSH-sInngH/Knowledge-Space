"""Transactional multi-policy admission; local SQLite, supplied logical time."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE buckets(name TEXT PRIMARY KEY,credit INTEGER,last_ms INTEGER,
                             capacity INTEGER,rate INTEGER);
        INSERT INTO buckets VALUES ('global',6000,0,6,2),('Acme',3000,0,3,1),('Beta',3000,0,3,1);
        CREATE TABLE admissions(tenant TEXT NOT NULL,key TEXT NOT NULL,cost INTEGER,active INTEGER,
                                PRIMARY KEY(tenant,key));
        ''')


def admit(path, tenant, key, now_ms, cost=1):
    if tenant not in {'Acme', 'Beta'} or type(cost) is not int or not 1 <= cost <= 3:
        raise ValueError('invalid trusted policy input')
    if type(key) is not str or not key:
        raise ValueError('nonempty admission identity required')
    if type(now_ms) is not int or now_ms < 0:
        raise ValueError('invalid time')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT cost FROM admissions WHERE tenant=? AND key=?', (tenant, key)).fetchone()
            if prior:
                if prior != (cost,):
                    raise ValueError('admission identity conflict')
                return 'replay'
            if db.execute('SELECT count(*) FROM admissions WHERE active=1').fetchone()[0] >= 2:
                return 'concurrency_full'
            updates = []
            for name in ('global', tenant):
                credit, last, capacity, rate = db.execute('SELECT credit,last_ms,capacity,rate '
                    'FROM buckets WHERE name=?', (name,)).fetchone()
                if now_ms < last:
                    raise ValueError('clock moved backward')
                credit = min(capacity*1000, credit+(now_ms-last)*rate)
                if credit < cost*1000:
                    return 'rate_exceeded'
                updates.append((credit-cost*1000, now_ms, name))
            db.executemany('UPDATE buckets SET credit=?,last_ms=? WHERE name=?', updates)
            db.execute('INSERT INTO admissions VALUES (?,?,?,1)', (tenant, key, cost))
        return 'admitted'


def finish(path, tenant, key):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('UPDATE admissions SET active=0 WHERE tenant=? AND key=?', (tenant, key))


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'limits.db'; setup(path)
        assert admit(path, 'Acme', 'a', 0) == 'admitted'
        assert admit(path, 'Acme', 'b', 0) == 'admitted'
        assert admit(path, 'Beta', 'c', 0) == 'concurrency_full'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT credit FROM buckets WHERE name='Beta'").fetchone() == (3000,)
        finish(path, 'Acme', 'a')
        assert admit(path, 'Beta', 'c', 0) == 'admitted'
        assert admit(path, 'Acme', 'a', 0) == 'replay'
        finish(path, 'Acme', 'b'); finish(path, 'Beta', 'c')
        with closing(sqlite3.connect(path)) as db:
            before = db.execute("SELECT credit,last_ms FROM buckets WHERE name='global'").fetchone()
        assert admit(path, 'Acme', 'd', 0, cost=2) == 'rate_exceeded'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("SELECT credit,last_ms FROM buckets WHERE name='global'").fetchone() == before
        assert admit(path, 'Acme', 'd', 1000, cost=2) == 'admitted'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM admissions WHERE active=1').fetchone() == (1,)
    print('atomic global/tenant budget, active slots, refusal, refill, and replay passed')


if __name__ == '__main__':
    main()

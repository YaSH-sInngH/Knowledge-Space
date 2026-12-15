"""Two-store snapshot-to-dataset fixture; publication is a local SQL pointer."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(source, target):
    with closing(sqlite3.connect(source)) as db:
        db.executescript('''CREATE TABLE source_meta(position INTEGER);
          INSERT INTO source_meta VALUES (3);
          CREATE TABLE orders(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,cents INTEGER,status TEXT);
          INSERT INTO orders VALUES (1,'Acme',100,'settled'),(2,'Acme',50,'settled'),(3,'Beta',200,'settled');''')
    with closing(sqlite3.connect(target)) as db:
        db.executescript('''CREATE TABLE datasets(run TEXT PRIMARY KEY,position INTEGER,transform TEXT,
          fingerprint TEXT,input_snapshot TEXT,row_count INTEGER);
          CREATE TABLE totals(run TEXT,tenant TEXT NOT NULL,cents INTEGER,PRIMARY KEY(run,tenant));
          CREATE TABLE active(id INTEGER PRIMARY KEY,run TEXT);
          INSERT INTO active VALUES (1,NULL);''')


def stage(source, target, run, transform='sum-settled-v1'):
    if transform != 'sum-settled-v1':
        raise ValueError('unsupported transform')
    with closing(sqlite3.connect(target)) as db:
        old = db.execute('SELECT transform FROM datasets WHERE run=?',(run,)).fetchone()
        if old:
            if old != (transform,):
                raise ValueError('run meaning conflict')
            return  # retained run never rereads mutable latest source
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('BEGIN')
            position = db.execute('SELECT position FROM source_meta').fetchone()[0]
            rows = db.execute('SELECT id,tenant,cents,status FROM orders ORDER BY id').fetchall()
    totals = {}
    for _,tenant,cents,status in rows:
        if status not in {'settled','refunded'}:
            raise ValueError('unknown source state requires review')
        if type(cents) is not int or cents < 0:
            raise ValueError('invalid source amount')
        if status == 'settled':
            totals[tenant] = totals.get(tenant,0)+cents
    assert sum(totals.values()) == sum(row[2] for row in rows if row[3] == 'settled')
    snapshot = json.dumps({'position':position,'rows':rows,'transform':transform},sort_keys=True)
    fingerprint = hashlib.sha256(snapshot.encode()).hexdigest()
    with closing(sqlite3.connect(target)) as db:
        with db:
            db.execute('INSERT INTO datasets VALUES (?,?,?,?,?,?)',
                       (run,position,transform,fingerprint,snapshot,len(totals)))
            db.executemany('INSERT INTO totals VALUES (?,?,?)',
                           [(run,tenant,cents) for tenant,cents in sorted(totals.items())])


def publish(target, run):
    with closing(sqlite3.connect(target)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT position,row_count FROM datasets WHERE run=?',(run,)).fetchone()
            if row is None or db.execute('SELECT count(*) FROM totals WHERE run=?',(run,)).fetchone()[0] != row[1]:
                raise ValueError('incomplete dataset')
            current = db.execute('SELECT d.position FROM active a JOIN datasets d ON a.run=d.run').fetchone()
            if current and row[0] < current[0]:
                raise ValueError('obsolete source position')
            db.execute('UPDATE active SET run=? WHERE id=1',(run,))


def visible(target):
    with closing(sqlite3.connect(target)) as db:
        return db.execute('SELECT t.tenant,t.cents FROM totals t JOIN active a ON t.run=a.run '
                          'ORDER BY t.tenant').fetchall()


def main():
    with TemporaryDirectory() as directory:
        source,target = [Path(directory)/name for name in ('source.db','warehouse.db')]
        setup(source,target)
        stage(source,target,'g1'); publish(target,'g1')
        assert visible(target) == [('Acme',150),('Beta',200)]
        with closing(sqlite3.connect(source)) as db:
            with db:
                db.execute("UPDATE orders SET status='refunded' WHERE id=2")
                db.execute('UPDATE source_meta SET position=4')
        stage(source,target,'g2')  # interruption before publication: old generation stays visible
        assert visible(target) == [('Acme',150),('Beta',200)]
        stage(source,target,'g2'); publish(target,'g2')
        assert visible(target) == [('Acme',100),('Beta',200)]
        try:
            publish(target,'g1')
        except ValueError:
            pass
        else:
            raise AssertionError('old source generation replaced new')
        with closing(sqlite3.connect(target)) as db:
            assert db.execute('SELECT count(*) FROM datasets').fetchone() == (2,)
        with closing(sqlite3.connect(source)) as db:
            with db:
                db.execute("UPDATE orders SET status='unrecognized' WHERE id=1")
        try:
            stage(source,target,'bad-run')
        except ValueError:
            pass
        else:
            raise AssertionError('unknown source state was silently excluded')
        assert visible(target) == [('Acme',100),('Beta',200)]
    print('consistent source snapshot, retained input, repeat build, atomic publication, stale-run refusal passed')


if __name__ == '__main__':
    main()

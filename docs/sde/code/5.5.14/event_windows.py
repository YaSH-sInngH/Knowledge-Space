"""Durable event identity and transactional online aggregation; logical seconds."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE events(tenant TEXT NOT NULL,source TEXT NOT NULL,id TEXT,event_time INTEGER,
          state TEXT DEFAULT 'pending',PRIMARY KEY(tenant,source,id));
        CREATE TABLE counts(tenant TEXT NOT NULL,window INTEGER NOT NULL,n INTEGER,version INTEGER,
                            PRIMARY KEY(tenant,window));
        ''')


def ingest(path, tenant, source, identity, event_time):
    if type(event_time) is not int or event_time < 0:
        raise ValueError('invalid event time')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO events(tenant,source,id,event_time) VALUES (?,?,?,?) '
                       'ON CONFLICT DO NOTHING',(tenant,source,identity,event_time))
            old = db.execute('SELECT event_time FROM events WHERE tenant=? AND source=? AND id=?',
                             (tenant,source,identity)).fetchone()
            if old != (event_time,):
                raise ValueError('event identity conflict')


def process_one(path, watermark, allowed_lateness=60, fail=False):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute("SELECT tenant,source,id,event_time FROM events WHERE state='pending' "
                             'ORDER BY rowid LIMIT 1').fetchone()
            if row is None:
                return False
            tenant,source,identity,event_time = row
            state = 'late' if event_time < watermark-allowed_lateness else 'processed'
            if state == 'processed':
                window = event_time//60*60
                db.execute('INSERT INTO counts VALUES (?,?,1,1) ON CONFLICT(tenant,window) '
                           'DO UPDATE SET n=n+1,version=version+1',(tenant,window))
            db.execute('UPDATE events SET state=? WHERE tenant=? AND source=? AND id=?',
                       (state,tenant,source,identity))
            if fail:
                raise RuntimeError('before sink/progress commit')
        return True


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'analytics.db'; setup(path)
        ingest(path,'Acme','gateway','e1',70)
        try:
            process_one(path,100,fail=True)
        except RuntimeError:
            pass
        assert process_one(path,100)
        ingest(path,'Acme','gateway','e1',70)
        ingest(path,'Acme','gateway','e2',80)
        assert process_one(path,100)
        ingest(path,'Acme','gateway','e3',10)
        assert process_one(path,200)
        assert not process_one(path,200)
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT window,n,version FROM counts').fetchall() == [(60,2,2)]
            assert db.execute("SELECT count(*) FROM events WHERE state='late'").fetchone() == (1,)
    print('ingress dedupe, atomic sink/progress, event-time window, and late lane passed')


if __name__ == '__main__':
    main()

"""Local acceptance and consumer atomicity; no external API calls."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE requests (
          tenant TEXT NOT NULL, operation TEXT NOT NULL, key TEXT NOT NULL,
          meaning TEXT NOT NULL, receipt TEXT NOT NULL,
          PRIMARY KEY(tenant,operation,key));
        CREATE TABLE jobs (
          id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, document INTEGER NOT NULL);
        CREATE TABLE inbox (
          consumer TEXT NOT NULL, event TEXT NOT NULL, meaning TEXT NOT NULL,
          PRIMARY KEY(consumer,event));
        CREATE TABLE counts (tenant TEXT PRIMARY KEY, completed INTEGER NOT NULL);
        INSERT INTO counts VALUES ('Acme',0);
        ''')


def accept(path, tenant, key, document, fail=False):
    # tenant is trusted authenticated context; this fixture is not an HTTP API.
    if tenant not in {'Acme', 'Beta'} or type(document) is not int or document <= 0:
        raise ValueError('invalid trusted scope or document')
    if type(key) is not str or not key:
        raise ValueError('nonempty request key required')
    meaning = json.dumps({'document': document}, sort_keys=True, separators=(',', ':'))
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT meaning,receipt FROM requests '
                               'WHERE tenant=? AND operation=? AND key=?',
                               (tenant, 'ingest', key)).fetchone()
            if prior:
                if prior[0] != meaning:
                    raise ValueError('same identity, different request')
                return prior[1]
            job = db.execute('INSERT INTO jobs(tenant,document) VALUES (?,?)',
                             (tenant, document)).lastrowid
            receipt = json.dumps({'job': job}, separators=(',', ':'))
            db.execute('INSERT INTO requests VALUES (?,?,?,?,?)',
                       (tenant, 'ingest', key, meaning, receipt))
            if fail:
                raise RuntimeError('before acceptance commit')
        return receipt


def consume(path, event, tenant, fail=False):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT meaning FROM inbox WHERE consumer=? AND event=?',
                             ('usage', event)).fetchone()
            if old:
                if old != (tenant,):
                    raise ValueError('event identity conflict')
                return 'duplicate'
            db.execute('INSERT INTO inbox VALUES (?,?,?)', ('usage', event, tenant))
            changed = db.execute('UPDATE counts SET completed=completed+1 WHERE tenant=?',
                                 (tenant,)).rowcount
            if changed != 1:
                raise ValueError('unknown counter')
            if fail:
                raise RuntimeError('before consumer commit')
        return 'committed'


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'identity.db'
        setup(path)
        try:
            accept(path, 'Acme', 'failed-key', 7, fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (0,)
        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts = list(pool.map(lambda _: accept(path, 'Acme', 'k7', 7), range(4)))
        assert len(set(receipts)) == 1
        assert accept(path, 'Beta', 'k7', 7) != receipts[0]
        try:
            accept(path, 'Acme', 'k7', 8)
        except ValueError:
            pass
        else:
            raise AssertionError('changed meaning accepted')
        try:
            consume(path, 'e7', 'Acme', fail=True)
        except RuntimeError:
            pass
        assert consume(path, 'e7', 'Acme') == 'committed'
        assert consume(path, 'e7', 'Acme') == 'duplicate'
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (2,)
            assert db.execute('SELECT completed FROM counts').fetchone() == (1,)
            assert db.execute('SELECT count(*) FROM inbox').fetchone() == (1,)
    print('concurrent replay, scope, conflict, rollback, and consumer repeat passed')


if __name__ == '__main__':
    main()

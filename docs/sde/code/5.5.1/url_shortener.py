"""Mapping allocation fixture, not a public redirect server."""
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE links(code TEXT PRIMARY KEY NOT NULL, tenant TEXT NOT NULL,
                           destination TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE requests(tenant TEXT NOT NULL,key TEXT NOT NULL,destination TEXT,code TEXT,
                              PRIMARY KEY(tenant,key));
        ''')


def create(path, tenant, key, destination, generate=lambda: secrets.token_urlsafe(9)):
    if any(type(value) is not str or not value for value in (tenant,key,destination)):
        raise ValueError('nonempty identity and destination required')
    parsed = urlsplit(destination)
    if parsed.scheme != 'https' or parsed.hostname not in {'docs.acme.example', 'help.acme.example'} or parsed.port not in {None,443}:
        raise ValueError('destination outside this demonstration allowlist')
    if parsed.username or parsed.password or any(ord(c)<32 or ord(c)==127 for c in destination):
        raise ValueError('invalid destination')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT destination,code FROM requests WHERE tenant=? AND key=?',
                               (tenant, key)).fetchone()
            if prior:
                if prior[0] != destination:
                    raise ValueError('key reused with a different destination')
                return prior[1]
            for _ in range(5):
                code = generate()
                inserted = db.execute('INSERT INTO links(code,tenant,destination) VALUES (?,?,?) '
                                      'ON CONFLICT(code) DO NOTHING', (code, tenant, destination)).rowcount
                if inserted:
                    db.execute('INSERT INTO requests VALUES (?,?,?,?)', (tenant, key, destination, code))
                    return code
            raise RuntimeError('allocation attempts exhausted')


def resolve(path, code):
    with closing(sqlite3.connect(path)) as db:
        row = db.execute('SELECT destination FROM links WHERE code=? AND active=1', (code,)).fetchone()
    return (404, None) if row is None else (302, row[0])


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'links.db'
        setup(path)
        old = 'https://docs.acme.example/guide/r1'
        first = create(path, 'Acme', 'request-1', old, generate=lambda: 'taken')
        candidates = iter(['taken', 'fresh'])
        second = create(path, 'Acme', 'request-2', old, generate=lambda: next(candidates))
        assert first == 'taken' and second == 'fresh'
        try:
            create(path,'Acme','request-1','https://help.acme.example/different')
        except ValueError:
            pass
        else:
            raise AssertionError('changed creation meaning was accepted')
        assert create(path, 'Acme', 'request-1', old) == first
        assert resolve(path, first) == (302, old)
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute('UPDATE links SET destination=? WHERE code=?',
                           ('https://help.acme.example/guide/r2', first))
        assert resolve(path, first) == (302, 'https://help.acme.example/guide/r2')
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute('UPDATE links SET active=0 WHERE code=?', (first,))
        assert resolve(path, first) == (404, None)
        assert resolve(path, 'unknown') == (404, None)
    print('collision retry, creation replay, redirect, retargeting, and disable passed')


if __name__ == '__main__':
    main()

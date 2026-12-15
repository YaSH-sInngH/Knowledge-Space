"""Durable conversation ordering/replay; no network transport implementation."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE members(tenant TEXT NOT NULL,room TEXT NOT NULL,user TEXT NOT NULL,PRIMARY KEY(tenant,room,user));
        INSERT INTO members VALUES ('Acme','support','alice');
        CREATE TABLE messages(tenant TEXT NOT NULL,room TEXT NOT NULL,seq INTEGER NOT NULL,user TEXT NOT NULL,nonce TEXT NOT NULL,body TEXT,
          PRIMARY KEY(tenant,room,seq),UNIQUE(tenant,room,user,nonce));
        ''')


def authorize(db, tenant, room, user):
    if db.execute('SELECT 1 FROM members WHERE tenant=? AND room=? AND user=?',
                  (tenant, room, user)).fetchone() is None:
        raise PermissionError('current room membership required')


def send(path, tenant, room, user, nonce, body):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            authorize(db, tenant, room, user)
            prior = db.execute('SELECT seq,body FROM messages WHERE tenant=? AND room=? AND user=? AND nonce=?',
                               (tenant, room, user, nonce)).fetchone()
            if prior:
                if prior[1] != body:
                    raise ValueError('client intent conflict')
                return prior[0]
            seq = db.execute('SELECT coalesce(max(seq),0)+1 FROM messages WHERE tenant=? AND room=?',
                             (tenant, room)).fetchone()[0]
            db.execute('INSERT INTO messages VALUES (?,?,?,?,?,?)', (tenant, room, seq, user, nonce, body))
            return seq


def replay(path, tenant, room, user, after):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN')
            authorize(db, tenant, room, user)
            return db.execute('SELECT seq,body FROM messages WHERE tenant=? AND room=? AND seq>? '
                              'ORDER BY seq', (tenant, room, after)).fetchall()


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'chat.db'; setup(path)
        assert send(path, 'Acme', 'support', 'alice', 'n1', 'hello') == 1
        assert send(path, 'Acme', 'support', 'alice', 'n1', 'hello') == 1
        assert send(path, 'Acme', 'support', 'alice', 'n2', 'status?') == 2
        assert replay(path, 'Acme', 'support', 'alice', 1) == [(2, 'status?')]
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute('DELETE FROM members')
        try:
            replay(path, 'Acme', 'support', 'alice', 0)
        except PermissionError:
            pass
        else:
            raise AssertionError('revoked member replayed history')
    print('durable send identity, room sequence, reconnect suffix, and revocation passed')


if __name__ == '__main__':
    main()

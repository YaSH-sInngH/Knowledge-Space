"""Application boundary and composite-key fixture; not PostgreSQL RLS."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


@dataclass(frozen=True)
class Context:
    subject: str
    tenant: str


def connect(path):
    db = sqlite3.connect(path)
    db.execute('PRAGMA foreign_keys=ON')
    return db


def setup(path):
    with closing(connect(path)) as db:
        db.executescript('''
        CREATE TABLE members(tenant TEXT NOT NULL,user TEXT NOT NULL,PRIMARY KEY(tenant,user));
        INSERT INTO members VALUES ('Acme','alice'),('Beta','bob');
        CREATE TABLE documents(tenant TEXT NOT NULL,id INTEGER,revision INTEGER NOT NULL,body TEXT,
                               PRIMARY KEY(tenant,id));
        INSERT INTO documents VALUES ('Acme',7,2,'Acme private'),('Beta',7,1,'Beta private'),
                                     ('Acme',8,1,'Acme only');
        CREATE TABLE jobs(tenant TEXT NOT NULL,id INTEGER,document INTEGER NOT NULL,
          PRIMARY KEY(tenant,id),FOREIGN KEY(tenant,document) REFERENCES documents(tenant,id));
        ''')


def load(path, context, document, cache):
    with closing(connect(path)) as db:
        with db:
            db.execute('BEGIN')
            if not db.execute('SELECT 1 FROM members WHERE tenant=? AND user=?',
                              (context.tenant,context.subject)).fetchone():
                raise PermissionError('membership unavailable')
            row = db.execute('SELECT revision FROM documents WHERE tenant=? AND id=?',
                             (context.tenant,document)).fetchone()
            if row is None:
                raise LookupError('document unavailable')
            key = (context.tenant,document,row[0])
            if key not in cache:
                cache[key] = db.execute('SELECT body FROM documents WHERE tenant=? AND id=?',
                                       (context.tenant,document)).fetchone()[0]
            return cache[key]


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'tenants.db'; setup(path)
        cache = {}
        assert load(path,Context('alice','Acme'),7,cache) == 'Acme private'
        assert load(path,Context('bob','Beta'),7,cache) == 'Beta private'
        try:
            load(path,Context('alice','Beta'),7,cache)
        except PermissionError:
            pass
        else:
            raise AssertionError('forged scope accepted')
        with closing(connect(path)) as db:
            try:
                with db:
                    db.execute('INSERT INTO jobs VALUES (?,?,?)', ('Beta',1,8))
            except sqlite3.IntegrityError:
                pass
            else:
                raise AssertionError('cross-tenant reference accepted')
            with db:
                db.execute("DELETE FROM members WHERE tenant='Acme' AND user='alice'")
        try:
            load(path,Context('alice','Acme'),7,cache)
        except PermissionError:
            pass
        else:
            raise AssertionError('cache bypassed revocation')
    print('equal local IDs, current membership, composite references, cache revocation passed')


if __name__ == '__main__':
    main()

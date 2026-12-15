"""Text-only local storage and publication fixture, not a PDF extractor."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE documents(tenant TEXT NOT NULL,id INTEGER,current INTEGER,deleted INTEGER DEFAULT 0,
                               PRIMARY KEY(tenant,id));
        INSERT INTO documents VALUES ('Acme',7,1,0);
        CREATE TABLE jobs(tenant TEXT NOT NULL,document INTEGER NOT NULL,revision INTEGER NOT NULL,digest TEXT,state TEXT,
                          PRIMARY KEY(tenant,document,revision));
        CREATE TABLE chunks(tenant TEXT NOT NULL,document INTEGER NOT NULL,revision INTEGER NOT NULL,position INTEGER,text TEXT,
                            PRIMARY KEY(tenant,document,revision,position));
        ''')


def accept(path, revision, data):
    digest = hashlib.sha256(data).hexdigest()
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?)', ('Acme', 7, revision, digest, 'queued'))
            db.execute('UPDATE documents SET current=? WHERE tenant=? AND id=?', (revision, 'Acme', 7))
    return digest


def extract(path, revision, data):
    with closing(sqlite3.connect(path)) as db:
        with db:
            expected = db.execute('SELECT digest FROM jobs WHERE tenant=? AND document=? AND revision=?',
                                  ('Acme', 7, revision)).fetchone()[0]
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError('wrong immutable bytes')
            for position, text in enumerate(data.decode('utf-8').splitlines()):
                db.execute('INSERT INTO chunks VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING',
                           ('Acme', 7, revision, position, text))
            db.execute("UPDATE jobs SET state='indexed' WHERE tenant=? AND document=? AND revision=? AND state!='ready'",
                       ('Acme', 7, revision))


def publish(path, revision):
    with closing(sqlite3.connect(path)) as db:
        with db:
            changed = db.execute("UPDATE jobs SET state='ready' WHERE tenant='Acme' AND document=7 "
                "AND revision=? AND state='indexed' AND EXISTS(SELECT 1 FROM documents "
                "WHERE tenant='Acme' AND id=7 AND current=? AND deleted=0)", (revision, revision)).rowcount
    return changed == 1


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'pipeline.db'; setup(path)
        accept(path, 1, b'old instructions')
        extract(path, 1, b'old instructions')
        accept(path, 2, b'new instructions\nsecond passage')
        assert not publish(path, 1)
        extract(path, 2, b'new instructions\nsecond passage')
        extract(path, 2, b'new instructions\nsecond passage')
        assert publish(path, 2)
        extract(path, 2, b'new instructions\nsecond passage')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM chunks WHERE revision=2').fetchone() == (2,)
            assert db.execute('SELECT state FROM jobs WHERE revision=2').fetchone() == ('ready',)
            with db:
                db.execute("UPDATE documents SET deleted=1 WHERE tenant='Acme' AND id=7")
        accept(path, 3, b'late bytes')
        extract(path, 3, b'late bytes')
        assert not publish(path, 3)
    print('immutable extraction, repeat stage, supersession, and delete/publication guard passed')


if __name__ == '__main__':
    main()

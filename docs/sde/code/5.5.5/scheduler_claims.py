"""Persistent occurrence and lease-generation fixture with logical seconds."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute('''CREATE TABLE jobs(schedule TEXT NOT NULL,occurrence INTEGER NOT NULL,payload TEXT,
          state TEXT DEFAULT 'queued',generation INTEGER DEFAULT 0,owner TEXT,until_time INTEGER,
          PRIMARY KEY(schedule,occurrence))''')
        db.commit()


def enqueue(path, schedule, occurrence, payload):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO jobs(schedule,occurrence,payload) VALUES (?,?,?) '
                       'ON CONFLICT DO NOTHING', (schedule, occurrence, payload))
            row = db.execute('SELECT payload FROM jobs WHERE schedule=? AND occurrence=?',
                             (schedule, occurrence)).fetchone()
            if row != (payload,):
                raise ValueError('occurrence meaning conflict')


def claim(path, owner, now):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("UPDATE jobs SET state='dead' WHERE state='running' AND until_time<=? "
                       'AND generation>=3', (now,))
            row = db.execute("SELECT schedule,occurrence,generation FROM jobs WHERE occurrence<=? "
                "AND (state='queued' OR (state='running' AND until_time<=? AND generation<3)) "
                'ORDER BY occurrence,schedule LIMIT 1', (now, now)).fetchone()
            if row is None:
                return None
            schedule, occurrence, generation = row
            db.execute("UPDATE jobs SET state='running',generation=?,owner=?,until_time=? "
                       'WHERE schedule=? AND occurrence=?', (generation+1, owner, now+5, schedule, occurrence))
            return schedule, occurrence, generation+1


def complete(path, token, owner, now):
    schedule, occurrence, generation = token
    with closing(sqlite3.connect(path)) as db:
        with db:
            changed = db.execute("UPDATE jobs SET state='succeeded' WHERE schedule=? AND occurrence=? "
                "AND generation=? AND owner=? AND state='running' AND until_time>?",
                (schedule, occurrence, generation, owner, now)).rowcount
    return changed == 1


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'scheduler.db'; setup(path)
        enqueue(path, 'Acme-refresh', 10, 'revision 2')
        enqueue(path, 'Acme-refresh', 10, 'revision 2')
        assert claim(path, 'A', 9) is None
        first = claim(path, 'A', 10)
        assert first == ('Acme-refresh', 10, 1)
        assert claim(path, 'B', 14) is None
        second = claim(path, 'B', 15)
        assert second == ('Acme-refresh', 10, 2)
        assert not complete(path, first, 'A', 16)
        assert complete(path, second, 'B', 16)
        assert claim(path, 'C', 19) is None
        enqueue(path, 'Acme-refresh', 20, 'revision 3')
        for now in (20, 25, 30):
            assert claim(path, 'C', now) is not None
        assert claim(path, 'D', 35) is None
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT state FROM jobs ORDER BY occurrence').fetchall() == [
                ('succeeded',), ('dead',)]
    print('occurrence dedupe, due boundary, lease takeover, stale completion, attempt cap passed')


if __name__ == '__main__':
    main()

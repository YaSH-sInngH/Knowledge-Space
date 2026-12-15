"""Two independent SQLite stores model database and transport commits."""
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(source, transport):
    with closing(sqlite3.connect(source)) as db:
        db.executescript('''
        CREATE TABLE jobs(id INTEGER PRIMARY KEY,tenant TEXT,revision INTEGER);
        CREATE TABLE outbox(event TEXT PRIMARY KEY,job INTEGER,sent INTEGER DEFAULT 0);
        ''')
    with closing(sqlite3.connect(transport)) as db:
        db.execute('CREATE TABLE deliveries(id INTEGER PRIMARY KEY,event TEXT,job INTEGER)')
        db.commit()


def publish(transport, event, job):
    with closing(sqlite3.connect(transport)) as db:
        with db:
            db.execute('INSERT INTO deliveries(event,job) VALUES (?,?)', (event, job))


def accept(source, job, fail=False):
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('INSERT INTO jobs VALUES (?,?,?)', (job, 'Acme', 2))
            db.execute('INSERT INTO outbox(event,job) VALUES (?,?)', (f'accepted:{job}', job))
            if fail:
                raise RuntimeError('rollback acceptance')


def relay(source, transport, lose_progress=False):
    with closing(sqlite3.connect(source)) as db:
        row = db.execute('SELECT event,job FROM outbox WHERE sent=0 ORDER BY event LIMIT 1').fetchone()
    if row is None:
        return False
    publish(transport, *row)
    if lose_progress:
        raise RuntimeError('publication succeeded; source progress missing')
    with closing(sqlite3.connect(source)) as db:
        with db:
            db.execute('UPDATE outbox SET sent=1 WHERE event=?', (row[0],))
    return True


def main():
    with TemporaryDirectory() as directory:
        source, transport = [Path(directory)/name for name in ('source.db', 'transport.db')]
        setup(source, transport)
        # Broken ordering: the transport commit survives the business rollback.
        try:
            with closing(sqlite3.connect(source)) as db:
                with db:
                    db.execute('INSERT INTO jobs VALUES (1,?,2)', ('Acme',))
                    publish(transport, 'broken:1', 1)
                    with closing(sqlite3.connect(source)) as observer:
                        assert observer.execute('SELECT id FROM jobs WHERE id=1').fetchone() is None
                    raise RuntimeError('business commit fails')
        except RuntimeError:
            pass
        with closing(sqlite3.connect(transport)) as db:
            assert db.execute('SELECT event FROM deliveries').fetchall() == [('broken:1',)]
        try:
            accept(source, 2, fail=True)
        except RuntimeError:
            pass
        with closing(sqlite3.connect(source)) as db:
            assert db.execute('SELECT count(*) FROM outbox').fetchone() == (0,)
        accept(source, 3)
        try:
            relay(source, transport, lose_progress=True)
        except RuntimeError:
            pass
        assert relay(source, transport)
        assert not relay(source, transport)
        with closing(sqlite3.connect(transport)) as db:
            assert db.execute('SELECT event,job FROM deliveries WHERE event=?',
                              ('accepted:3',)).fetchall() == [('accepted:3', 3)] * 2
        with closing(sqlite3.connect(source)) as db:
            assert db.execute('SELECT id FROM jobs').fetchall() == [(3,)]
            assert db.execute('SELECT sent FROM outbox').fetchone() == (1,)
    print('early visibility race, atomic rollback, relay replay with stable identity passed')


if __name__ == '__main__':
    main()

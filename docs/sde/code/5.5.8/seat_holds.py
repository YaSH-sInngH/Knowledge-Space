"""One-seat transactional hold/confirmation fixture with logical seconds."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE seats(tenant TEXT NOT NULL,seat TEXT,current_hold INTEGER,PRIMARY KEY(tenant,seat));
        INSERT INTO seats VALUES ('Acme','show7:A1',NULL);
        CREATE TABLE holds(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,key TEXT NOT NULL,seat TEXT,user TEXT NOT NULL,
                           until_time INTEGER,state TEXT,UNIQUE(tenant,key));
        ''')


def hold(path, key, user, now):
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT id,user FROM holds WHERE tenant=? AND key=?', ('Acme',key)).fetchone()
            if prior:
                if prior[1] != user:
                    raise ValueError('hold identity conflict')
                return prior[0]
            current = db.execute('SELECT h.id,h.until_time,h.state FROM seats s LEFT JOIN holds h '
                                 'ON h.id=s.current_hold WHERE s.tenant=? AND s.seat=?',
                                 ('Acme','show7:A1')).fetchone()
            old_id, until, state = current
            if state == 'confirmed' or (state == 'held' and now < until):
                return None
            if state == 'held':
                db.execute("UPDATE holds SET state='expired' WHERE id=?", (old_id,))
            token = db.execute('INSERT INTO holds(tenant,key,seat,user,until_time,state) VALUES (?,?,?,?,?,?)',
                               ('Acme',key,'show7:A1',user,now+10,'held')).lastrowid
            db.execute('UPDATE seats SET current_hold=? WHERE tenant=? AND seat=?', (token,'Acme','show7:A1'))
            return token


def confirm(path, token, user, now):
    with closing(sqlite3.connect(path)) as db:
        with db:
            return db.execute("UPDATE holds SET state='confirmed' WHERE id=? AND user=? "
                "AND (state='confirmed' OR (state='held' AND until_time>?)) AND EXISTS(SELECT 1 FROM seats WHERE tenant=holds.tenant "
                'AND seat=holds.seat AND current_hold=holds.id)', (token,user,now)).rowcount == 1


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'booking.db'; setup(path)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda user: (user,hold(path,user,user,0)), ['alice','bob']))
        winners = [(user,token) for user,token in results if token is not None]
        assert len(winners) == 1
        user, token = winners[0]
        assert not confirm(path, token, user, 10)
        replacement = hold(path, 'replacement', 'carol', 10)
        assert replacement != token
        assert not confirm(path, token, user, 11)
        assert confirm(path, replacement, 'carol', 11)
        assert confirm(path, replacement, 'carol', 100)  # replay of committed booking
        assert hold(path, 'another', 'dave', 101) is None
        assert hold(path, user, user, 101) == token  # historical receipt, not new permission
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT state FROM holds ORDER BY id').fetchall() == [('expired',),('confirmed',)]
    print('competing holds, exact expiry, obsolete confirmation, and confirmed-seat exclusion passed')


if __name__ == '__main__':
    main()

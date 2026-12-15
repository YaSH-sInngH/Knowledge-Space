"""Durable nonreclaimed numeric range allocation; IDs are not access tokens."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE sequence(id INTEGER PRIMARY KEY CHECK(id=1),next_value INTEGER NOT NULL);
        INSERT INTO sequence VALUES (1,1);
        CREATE TABLE reservations(client TEXT NOT NULL,key TEXT NOT NULL,size INTEGER,start INTEGER,end INTEGER,
                                  PRIMARY KEY(client,key));
        ''')


def reserve(path, client, key, size):
    if any(type(value) is not str or not value for value in (client,key)):
        raise ValueError('nonempty client and request identity required')
    if type(size) is not int or not 1 <= size <= 1000:
        raise ValueError('range size outside policy')
    with closing(sqlite3.connect(path,timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT size,start,end FROM reservations WHERE client=? AND key=?',
                               (client,key)).fetchone()
            if prior:
                if prior[0] != size:
                    raise ValueError('reservation identity conflict')
                return prior[1:]
            start = db.execute('SELECT next_value FROM sequence WHERE id=1').fetchone()[0]
            end = start+size
            if end > 2**63-1:
                raise OverflowError('allocator horizon reached')
            db.execute('UPDATE sequence SET next_value=? WHERE id=1',(end,))
            db.execute('INSERT INTO reservations VALUES (?,?,?,?,?)',(client,key,size,start,end))
            return start,end


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'ids.db'; setup(path)
        with ThreadPoolExecutor(max_workers=4) as pool:
            blocks = list(pool.map(lambda n: reserve(path,f'worker-{n}','batch-1',10),range(4)))
        assert sorted(blocks) == [(1,11),(11,21),(21,31),(31,41)]
        assert reserve(path,'worker-0','batch-1',10) == blocks[0]
        after_restart = reserve(path,'worker-0','batch-2',10)
        assert after_restart == (41,51)
        # Replaying a block is not permission for two issuers to restart its cursor.
        start, end = blocks[0]
        issuer_a, issuer_b = iter(range(start,end)),iter(range(start,end))
        assert next(issuer_a) == next(issuer_b)  # deliberately exposed misuse
    print('disjoint concurrent ranges, durable high-water mark, replay, restart misuse passed')


if __name__ == '__main__':
    main()

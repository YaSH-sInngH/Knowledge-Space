"""Real child-process exits; local durable provider and acknowledgement models."""
from contextlib import closing
import multiprocessing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(local, provider):
    with closing(sqlite3.connect(local)) as db:
        db.executescript('''
        CREATE TABLE jobs(id INTEGER PRIMARY KEY,request_key TEXT UNIQUE,
                          meaning TEXT,status TEXT,result TEXT);
        INSERT INTO jobs VALUES (7,'Acme:job7:model','Acme/doc7/r2','pending',NULL);
        ''')
    with closing(sqlite3.connect(provider)) as db:
        db.executescript('''
        CREATE TABLE operations(key TEXT PRIMARY KEY,meaning TEXT,result TEXT);
        CREATE TABLE attempts(key TEXT);
        ''')


def provider_call(provider, key, meaning):
    with closing(sqlite3.connect(provider)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO attempts VALUES (?)', (key,))
            row = db.execute('SELECT meaning,result FROM operations WHERE key=?', (key,)).fetchone()
            if row:
                if row[0] != meaning:
                    raise ValueError('provider key conflict')
                return row[1]
            result = 'retained answer for '+meaning
            db.execute('INSERT INTO operations VALUES (?,?,?)', (key, meaning, result))
        return result


def worker(local, provider, interruption):
    with closing(sqlite3.connect(local)) as db:
        key, meaning, status = db.execute(
            'SELECT request_key,meaning,status FROM jobs WHERE id=7').fetchone()
    if status == 'succeeded':
        return
    answer = provider_call(provider, key, meaning)
    if interruption == 'after_provider':
        os._exit(31)
    with closing(sqlite3.connect(local)) as db:
        with db:
            db.execute("UPDATE jobs SET status='succeeded',result=? WHERE id=7", (answer,))
    if interruption == 'after_completion':
        os._exit(31)


def run_process(local, provider, interruption):
    child = multiprocessing.get_context('spawn').Process(
        target=worker, args=(local, provider, interruption))
    child.start()
    child.join(15)
    if child.is_alive():
        child.terminate()
        child.join()
        raise RuntimeError('child did not finish within test bound')
    assert child.exitcode == (0 if interruption == 'none' else 31), child.exitcode


def main():
    for phase, expected_attempts in [('after_provider', 2), ('after_completion', 1)]:
        with TemporaryDirectory() as directory:
            local, provider = [Path(directory)/name for name in ('jobs.db', 'provider.db')]
            setup(local, provider)
            acknowledged = False
            run_process(local, provider, phase)
            assert not acknowledged  # delivery is offered again in this model
            with closing(sqlite3.connect(local)) as db:
                expected = 'pending' if phase == 'after_provider' else 'succeeded'
                assert db.execute('SELECT status FROM jobs').fetchone() == (expected,)
            run_process(local, provider, 'none')
            acknowledged = True
            with closing(sqlite3.connect(local)) as db:
                assert db.execute('SELECT status,result FROM jobs').fetchone() == (
                    'succeeded', 'retained answer for Acme/doc7/r2')
            with closing(sqlite3.connect(provider)) as db:
                assert db.execute('SELECT count(*) FROM operations').fetchone() == (1,)
                assert db.execute('SELECT count(*) FROM attempts').fetchone() == (expected_attempts,)
            assert acknowledged
    print('process exits after provider and completion recovered; one retained provider operation')


if __name__ == '__main__':
    main()

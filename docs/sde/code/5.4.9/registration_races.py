"""Disposable PostgreSQL lab. Requires Docker and a local postgres:18 image."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
from threading import Barrier
import time
from uuid import uuid4


def command(args, *, timeout=20, check=True):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=check)


def main():
    image = 'postgres:18'
    command(['docker', 'image', 'inspect', image])  # never pull implicitly
    name = 'sde-549-'+uuid4().hex[:12]
    command(['docker', 'run', '--detach', '--name', name, '--network', 'none',
             '--env', 'POSTGRES_HOST_AUTH_METHOD=trust', image])
    def sql(text):
        result = command(['docker', 'exec', name, 'psql', '-XqAt',
                          '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-c', text])
        return result.stdout.strip().splitlines()
    def pair(queries):
        barrier = Barrier(2)
        def execute(query):
            barrier.wait(timeout=5)
            return sql(query)
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(execute, queries))
    try:
        ready_by = time.monotonic()+20
        while True:
            logs = command(['docker', 'logs', name], check=False)
            initialized = 'PostgreSQL init process complete' in logs.stdout + logs.stderr
            if initialized:
                ready = command(['docker', 'exec', name, 'pg_isready', '-U', 'postgres'], check=False)
                if ready.returncode == 0:
                    break
            if time.monotonic() >= ready_by:
                raise RuntimeError('PostgreSQL startup exceeded test bound')
            time.sleep(0.1)
        print(sql('SHOW server_version;')[0])
        sql('''
        CREATE TABLE requests(tenant TEXT NOT NULL,key TEXT NOT NULL,document INTEGER NOT NULL,
                              PRIMARY KEY(tenant,key));
        CREATE TABLE seats(tenant TEXT PRIMARY KEY,remaining INTEGER NOT NULL CHECK(remaining>=0),
                           version INTEGER NOT NULL);
        INSERT INTO seats VALUES ('Acme',1,0);
        CREATE TABLE registrations(tenant TEXT NOT NULL,key TEXT NOT NULL,document INTEGER NOT NULL,
                                   PRIMARY KEY(tenant,key));
        ''')
        query = "INSERT INTO requests VALUES ('Acme','k7',7) ON CONFLICT(tenant,key) DO NOTHING RETURNING 'created';"
        outcomes = pair([query, query])
        assert sum(row.count('created') for row in outcomes) == 1
        assert sql('SELECT count(*) FROM requests;') == ['1']
        def locked(key):
            # key is a fixed fixture constant, never caller-provided SQL.
            return f"""DO $block$
            DECLARE available INTEGER;
            BEGIN
              SELECT remaining INTO available FROM seats WHERE tenant='Acme' FOR UPDATE;
              IF available>0 THEN
                PERFORM pg_sleep(0.05);
                UPDATE seats SET remaining=available-1 WHERE tenant='Acme';
                INSERT INTO registrations VALUES ('Acme','{key}',7);
              END IF;
            END $block$;"""
        pair([locked('lock-a'), locked('lock-b')])
        assert sql('SELECT remaining FROM seats;') == ['0']
        assert sql('SELECT count(*) FROM registrations;') == ['1']
        sql("TRUNCATE registrations; UPDATE seats SET remaining=1,version=0;")
        def optimistic(key):
            return f"""WITH won AS (
              UPDATE seats SET remaining=remaining-1,version=version+1
              WHERE tenant='Acme' AND version=0 AND remaining>0 RETURNING tenant
            ) INSERT INTO registrations SELECT tenant,'{key}',7 FROM won RETURNING 'created';"""
        outcomes = pair([optimistic('cas-a'), optimistic('cas-b')])
        assert sum(row.count('created') for row in outcomes) == 1
        assert sql("SELECT remaining||':'||version FROM seats;") == ['0:1']
        assert sql('SELECT count(*) FROM registrations;') == ['1']
        print('unique identity, row-locked capacity, and version-guarded registration passed')
    finally:
        command(['docker', 'rm', '--force', '--volumes', name], check=False)


if __name__ == '__main__':
    main()

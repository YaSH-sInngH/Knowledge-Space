<a id="topic-3-9-1"></a>
# 3.9.1 Synchronous vs asynchronous replication

The document service confirms a corrected heading, then its database server becomes unavailable. A second server is ready to take over, but does it contain the acknowledged correction? Another team asks a different question: can it immediately read that correction from the second server? Those questions sound similar and require different replication boundaries.

This hypothetical service will use PostgreSQL physical streaming replication: a primary generates write-ahead log, or WAL, and a standby receives and replays that log. [3.8.6](QA-3.8.6-wal-and-crash-recovery.md#topic-3-8-6) established local logging and crash recovery. Now we follow the same information across another database process.

## 3.9.1.1 Follow the write past local durability

A primary accepts writes. A standby continuously recovers from the primary's log; a hot standby can also answer read-only queries while doing so. Physical replication copies database state through WAL replay rather than executing the application's SQL separately on the standby.

The path has several boundaries:

```text
primary WAL -> send -> standby receive/write -> flush -> replay
    |                                            |        |
local ack possible                          logged   readable
```

Receiving bytes is different from flushing them according to storage durability rules. Replaying applies the logged changes so new standby snapshots can observe committed state. A log sequence number, or LSN, identifies a position in that stream; it is not a timestamp or a duration.

Asynchronous replication allows an ordinary locally synchronous transaction to acknowledge after its required local WAL flush without waiting for standby progress. The name does **not** mean `synchronous_commit=off`. Local asynchronous commit is a separate setting that can weaken local acknowledgment durability.

If the primary and its storage are lost before the required WAL reaches a usable standby, some acknowledged writes can be absent from the promoted copy. How much can be lost depends on observed progress and the failure, not a universal promise such as “only one second.”

## 3.9.1.2 Make the acknowledgment boundary explicit

PostgreSQL can wait for configured synchronous standbys. `synchronous_standby_names` chooses which standby application names and how many acknowledgments matter. `synchronous_commit` selects the stage required for the transaction.

| Relevant mode | Acknowledgment condition in this configuration |
|---|---|
| `local` | Required local WAL flush; no remote wait |
| `on`, no synchronous standby requirement | Local flush without a synchronous remote promise |
| `remote_write`, configured synchronous standby | Remote operating-system write, weaker than remote durable flush |
| `on`, configured synchronous standby | Required remote WAL flush as well as local flush |
| `remote_apply`, configured synchronous standby | Required remote replay as well as the preceding boundaries |

This table concerns PostgreSQL's physical synchronous replication, not a universal vocabulary across database products. Remote operating-system write is weaker than flush against an operating-system or power failure. The underlying storage stack must still honor its durability obligations.

Our fixture selects one named standby:

```sql
ALTER SYSTEM SET synchronous_standby_names=
    'FIRST 1 (lesson_standby)';
SELECT pg_reload_conf();
```

The test waits until `pg_stat_replication` reports that sender's synchronous state before proceeding. Reload acknowledgment alone would not prove the intended configuration had taken effect on the replication connection.

`FIRST` expresses a priority-based selection. PostgreSQL also supports quorum-style `ANY` selection among listed standbys. A quorum of WAL acknowledgments does not by itself elect a unique leader or fence an old primary. Failover authority remains a separate mechanism developed in [3.9.3](QA-3.9.3-failover.md#topic-3-9-3).

## 3.9.1.3 Pause replay and distinguish stored log from readable data

The fixture begins with `Guide` on both servers. We pause standby replay, then change the primary to `Async edit`. The primary acknowledges, while the standby still returns `Guide`.

Next we enable the synchronous standby requirement and change the heading to `Remote flush`, leaving replay paused. The transaction still acknowledges: the standby can receive and flush WAL even while application of that WAL is paused. The test checks the sender's reported flush position reaches the post-write boundary, and a standby SELECT still returns `Guide`.

This exposes the misconception that synchronous replication always makes every replica read current. A remote-flush acknowledgment protects a different boundary from a read-visibility acknowledgment. It can establish retained recovery information on a required standby without making that information visible to queries yet.

The physical position sampled after commit is a conservative boundary on the same primary's WAL stream, not a claim that it is precisely the transaction's commit-record address. Later log activity can advance it further. The test uses the position only to establish the required progress relation.

## 3.9.1.4 Require replay, then observe the wait

For the final edit, the worker connection selects:

```sql
SET synchronous_commit=remote_apply;
```

It changes the heading to `Remote apply`. With replay paused, the statement waits for synchronous replication. A separate primary connection observes its `SyncRep` wait event before allowing the standby to resume. That observed state establishes the interleaving; a guessed sleep would not.

After `pg_wal_replay_resume()`, the worker completes and a new standby statement reads `Remote apply`. The sequence is now reconstructible: generated WAL reached the required standby, the standby replayed through the commit, and only then did the worker receive completion.

This does not update an already-established Repeatable Read snapshot on the standby, and it does not make an unrelated asynchronous standby current. A client needs the correct replica and a fresh enough snapshot as well as the promised acknowledgment boundary. [3.9.2](QA-3.9.2-replication-lag-and-read-after-write-expectations.md#topic-3-9-2) develops that read-routing problem.

## 3.9.1.5 Budget for the standby becoming unavailable

Waiting for a remote acknowledgment couples write completion to that standby's progress. If the required acknowledgments cannot arrive, commits can wait. Reducing the requirement may restore write availability but changes which failures the acknowledgment protects against. That is an explicit operating decision, not a harmless timeout adjustment.

Recovery point objective, abbreviated RPO, is the maximum data-loss interval or amount the service intends to tolerate after recovery. Synchronous replication can support stronger objectives for specified failures when the candidate and durable acknowledgment requirements are respected. It cannot establish zero loss under arbitrary combinations of destroyed storage, wrong candidate selection, or broken durability settings.

A client timeout while a server is waiting for replication is especially subtle: the local transaction may already be committed. Cancellation or a missing response does not prove the business operation rolled back. Preserve an idempotency identity and inspect recorded outcome under the retry protocol rather than issuing a new operation blindly.

Separate failure domains also matter. Two PostgreSQL processes on one machine share the machine's failure. Two copies sharing credentials or storage administration can share destructive mistakes. Our local test isolates database processes for observation, but deliberately does not claim independent availability or hardware durability.

## 3.9.1.6 Run a primary and standby in a disposable fixture

Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and Docker on Linux. Install the Python driver in a virtual environment and ensure the Docker daemon is available:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install 'psycopg[binary]==3.3.10'
```

Save the following helper as `recovery_lab.py`. It creates a uniquely named, labelled container with no network, initializes an isolated primary, takes a physical base backup, and starts the standby at another Unix-socket port. A long-running container supervisor keeps either database process independent of the container's lifetime. All database and archive files are temporary and removed when the context exits.

`pg_basebackup -R` writes standby connection/recovery configuration, `-X stream` includes the WAL needed for a consistent backup, and `-c fast` requests a fast checkpoint for this tiny fixture. The connection string names the standby `lesson_standby`, matching the synchronous selector. Authentication is local trust inside the disposable environment, not a production access policy.

The helper's `catch_up` compares replay position against a sampled primary flush position. `eventually` bounds polling of a concrete condition; its deadline is a test guard, not an availability guarantee. Connections use autocommit so each read takes a new ordinary statement snapshot unless an experiment explicitly begins a transaction.

The archive configuration prepares later recovery exercises; it uses a local directory in the same disposable container and is not an independent backup location. All subprocess arguments and configuration paths are fixed by this lab, with no access to a user's existing database.

```python file=recovery_lab.py
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
import psycopg


def scalar(db, query, values=()):
    return db.execute(query,values).fetchone()[0]


def eventually(probe, seconds=10):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if probe():
            return
        time.sleep(0.02)
    raise AssertionError('lab condition did not arrive within its test budget')


class RecoveryLab:
    def __enter__(self):
        self.name='sde-recovery-'+secrets.token_hex(5)
        self.directory=tempfile.TemporaryDirectory(prefix='pg-recovery-')
        self.socket=Path(self.directory.name)
        self.socket.chmod(0o777)
        self.connections=[]
        try:
            self.docker('run','--rm','-d','--network','none',
                '--label','textbook.lesson=3.9','--name',self.name,
                '--tmpfs','/tmp','-v',f'{self.socket}:/var/run/postgresql',
                '--entrypoint','sleep','postgres:18','infinity')
            self.docker('exec',self.name,'install','-d','-o','postgres','-g','postgres',
                '/tmp/lesson-primary','/tmp/lesson-archive')
            self.pg('initdb','-D','/tmp/lesson-primary','-A','trust',
                    '--no-locale','-E','UTF8','--data-checksums')
            self.write('/tmp/lesson-primary/postgresql.auto.conf',
                "archive_mode=on\narchive_command='if test -f /tmp/lesson-archive/%f; then cmp -s %p /tmp/lesson-archive/%f; else cp %p /tmp/lesson-archive/%f.tmp && mv /tmp/lesson-archive/%f.tmp /tmp/lesson-archive/%f; fi'\n")
            self.start('/tmp/lesson-primary',5432)
            self.pg('pg_basebackup','-d',
                'host=/var/run/postgresql port=5432 user=postgres application_name=lesson_standby',
                '-D','/tmp/lesson-standby','-R','-X','stream','-c','fast')
            self.start('/tmp/lesson-standby',5433)
            self.primary=self.connect(5432)
            self.standby=self.connect(5433)
            assert scalar(self.standby,'SELECT pg_is_in_recovery()')
            eventually(lambda: scalar(self.primary,"SELECT count(*) FROM pg_stat_replication WHERE application_name='lesson_standby' AND state='streaming'")==1)
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def docker(self,*args,input=None):
        result=subprocess.run(['docker',*args],input=input,text=True,
                              capture_output=True,timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr[-3000:])
        return result.stdout.strip()

    def pg(self,*args):
        return self.docker('exec','-u','postgres',self.name,*args)

    def write(self,path,text):
        self.docker('exec','-i','-u','postgres',self.name,'tee','-a',path,input=text)

    def start(self,path,port):
        self.pg('pg_ctl','-D',path,'-l',path+'.log','-w','-t','15',
                '-o',f'-p {port} -k /var/run/postgresql','start')

    def connect(self,port):
        db=psycopg.connect(host=str(self.socket),port=port,user='postgres',
            dbname='postgres',autocommit=True,connect_timeout=3,
            options='-c statement_timeout=10000 -c lock_timeout=4000')
        self.connections.append(db)
        return db

    def catch_up(self,token=None):
        token=token or scalar(self.primary,'SELECT pg_current_wal_flush_lsn()::text')
        eventually(lambda: scalar(self.standby,
            'SELECT COALESCE(pg_last_wal_replay_lsn()>=%s::pg_lsn,false)',(token,)))
        return token

    def __exit__(self,*unused):
        for db in self.connections:
            db.close()
        try:
            self.docker('rm','-f',self.name)
        finally:
            self.directory.cleanup()
```

The helper is setup reference, not the replication policy itself. The policy experiment below changes only acknowledgment conditions and replay state. Save it beside the helper as `sync_check.py`, then run `.venv/bin/python sync_check.py`.

`worker` is a separate connection because its remote-apply commit must wait while the main thread observes it. `pending` remembers the background command's future result. The finally block resumes replay even if an observation fails, preventing the harness from deliberately leaving the commit blocked.

```python file=sync_check.py
from concurrent.futures import ThreadPoolExecutor
from recovery_lab import RecoveryLab,scalar,eventually

with RecoveryLab() as lab:
    p,s=lab.primary,lab.standby
    print('server',scalar(p,'SHOW server_version'))
    assert scalar(p,'SHOW synchronous_commit')=='on'
    p.execute('CREATE TABLE documents(id integer PRIMARY KEY,title text)')
    p.execute("INSERT INTO documents VALUES(1,'Guide')")
    lab.catch_up()
    s.execute('SELECT pg_wal_replay_pause()')
    eventually(lambda: scalar(s,'SELECT pg_get_wal_replay_pause_state()')=='paused')
    p.execute("UPDATE documents SET title='Async edit' WHERE id=1")
    async_token=scalar(p,'SELECT pg_current_wal_flush_lsn()::text')
    assert scalar(s,'SELECT title FROM documents WHERE id=1')=='Guide'
    p.execute("ALTER SYSTEM SET synchronous_standby_names='FIRST 1 (lesson_standby)'")
    p.execute('SELECT pg_reload_conf()')
    eventually(lambda: scalar(p,"SELECT sync_state FROM pg_stat_replication WHERE application_name='lesson_standby'")=='sync')
    p.execute("UPDATE documents SET title='Remote flush' WHERE id=1")
    flush_token=scalar(p,'SELECT pg_current_wal_flush_lsn()::text')
    assert scalar(s,'SELECT title FROM documents WHERE id=1')=='Guide'
    eventually(lambda: scalar(p,"SELECT flush_lsn>=%s::pg_lsn FROM pg_stat_replication WHERE application_name='lesson_standby'",(flush_token,)))
    worker=lab.connect(5432)
    worker.execute('SET synchronous_commit=remote_apply')
    pid=scalar(worker,'SELECT pg_backend_pid()')
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending=executor.submit(worker.execute,"UPDATE documents SET title='Remote apply' WHERE id=1")
        try:
            eventually(lambda: scalar(p,"SELECT wait_event='SyncRep' FROM pg_stat_activity WHERE pid=%s",(pid,)))
            assert not pending.done()
            print('remote_apply waiting while replay is paused')
        finally:
            s.execute('SELECT pg_wal_replay_resume()')
        pending.result(timeout=10)
    assert scalar(s,'SELECT title FROM documents WHERE id=1')=='Remote apply'
    print('async and remote-flush commits returned before replay; remote_apply waited; final standby title=Remote apply')
```

The executed assertions observed asynchronous and remote-flush completion while the standby still read `Guide`, the worker's SyncRep wait under remote_apply, and the final new standby read after resumption. No latency comparison, remote operating-system failure, network partition, production quorum, or loss-of-primary-storage test was performed. Both database processes share one host and temporary storage.

## 3.9.1.7 Try choosing which promise the product needs

The service promises only that an acknowledged extraction survives losing the primary machine, while the results page may briefly show an old heading. Does it necessarily need remote_apply?

Not for that distinction alone. Durable WAL on an appropriate independent failover candidate may satisfy the specified data-loss requirement while reads tolerate replay delay. If the product also requires immediate replica visibility, the policy must cover replay and read routing. State the failure domain and eligible candidate, rather than using the word synchronous as a complete guarantee.

For an investigation variation, configure two standbys and ask which one must be queried after an acknowledgment requiring only one. A read from the other standby has no inherited replay guarantee. Explain what candidate selection, replay-position checking, or primary routing would be needed before writing that broader promise into the API.

Replication becomes understandable when acknowledgment names a precise boundary. The right choice follows from which information must survive which failure, and when a particular reader must be able to use it.

## Sources

- [PostgreSQL 18: Log-Shipping Standby Servers](https://www.postgresql.org/docs/18/warm-standby.html) — physical streaming, synchronous standby selection, and asynchronous loss boundaries.
- [PostgreSQL 18: synchronous_commit](https://www.postgresql.org/docs/18/runtime-config-wal.html#GUC-SYNCHRONOUS-COMMIT) — local, remote-write, flush, and replay acknowledgment semantics.
- [PostgreSQL 18: Replication Configuration](https://www.postgresql.org/docs/18/runtime-config-replication.html) — synchronous_standby_names and sender/standby settings.
- [PostgreSQL 18: Recovery Control Functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-RECOVERY-CONTROL) — pause, resume, and replay-position observations.
- [PostgreSQL 18: pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html) — physical-clone setup and tested flags.

Verified on: 2026-12-12

<a id="topic-3-8-6"></a>
# 3.8.6 WAL and crash recovery

The document service acknowledges an extraction result, then a database backend crashes. The table page holding that result may not have been written to durable storage yet. If every commit had to flush every changed table and index page, small transactions would pay for many scattered writes. How can acknowledgment still have a useful durability meaning?

Write-ahead logging, or WAL, records the information needed to recover database changes before allowing the corresponding data-page writes. We will follow two committed fixture rows and one unfinished row through an actual process-crash recovery, while keeping that evidence separate from power-loss and backup guarantees.

## 3.8.6.1 Make the log precede the data it can repair

An UPDATE changes in-memory database pages and produces WAL records describing relevant changes. A dirty page is a cached page modified since its last write to storage. PostgreSQL can delay writing that page while using the log to protect recovery.

The ordering rule is that WAL describing a data-page change must be flushed before that changed page is written out. Otherwise a crash could leave a page containing a change with no reliable recovery description. With normal synchronous local commit behavior, the server flushes the transaction's required WAL, including its commit information, before reporting success.

```text
change pages in memory + generate WAL records
                         |
              flush required WAL information
                         |
              acknowledge committed transaction
                         |
        changed data pages can be written separately
```

This diagram omits parallel activity: some data pages may be written earlier, provided their WAL is already flushed. It does not require all page writes to happen after acknowledgment. The important distinction is that commit need not synchronously flush every touched heap and index page.

WAL is not simply a saved copy of the SQL statement. PostgreSQL records recovery information at the database-storage level, including changes that SQL callers do not express individually. Recovery uses those records to restore a consistent state. Sequential log writes and shared flushing across multiple commits can avoid the scattered-page synchronization cost of flushing each transaction's data pages independently.

## 3.8.6.2 Track a position without treating it as a timestamp

A log sequence number, or LSN, identifies a position in the WAL byte stream. PostgreSQL prints positions in a hexadecimal form such as `0/1787E20`. A later position means later log position, not a duration, wall-clock instant, or one-to-one transaction number.

The fixture records `pg_current_wal_insert_lsn()` before its writes and `pg_current_wal_flush_lsn()` afterward. Insert position concerns generated log; flush position concerns how far the server has flushed it. Generated, written, and flushed are distinct stages.

These are the two observation statements used around the fixture writes:

```sql
SELECT pg_current_wal_insert_lsn()::text;
SELECT pg_current_wal_flush_lsn()::text;
```

They run at different points in the complete script, not as a standalone claim that the two positions must always differ. `before` remembers the initial insertion position, and `flushed` remembers the later flush position after both acknowledged commits. Keeping both values lets the test check progress rather than infer logging merely from a successful INSERT.

`pg_wal_lsn_diff` computes a byte-position difference. A positive difference in the experiment establishes that WAL advanced across the writes. It is not an exact measurement of one row's WAL cost: the stream may contain transaction, index, page-image, and other server activity.

More frequent commits can add synchronization work, while grouping suitable writes in one transaction can amortize it. Larger transactions also retain locks and resources longer and can create more expensive retries. Choose the boundary from correctness and workload evidence rather than treating fewer commits as automatically better.

## 3.8.6.3 Start recovery from a known point

A checkpoint establishes a recovery reference point while coordinating the writing of dirty data pages. Recovery can inspect checkpoint information and determine where redo, replay of necessary WAL changes, must begin instead of scanning the installation's entire history.

A checkpoint is not “commit every open transaction.” Transactions can remain active, and their eventual outcomes still matter. More frequent checkpoints can reduce the span of work needed for recovery but increase write pressure and full-page-image overhead. PostgreSQL schedules and spreads checkpoint work using configuration and workload conditions.

A torn page is a page only partly written when a failure interrupts storage. With `full_page_writes` enabled, PostgreSQL logs full-page images as needed around checkpoints so recovery can repair such states. This complements WAL ordering; neither a page checksum nor a successful SQL result substitutes for the required storage and configuration behavior.

WAL recycling also depends on retention obligations such as recovery, archiving, and replication. Do not manually delete files from `pg_wal` because an application report says the old transactions are complete. The log stream supports more consumers than the current query.

## 3.8.6.4 Replay changes, then respect transaction outcomes

The experiment checkpoints its empty fixture, commits row 1, and leaves row 2 inserted inside an unfinished transaction. Another connection commits row 3 afterward. With synchronous commit enabled, that later commit flushes the required earlier log stream as well.

We then abruptly terminate the backend holding row 2. PostgreSQL detects the abnormal backend exit, terminates/reinitializes its server processes, and performs crash recovery. This is deliberately stronger than an orderly transaction rollback or a graceful server shutdown.

After recovery, rows 1 and 3 are visible and row 2 is absent from an ordinary query. Server logs show reinitialization and the start of redo. That combines application-visible evidence with evidence that the recovery path actually ran.

Do not infer that recovery physically erases every unfinished tuple by reversing every page operation. Redo can reconstruct logged page changes while transaction-status and MVCC rules keep uncommitted effects from becoming valid business rows. Later cleanup can reclaim obsolete versions. Recovery correctness is about the consistent recovered state, not a claim that every unused byte was undone immediately.

## 3.8.6.5 State exactly which durability promise is configured

The script verifies automatic restart after a backend crash and checks `fsync=on`, `full_page_writes=on`, and `synchronous_commit=on`. These are relevant conditions, not proof that the underlying storage hardware honors every flush correctly. A nonvolatile storage stack and correct operating-system/device behavior remain part of a real durability guarantee.

Asynchronous commit can acknowledge success before the transaction's WAL reaches durable storage. A crash may then lose recently acknowledged transactions while preserving a consistent database. That is different from disabling fsync, which can undermine the storage ordering guarantees needed for reliable recovery. Do not group all performance-related durability settings into one harmless “faster writes” switch.

Local durability is also distinct from a remote replica having the data and from a recoverable backup existing. A disk can fail, an operator can delete valid rows, or an application can commit incorrect data. WAL plus a suitable physical backup and retained archive can support point-in-time recovery, but the active log directory alone is not that complete recovery plan. [3.9](README.md#topic-3-9) develops replication and recovery choices next.

Finally, client certainty differs from server durability. A server can commit and lose the network before the client receives acknowledgment. The client then has an unknown outcome, not proof of rollback. A stable idempotency identity and a way to query the recorded result, as developed in [3.4.6](QA-3.4.6-unique-constraints-for-race-prevention.md#topic-3-4-6), help avoid repeating a business effect blindly.

## 3.8.6.6 Run a process crash only in the labelled lesson server

Use the disposable setup from 3.8.1, including its `textbook.lesson=3.8` container label. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and Docker. Save the script as `wal_check.py`, beside `internals_lab.py`, and run:

```bash
export LESSON_CONTAINER=internals-postgres
.venv/bin/python wal_check.py
```

The script verifies the label and compares the database system identifier reached through SQL with the identifier inside the named container before killing a backend. These checks prevent an accidental mismatch between the test connection and the target container. The entire server's active connections may be interrupted, so the container must contain only this disposable lesson workload.

This fixture's data directory uses temporary memory-backed storage. It survives this backend-process failure because the host and container keep running. It does **not** establish survival of host power loss, a container removal, or failure of durable storage. Use a separate supported recovery-test environment for those failure models.

Read the script in three parts: identify the fixture and establish settings, create committed and unfinished state, then reconnect and inspect rows and logs. The reconnect deadline bounds the lab's wait; it is not a measured service recovery objective. The Docker subprocess uses an explicit argument list and the server-provided backend PID, rather than interpolating shell commands.

```python file=wal_check.py
import json
import os
import subprocess
import time
from datetime import datetime,timezone
import psycopg
from internals_lab import connect,scalar

container=os.environ.get('LESSON_CONTAINER','internals-postgres')
def docker(*arguments):
    return subprocess.run(['docker',*arguments],check=True,text=True,
                          capture_output=True,timeout=15).stdout.strip()

info=json.loads(docker('inspect',container))[0]
assert info['Config']['Labels'].get('textbook.lesson')=='3.8', 'requires labelled disposable lesson server'
admin=connect()
writer=connect()
try:
    system_id=scalar(admin,'SELECT system_identifier::text FROM pg_control_system()')
    inside=docker('exec',container,'psql','-XAt','-U','postgres','-d','postgres',
                  '-c','SELECT system_identifier::text FROM pg_control_system()')
    assert inside==system_id, 'SQL connection and container must name the same cluster'
    assert scalar(admin,'SHOW restart_after_crash')=='on'
    assert scalar(admin,'SHOW fsync')=='on'
    assert scalar(admin,'SHOW full_page_writes')=='on'
    assert scalar(admin,'SHOW synchronous_commit')=='on'
    admin.execute('DROP SCHEMA IF EXISTS recovery_lab CASCADE')
    admin.execute('CREATE SCHEMA recovery_lab')
    admin.execute('CREATE TABLE recovery_lab.events(id integer PRIMARY KEY,note text)')
    admin.execute('CHECKPOINT')
    before=scalar(admin,'SELECT pg_current_wal_insert_lsn()::text')
    admin.execute("INSERT INTO recovery_lab.events VALUES(1,'committed')")
    writer.execute('BEGIN')
    writer.execute("INSERT INTO recovery_lab.events VALUES(2,'uncommitted')")
    pid=scalar(writer,'SELECT pg_backend_pid()')
    admin.execute("INSERT INTO recovery_lab.events VALUES(3,'later commit')")
    flushed=scalar(admin,'SELECT pg_current_wal_flush_lsn()::text')
    assert scalar(admin,'SELECT pg_wal_lsn_diff(%s::pg_lsn,%s::pg_lsn)>0',(flushed,before))
    since=datetime.now(timezone.utc).isoformat()
    # This kills one backend; PostgreSQL restarts its processes and recovers.
    docker('exec',container,'kill','-KILL',str(pid))
finally:
    writer.close()
    admin.close()

recovered=None
deadline=time.monotonic()+15
while time.monotonic()<deadline:
    try:
        recovered=connect()
        rows=recovered.execute('SELECT id,note FROM recovery_lab.events ORDER BY id').fetchall()
        break
    except psycopg.OperationalError:
        if recovered is not None:
            recovered.close()
            recovered=None
        time.sleep(0.05)
else:
    raise AssertionError('server did not become available within the lab budget')
try:
    assert rows==[(1,'committed'),(3,'later commit')]
    logs=subprocess.run(['docker','logs','--since',since,container],check=True,
        text=True,capture_output=True,timeout=15)
    evidence=logs.stdout+logs.stderr
    assert 'reinitializing' in evidence and 'redo starts at' in evidence
    print('WAL before/flush',before,flushed,'recovered rows',rows)
    print('reinitialization and redo confirmed in server logs; pending row absent')
    recovered.execute('DROP SCHEMA recovery_lab CASCADE')
finally:
    recovered.close()
```

The executed run observed WAL advancement, preserved rows 1 and 3, excluded row 2, and found reinitialization/redo messages. No hardware power failure, asynchronous-commit data-loss window, WAL archive restore, replica failover, or end-to-end recovery-time target was tested. The temporary-storage limitation is material even though the process-recovery assertions passed.

## 3.8.6.7 Try interpreting a lost acknowledgment

An API times out while waiting for COMMIT. The application retries the same extraction completion with a new request ID. Why can WAL durability make this more dangerous rather than less?

The first transaction may already be durably committed. A new identity can make the retry look like a new business action. Preserve the original idempotency identity and inspect the recorded outcome under the designed retry protocol; do not convert a missing response into an assumed abort.

For an investigation variation, compare several row inserts in one transaction with the same inserts committed individually. Record WAL positions and relevant settings without claiming byte differences are only payload cost. Then measure latency separately under a representative storage stack if synchronization cost is the question. This lab's temporary filesystem cannot establish a production disk-flush result.

WAL allows acknowledged state to outlive incomplete data-page writes by making recovery information lead the way. Its promise is only as precise as the commit settings, storage assumptions, and failure model attached to it.

## Sources

- [PostgreSQL 18: Write-Ahead Logging](https://www.postgresql.org/docs/18/wal-intro.html) — write-ahead ordering, redo, commit flushing, and backup context.
- [PostgreSQL 18: Reliability](https://www.postgresql.org/docs/18/wal-reliability.html) — operating-system and storage-cache assumptions.
- [PostgreSQL 18: WAL Configuration](https://www.postgresql.org/docs/18/wal-configuration.html) — checkpoints, recovery start, and full-page writes.
- [PostgreSQL 18: Asynchronous Commit](https://www.postgresql.org/docs/18/wal-async-commit.html) — acknowledged-transaction loss versus database consistency.
- [PostgreSQL 18: Backup Control Functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-BACKUP) — WAL position and control observations.

- [PostgreSQL 18: Error Handling](https://www.postgresql.org/docs/18/runtime-config-error-handling.html) — restart_after_crash behavior used by the controlled failure.

Verified on: 2026-12-12

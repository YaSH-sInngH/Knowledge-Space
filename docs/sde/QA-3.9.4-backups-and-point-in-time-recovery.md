<a id="topic-3-9-4"></a>
# 3.9.4 Backups and point-in-time recovery

A maintenance job deletes every document row and commits. The primary is healthy. Its standby faithfully replays the deletion, so switching servers would reproduce the same empty table. The service needs a state from before the mistake, including legitimate corrections made after last night's backup.

Point-in-time recovery, abbreviated PITR, combines a suitable physical base backup with the WAL needed to replay forward to a chosen consistent target. Our hypothetical document service will restore to a named point before the bad DELETE, validate the result in isolation, and leave the live empty database untouched.

## 3.9.4.1 Choose the starting material for the recovery question

A logical dump describes database objects and data in a form that can be recreated through database commands. PostgreSQL's pg_dump takes a consistent database snapshot and can support selective restoration or migration. Global objects such as roles require their own scope, commonly pg_dumpall's globals output. A dump is not a physical starting image to which arbitrary physical WAL can be applied.

A physical base backup captures the cluster's files under a supported backup protocol, including the recovery information needed for consistency. pg_basebackup can produce that starting point for a standby or archive recovery. It is version/platform sensitive and covers the cluster, not just one selected application table.

| Recovery need | Useful starting mechanism | Qualification |
|---|---|---|
| Recreate selected objects/data | Logical dump | Scope roles, dependencies, and restore privileges |
| Start a physical standby | Physical base backup plus required WAL | Compatible PostgreSQL environment |
| Recover to a later chosen historical point | Physical base backup plus continuous WAL | Complete chain to a valid target |

These mechanisms answer different questions. For one accidentally deleted table, an isolated physical restore can provide historical rows for a reviewed selective repair. Replacing the whole live cluster with that historical state would also discard unrelated valid work committed after the target.

## 3.9.4.2 A base backup is the beginning of a chain

The fixture first creates `Guide` and `Draft`, then takes a base backup. Afterward it changes Draft to `Corrected`, increments its version, and inserts a third document called `After backup`. Those later changes are absent from the original backup files but present in subsequent WAL.

```text
base backup -> correction -> new document -> restore point
                                                   |
                                             bad DELETE
                                                   |
                                         live + standby empty

restore base + replay to named point -> three valid rows
```

The chain needs every required log segment and relevant history information from the backup's recovery start through the target. A missing middle segment is not repaired by possessing a later one. The target also must be reachable after the backup has reached the consistency boundary required for recovery; an arbitrary earlier timestamp is not guaranteed to work with a newer base backup.

The fixture uses `pg_basebackup -X stream` to include WAL needed to make the backup consistent. Continuous archiving supplies later records. That streamed backup WAL does not automatically provide an indefinite archive of everything the service does afterward.

## 3.9.4.3 Archive completed log before promising a recovery horizon

`archive_command` copies completed WAL segments to the archive location. A successful command must mean the archived file is safely stored according to the archive's design, not merely queued in volatile memory. It must fail when copying fails and avoid silently overwriting different contents under the same name.

Our lab's tiny command compares an existing file before accepting a retry; otherwise it copies to a temporary file and renames that copy into place only after copying succeeds. The destination is in the same disposable container. That is sufficient to observe archive replay, but offers no independent protection against losing the container, host, or its credentials. Production repositories need their own durability, integrity, access, and retention design.

A low-write system can leave a segment open, delaying file-based archival even though individual transactions have committed. The fixture explicitly calls `pg_switch_wal()` and waits until `pg_stat_archiver.last_archived_wal` reports the expected segment. Merely seeing a destination filename would not establish that the archive command completed; the file could still be copying.

The latest recoverable point therefore depends on archive completeness, not just the most recent primary commit. Measure archive failures and the retained chain against the service's RPO. Keep needed base backups and WAL together under a retention policy; deleting an older base or required segment can invalidate a target that a timestamp-only inventory still appears to promise.

## 3.9.4.4 Choose a target before replaying the mistake

The experiment creates an explicit named restore point after the legitimate changes:

```sql
SELECT pg_create_restore_point('lesson_before_delete');
```

The function writes a named WAL marker. It does not take a new base backup, freeze the database, or validate that the chosen moment is business-correct. We choose it here because the fixture knows exactly where the erroneous transaction will begin.

Real incidents often require timestamp, transaction-ID, or LSN-based targets and investigation of transaction boundaries. Be explicit about whether the boundary transaction is included where that target supports inclusivity settings. Wall-clock observations, database timestamps, and a user's approximate incident time are not interchangeable evidence.

For the named target, the restored copy receives configuration equivalent to:

```text
restore_command='cp /tmp/lesson-archive/%f %p'
recovery_target_name='lesson_before_delete'
recovery_target_timeline='current'
recovery_target_action='pause'
```

This is PostgreSQL configuration, not an architecture diagram. `%f` represents a requested archive filename and `%p` its destination path. The helper writes the settings to the copied cluster's auto-configuration file and creates `recovery.signal`, which tells startup to perform archive recovery.

Timeline selection identifies the history to follow. This single-branch fixture deliberately uses its backup's current timeline. A production restore spanning promotion needs the intended timeline and its history files, rather than guessing that the numerically latest branch is the business state desired.

## 3.9.4.5 Pause the recovered copy and validate the data

The restore starts on port 5434, separate from the live primary and standby. Recovery reads the base's required WAL and later archive segments until it reaches the named marker, then pauses. The script checks recovery mode and the actual paused state before reading the table.

It recovers three rows: Guide version 1, Corrected version 2, and After backup version 1. Recovering the correction and third row proves the result came from replay beyond the original base, not just reading that older backup's contents. The live primary and standby remain empty.

Pausing lets us validate before choosing a write authority. Check meaningful rows and relationships, schema state, totals, permissions, and application behavior relevant to the incident. A server accepting connections is not proof the correct target or data was recovered.

If the recovered environment is approved for service, promotion/continuation, fencing, endpoint changes, and client reconciliation need a separate procedure. If only selected rows are needed, extract and repair them through a reviewed plan instead. Restoring historical database state does not undo external emails, payments, object deletions, or model calls performed after that state.

## 3.9.4.6 Check backup integrity, then prove an actual restore

pg_verifybackup compares a physical backup against its manifest and checks required backup WAL, detecting many missing or changed-file problems. Its own documentation explicitly distinguishes this from all checks a running server performs. A verified manifest is useful evidence, not a substitute for a test restore and application-level assertions.

Recovery also depends on compatible binaries, extensions, configuration, keys, credentials, and external artifacts. Database tables may contain references to uploaded documents whose bytes live elsewhere. [3.6.4](QA-3.6.4-supabase-what-it-is-and-is-not.md#topic-3-6-4) illustrated the distinction between database metadata backups and object-storage contents.

RTO must include retrieving and validating the backup, obtaining keys, reconstructing required storage, replaying WAL, validating the target, and restoring the service path. The few rows and local copy in this fixture do not predict a multi-terabyte production restore time.

## 3.9.4.7 Execute the archive restore

Use `recovery_lab.py` and the environment from 3.9.1. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and Docker. The lab starts a fresh pair; all backup and archive files are internal to its disposable container and vanish at exit. Never substitute an existing production data directory for these fixed fixture paths.

Save the following helper as `backup_tools.py`. `take_backup` uses pg_basebackup and validates its manifest. `archive_current_segment` remembers the final needed segment and waits for confirmed archival. `restore_point` copies the untouched base, adds recovery settings, starts an isolated server, and waits for the target pause.

The restore-point name is restricted to a simple identifier before being written into configuration. The helper's fixed paths and arguments are for this lab; a production recovery tool needs stronger repository and target validation.

```python file=backup_tools.py
import re
from recovery_lab import scalar,eventually


def take_backup(lab):
    lab.pg('pg_basebackup','-h','/var/run/postgresql','-p','5432','-U','postgres',
        '-D','/tmp/lesson-base','-X','stream','-c','fast')
    lab.pg('pg_verifybackup','/tmp/lesson-base')


def archive_current_segment(lab):
    segment=scalar(lab.primary,'SELECT pg_walfile_name(pg_current_wal_insert_lsn())')
    lab.primary.execute('SELECT pg_switch_wal()')
    eventually(lambda: scalar(lab.primary,
        "SELECT last_archived_wal=%s FROM pg_stat_archiver",(segment,)) is True)
    assert scalar(lab.primary,
        "SELECT count(*) FROM pg_ls_dir('/tmp/lesson-archive') f WHERE f=%s",(segment,))==1
    return segment


def restore_point(lab,point):
    assert re.fullmatch('[a-z][a-z0-9_]*',point)
    lab.pg('cp','-a','/tmp/lesson-base','/tmp/lesson-restored')
    lab.write('/tmp/lesson-restored/postgresql.auto.conf',
        "archive_mode=off\nprimary_conninfo=''\n"
        "restore_command='cp /tmp/lesson-archive/%f %p'\n"
        f"recovery_target_name='{point}'\n"
        "recovery_target_timeline='current'\nrecovery_target_action='pause'\n")
    lab.pg('touch','/tmp/lesson-restored/recovery.signal')
    lab.start('/tmp/lesson-restored',5434)
    restored=lab.connect(5434)
    eventually(lambda: scalar(restored,'SELECT pg_get_wal_replay_pause_state()')=='paused')
    assert scalar(restored,'SELECT pg_is_in_recovery()')
    return restored
```

Save the next block as `pitr_check.py`, beside both helpers, and run `.venv/bin/python pitr_check.py`. The input and expected target state are established before the destructive fixture DELETE. Cleanup removes only the newly created lab container.

```python file=pitr_check.py
from recovery_lab import RecoveryLab,scalar
from backup_tools import take_backup,archive_current_segment,restore_point

with RecoveryLab() as lab:
    p=lab.primary
    p.execute('CREATE TABLE documents(id integer PRIMARY KEY,title text,version integer)')
    p.execute("INSERT INTO documents VALUES(1,'Guide',1),(2,'Draft',1)")
    take_backup(lab)
    p.execute("UPDATE documents SET title='Corrected',version=2 WHERE id=2")
    p.execute("INSERT INTO documents VALUES(3,'After backup',1)")
    target='lesson_before_delete'
    target_lsn=scalar(p,'SELECT pg_create_restore_point(%s)::text',(target,))
    p.execute('DELETE FROM documents')
    lab.catch_up()
    assert scalar(p,'SELECT count(*) FROM documents')==0
    assert scalar(lab.standby,'SELECT count(*) FROM documents')==0
    archived=archive_current_segment(lab)
    restored=restore_point(lab,target)
    rows=restored.execute('SELECT id,title,version FROM documents ORDER BY id').fetchall()
    assert rows==[(1,'Guide',1),(2,'Corrected',2),(3,'After backup',1)]
    assert scalar(p,'SELECT count(*) FROM documents')==0
    print('verified base backup; archived',archived,'target',target_lsn)
    print('live and standby rows=0; isolated paused restore recovered',rows)
```

The executed run verified the base backup, confirmed the completed archive segment, showed the DELETE on both live servers, and recovered all three expected rows at the paused named target. It also verified that inspection of the restored copy did not modify the live empty table.

No off-host restore, missing-segment failure, encrypted repository, timestamp-target inclusivity case, logical dump restore, object-store restore, production cutover, or RTO benchmark was tested. The result proves this local physical-backup/archive chain reaches the selected target, not that a real service's entire recovery plan is complete.

## 3.9.4.8 Try selecting the repair boundary

The incident deleted one document table, but billing and account updates after the chosen target are valid. Should the team automatically replace the whole live cluster with the historical copy?

Not without accounting for that valid later work. Use the isolated restore to investigate and possibly extract the missing rows, then reconcile through a reviewed repair. If a whole-cluster rollback is required, its business consequences and external effects need explicit handling.

For an investigation variation, choose a target before the base backup's recoverable consistency boundary. Explain why retaining later WAL cannot make that newer physical base into an arbitrary older image. Select a suitable earlier base and its full chain, then demonstrate the target rather than inferring recoverability from filenames alone.

A backup becomes useful through a complete path to a validated historical state. PITR supplies the replay mechanism; the recovery plan must still choose the right history and decide how that state returns to the service.

## Sources

- [PostgreSQL 18: Continuous Archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html) — archive chains, restore targets, timelines, and recovery procedure.
- [PostgreSQL 18: pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html) — physical backup scope and WAL inclusion.
- [PostgreSQL 18: pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html) — manifest checks and limits of integrity verification.
- [PostgreSQL 18: Recovery Target Settings](https://www.postgresql.org/docs/18/runtime-config-wal.html#RUNTIME-CONFIG-WAL-RECOVERY-TARGET) — target selection and pause action.
- [PostgreSQL 18: SQL Dump](https://www.postgresql.org/docs/18/backup-dump.html) — consistent logical dumps, restore scope, and globals.
- [PostgreSQL 18: System Administration Functions](https://www.postgresql.org/docs/18/functions-admin.html) — named restore points, WAL switching, and replay-state checks.

Verified on: 2026-12-12

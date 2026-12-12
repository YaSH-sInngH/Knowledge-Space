<a id="topic-3-9-5"></a>
# 3.9.5 Replication vs a recoverable backup

The document service has a primary and two standby servers. A cleanup bug commits a valid DELETE, and all three copies become empty. The overnight backup job also finishes successfully afterward. The team has several database copies and a green backup status, but the missing documents have not returned.

This hypothetical incident asks what each copy protects against. Replication follows an accepted history to support continuity. A recovery plan must also retain and reconstruct a suitable earlier state. We will compare a current replica, a later logical backup, a damaged retained backup copy, and a validated historical restore.

## 3.9.5.1 Name the failure before counting the copies

A standby can reduce interruption after losing a primary process or machine, provided candidate state, fencing, and routing satisfy the failover design from [3.9.3](QA-3.9.3-failover.md#topic-3-9-3). That is an availability benefit.

A committed erroneous DELETE is another failure. Replication is supposed to reproduce accepted database changes, including an incorrect command that passed permissions and constraints. The standby being up to date makes it an accurate copy of the mistake, not a historical escape from it.

An acknowledged write absent from an asynchronous candidate is different again. An old backup might retain some history while still missing more recent valid work. More copies do not settle which data exists where, which branch is authoritative, or how far recovery can reach.

| Incident | What a current replica can contribute | What historical recovery needs |
|---|---|---|
| Primary becomes unavailable | Candidate for service continuity | A fallback if candidates are unusable |
| Valid SQL deletes needed rows | Usually reproduces that accepted deletion | A retained earlier state and repair procedure |
| Repository file is damaged | A separate source may remain available | Integrity checks and another usable chain |
| All copies share one lost host | No independent host protection | Independently retained, accessible material |
| Latest backup captures the bad state | Another copy of that state may exist | An older suitable version plus required logs |

These are qualified capabilities, not absolute promises. A particular corruption may remain local, or a malicious actor may reach several locations. Design against the actual failure and access domains rather than claiming every fault propagates or every remote copy is safe.

## 3.9.5.2 A backup can be valid and still contain the wrong state

The fixture starts with two document rows, takes a physical base backup, then applies legitimate changes: Draft becomes Corrected version 2, and a third document arrives. A named restore point marks that desired state before the bad DELETE.

The DELETE then empties the primary and standby. We take a selective logical dump of `documents` after the deletion and restore it into a separate database. The restore succeeds, and the restored table has zero rows. That is correct behavior for the captured state.

A green job status may establish that a command ran, or that bytes were written according to that command. A successful restore additionally establishes that those bytes can reconstruct something. Neither alone establishes that the reconstructed data is the historical state the incident requires.

The late dump is not “corrupt” because it lacks the deleted rows. It represents the empty table it was asked to capture. Retention must therefore cover a usable version from before the mistake, and discovery delay matters. If the error is noticed after every good version has expired, a perfectly functioning latest-backup job cannot recreate lost history.

## 3.9.5.3 Retain the chain, not just the oldest directory

The earlier physical base contains Guide and Draft, but not the later correction and third row. [3.9.4](QA-3.9.4-backups-and-point-in-time-recovery.md#topic-3-9-4) showed why WAL is needed to reach the intended pre-deletion point.

```text
retained base + complete WAL to chosen target
                         |
                isolated recovered copy
                         |
             application-data validation
                         |
               reviewed service repair
```

Each arrow is necessary to this recovery path. Retaining a base while pruning required intermediate WAL breaks it. Retaining WAL without a suitable compatible base also does not supply the complete starting state. Timeline history, backup metadata, and the supported restore procedure must agree.

A delayed standby can preserve an earlier applied state temporarily and may help some incidents, but it is still a moving recovery process with finite delay and shared operating risks. It does not by itself provide the retention catalog, independent access controls, integrity evidence, and tested arbitrary recovery points of a complete backup design.

Independence includes who can delete the retained copies. If the same compromised credential can erase the primary, replicas, and every backup version, location count overstates protection. Consider separate credentials, restricted deletion, and protected retention appropriate to the threat model. Keep recovery credentials and decryption material available through a tested path as well: inaccessible encrypted bytes are not a completed recovery capability.

Our fixture uses one host and one disposable container, so none of those independence properties is claimed by its copies. The purpose is to observe the semantic difference between following live state and reconstructing selected historical state.

## 3.9.5.4 Verify bytes and validate meaning as separate tests

The experiment deliberately corrupts a separate copy of the retained physical base by truncating one manifest-listed data file. pg_verifybackup rejects that copy because its file size or checksum no longer matches the manifest. The untouched original base still passes.

The script chooses the damaged file from the backup's own manifest, not from a user's filesystem. It modifies only `/tmp/lesson-broken` inside the newly created lab container. This controlled failure tests whether the integrity check detects the intended physical defect.

Passing that check still does not prove every recovery property. PostgreSQL documents limits to what manifest/WAL validation can establish. We therefore restore the intact base through the archive to the chosen named point, wait for recovery to pause, and inspect actual business rows.

The resulting rows are Guide version 1, Corrected version 2, and After backup version 1. Those assertions establish both the chosen pre-deletion data and replay of valid post-backup changes. They are stronger than merely counting three arbitrary rows or observing that a PostgreSQL process started.

For a real document service, validation also needs relevant relationships, tenant isolation, schema expectations, and access to referenced file objects. A database restoring correctly does not establish that private PDFs, external secrets, or downstream indexes are recoverable under the same plan. Define which derived data can be rebuilt and which original artifacts must be retained.

## 3.9.5.5 Turn RPO and RTO into observations

RPO describes tolerated loss; RTO describes the target time to restore the required service. A replica's replay position, a backup's timestamp, and an archive's last completed segment are evidence about different parts of those objectives. None is automatically the complete objective.

For this incident, ask which valid transactions would be lost by the selected target and how later valid work will be reconciled. Ask how long it takes to obtain the retained copy, retrieve keys, replay the required chain, validate the result, repair or reroute the service, and rebuild protection afterward.

Record restore rehearsals against actual representative data and application checks. A small test can verify a mechanism without predicting production duration; a large restore that merely starts a server can consume time without proving the application state. Measure both technical completion and the business operation that must work again.

Retention review should also test negative cases: missing material, inaccessible credentials, damaged files, the wrong target, and a latest valid backup containing already-bad data. The fixture exercises two of these cases concretely. It does not pretend to cover every production repository or operating failure.

## 3.9.5.6 Execute the comparison

Use `recovery_lab.py` from 3.9.1 and `backup_tools.py` from 3.9.4. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and Docker. Save the full reference below as `backup_vs_replica_check.py` and run `.venv/bin/python backup_vs_replica_check.py`.

The logical dump is deliberately limited to one fixture table. `pg_dump -Fc` writes a custom-format archive; pg_restore reconstructs it in a new fixture database. `--exit-on-error` prevents an unsuccessful restore from being silently treated as a pass. This selective dump is not presented as a full cluster backup, and the simple table has no external object dependencies.

The next stage reads the physical backup manifest, copies the base, and damages only that copy. Catching the expected verification failure establishes the negative case. Finally, `restore_point` uses the original retained base and archive, not the damaged copy or the later dump.

```python file=backup_vs_replica_check.py
import json
from recovery_lab import RecoveryLab,scalar
from backup_tools import take_backup,archive_current_segment,restore_point

with RecoveryLab() as lab:
    p=lab.primary
    p.execute('CREATE TABLE documents(id integer PRIMARY KEY,title text,version integer)')
    p.execute("INSERT INTO documents VALUES(1,'Guide',1),(2,'Draft',1)")
    take_backup(lab)
    p.execute("UPDATE documents SET title='Corrected',version=2 WHERE id=2")
    p.execute("INSERT INTO documents VALUES(3,'After backup',1)")
    point='lesson_retained_good_state'
    scalar(p,'SELECT pg_create_restore_point(%s)',(point,))
    p.execute('DELETE FROM documents')
    lab.catch_up()
    assert scalar(lab.standby,'SELECT count(*) FROM documents')==0
    archive_current_segment(lab)
    # A later, valid selective dump preserves the already-empty table.
    lab.pg('pg_dump','-h','/var/run/postgresql','-p','5432','-U','postgres',
        '-Fc','--table=public.documents','-f','/tmp/lesson-late.dump','postgres')
    lab.pg('createdb','-h','/var/run/postgresql','-p','5432','-U','postgres','lesson_late')
    lab.pg('pg_restore','--exit-on-error','--no-owner','--no-privileges',
        '-h','/var/run/postgresql','-p','5432','-U','postgres',
        '-d','lesson_late','/tmp/lesson-late.dump')
    late_count=lab.pg('psql','-XAt','-h','/var/run/postgresql','-p','5432',
        '-U','postgres','-d','lesson_late','-c','SELECT count(*) FROM documents')
    assert late_count=='0'
    # Corrupt only a separate copy of the retained physical backup.
    manifest=json.loads(lab.pg('cat','/tmp/lesson-base/backup_manifest'))
    victim=next(f['Path'] for f in manifest['Files']
                if f['Path'].startswith('base/') and f['Size']>0)
    lab.pg('cp','-a','/tmp/lesson-base','/tmp/lesson-broken')
    lab.pg('truncate','-s','0','/tmp/lesson-broken/'+victim)
    try:
        lab.pg('pg_verifybackup','/tmp/lesson-broken')
    except RuntimeError as error:
        assert 'size' in str(error) or 'checksum' in str(error)
    else:
        raise AssertionError('damaged backup passed verification')
    lab.pg('pg_verifybackup','/tmp/lesson-base')
    recovered=restore_point(lab,point)
    rows=recovered.execute('SELECT id,title,version FROM documents ORDER BY id').fetchall()
    assert rows==[(1,'Guide',1),(2,'Corrected',2),(3,'After backup',1)]
    print('replica and late logical restore both empty; damaged physical copy rejected; retained verified base plus archive recovered',rows)
```

The executed assertions confirmed that the replica and late logical restore both contained zero documents, the damaged physical copy was rejected, the original still passed verification, and its archive restore recovered all three intended rows. Those are different outcomes under one incident, not a ranking of backup utilities by speed.

No independent host loss, immutable repository, credential compromise, missing archive segment, encryption-key recovery, object-storage restore, full-cluster logical dump, or production RPO/RTO measurement was tested. All fixture files disappear on context exit, so this runnable demonstration is intentionally not a retained backup service.

## 3.9.5.7 Try reviewing the recovery claim

A team says, “We have three replicas and a successful nightly backup, so we can recover from any data loss.” Which evidence would you request first?

Ask for a concrete failure and target, the retained material needed for that target, and the last successful isolated restore with application validation. Then examine independence of storage and credentials, retention against detection delay, archive completeness where required, and the measured recovery path. Copy count and job success alone cannot answer those questions.

For an investigation variation, keep the good base but remove one required middle archive segment in a separate test repository. Predict that a later segment cannot fill the gap. Record whether recovery fails or remains unable to reach its target, and ensure the procedure does not label an earlier readable but incorrect state as success. This variation is not executed by the script above.

Replication keeps another server following the accepted present. A recoverable backup preserves a demonstrated route to an appropriate past, with the material and authority needed to bring that state back safely.

## Sources

- [PostgreSQL 18: Log-Shipping Standby Servers](https://www.postgresql.org/docs/18/warm-standby.html) — replication follows the primary's log and supports continuity under defined conditions.
- [PostgreSQL 18: Continuous Archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html) — retained base/WAL chains, targets, and restore procedure.
- [PostgreSQL 18: pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html) — integrity checks, manifest validation, and the need for test restores.
- [PostgreSQL 18: SQL Dump](https://www.postgresql.org/docs/18/backup-dump.html) — consistent captured state and logical restoration.
- [PostgreSQL 18: pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html) — custom archive restoration and error handling.

Verified on: 2026-12-12

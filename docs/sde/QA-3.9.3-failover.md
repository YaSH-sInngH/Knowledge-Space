<a id="topic-3-9-3"></a>
# 3.9.3 Failover

The document service loses contact with its primary. Its standby answers SELECT, and an operator is ready to promote it. Meanwhile, the old primary may still be alive on the other side of a broken network link. If both begin accepting writes, which corrected heading is authoritative?

Failover transfers the primary role and restores the application's write path. Promotion is one database operation inside that larger process. Our hypothetical service needs authority, data-history selection, routing, and rejoining decisions as well as a writable server.

## 3.9.3.1 A failed connection is evidence of uncertainty

A timeout can mean a dead database, a dead host, a network partition, overload, an exhausted connection budget, or a broken route. A partition is a communication failure between parts of the system; it does not require either database process to stop.

If a controller promotes a standby merely because it cannot reach the primary, the old primary may keep serving clients reachable from its side. Split brain means multiple nodes act as authoritative writers for a supposedly single-writer system. Ordinary physical streaming replication does not merge the resulting independent write histories safely.

Failure detection therefore needs an authority policy, not just a fast timeout. A leader election or lease mechanism can coordinate the control decision, but the old writer must also be prevented from continuing to accept relevant writes. A lease expiring in a controller does not itself stop an isolated PostgreSQL process.

Fencing is that enforcement boundary: preventing the former primary from operating as a writer. Depending on the platform, it can involve verified process/power shutdown, storage or network isolation, or another infrastructure-enforced mechanism. Changing a friendly client's connection string alone does not fence old pools, workers, administrative paths, or clients still using the old endpoint.

## 3.9.3.2 Choose a history before declaring a new authority

The candidate must belong to the intended cluster history, possess the required WAL, and be capable of replaying it to a consistent state. [3.9.1](QA-3.9.1-synchronous-vs-asynchronous-replication.md#topic-3-9-1) explains how acknowledgment policy affects which writes a candidate is expected to hold.

With asynchronous replication, acknowledged writes can be absent if they never reached the candidate and cannot be recovered from another source. With synchronous replication, verify that the selected candidate is covered by the required acknowledgments. Promoting an unrelated asynchronous standby does not inherit another standby's synchronous promise.

Received/flushed and replayed positions need separate interpretation. A candidate can possess WAL it has not yet applied. Paused replay alone is not evidence that those received writes will be lost on promotion. Inspect actual candidate state and the recovery process instead of turning a lag label into a data-loss estimate.

The local fixture deliberately waits for replay through a sampled primary boundary before stopping the old primary. This makes the controlled transition's expected data clear: document 1 must survive. It is a planned, fully caught-up rehearsal, not a demonstration that every unplanned primary loss has zero RPO.

## 3.9.3.3 Fence, promote, validate, then route

The fixture's transition is:

```text
verify candidate history/progress
               |
stop and verify old primary is stopped
               |
promote standby -> verify recovery ended
               |
connect intended writer -> validate application data
               |
rebuild a standby for the new primary
```

Here stopping the known local process is sufficient for the fixture because no external service manager can restart it behind our back. A production fence must remain effective while the authority transition and recovery procedures run.

Promotion is requested with:

```sql
SELECT pg_promote(true,10);
```

The function asks the standby to finish promotion and waits within the specified function budget. A subsequent `pg_is_in_recovery()` check returns false. That is necessary evidence about this server's role, not proof that every other server is fenced or that clients route correctly.

The script then opens a new writer connection to the chosen port, changes the heading to `New leader`, and verifies version 2. Its routing object is only a test decision; it is not a production proxy or service-discovery update. Real clients need stale connection handling, pool renewal, role-aware health checks, request deadlines, and the intended write endpoint.

A health check that can execute SELECT may still be connected to a read-only standby. Conversely, a writable connection can reach the wrong old primary if authority was not enforced. Database role checks and control-plane authority must agree.

## 3.9.3.4 Treat the new timeline as a branch

A timeline records a PostgreSQL WAL history branch. Promotion creates a new timeline so recovery can distinguish the new primary's continuation from the old history. The fixture checkpoints after promotion and observes timeline ID changing from 1 to 2.

A higher timeline number is not proof that its business data is preferable or that every required write survived. It identifies a branch, with history information describing its ancestry. This is why comparing a naked numeric LSN from a different branch is insufficient for [3.9.2's freshness token](QA-3.9.2-replication-lag-and-read-after-write-expectations.md#topic-3-9-2).

The former primary must not simply restart as though nothing happened. It may contain a divergent history, stale configuration, and clients that still consider it authoritative. Preserve evidence before overwriting data that might contain unreconciled writes.

The fixture renames the former data directory for inspection, takes a fresh base backup from the promoted server, writes standby configuration, and starts the rebuilt copy at the old port. It now reports recovery mode, reads version 2, and receives a later inserted document. That rebuild restores redundancy rather than creating a second writer.

`pg_rewind` can be an alternative to a full clone when its prerequisites and required WAL are available. It aligns a divergent data directory with the chosen source history; it is not a conflict-merging tool that preserves every independent write from both sides. Inspect configuration and recovery settings before restarting a rewound node. This lesson documents that option but executes a full rebuild instead.

## 3.9.3.5 Measure recovery at the application boundary

Recovery time objective, or RTO, is the target maximum time to restore the required service after disruption. Promotion duration alone omits detection, fencing, replay, endpoint updates, reconnects, application validation, and any business reconciliation. Define which service functions must work again and measure the complete path.

An interrupted client also has an outcome question. The old primary might have committed a request before the connection failed. Failover does not give the client permission to repeat it under a new identity. Preserve idempotency keys, check recorded outcomes on the selected history, and distinguish a known aborted transaction from an uncertain commit response.

After promotion, reduced redundancy is another recovery task. The system may be serving writes but have no standby. Rebuild or rejoin protection, confirm archiving/backup ownership on the new primary, inspect replication slots and retention, and monitor the new topology. A recovered endpoint is not the end of the operating procedure.

The control-plane algorithm and infrastructure fencing are deliberately outside this local script. PostgreSQL provides promotion and recovery tools; it does not by itself provide every application's complete failure detector, election, fencing, or client-routing system.

## 3.9.3.6 Rehearse the role transition and full rejoin

Use `recovery_lab.py` and the Python environment from 3.9.1. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and Docker. Each run starts an independent disposable pair. Save the reference as `failover_check.py` and run `.venv/bin/python failover_check.py`.

`pg_ctl ... stop -w` waits for the known old primary to stop; checking that its PID file is absent adds an explicit fixture observation. The supervisor keeps the container alive while the standby runs independently. All paths are fixed inside this uniquely created container.

`original_timeline` and `promoted_timeline` retain the history observation. The route object selects the next connection only after promotion. The original data directory is retained until fixture cleanup, and a new base backup creates the rejoined node's data instead of trusting the old one.

```python file=failover_check.py
from recovery_lab import RecoveryLab,scalar,eventually

with RecoveryLab() as lab:
    p,s=lab.primary,lab.standby
    p.execute('CREATE TABLE documents(id integer PRIMARY KEY,title text,version integer)')
    p.execute("INSERT INTO documents VALUES(1,'Guide',1)")
    token=lab.catch_up()
    original_timeline=scalar(p,'SELECT timeline_id FROM pg_control_checkpoint()')
    route={'write_port':5432}
    # Controlled failure simulation: stop and verify the old primary first.
    lab.pg('pg_ctl','-D','/tmp/lesson-primary','-m','fast','-w','stop')
    lab.pg('test','!','-f','/tmp/lesson-primary/postmaster.pid')
    assert scalar(s,'SELECT pg_promote(true,10)')
    assert not scalar(s,'SELECT pg_is_in_recovery()')
    s.execute('CHECKPOINT')
    promoted_timeline=scalar(s,'SELECT timeline_id FROM pg_control_checkpoint()')
    assert promoted_timeline>original_timeline
    route['write_port']=5433  # A test routing decision, not a real proxy update.
    new_writer=lab.connect(route['write_port'])
    new_writer.execute("UPDATE documents SET title='New leader',version=2 WHERE id=1")
    assert scalar(new_writer,'SELECT version FROM documents WHERE id=1')==2
    # Keep the former directory for inspection; rebuild instead of restarting it.
    lab.pg('mv','/tmp/lesson-primary','/tmp/lesson-former-primary')
    lab.pg('pg_basebackup','-d',
        'host=/var/run/postgresql port=5433 user=postgres application_name=lesson_rejoined',
        '-D','/tmp/lesson-primary','-R','-X','stream','-c','fast')
    lab.start('/tmp/lesson-primary',5432)
    rejoined=lab.connect(5432)
    assert scalar(rejoined,'SELECT pg_is_in_recovery()')
    eventually(lambda: scalar(rejoined,'SELECT version FROM documents WHERE id=1')==2)
    new_writer.execute("INSERT INTO documents VALUES(2,'After rejoin',1)")
    eventually(lambda: scalar(rejoined,'SELECT count(*) FROM documents')==2)
    print('caught-up boundary',token,'timelines',original_timeline,promoted_timeline)
    print('old primary stopped before promotion; routed write succeeded; rebuilt former node is read-only standby and received later insert')
```

The executed checks confirmed caught-up source data, verified shutdown before promotion, recovery ending on the new primary, a timeline change, a successful routed write, and a rebuilt former node receiving later writes in standby mode. Existing primary connections were not reused for the promoted endpoint.

No network partition, competing controller, failed infrastructure fence, automatic service discovery, pg_rewind execution, asynchronous data-loss case, or end-to-end RTO benchmark was tested. Both databases share one host, so this is a controlled process-role rehearsal rather than a high-availability deployment.

## 3.9.3.7 Try identifying the unsafe shortcut

An operator promotes the standby, updates the web application's endpoint, and leaves the former primary accessible to queue workers. Has the single-writer property been restored?

No. Routing one client population does not prevent the workers from continuing the old history. Establish and verify fencing for every relevant write path before accepting the new authority. Then renew pools and validate that each service reaches the intended writable node.

For an investigation variation, ask how to rejoin a former primary that contains writes absent from the selected new timeline. Preserve that directory and the audit evidence, decide whether business reconciliation is required, then rebuild or rewind only under the chosen authority policy. Restarting it as a second primary is not a recovery strategy.

Failover is the transfer of a write authority, not merely the creation of another writable process. A convincing recovery procedure accounts for the old writer, the selected history, the clients, and the redundancy that must be rebuilt afterward.

## Sources

- [PostgreSQL 18: Failover](https://www.postgresql.org/docs/18/warm-standby-failover.html) — fencing, promotion context, external control tooling, and restoring redundancy.
- [PostgreSQL 18: Log-Shipping Standby Servers](https://www.postgresql.org/docs/18/warm-standby.html) — candidate state and acknowledgment-related loss boundaries.
- [PostgreSQL 18: System Administration Functions](https://www.postgresql.org/docs/18/functions-admin.html) — pg_promote, recovery-role checks, and control observations.
- [PostgreSQL 18: pg_rewind](https://www.postgresql.org/docs/18/app-pgrewind.html) — rejoin semantics, prerequisites, and configuration risks.
- [PostgreSQL 18: Continuous Archiving](https://www.postgresql.org/docs/18/continuous-archiving.html#BACKUP-TIMELINES) — timeline branches and history.

Verified on: 2026-12-12

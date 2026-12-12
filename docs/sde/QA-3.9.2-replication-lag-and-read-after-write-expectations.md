<a id="topic-3-9-2"></a>
# 3.9.2 Replication lag and read-after-write expectations

A user edits a document heading, sees a success response, and refreshes. The page briefly shows the old heading. The write succeeded on the primary; the refresh was routed to a standby that had not replayed it. Retrying the edit would create another operation without solving the routing mistake.

The hypothetical document service needs a read-after-write policy: a later read in the relevant user flow must include the user's acknowledged write. [3.9.1](QA-3.9.1-synchronous-vs-asynchronous-replication.md#topic-3-9-1) separated acknowledgment boundaries. Here we turn those boundaries into an explicit reader decision.

## 3.9.2.1 Locate the lag before choosing a metric

WAL can be waiting to leave the primary, waiting in transit, received but not durably flushed, or flushed but not replayed. A standby query needs replayed committed state and an appropriate snapshot, not merely received bytes.

The fixture pauses only replay. WAL keeps arriving and reaches the required post-write position, but the document row remains old. `pg_last_wal_receive_lsn` reports the standby's last streaming receive position synchronized to disk; `pg_last_wal_replay_lsn` reports replay progress. They answer different questions.

```text
write commits -> token position T
                         |
standby receive reaches T -> still insufficient for the read
                         |
standby replay reaches T  -> progress condition satisfied
                         |
new snapshot reads row    -> visible committed correction
```

A primary-side position difference can indicate bytes of backlog for a particular stage. Bytes are not seconds: replay cost depends on the records and workload. Dividing by a guessed constant throughput is at best an estimate under assumptions, not a recovery or freshness guarantee.

Monitoring views expose write, flush, and replay lag observations, but those fields are not universal catch-up forecasts. During idle periods a last replayed transaction timestamp can become old even when no missing write exists. Timestamp subtraction also involves clock assumptions. For a particular acknowledged write, comparing positions on the correct replication history is more direct than interpreting an old timestamp as proof of missing data.

## 3.9.2.2 Carry a boundary from the write to the reader

The primary connection updates document 1 to version 2, commits, and then samples its flush position. That sample is at or beyond the relevant transaction's local WAL boundary in this fixture. Sampling a position inside the transaction before its commit record would not establish the same fact.

The value is retained as `token`. It is a progress requirement, not an authorization credential or the exact address of one row. Later unrelated WAL may make it conservative by including more progress than this user strictly needs.

On a standby in recovery, the check is:

```sql
SELECT COALESCE(
    pg_last_wal_replay_lsn()>=%s::pg_lsn,false
);
```

This is the parameterized expression used by the Python driver, not literal psql input. `%s` is a bound value, and `::pg_lsn` interprets it as a log position. COALESCE treats a NULL result as not ready, rather than silently declaring success.

An LSN is meaningful only in the correct cluster and replication history. After failover, two timelines can contain different histories at comparable numeric positions. A production token/routing protocol needs a validated cluster identity and leadership/history epoch, with explicit behavior when that history no longer applies. A naked LSN should not be accepted as universal proof across arbitrary replicas.

## 3.9.2.3 Spend a small budget, then choose a defined fallback

Our reader polls the progress check within a small test budget. While replay is paused, it fails to reach the token and returns false. The fixture then reads version 2 from the primary.

That fallback is one possible policy. Another is to route the entire immediate post-write flow to the primary. An optimistic UI can display the committed write response while subsequent reads reconcile. If the requirement forbids stale data and no authoritative route is available within the deadline, a controlled failure is more honest than silently returning an old value.

A time-based “stick to primary for five seconds” rule can be convenient, but does not prove a lag bound. If lag exceeds the interval, the next replica read can regress. Position-aware eligibility avoids assuming a fixed propagation time, provided the token's lineage, routing, and snapshot conditions are maintained.

The loop's monotonic clock measures elapsed budget independently of wall-clock changes. It checks the budget between probes. It does not forcibly interrupt a slow probe or network operation, so a production deadline must also bound database calls, connection acquisition, and total request work. Our local helper's statement timeout is a separate test guard.

Never wait indefinitely for an arbitrary user-supplied future LSN. Issue and validate progress markers under the application's protocol, limit resource use, and define fallback. Scope authorization remains independent: proving a replica is current does not grant the caller access to every document on it.

## 3.9.2.4 A caught-up server can still serve an old snapshot

Before the write, the fixture opens a Repeatable Read transaction on the standby and reads version 1. A separate control connection pauses and later resumes replay. Once replay reaches the token, both connections' progress functions report success.

The old transaction still reads version 1. Its snapshot was established before the committed correction became visible there, and replay progress does not rewrite that snapshot. After rolling back the transaction and taking a new statement snapshot, the same connection reads version 2.

This reproduces the version-view distinction from [3.8.4](QA-3.8.4-mvcc-snapshots.md#topic-3-8-4). A replay gate must precede the data snapshot whose freshness is promised. Checking progress inside an old transaction, then reading through that old snapshot, does not provide read-after-write visibility.

Ordinary autocommit Read Committed queries can provide a fresh statement snapshot after the check on the same selected standby. If a pool or router changes servers between the check and read, that proof may be lost. Keep the eligible target attached to the read, or recheck the target that will actually serve it.

## 3.9.2.5 Distinguish user guarantees from aggregate health

A dashboard showing small average lag is useful for capacity and alerting. It cannot prove one user's write is visible on the server handling their next request. Conversely, one gated read succeeding does not establish that every standby is healthy.

Monitor each pipeline stage, replica identity, replay pause state, receiver connectivity, and relevant query conflicts. Long-running standby reads can conflict with recovery work; PostgreSQL may delay recovery or cancel conflicting queries according to its configuration. `hot_standby_feedback` can shift some cleanup pressure to the primary, so eliminating one cancellation symptom may introduce retained-version costs elsewhere.

Cached responses add another layer. A fresh database replica cannot repair a stale application cache automatically, and a primary read inside an old snapshot can still be stale relative to a later commit. Name the component whose freshness the guarantee covers, and verify the whole response path if that is what the API promises.

## 3.9.2.6 Execute receipt, replay, fallback, and snapshot renewal

Use `recovery_lab.py` and the Python environment from 3.9.1. Each run creates and removes its own primary/standby container. Executed with PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and Docker.

Save the complete reference as `lag_check.py` and run `.venv/bin/python lag_check.py`. `old` holds the deliberately stale snapshot. `control` observes current replay progress and changes pause state. `fallback` remembers the primary result so it can be checked independently of standby progress.

```python file=lag_check.py
import time
from recovery_lab import RecoveryLab,scalar,eventually


def replay_at_least(db,token,seconds):
    deadline=time.monotonic()+seconds
    while True:
        if scalar(db,'SELECT COALESCE(pg_last_wal_replay_lsn()>=%s::pg_lsn,false)',(token,)):
            return True
        if time.monotonic()>=deadline:
            return False
        time.sleep(0.01)


with RecoveryLab() as lab:
    p,old=lab.primary,lab.standby
    control=lab.connect(5433)
    p.execute('CREATE TABLE documents(id integer PRIMARY KEY,title text,version integer)')
    p.execute("INSERT INTO documents VALUES(1,'Guide',1)")
    lab.catch_up()
    old.execute('BEGIN ISOLATION LEVEL REPEATABLE READ')
    assert scalar(old,'SELECT version FROM documents WHERE id=1')==1
    control.execute('SELECT pg_wal_replay_pause()')
    eventually(lambda: scalar(control,'SELECT pg_get_wal_replay_pause_state()')=='paused')
    p.execute("UPDATE documents SET title='Revised',version=2 WHERE id=1")
    token=scalar(p,'SELECT pg_current_wal_flush_lsn()::text')
    eventually(lambda: scalar(control,'SELECT pg_last_wal_receive_lsn()>=%s::pg_lsn',(token,)))
    assert not replay_at_least(control,token,0.05)
    fallback=scalar(p,'SELECT version FROM documents WHERE id=1')
    assert fallback==2
    received=scalar(control,'SELECT pg_last_wal_receive_lsn()::text')
    replayed=scalar(control,'SELECT pg_last_wal_replay_lsn()::text')
    control.execute('SELECT pg_wal_replay_resume()')
    assert replay_at_least(control,token,5)
    # Progress functions observe replay, but the old row snapshot remains old.
    assert replay_at_least(old,token,0.05)
    assert scalar(old,'SELECT version FROM documents WHERE id=1')==1
    old.execute('ROLLBACK')
    assert scalar(old,'SELECT version FROM documents WHERE id=1')==2
    print('required',token,'received',received,'replayed while paused',replayed)
    print('gate timed out -> primary returned2; caught-up standby old snapshot still1; new snapshot returned2')
```

The executed run confirmed receipt reached the required position while replay remained behind, the gate exhausted its polling budget, and primary fallback returned version 2. After replay resumed, the old snapshot still returned version 1 even though its progress check passed; a new snapshot returned version 2.

No production token signing/validation, router/pool integration, end-to-end hard deadline, network partition, cross-timeline token, or lag-under-load benchmark was implemented. The helper uses local sockets and one host, so it does not measure geographic replication latency.

## 3.9.2.7 Try finding the broken proof

A service checks replica A's replay position, releases the connection, and asks a load balancer to send the document query to any replica. What assumption has disappeared?

The successful check established progress only for replica A. Replica B may still be behind. Retain the checked target for the read, or validate the actual target and take a new snapshot there before claiming the result includes the write.

For a practical variation, keep the old Repeatable Read transaction open and replace the control connection's gate with a gate on that old connection. Predict that the progress function may pass while the document remains version 1. Explain why the correct repair changes the snapshot boundary rather than increasing the polling interval.

Freshness is a relationship between a known write, an eligible replica history, and the snapshot that supplies the response. A lag number becomes useful when it supports that relationship instead of standing in for it.

## Sources

- [PostgreSQL 18: Hot Standby](https://www.postgresql.org/docs/18/hot-standby.html) — replay visibility, snapshot behavior, query conflicts, and feedback trade-offs.
- [PostgreSQL 18: System Administration Functions](https://www.postgresql.org/docs/18/functions-admin.html) — receive/replay LSNs and pause/resume functions.
- [PostgreSQL 18: Monitoring Database Activity](https://www.postgresql.org/docs/18/monitoring-stats.html) — replication position and lag-field interpretation.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — statement versus retained transaction snapshots.

Verified on: 2026-12-12

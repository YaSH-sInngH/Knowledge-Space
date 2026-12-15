<a id="topic-5-3-6"></a>
# 5.3.6 Replication

An Acme editor publishes revision 2 and immediately refreshes the page. The write succeeds, yet the page shows revision 1. Guide has added a second database to handle reads, and the refresh reached that second copy before the update did. The system has more copies without yet having a clear promise about which copy a reader may trust.

## 5.3.6.1 Copy the history, then ask when it becomes visible

**Replication** maintains copies of data on multiple nodes. In a leader-based design, one node accepts the relevant writes and sends their ordered changes to replicas. A replica can improve read capacity or provide a candidate for recovery, but those benefits require different properties. A read copy can be stale; a safe replacement must also participate in a controlled transfer of authority.

PostgreSQL physical replication streams **write-ahead log**, or WAL: records used to reproduce database changes. Receiving a record, durably storing it, and replaying it into a query-visible state are distinct steps. This distinction explains why “the other server has the update” is too vague to define a commit promise.

```text
primary: commit revision 2 -> send log
replica:                     receive -> flush -> replay
reader: before replay sees revision 1
```

With **asynchronous replication**, the primary can acknowledge a commit before a replica has received it. This avoids waiting for that replica on every write, but creates both stale-read and failover data-loss possibilities. With **synchronous replication**, selected acknowledgements become part of commit completion. What is acknowledged matters: durability on a standby and visibility to standby queries are different guarantees.

PostgreSQL 18 exposes these distinctions through `synchronous_commit` and synchronous standby configuration. For example, `remote_apply` waits for application on the selected synchronous standby, whereas other modes have different waiting boundaries. This does not make every arbitrary replica current or choose a new primary safely on its own.

## 5.3.6.2 Reconstruct the stale refresh

Use a small ordered-history model. The initial dictionaries both contain `('Acme', 7): 1`. A commit changes the primary to revision 2 and appends one log record. The returned position is 1, while the replica's applied position remains 0.

```python
receipt = commit(('Acme', 7), 2)
assert applied < receipt
```

`receipt` remembers how far this write reached in our history. A read routed to the replica before it applies that position sees revision 1. Advancing the replica changes both its data and its progress marker:

```python
for key, value in log[applied:position]:
    replica[key] = value
applied = position
```

The slice selects only the records not yet applied. Updating `applied` afterward prevents the marker from claiming progress before the corresponding mutations. A real database's progress identifiers and transaction snapshots are more involved; this integer is a teaching model, not a PostgreSQL log sequence number implementation.

Save the complete Python 3.13 reference as `replica_trace.py` and run it directly.

Runnable file: [replica_trace.py](code/5.3.6/replica_trace.py). Run from `docs/sde` with `python code/5.3.6/replica_trace.py`. The complete file is reproduced below.

```python file=replica_trace.py
log = []
primary = {('Acme', 7): 1}
replica = primary.copy()
applied = 0

def commit(key, value):
    primary[key] = value
    log.append((key, value))
    return len(log)

def replay_through(position):
    global applied
    if not applied <= position <= len(log):
        raise ValueError('position outside retained history')
    for key, value in log[applied:position]:
        replica[key] = value
    applied = position

receipt = commit(('Acme', 7), 2)
assert primary['Acme', 7] == 2 and replica['Acme', 7] == 1
assert applied < receipt
replay_through(receipt)
assert applied >= receipt and replica['Acme', 7] == 2
commit(('Acme', 7), None)  # deletion not yet replayed
assert replica['Acme', 7] == 2  # unsafe source of current eligibility
print('lagging read, replay barrier, and stale deletion trace passed')
```


These assertions were executed with Python 3.13.11. They reproduce lag, catch-up, and an unreplayed deletion. They do not run database replication, simulate disk durability, or establish a failover recovery time.

For the editor's read-your-writes requirement, one option is to route the refresh to the primary. Another is a tested progress barrier: wait until a selected replica has replayed the required write, then read under appropriate snapshot rules. Such waiting needs a timeout and fallback. Pinning a session to a primary is simpler but reduces the read offload; a replica barrier needs trustworthy progress tracking and failover-aware identity. A fixed sleep only guesses that replication has caught up.

## 5.3.6.3 A deletion exposes the security consequence

After revision 2 is replayed, the model commits a deletion represented by `None`. The replica still reports revision 2 until it replays that record. Serving a slightly old public counter may be acceptable. Selecting that stale revision as authorized model context after deletion may violate Guide's source policy.

Choose consistency per operation, not per database marketing label. A replica might serve a historical immutable body after an authoritative permission and eligibility check, but it should not decide current membership merely because its reads are cheap. Reusing the same replica for both operations silently gives them the same stale-state risk.

## 5.3.6.4 More copies do not choose a rightful writer

If the primary stops responding, promoting a replica creates a new writer. But a network failure can hide an old primary that is still running. **Fencing** prevents an obsolete writer from continuing to make accepted changes. Promotion needs a coordination and fencing mechanism, not simply a health-check failure followed by a role change.

The **recovery point objective** is the maximum acceptable loss of recently committed data; the **recovery time objective** is the acceptable duration of service disruption. Choosing asynchronous replication changes the possible recovery point. Detecting failure, selecting a candidate, fencing, promotion, connection routing, and application recovery all contribute to recovery time. A successful local replay fixture establishes neither objective.

Replication is also not a backup. A mistaken deletion can be faithfully copied everywhere. Recovering earlier state needs retained history or backups and tested restoration, with permissions and retention suitable for that purpose.

## 5.3.6.5 Try choosing the acknowledgement

A requirement says, “After success, an immediate read from standby S must include this write.” Is waiting for S to receive bytes sufficient?

No. The bytes may not yet be replayed into query-visible state. The selected acknowledgement and subsequent read snapshot must support the visibility requirement. Waiting for a different standby is insufficient too. For another exercise, explain why adding a third asynchronous copy does not guarantee zero lost acknowledged commits after every primary failure. All three can still lag behind an acknowledged primary write; copy count alone says nothing about the acknowledgement boundary.

Replication copies changes, but a service promise must say when those changes count and who may speak for them. The useful question is not how many copies exist; it is which completed event makes a particular read or recovery safe.

## Sources

- [PostgreSQL 18 standby servers](https://www.postgresql.org/docs/18/warm-standby.html) — Physical streaming, asynchronous loss windows, and synchronous replication.
- [PostgreSQL 18 WAL settings](https://www.postgresql.org/docs/18/runtime-config-wal.html#GUC-SYNCHRONOUS-COMMIT) — Local and remote commit acknowledgement boundaries, including remote_apply.

Verified on: 2026-12-15

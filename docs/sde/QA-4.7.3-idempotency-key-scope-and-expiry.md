<a id="topic-4-7-3"></a>
# 4.7.3 Idempotency-key scope and expiry

Acme submits a processing job, loses the success response, and retries the next morning. The server's cleanup task deleted yesterday's request keys overnight. The retry now creates another job. Every lookup and insert may be correct according to the remaining rows; the system forgot the fact needed to recognize an old purchase.

This hypothetical incident extends [4.1.2 HTTP idempotency](QA-4.1.2-http-idempotency.md#topic-4-1-2) into [4.7.3](README.md#topic-4-7-3). That earlier lesson constructs atomic acceptance and replay. Here we focus on the identity's namespace, who may replay it, and what expiration permits. The policy must survive a cleanup job as well as a lost network response.

## 4.7.3.1 Decide whose operation the key names

A string such as `k7` has no meaning on its own. Acme and Beta may each generate it without coordinating. Creating a processing job and exporting a document are also different operations. Our ledger therefore keys requests by `(tenant, operation, key)`.

The tenant comes from authenticated and authorized server context. The operation is selected by trusted routing, not an arbitrary caller field that bypasses another endpoint's checks. A caller allowed to view one tenant's current jobs is not necessarily entitled to replay every actor's sensitive response. If principals have different permissions within a tenant, include the relevant principal or enforce an appropriate replay authorization policy; tenant-only scope is not a universal answer.

```text
acme / create_job      / k7 -> job 1
beta / create_job      / k7 -> job 2
acme / export_document / k7 -> job 3
```

Each line is independent. Repeating the first line with the same validated meaning returns its accepted job, while changing the document under that same identity is a conflict. A new legitimate purchase uses a new key even if its inputs are identical. A payload hash alone cannot distinguish “retry my purchase” from “buy the same thing again.”

## 4.7.3.2 Separate response retention from permission to execute again

There are two different expiration decisions. How long can the server replay the original response? How long must it prevent the same identity from starting another operation? Deleting the entire row makes both decisions at once. That can be acceptable under an explicit reuse contract, but it cannot preserve indefinite duplicate prevention.

Our demonstration chooses a conservative policy: replay an accepted response for ten logical seconds, then refuse that identity with HTTP 410 Gone, meaning that its replay capability is no longer available. A small retained marker, often called a tombstone, continues reserving the identity. The example keeps the meaning, expiry, and an irreversible expired state while clearing the response body. Once a matching request or compactor observes expiry and commits that state, a later clock rollback cannot restore replay capability. This is our application policy, not an HTTP requirement for idempotency keys and not a Stripe default.

| Trusted server time | Retained `k7` record | Result for the same meaning |
|---|---|---|
| 100 | Created with expiry 110 and job receipt | Accept one job with 202 |
| 109 | Receipt still retained | Replay that 202 receipt |
| 110 | Identity retained, replay interval ended | 410; no new job |
| 111 after compaction | Expired tombstone, response cleared | 410; no new job |
| 109 after a clock rollback | Same expired tombstone | Still 410; no resurrection |

HTTP 202 means accepted, with execution potentially still pending. Its stored body is a historical acceptance receipt, not a claim that the job is still queued or even still retained. A separately authorized job lookup supplies current lifecycle information. Explain this difference if the resource is later deleted.

## 4.7.3.3 Check a retained identity before making a new obligation

Inside the transaction, load the row using all three identity components. The following partial branch from `accept` handles what it remembers:

```python
old, expires, response, state = prior
if old != meaning:
    return 409, 'key_conflict', False
if state == 'expired' or now >= expires:
    db.execute("UPDATE requests SET state='expired',response=NULL "
               "WHERE tenant=? AND operation=? AND key=?", (tenant, operation, key))
    return 410, 'key_expired', False
return 202, response, False
```

For the time-109 row before expiry is observed, `old` equals the normalized Guide request, `expires` is 110, and the stored response names job 1. The conflict condition is false, the expiry condition is false, and the function returns the original receipt. At 110, `>=` deliberately closes the interval; changing it to `>` would permit a replay exactly at the documented expiry boundary. Before returning 410, the branch sets state to expired and clears the response in the same transaction. The transaction context commits even though the return is inside it; if commit fails, the function does not successfully return that result. A later invocation at time 109 sees expired and still returns 410.

The final boolean is an internal “created new work” observation, not part of the public replay response. Returning it as if it were a different business result would confuse clients. We compare meanings even after expiry, so a changed document gets 409 while an identical expired request gets 410. This is a declared policy choice; another service could conceal the distinction.

Only an absent identity reaches insertion. Create the job and ledger entry in one transaction, assigning `expires = now + 10`. A failed commit must create neither. SQLite's `BEGIN IMMEDIATE` serializes this local read/accept sequence, and the composite primary key supplies the stored identity constraint. Production contention, lock errors, and retry budgets still need handling appropriate to the chosen database.

## 4.7.3.4 Bound forgetting without hiding its costs

The clock in this experiment is an injected trusted callable so boundary tests need no sleep. Production code must obtain time from a chosen server/database authority; do not let a client submit the value that decides whether its key is old. Read the time at the acceptance decision rather than before an unbounded queue wait. Before expiry has been observed and retained, a wall-clock rollback can extend an interval, while a jump forward can expire it early. Once expired state commits, that identity stays expired regardless of later clock readings. Document clock assumptions; an in-process monotonic value alone is not a durable multi-host expiry timestamp.

The compactor clears only responses whose expiry has passed:

```python
db.execute("UPDATE requests SET state='expired',response=NULL WHERE expires<=?", (clock(),))
```

This partial statement marks expired and clears the response atomically without deleting the unique identity. The table CHECK permits only active rows with a retained response or expired rows without one. Thus the replay branch cannot return 202 with a NULL receipt from a valid row. The CHECK protects row shape; the application protocol makes expiry irreversible by never updating expired back to active. All writers must respect that protocol. A concurrent acceptance sees a retained response or an expired marker, and neither path creates new work.

Retaining tombstones forever has storage and privacy costs. This script chooses it for a small demonstration, not as a complete retention recommendation. If markers must eventually disappear, use a declared acceptance horizon that old requests cannot cross, an authoritative business identity retained elsewhere, or explicitly permit reuse after forgetting. A client timestamp alone is not an enforceable age boundary unless its authority is established. Random keys reduce accidental collision; they do not tell a server whether a delayed retry is a new operation.

AWS's first-party account of idempotent APIs discusses caller-scoped request identifiers, atomic recording, equivalent responses, and delayed requests after resource deletion. Those are useful design concerns; the exact retention interval and tombstone contract here belong to our hypothetical service. No AWS or payment API is invoked by this lesson.

## 4.7.3.5 Run scope and expiration without sleeping

Save `key_lifetime.py` and run `python key_lifetime.py`. Executed with CPython 3.13.11 and SQLite 3.45.1, using only the standard library and a temporary local database. This fixture omits charging and actual export execution so the retained-identity mechanism stays visible. Its simple normalized document input will be examined more carefully in 4.7.4.

```python file=key_lifetime.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
            CREATE TABLE jobs(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,
                operation TEXT NOT NULL,document TEXT NOT NULL);
            CREATE TABLE requests(tenant TEXT NOT NULL,operation TEXT NOT NULL,
                key TEXT NOT NULL,meaning TEXT NOT NULL,expires INTEGER NOT NULL,
                response TEXT,state TEXT NOT NULL DEFAULT 'active',
                CHECK((state='active' AND response IS NOT NULL) OR
                      (state='expired' AND response IS NULL)),
                PRIMARY KEY(tenant,operation,key));
        ''')


def accept(path, tenant, operation, key, document, clock, fail=False):
    # tenant, operation, document permission, and clock are trusted adapter inputs.
    if operation not in {'create_job', 'export_document'}:
        raise ValueError('unknown operation')
    if type(key) is not str or not 1 <= len(key) <= 64:
        raise ValueError('invalid key')
    if type(document) is not str or not document:
        raise ValueError('invalid document')
    meaning = json.dumps({'document': document}, sort_keys=True, separators=(',', ':'))
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            now = clock()
            prior = db.execute('SELECT meaning,expires,response,state FROM requests '
                               'WHERE tenant=? AND operation=? AND key=?',
                               (tenant, operation, key)).fetchone()
            if prior is not None:
                old, expires, response, state = prior
                if old != meaning:
                    return 409, 'key_conflict', False
                if state == 'expired' or now >= expires:
                    db.execute("UPDATE requests SET state='expired',response=NULL "
                               "WHERE tenant=? AND operation=? AND key=?", (tenant, operation, key))
                    return 410, 'key_expired', False
                return 202, response, False
            job = db.execute('INSERT INTO jobs(tenant,operation,document) VALUES (?,?,?)',
                             (tenant, operation, document)).lastrowid
            response = json.dumps({'job': job}, separators=(',', ':'))
            db.execute('INSERT INTO requests(tenant,operation,key,meaning,expires,response) VALUES (?,?,?,?,?,?)',
                       (tenant, operation, key, meaning, now + 10, response))
            if fail:
                raise RuntimeError('injected before commit')
        return 202, response, True


def compact(path, clock):
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute("UPDATE requests SET state='expired',response=NULL WHERE expires<=?", (clock(),))


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'keys.db'
        setup(path)
        def send(tenant='acme', operation='create_job', key='k7', document='guide', now=100, **kw):
            return accept(path, tenant, operation, key, document, lambda: now, **kw)
        try:
            send(key='rollback', fail=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError('failure missing')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (0,)
            assert db.execute('SELECT count(*) FROM requests').fetchone() == (0,)
        with ThreadPoolExecutor(max_workers=2) as pool:
            pair = list(pool.map(lambda _: send(), range(2)))
        assert all(item[0] == 202 for item in pair)
        assert pair[0][1] == pair[1][1]
        assert sum(item[2] for item in pair) == 1
        assert send(now=109)[:2] == pair[0][:2]
        assert send(document='other')[0] == 409
        assert send(tenant='beta')[2]
        assert send(operation='export_document')[2]
        assert send(now=110)[:2] == (410, 'key_expired')
        assert send(now=109)[:2] == (410, 'key_expired')  # request-observed expiry persists
        compact(path, lambda: 110)
        assert send(now=111)[:2] == (410, 'key_expired')
        assert send(tenant='beta', now=109)[:2] == (410, 'key_expired')  # compactor-observed expiry
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert all(item[:2] == (410, 'key_expired') for item in
                       pool.map(lambda _: send(now=109), range(2)))
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (3,)
            assert db.execute('SELECT count(*) FROM requests WHERE response IS NULL').fetchone() == (3,)
            assert db.execute("SELECT count(*) FROM requests WHERE state='expired'").fetchone() == (3,)
            try:
                with db:
                    db.execute("UPDATE requests SET state='active' WHERE key='k7'")
            except sqlite3.IntegrityError:
                pass
            else:
                raise AssertionError('active row without a receipt accepted')
        assert send(key='new-purchase', now=111)[2]
    print('PASS: scoped keys, concurrent replay, rollback, expiry tombstones')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: scoped keys, concurrent replay, rollback, expiry tombstones`. Two competing requests produce one job and the same receipt. The same key in another tenant or operation produces separate work. Changed input conflicts, time 109 replays, and times 110/111 refuse without creating another job. After both request-observed expiry and compactor-observed expiry, rolling the clock back to 109 still returns 410, including concurrent retries. The schema rejects an active row with no receipt. A new key at 111 intentionally creates another purchase. Failure before commit leaves both tables empty.

This tests deterministic server-time decisions and local transactions, not actual delayed packets, a distributed clock service, key entropy, cleanup at production scale, or external-provider idempotency. Authentication and document permissions are prerequisites to this core, not features supplied by its tenant argument.

## 4.7.3.6 Try deleting the last memory

**Exercise:** Replace compaction with deletion of expired rows. A `k7` retry arrives at time 111. Which branch executes, and what promise changed?

**Solution:** The lookup finds no row, so it creates a new job. The contract has changed from “this identity never starts another operation” to “recognition lasts only while a row survives.” Cleanup timing now affects duplicate behavior unless the advertised reuse boundary and acceptance logic agree.

**Implementation variation:** Keep identities for thirty days but allow clients to retry for forty-five days.

**Worked solution:** There is a fifteen-day interval in which the service cannot recognize an allowed retry using this ledger alone. Either retain sufficient identity evidence for the full permitted horizon, shorten the enforceable acceptance interval, or use another retained business-operation identity. Include recovery queues, manual resends, and restored clients in the analysis. Extending a response cache to thirty days is insufficient if the identity itself is deleted earlier. Test the exact cutoff on both sides and after compaction, as the ten-second fixture does.

An idempotency key is a promise made within a namespace and a memory horizon. Expiry is part of that promise: forgetting a response and permitting another purchase must be separate, deliberate decisions.

## Sources

- [AWS Builders' Library: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — caller request identities, atomic recording, equivalent responses, and late-arriving requests; first-party design discussion, not the source of this fixture's ten-second policy.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — single-writer coordination and atomic acceptance in the executed experiment.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — composite-key persistence, parameter binding, and transactional connection contexts.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html) — meanings of 202, 409, and 410; application-specific idempotency policy is explicitly separate.

Verified on: 2026-12-13

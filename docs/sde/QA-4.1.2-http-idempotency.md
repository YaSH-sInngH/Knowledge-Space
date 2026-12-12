<a id="topic-4-1-2"></a>
# 4.1.2 HTTP idempotency

The service accepts a seven-credit processing job, commits the deduction, and sends a response. The connection breaks before the client receives it. The client knows only that it timed out. Sending the same submission again might create another job; abandoning it might leave the user believing nothing happened even though work was accepted.

This hypothetical failure develops [4.1.2](README.md#topic-4-1-2). Start with [4.1.1 methods and status codes](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1), and recall the authoritative request-identity rule from [3.4.6](QA-3.4.6-unique-constraints-for-race-prevention.md#topic-3-4-6). We will connect that database mechanism to an HTTP retry contract rather than assume a method name provides duplicate prevention.

## 4.1.2.1 Locate the uncertainty before choosing a retry

A timeout measures the client's waiting boundary. It does not tell the client whether the server received the request, started work, committed, or merely failed to deliver a response. A gateway's 504 response, meaning that it did not obtain a timely upstream response, can leave the same uncertainty.

```text
client           application             database
POST job ------> deduct + create -------> COMMIT
                 response ----X
client deadline expires
retry POST ----> same purchase or a new purchase?
```

The operation needs an identity that survives a connection. A TCP connection identifies a transport conversation, not a business purchase. A tracing identifier may name one attempt; it is not necessarily stable across attempts. A request key instead names the user's logical submission and must be reused for retries of that submission. A genuinely new purchase gets a new key even when its document and cost happen to match.

HTTP defines an idempotent method by its intended server effect: repeating an identical request has the same intended effect as one request. GET and other safe methods are idempotent, as are PUT and DELETE. Equal effect does not require identical response bytes: our repeated DELETE returned 204 and then 404, with the target absent both times. Nor does it forbid separate access-log entries.

POST has no general idempotence guarantee. An application can define an idempotent submission contract for a POST endpoint by retaining request identities and their outcomes. Conversely, calling an endpoint PUT does not rescue an implementation that increments a balance on every repetition. The implementation must honor the method's promised semantics.

## 4.1.2.2 Remember the operation, its meaning, and its outcome

Our submission identity is `(tenant, operation, key)`. Tenant scopes the request to an authorized customer, operation distinguishes job creation from other actions, and key names one logical submission. The authenticated tenant must come from trusted server context, not an unauthenticated body field. The fixture assumes both identity and access to the document have already been checked.

Our hypothetical HTTP adapter reads an `Idempotency-Key` request field into the function's `key` argument. This is the endpoint's explicit application contract, not a claim that every POST server implements this field. The client generates a sufficiently unpredictable key for a new submission and retains it across retries. The adapter also derives or validates the charge against an authorized pricing/quote rule; it must not let a caller buy arbitrary work at a self-chosen price. The Python experiment accepts `cost` as that already approved decision input.

For key `retry-1`, retain the normalized document and cost, the accepted job ID, response status 202, Location, and body. Normalization means turning the validated operation inputs into one deterministic representation. Sorting two fixed JSON fields makes object-key ordering irrelevant here. A richer API must deliberately handle defaults, versions, numeric representations, and every input that changes the operation's meaning. Hashing an incomplete input does not make it complete.

The stored request distinguishes two important repetitions. Same key and same meaning replays the accepted result. Same key with a different cost returns our chosen 409 Conflict rather than silently buying different work or pretending the old result answers the new request. This status policy is an application choice; HTTP does not prescribe a universal idempotency-key error schema.

Do the lookup before testing today's available balance. After the first seven-credit purchase, the balance is 13. A replay refers to the already accepted purchase and must return it without another deduction. Reapplying affordability first could reject a valid replay when later purchases have spent the remaining credits.

## 4.1.2.3 Put recognition and acceptance in one transaction

A precheck followed by an unprotected insert leaves two callers free to see absence. The retained identity therefore has a database primary key with explicit non-NULL identity columns. For the small local experiment we use SQLite, which permits only one write transaction at a time. `BEGIN IMMEDIATE` obtains the write-transaction position before reading the request ledger; another writer must wait or fail with a busy condition.

This is deliberately coarse coordination. PostgreSQL's uniqueness and transaction behavior from 3.4.6 is the more relevant starting point for a larger backend. Do not translate SQLite's single-writer mechanism into a claim that PostgreSQL serializes all writers globally.

The complete acceptance transaction performs three related changes: deduct credits if sufficient, create a queued job, and store the replay result. If it fails before commit, none should remain. If it commits and response delivery fails, all must remain so the retry can recognize the accepted operation.

The lookup branch is this partial fragment from `submit`:

```python
prior = db.execute(
    'SELECT request,status,location,body FROM requests '
    'WHERE tenant=? AND operation=? AND key=?',
    (tenant, 'create_job', key),
).fetchone()
```

Question marks are SQLite value placeholders. `prior` is None for a new identity; otherwise it remembers the normalized request and the original accepted response. The read occurs inside the write transaction. Once a retained record is found, the function releases that transaction with ROLLBACK because it has changed nothing, compares meanings, and returns either the replay or conflict.

For a new identity, guarded subtraction returns the number of changed rows. One row means this tenant could pay; zero means no qualifying account was changed. Only the successful path inserts the job and result. `lastrowid` retrieves the ID generated by SQLite's integer primary key. The saved response refers to that durable ID, not a fresh ID allocated on each retry.

The response tuple has a fourth value, `created`, for the test to observe whether this invocation accepted new work. A real HTTP adapter would not confuse that internal flag with the stored public response: both first acceptance and replay return the saved 202, Location, and body. A queued response is a historical submission receipt; GET on the job supplies its current state.

## 4.1.2.4 Execute the uncertain-response experiment

Save `idempotency.py` and run `python idempotency.py`. It is self-contained standard-library Python, executed with CPython 3.13.11 and SQLite 3.45.1. It creates a temporary local database that vanishes afterward. The closing context explicitly closes setup and inspection connections; a SQLite connection's ordinary context manager alone controls transactions rather than closing the connection. Every submission call opens and closes its own connection, so replay cannot depend on a Python dictionary surviving between calls.

`isolation_level=None` selects SQLite's explicit transaction control through our SQL BEGIN, COMMIT, and ROLLBACK statements. The five-second connection timeout is a waiting allowance for lock contention, not an end-to-end API deadline or guarantee that all competing writers succeed. Database errors propagate after rollback; this fixture does not implement a network retry budget.

```python file=idempotency.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile


def initialize(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
          CREATE TABLE accounts(tenant TEXT PRIMARY KEY,balance INTEGER NOT NULL CHECK(balance>=0));
          INSERT INTO accounts VALUES('acme',20),('beta',20);
          CREATE TABLE jobs(id INTEGER PRIMARY KEY,tenant TEXT NOT NULL,document TEXT NOT NULL,cost INTEGER NOT NULL);
          CREATE TABLE requests(tenant TEXT NOT NULL,operation TEXT NOT NULL,key TEXT NOT NULL,request TEXT NOT NULL,
            status INTEGER NOT NULL,location TEXT NOT NULL,body TEXT NOT NULL,
            PRIMARY KEY(tenant,operation,key));
        ''')


def submit(path,tenant,key,document,cost,fail_before_commit=False):
    # tenant is already authenticated and authorized by an adapter, not body input.
    if not isinstance(key,str) or not 1<=len(key)<=64:
        raise ValueError('key must contain 1 through 64 characters')
    if not isinstance(document,str) or not document or type(cost) is not int or cost<=0:
        raise ValueError('invalid document or cost')
    payload = json.dumps({'document':document,'cost':cost},sort_keys=True,separators=(',',':'))
    db = sqlite3.connect(path,timeout=5,isolation_level=None)
    try:
        db.execute('BEGIN IMMEDIATE')
        prior = db.execute('SELECT request,status,location,body FROM requests WHERE tenant=? AND operation=? AND key=?', (tenant,'create_job',key)).fetchone()
        if prior:
            db.execute('ROLLBACK')
            if prior[0] != payload:
                return 409,'',{'error':'key_reused'},False
            return prior[1],prior[2],json.loads(prior[3]),False
        changed = db.execute('UPDATE accounts SET balance=balance-? WHERE tenant=? AND balance>=?', (cost,tenant,cost)).rowcount
        if changed != 1:
            db.execute('ROLLBACK')
            return 422,'',{'error':'insufficient_credits'},False
        job = db.execute('INSERT INTO jobs(tenant,document,cost) VALUES(?,?,?)', (tenant,document,cost)).lastrowid
        location = '/jobs/'+str(job)
        body = {'job':job,'state':'queued'}
        encoded = json.dumps(body,sort_keys=True)
        db.execute('INSERT INTO requests VALUES(?,?,?,?,?,?,?)', (tenant,'create_job',key,payload,202,location,encoded))
        if fail_before_commit:
            raise RuntimeError('injected before commit')
        db.execute('COMMIT')
        return 202,location,body,True
    except BaseException:
        if db.in_transaction:
            db.execute('ROLLBACK')
        raise
    finally:
        db.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)/'jobs.db'
        initialize(path)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _:submit(path,'acme','retry-1','guide',7),range(2)))
        assert results[0][:3] == results[1][:3]
        assert sorted(r[3] for r in results) == [False,True]
        # Ignore the original result, then reconnect as if its response was lost.
        replay = submit(path,'acme','retry-1','guide',7)
        assert replay[:3] == results[0][:3] and replay[3] is False
        assert submit(path,'acme','retry-1','guide',8)[0] == 409
        assert submit(path,'beta','retry-1','guide',7)[3] is True
        assert submit(path,'acme','too-expensive','guide',17)[0] == 422
        try:
            submit(path,'acme','rollback','guide',7,fail_before_commit=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError('fault was not injected')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT balance FROM accounts WHERE tenant=\'acme\'').fetchone() == (13,)
            assert db.execute('SELECT count(*) FROM jobs').fetchone() == (2,)
            assert db.execute('SELECT count(*) FROM requests').fetchone() == (2,)
        assert submit(path,'acme','rollback','guide',7)[3] is True
        print('one race winner; durable replay; mismatch 409; tenant scope; insufficient funds; atomic rollback verified')
        print('SQLite',sqlite3.sqlite_version)
```

The executed two-thread test produced one newly created submission and one replay, with equal public results. It tests competing callers without asserting an observed lock-wait duration or a particular thread's victory. Reopening the connection replayed the same receipt. Changed payload produced 409, another tenant could independently use the same key, and an unaffordable new purchase produced 422 without retention.

The injected pre-commit exception rolled back the deduction, job, and retained request. Counts remained two accepted jobs and two receipts, and Acme still had 13 credits. Reusing the rolled-back identity then accepted a new operation. The lost-response case is simulated by discarding the returned value and retrying; no real network disconnect or process crash was injected.

## 4.1.2.5 Bound the promise and the retry budget

This contract retains only accepted submissions. Input validation and insufficient-credit rejection are not remembered, so a later attempt with the same key can be reconsidered after the underlying condition changes. Other contracts may deliberately retain failures too. Document that choice so a client knows whether retry means “replay the old answer” or “try again.”

Stripe provides a useful first-party contrast. Its API v1 documentation describes saved status/body replay, including 500 responses, parameter comparison, and possible removal after keys are at least 24 hours old. Its API v2 contract differs. Those are provider-specific policies, not requirements implied by an Idempotency-Key field or guarantees our example inherits.

Retaining an identity forever consumes storage; expiring it weakens the promise. Once the server forgets a key, a delayed retry can become a new submission. Define retention, client retry limits, and any long-lived uniqueness rule together. Treat keys as potentially sensitive metadata, bound their size, and avoid embedding customer secrets in them.

A bounded retry policy also needs an overall deadline, limited attempts, and delays that avoid many clients retrying together. Exponential backoff increases delay between attempts; jitter varies it across callers. These reduce synchronized pressure, but neither solves the identity problem. Retry-After supplies server guidance when present, not authorization to duplicate an unsafe operation.

Finally, our transaction atomically accepts database work. It does not atomically call an external model or payment provider. A worker can fail after an external action and before recording success. It needs the downstream system's own idempotency protocol or another explicit reconciliation design. Calling this example “exactly once” without naming that boundary would overstate it.

## 4.1.2.6 Try a retry that outlives its memory

Suppose receipts expire after one day, a job runs for two days, and a client retries its original submission on day three. Can the server promise no duplicate job? **Explanation:** not from this receipt ledger alone. It may see absence and accept another operation. Extend retention, keep a durable business identity beyond the cached response, or explicitly bound the client contract so the client switches to lookup/reconciliation instead of blind resubmission.

For a second variation, replay the same key after setting the current balance to zero. Predict the result before changing the fixture. **Solution:** the lookup should still replay the accepted receipt because it precedes affordability. Assert unchanged job and receipt counts and unchanged zero balance. Then use a new key and expect rejection. This separates recognizing old success from admitting new work.

Retries become safe when uncertainty is attached to a retained operation identity. A transport failure can hide a committed result; it must not invent a second purchase.

## Sources

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html) — June 2022; idempotent method effects, differing responses, and retry considerations.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — single-writer transactions, BEGIN IMMEDIATE, and busy outcomes; exercised with SQLite 3.45.1.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — connection timeouts, explicit transaction control, parameter binding, and generated row identities.
- [Stripe: Idempotent requests](https://docs.stripe.com/api/idempotent_requests) — first-party example of API v1 replay, parameter matching, retention, and the distinction from API v2; provider policy checked on the verification date.

Verified on: 2026-12-12

<a id="topic-3-4-6"></a>

# 3.4.6 Unique constraints for race prevention

A client retries a document-processing request after losing its response. The service checks whether its request key already exists, finds nothing, and creates a registration. Another instance makes the same check before that insertion commits and also finds nothing.

Both checks can be truthful. What is missing is an authoritative rule at the point where the identity is created. We will let a tenant-scoped unique constraint arbitrate the race, then decide whether a losing insert means an error, a replay, or a mismatched request.

**Scope:** [3.4.6](README.md#topic-3-4-6): check/insert races, uniqueness waits, commit versus rollback outcomes, targeted ON CONFLICT, request identity, and replay boundaries. Prerequisites are [3.2.1 Constraints](QA-3.2.1-keys-and-constraints.md#topic-3-2-1), [3.4.2 Isolation](QA-3.4.2-isolation-levels.md#topic-3-4-2), and [3.4.3 Locks](QA-3.4.3-row-locks-and-select-for-update.md#topic-3-4-3). Use lab.py and the disposable setup from 3.4.1. Experiments ran on PostgreSQL 18.1, Psycopg 3.3.10, and CPython 3.13.11. This is a registration ledger, not an implemented billing, publishing, or model-execution service.

## 3.4.6.1 Make two absent reads coexist

A request identity is `(tenant,request_key)`. Tenant acme's key retry is independent of another tenant's identical local string. The registration also records doc_id and cost so a later replay can be checked against the original operation's meaning. A generated job_id identifies the stored registration; it is not the client's replay key.

The schema declares request_identity as UNIQUE(tenant,request_key), with both columns NOT NULL. The exact tenant/document pair also references an existing document, and cost must be positive. These are separate validity rules with separate failure meanings.

```text
A checks key: absent
B checks key: absent
A inserts key, transaction still open
B inserts same key -> waits for A's outcome
```

A precheck does not reserve an absent identity. SELECT FOR UPDATE does not solve that merely by returning no row. A process-local mutex also cannot coordinate another service instance unless all writers share an appropriate protocol. The database constraint is the authority for every insertion reaching this table.

## 3.4.6.2 Follow the conflicting transaction to its outcome

If A commits, B's ordinary INSERT fails with 23505, unique_violation. If A rolls back, B can proceed and commit its own row. The potential conflict was not enough to decide while A remained uncommitted, which is why B waited.

The checker executes both schedules. Both connections perform absent prechecks, A inserts, B attempts insertion on a worker thread, and an observer confirms B is blocked by A. Only then does A commit or roll back. Exactly one matching registration remains in either case.

The ordinary failure handler checks both the SQLSTATE and constraint_name=request_identity. A unique failure from a different rule must not be mislabeled as the intended duplicate. After an error inside an explicit transaction, rollback is required before reusing that transaction's connection. The helper handles this at the known owner boundary.

PostgreSQL uses unique indexes to enforce these constraints alongside row-version visibility. The physical index can contain entries for successive row versions; do not infer that a uniqueness guarantee means no equal-looking physical entries ever exist. The guarantee concerns the admissible logical data, including conflicting concurrent inserts.

## 3.4.6.3 Decide whether a duplicate is a replay or a conflict

For registration, an existing key with the same document and cost can be a successful replay. A key reused with another cost or document is a different request and must not silently replace the original. Key uniqueness alone does not decide that policy.

The replay insert targets only the intended identity:

```sql
INSERT INTO tx_unique.requests(tenant,request_key,doc_id,cost)
VALUES ('acme','retry',1,7)
ON CONFLICT (tenant,request_key) DO NOTHING
RETURNING job_id,doc_id,cost;
```

A new row returns its generated identity and payload. An existing conflict returns no inserted row, so the function reads the retained registration and compares its payload. Same payload returns the existing job ID with created=False; a different valid payload raises a request-key-reuse error. The created flag describes this invocation's registration result, not proof that a worker executed the job or that its external effects happened once.

The Python result row has shape `(job_id,doc_id,cost)`. register remembers whether insertion returned it using `created=row is not None`. If lookup supplies an existing row, this partial branch checks the meaning before the function returns:

```python
# Partial register branch after the existing row is found.
if row[1:]!=(doc_id,cost):
    raise ValueError('request key reused with different payload')
```

The slice row[1:] excludes the generated identifier, leaving the two operation fields for comparison. A different job ID is not itself a different payload; a changed document or cost is. The exception exits the transaction instead of pretending the mismatched request succeeded.

The conflict target is deliberately narrow. CHECK, foreign-key, and NOT NULL errors remain errors, as the tests demonstrate. DO NOTHING does not mean ignore every integrity problem. DO UPDATE would be a different policy and can modify existing rows or trigger update effects; do not choose it merely as a shortcut to fetching an ID.

Generated IDs can have gaps because attempted inserts can allocate sequence values even when insertion later conflicts or rolls back. The tests compare returned identities rather than expecting consecutive numbers. Missing numbers are not evidence that another job executed.

## 3.4.6.4 Use a fresh statement for the conflict lookup

Under Read Committed, an ON CONFLICT DO NOTHING insertion can be suppressed by a conflicting transaction whose committed row was not visible to the insert statement's original snapshot. A single-statement insert-or-select construction can therefore have subtleties: its fallback SELECT may still use that earlier snapshot.

Our function uses a second statement after the insert completes. It obtains the later Read Committed statement view and finds the now-committed registration. The controlled replay race exercises exactly that sequence: B starts its insert while A is uncommitted, waits, then returns A's retained identity after A commits.

The helper assumes an idle Read Committed connection and retained request identities. Its ledger rows are not concurrently deleted or rewritten while replays may arrive. Production privileges and retention rules must support that assumption; the fixture's administrator login does not enforce an append-only API by itself. If the row unexpectedly disappears, the function raises instead of inventing a successful replay. Stronger isolation can produce serialization failures requiring a fresh whole-transaction attempt rather than this same outcome.

The payload here consists only of document ID and cost. A real request may need an explicitly normalized representation or fingerprint of all meaningfully relevant fields. Decide how defaults, ordering, model/configuration versions, and omitted values affect request identity before comparing arbitrary serialized bodies. The checker makes no claim to implement that general canonicalization.

## 3.4.6.5 Connect registration to the action it gates

The credit debit from 3.4.1 would need to cooperate with this registration transaction if the desired contract is one successful charge per stable request. Charge only for the newly created operation under the same atomic decision; a replay should return the original outcome rather than debit again. If credit reservation fails, the transaction's effect on the request record must match the chosen API semantics.

This program deliberately does not implement that combined debit. Nor does it publish a queue message or call a model. A retained key can prevent duplicate database registration while a worker still needs retry-safe external effects. [4.8.1 Transactional outbox and inbox](README.md#topic-4-8-1) develops durable handoff; it does not follow automatically from the unique constraint.

Choose retention deliberately too. Deleting the request record can permit the same key to create another operation later. A lifetime uniqueness rule, a bounded replay window, and an active-only business-name rule are different contracts. The partial uniqueness taught in [3.2.5](QA-3.2.5-soft-deletes-and-audit-columns.md#topic-3-2-5) can release names intentionally; applying that release to idempotency identities without a policy can re-enable duplication.

## 3.4.6.6 Appendix: execute both insert races and the replay path

Save unique_check.py beside lab.py. INSERT performs an ordinary write for the raw race. ENSURE performs the targeted replay insert. register owns a transaction, checks whether RETURNING produced a row, and runs the later lookup only when needed. It returns the result after context exit, so a successful response is not constructed before that transaction's outcome.

raw_race establishes both absent reads and verifies actual blocking before deciding A's outcome. The later replay experiment starts A's uncommitted row, calls register on B, observes the wait, commits A, and checks B returns the same job ID with created=False. The final cases test a same-key different-payload conflict, independent tenant identity, and unhidden CHECK/FK/NULL errors.

The schema setup truncates only the named scratch tables. Connection closures and rollback paths bound abandoned work if a check fails. This complete reference is a correctness experiment with a small registration function, not an exhaustive production request processor.

```python file=unique_check.py
from concurrent.futures import ThreadPoolExecutor
from lab import connect,scalar,closing,wait_blocked
from psycopg.errors import UniqueViolation,CheckViolation,ForeignKeyViolation,NotNullViolation

INSERT='''INSERT INTO tx_unique.requests(tenant,request_key,doc_id,cost)
    VALUES (%s,%s,%s,%s) RETURNING job_id,doc_id,cost'''
ENSURE='''INSERT INTO tx_unique.requests(tenant,request_key,doc_id,cost)
    VALUES (%s,%s,%s,%s) ON CONFLICT (tenant,request_key) DO NOTHING
    RETURNING job_id,doc_id,cost'''


def register(connection,tenant,key,doc_id,cost):
    # Idle Read Committed connection; request identities are retained, not deleted.
    with connection.transaction():
        row=connection.execute(ENSURE,(tenant,key,doc_id,cost)).fetchone()
        created=row is not None
        if row is None:
            row=connection.execute('''SELECT job_id,doc_id,cost FROM tx_unique.requests
                WHERE tenant=%s AND request_key=%s''',(tenant,key)).fetchone()
            if row is None:
                raise RuntimeError('request identity disappeared; retry the whole operation')
            if row[1:]!=(doc_id,cost):
                raise ValueError('request key reused with different payload')
    return row[0],created


def finish_insert(connection,key):
    try:
        row=connection.execute(INSERT,('acme',key,1,7)).fetchone()
        connection.execute('COMMIT')
        return 'created',row[0]
    except UniqueViolation as error:
        assert error.sqlstate=='23505' and error.diag.constraint_name=='request_identity'
        connection.execute('ROLLBACK')
        return 'duplicate',None


def raw_race(commit_first):
    key='raw-commit' if commit_first else 'raw-rollback'
    with closing(connect()) as a,closing(connect()) as b,closing(connect()) as observer:
        a.execute('BEGIN');b.execute('BEGIN')
        predicate='SELECT count(*) FROM tx_unique.requests WHERE tenant=%s AND request_key=%s'
        assert scalar(a,predicate,('acme',key))==scalar(b,predicate,('acme',key))==0
        a.execute(INSERT,('acme',key,1,7)).fetchone()
        with ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(finish_insert,b,key)
            try:
                wait_blocked(observer,b.info.backend_pid,a.info.backend_pid)
                a.execute('COMMIT' if commit_first else 'ROLLBACK')
            finally:
                a.execute('ROLLBACK')
            result=future.result(timeout=5)
        assert result[0]==('duplicate' if commit_first else 'created')
        assert scalar(observer,predicate,('acme',key))==1
        return result[0]


if __name__=='__main__':
    with closing(connect()) as c:
        c.execute('CREATE SCHEMA IF NOT EXISTS tx_unique')
        c.execute('CREATE TABLE IF NOT EXISTS tx_unique.documents(tenant text,doc_id integer,PRIMARY KEY(tenant,doc_id))')
        c.execute('''CREATE TABLE IF NOT EXISTS tx_unique.requests (
            job_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant text NOT NULL,request_key text NOT NULL,
            doc_id integer NOT NULL,cost integer NOT NULL CHECK(cost>0),
            CONSTRAINT request_identity UNIQUE(tenant,request_key),
            FOREIGN KEY(tenant,doc_id) REFERENCES tx_unique.documents(tenant,doc_id))''')
        c.execute('TRUNCATE tx_unique.requests,tx_unique.documents')
        c.execute("INSERT INTO tx_unique.documents VALUES ('acme',1),('other',1)")
    assert raw_race(True)=='duplicate'
    assert raw_race(False)=='created'
    with closing(connect()) as a,closing(connect()) as b,closing(connect()) as observer:
        a.execute('BEGIN')
        original=a.execute(INSERT,('acme','retry',1,7)).fetchone()[0]
        with ThreadPoolExecutor(max_workers=1) as executor:
            future=executor.submit(register,b,'acme','retry',1,7)
            try:
                wait_blocked(observer,b.info.backend_pid,a.info.backend_pid)
                a.execute('COMMIT')
            finally:
                a.execute('ROLLBACK')
            assert future.result(timeout=5)==(original,False)
        assert register(b,'acme','retry',1,7)==(original,False)
        try:
            register(b,'acme','retry',1,8)
        except ValueError:
            pass
        else:
            raise AssertionError('mismatched payload accepted')
        other,created=register(b,'other','retry',1,7)
        assert created and other!=original
        for key,doc_id,cost,error_type in (
            ('bad-cost',1,0,CheckViolation),('bad-doc',999,7,ForeignKeyViolation),
            (None,1,7,NotNullViolation)):
            try:
                register(b,'acme',key,doc_id,cost)
            except error_type:
                pass
            else:
                raise AssertionError('unrelated integrity error was hidden')
    print('PASS: both prechecks empty, observed conflict wait, commit/rollback winners, replay identity, payload mismatch, tenant scope, CHECK/FK/NULL errors')
```

```bash
.venv/bin/python unique_check.py
```

All checks passed on the pinned environment from 3.4.1. Both prechecks read absent; the commit case rejected B, the rollback case admitted B, and the concurrent replay returned A's retained identity. Payload, tenant, and unrelated-integrity checks also passed. No arbitrary scheduler sleep was used as proof of the critical wait. This is controlled concurrency evidence, not throughput, outage, or exactly-once external-processing verification.

## 3.4.6.7 Try changing the identity contract

**Exercise 1.** Remove NOT NULL from request_key and accept NULL for ordinary requests. Does the default unique rule necessarily permit only one such request per tenant?

**Solution.** No. PostgreSQL's default unique NULL treatment permits multiple NULL values. Keep a real non-NULL request identity or deliberately choose another constraint design whose NULL semantics match the contract. Do not assume uniqueness supplies omitted value requirements.

**Exercise 2.** Reuse an existing request key with a new model configuration but the same document and numeric cost. Would this example notice the semantic difference?

**Solution.** No. Its payload comparison covers only doc_id and cost. Extend the defined request representation when configuration changes the operation's meaning. A stable key with an incomplete payload check can return the wrong original operation.

**Exercise 3.** Delete completed registration rows immediately to save space. What happens to a delayed retry?

**Solution.** The identity can become available again, allowing a new operation. Choose and document the replay lifetime and retention mechanism, including what clients may assume after expiry. Database registration uniqueness is only as durable in time as the identity record or equivalent retained rule.

## 3.4.6.8 Closing thought

An absent read describes one view; a unique constraint decides whether an identity may be created. Build replay semantics around that authoritative decision, and keep registration separate from promises about the external work that follows.

## Sources

- PostgreSQL 18, [Unique Indexes](https://www.postgresql.org/docs/18/indexes-unique.html) and [Index Uniqueness Checks](https://www.postgresql.org/docs/18/index-unique-checks.html). Support combined-key/NULL semantics and waiting for conflicting transactions' outcomes.
- PostgreSQL 18, [INSERT](https://www.postgresql.org/docs/18/sql-insert.html) and [Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html). Support targeted ON CONFLICT, RETURNING behavior, and Read Committed insert-conflict snapshot qualifications.
- PostgreSQL 18, [Sequence Manipulation Functions](https://www.postgresql.org/docs/18/functions-sequence.html). Supports non-gap-free generated identities; observed race and replay outcomes are from the executed fixture.

Verified on: 2026-12-12

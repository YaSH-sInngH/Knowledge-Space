<a id="topic-3-6-4"></a>
# 3.6.4 Supabase: what it is and is not

The document service needs sign-in, private uploads, a list of documents for each location, and progress updates when extraction finishes. Building each supporting service from scratch would delay the actual workflow. Supabase offers several of those pieces together, and a prototype quickly starts returning rows from the browser.

Then Alice changes a location filter in a request and receives a document from another location. The database is working, authentication is working, and the application is still wrong. To understand what Supabase saves us—and what it cannot decide for us—we will follow Alice's request from credentials to rows and then to the file behind a row.

This is a hypothetical application. Platform behavior is checked against official documentation on the verification date. The executable evidence below covers PostgreSQL row-level security locally; it does not claim a hosted Supabase project, authentication flow, Storage deployment, or Realtime connection was exercised.

## 3.6.4.1 Follow the request through distinct services

Supabase is a backend platform built around PostgreSQL, with integrated services including Auth, a generated data API, Storage, Realtime, and function execution. PostgreSQL is the relational database engine underneath; Supabase is not a separate NoSQL database category. The JSONB and relational modeling choices from [3.6.3](QA-3.6.3-sql-vs-nosql.md#topic-3-6-3) still apply.

A browser can use the data API instead of holding database credentials. The REST data API is based on PostgREST, a service exposing permitted PostgreSQL tables, views, and functions through HTTP. REST is a style of web API; HTTP is the request/response protocol carrying the calls. A generated endpoint reduces routine request plumbing, but it does not know which business or location Alice may access.

Auth establishes a user identity and issues access credentials. A JWT, or JSON Web Token, carries claims such as the user's identifier in a signed format. Claims are statements made by the issuer. Decoding a token merely reads those statements; verification checks that it is authentic and valid for the intended use. Authorization then decides what that identity may do.

```text
browser + project key + user access token
                    |
           API authentication/context
                    |
                Data API
                    |
       PostgreSQL role + grants + row policies
                    |
             permitted document rows
```

Each arrow is a boundary with a job. The platform carries trusted identity context into the database request. PostgreSQL uses that context with its privileges and policies. A client-supplied `location_id=10` is a requested target, not proof that Alice belongs there.

Python services can also connect with a PostgreSQL driver or use an API client. Those paths have different credentials and connection behavior. A direct database connection does not acquire browser-user authorization automatically. Decide which role it uses, what identity context it trusts, and where its application authorization is enforced.

## 3.6.4.2 A public project key does not identify Alice

Current Supabase documentation distinguishes publishable keys for public application components from secret keys for controlled server components. Publishable and secret keys are not user-session tokens. Legacy `anon` and `service_role` project keys also appear in older applications and tutorials; review the project's actual key type rather than copying assumptions from an old example.

A publishable key identifies the application component accessing the project. A signed-in user's access token supplies the user identity separately. With the ordinary data API flow, signed-out and signed-in requests map to the PostgreSQL roles `anon` and `authenticated`. These are database roles shared by categories of requests, not a separate PostgreSQL login per human.

Secret keys allow elevated access through `service_role`, which bypasses row-level security. Keep them in controlled server environments and authorize callers before using that power. Hiding a secret in frontend environment-variable syntax does not keep it secret if the bundler includes it in shipped code. A public application's publishable key is expected to be discoverable; the security boundary is the allowed access behind it.

Do not solve Alice's cross-location error by substituting an elevated key. That removes the policy boundary instead of fixing it. A server client initialized with elevated credentials may be appropriate for a trusted maintenance task, but its queries do not demonstrate what Alice can access through her ordinary session.

Key formats and platform migration guidance can change. This lesson uses their documented roles and separation of responsibilities, not a claim about every older project's configuration or a promised deprecation schedule.

## 3.6.4.3 Combine table privileges with row policies

PostgreSQL first needs a role that is permitted to perform the operation. A GRANT gives a privilege such as SELECT on a table. Row-level security, abbreviated RLS, then restricts which rows an eligible operation may access. The table privilege and row policy answer different questions.

Enabling RLS with no applicable policies denies normal row access by default. It does not grant table privileges. Conversely, granting SELECT does not restrict that role to a tenant unless an applicable policy or another trusted mechanism imposes the restriction. Audit both grants and policies for exposed schemas, including tables introduced later by migrations.

For Alice, the trusted membership is `(alice, business 1, location 10)`. Bob belongs to business 1/location 11. A business-only check would let Alice reach Bob's location. Our document policy asks for an exact membership matching the user, business, and location.

```sql
EXISTS (
    SELECT 1 FROM platform_access.memberships m
    WHERE m.user_id=platform_access.lesson_user()
      AND m.business_id=documents.business_id
      AND m.location_id=documents.location_id
)
```

This is a policy-expression fragment used by the local fixture, not a standalone SQL statement. `EXISTS` is true when its subquery finds at least one matching membership. For document 7 at `(1,10)`, Alice's row matches. For document 8 at `(1,11)`, it does not. Reading the document table without any client filter therefore still returns only her permitted rows.

The membership table itself permits clients to read only their own memberships and grants them no membership-writing privilege. Otherwise a client could grant itself the location needed to satisfy the document policy. A policy is only as trustworthy as the facts it consults.

In an actual Supabase policy, `auth.uid()` supplies the authenticated user's ID from the trusted request context. It can be NULL for unauthenticated requests, so require the intended identity and role explicitly. The local fixture uses a separate function, `lesson_user()`, reading a test setting, with simple text names instead of Supabase user UUIDs. This lets us test the policy mechanism without pretending to implement token verification.

An arbitrary direct SQL client allowed to set that test identity could impersonate Alice. The fixture's setting is supplied by the test harness acting as a trusted request layer. Do not expose it as a production authentication design. The database cannot prove a caller's real identity from a value that caller is free to invent.

## 3.6.4.4 Distinguish permission to edit a row from permission to move it

A SELECT policy uses `USING` to decide which existing rows are visible. An INSERT policy uses `WITH CHECK` to decide which proposed rows may be created. An UPDATE policy can use both: the existing row must be editable, and the resulting row must remain permitted.

Alice may edit document 7's title. But if she changes its location to 11, the new row no longer belongs to any location she can access. The UPDATE policy's WITH CHECK rejects the move. An INSERT forging location 11 is rejected for the same reason.

An attempted UPDATE of document 8 behaves differently. That row is not visible as an eligible target, so the fixture sees zero updated rows rather than a policy exception. A hidden target and a forbidden proposed value are different outcomes. Confirm affected rows or returned data; a request completing without an exception does not prove the intended edit happened.

The fixture intentionally gives no DELETE privilege. Deleting Alice's own document fails before a deletion policy could authorize it. This demonstrates why debugging only policy expressions can miss the actual cause of a permission error.

RLS ordinarily does not constrain a table owner, and superusers or roles with BYPASSRLS bypass it. Owner behavior can be changed with FORCE ROW LEVEL SECURITY in applicable cases, but that does not turn superuser access into an ordinary user test. PostgreSQL also excludes operations such as TRUNCATE from row-policy protection. Grant only the operations the client needs.

Policies and views/functions need review together. A view or a function executing with its owner's privileges can expose access different from the caller's ordinary table path. Prefer the appropriate invoker behavior where intended and narrowly review any elevated function, its execution grants, and its object lookup path. Do not treat RLS on one table as an audit of every way to reach the data.

## 3.6.4.5 Put files, notifications, and business work on their proper paths

Alice's permitted document row points to a private uploaded PDF. Supabase Storage handles file operations and stores metadata in PostgreSQL, while the file contents live in object storage. Storage access needs its own bucket/object policies. Protecting `documents` does not automatically authorize or deny every download path.

Use the Storage API for file operations, with a policy that matches the intended membership and object ownership. A guessed filename must not substitute for authorization. A signed URL grants time-limited access to whoever possesses it, so its duration and sharing behavior are part of the access decision. Keep uploaded artifacts, document rows, and any extracted chunks linked by stable identifiers and explicit cleanup rules.

Realtime can notify the client about changes. Configure the appropriate mechanism and authorization, then let reconnecting clients reconcile current state. The presence of a live update feature does not by itself establish durable job execution, exactly-once effects, or recovery of every missed application transition. A job that must survive a worker crash needs stored state and an acknowledgment/retry design, even if the UI receives a fast notification about it.

The same separation matters for GenAI. Supabase supports PostgreSQL's pgvector extension for vector storage and similarity operations. An embedding is a numeric representation used for similarity comparison; storing it does not determine the model, chunking, retrieval evaluation, prompt, or authorization policy. Tenant filters and row policies must apply to retrieved text and metadata before they enter an answer, including through any elevated search function.

Edge Functions provide a server-side execution environment; the documented runtime is based on Deno and commonly uses TypeScript. They can hold secrets and handle short server-side tasks. They are not automatically a home for a Python backend's long extraction jobs or model workloads. Choose a worker environment with suitable runtime, resource limits, retries, cancellation, and observability. Check the current platform limits instead of assuming that the word “serverless” removes them.

## 3.6.4.6 Preserve workflow transactions and operating responsibility

Suppose submitting an extraction must debit credits and create one job. Two separate data API calls do not make one transaction together. The first can commit and the second fail. Use a reviewed database function invoked as one operation when appropriate, or a backend service using an explicit PostgreSQL transaction. PostgREST wraps an individual request in a database transaction; it does not combine unrelated requests from one browser into a shared transaction.

That function must preserve authorization and business constraints as carefully as a Python endpoint. If it executes with elevated privileges, its input checks and grants become especially consequential. The fact that an operation can be exposed as a remote procedure call does not make arbitrary client-supplied business IDs trustworthy.

A managed platform reduces infrastructure setup, but the service still needs indexes, connection budgets, query deadlines, migrations, monitoring, and recovery exercises. Supabase offers direct and pooled PostgreSQL connection paths. Pooling mode affects whether a client can rely on session state; choose and test the path with the actual driver rather than assuming a session survives between transactions.

Database backup coverage is another concrete boundary. Supabase documents that database backups do not include the file objects stored through Storage; the database holds their metadata. A restored row is not proof that its PDF was restored. Define recovery for database rows, files, credentials, policies, and deployed code, and perform a restore rehearsal. Backup availability, retention, recovery options, and pricing depend on the selected plan and configuration; no plan-specific promise is assumed here.

PostgreSQL tables and SQL provide useful portability. Moving an application also involves its Auth integration, Storage policies and objects, Realtime assumptions, functions, extensions, and operational tooling. Self-hosting changes who operates those pieces. “Built on PostgreSQL” is a reason to inspect the underlying mechanisms, not proof that a migration requires only a connection-string change.

## 3.6.4.7 Run the row-policy boundary locally

Use PostgreSQL 18.1, CPython 3.13.11, Psycopg 3.3.10, and `pg_lab.py` with the disposable PostgreSQL fixture from 3.6.2. The harness needs administrative rights to create its restricted test role. It drops only the named `platform_access` schema and `sde_ch36_client` role, so use the isolated lab server and never a shared project.

Save the complete reference below as `rls_check.py` and run `.venv/bin/python rls_check.py`. It creates three locations, one trusted membership per user, and three documents. It then sets up privileges and policies, exercises ordinary-user outcomes, and finally shows an administrative observation bypassing that restriction.

The Python variable `allowed` holds one fixed policy expression reused in three declarations. Its f-string insertion includes no untrusted input. The `request` context manager begins a transaction, switches to the restricted role with SET LOCAL ROLE, and binds the test identity through `set_config`. The final `true` argument makes that setting transaction-local. Exiting restores the prior context; catching expected exceptions outside the context lets rollback finish before the next request.

```python file=rls_check.py
from contextlib import contextmanager
from psycopg import errors
from pg_lab import connect

with connect() as db:
    db.execute('DROP SCHEMA IF EXISTS platform_access CASCADE')
    db.execute('DROP ROLE IF EXISTS sde_ch36_client')
    db.execute('CREATE ROLE sde_ch36_client NOLOGIN NOSUPERUSER NOBYPASSRLS')
    db.execute('CREATE SCHEMA platform_access')
    db.execute('SET search_path TO platform_access')
    db.execute('''CREATE TABLE locations(business_id integer,location_id integer,
        PRIMARY KEY(business_id,location_id))''')
    db.execute('INSERT INTO locations VALUES(1,10),(1,11),(2,20)')
    db.execute('''CREATE TABLE memberships(user_id text,business_id integer,
        location_id integer,PRIMARY KEY(user_id,business_id,location_id),
        FOREIGN KEY(business_id,location_id) REFERENCES locations)''')
    db.execute("INSERT INTO memberships VALUES('alice',1,10),('bob',1,11),('carol',2,20)")
    db.execute('''CREATE TABLE documents(id integer PRIMARY KEY,
        business_id integer NOT NULL,location_id integer NOT NULL,title text NOT NULL,
        FOREIGN KEY(business_id,location_id) REFERENCES locations)''')
    db.execute("INSERT INTO documents VALUES(7,1,10,'Guide'),(8,1,11,'Other site'),(9,2,20,'Other business')")
    db.execute('''CREATE FUNCTION lesson_user() RETURNS text LANGUAGE sql STABLE
        AS $$ SELECT current_setting('lesson.user_id',true) $$''')
    db.execute('REVOKE ALL ON FUNCTION lesson_user() FROM PUBLIC')
    db.execute('GRANT USAGE ON SCHEMA platform_access TO sde_ch36_client')
    db.execute('GRANT EXECUTE ON FUNCTION lesson_user() TO sde_ch36_client')
    db.execute('GRANT SELECT ON memberships TO sde_ch36_client')
    db.execute('GRANT SELECT,INSERT,UPDATE ON documents TO sde_ch36_client')
    db.execute('ALTER TABLE memberships ENABLE ROW LEVEL SECURITY')
    db.execute('ALTER TABLE documents ENABLE ROW LEVEL SECURITY')
    db.execute('''CREATE POLICY own_memberships ON memberships FOR SELECT
        TO sde_ch36_client USING(user_id=platform_access.lesson_user())''')
    allowed = '''EXISTS(SELECT 1 FROM platform_access.memberships m
        WHERE m.user_id=platform_access.lesson_user()
          AND m.business_id=documents.business_id
          AND m.location_id=documents.location_id)'''
    db.execute(f'''CREATE POLICY read_documents ON documents FOR SELECT
        TO sde_ch36_client USING({allowed})''')
    db.execute(f'''CREATE POLICY insert_documents ON documents FOR INSERT
        TO sde_ch36_client WITH CHECK({allowed})''')
    db.execute(f'''CREATE POLICY update_documents ON documents FOR UPDATE
        TO sde_ch36_client USING({allowed}) WITH CHECK({allowed})''')
    @contextmanager
    def request(user):
        with db.transaction():
            db.execute('SET LOCAL ROLE sde_ch36_client')
            db.execute("SELECT set_config('lesson.user_id',%s,true)",(user,))
            yield db
    with request('alice') as client:
        assert client.execute('SELECT id FROM documents').fetchall() == [(7,)]
        assert client.execute("UPDATE documents SET title='Edited' WHERE id=7").rowcount == 1
        assert client.execute("UPDATE documents SET title='Intrusion' WHERE id=8").rowcount == 0
        client.execute("INSERT INTO documents VALUES(10,1,10,'Allowed')")
    for statement in [
        "INSERT INTO documents VALUES(11,1,11,'Forged scope')",
        'UPDATE documents SET location_id=11 WHERE id=7',
        "INSERT INTO memberships VALUES('alice',1,11)",
        'DELETE FROM documents WHERE id=7',
    ]:
        try:
            with request('alice') as client:
                client.execute(statement)
        except errors.InsufficientPrivilege:
            pass
        else:
            raise AssertionError('expected policy or grant rejection')
    with request('') as client:
        assert client.execute('SELECT id FROM documents').fetchall() == []
    with request('bob') as client:
        assert client.execute('SELECT id FROM documents').fetchall() == [(8,)]
    # Administrative observations deliberately bypass the restricted role.
    assert db.execute('SELECT count(*) FROM documents').fetchone()[0] == 4
    assert db.execute('SELECT current_user').fetchone()[0] == 'postgres'
    db.execute("DELETE FROM memberships WHERE user_id='alice'")
    with request('alice') as client:
        assert client.execute('SELECT id FROM documents').fetchall() == []
    db.execute('DROP SCHEMA platform_access CASCADE')
    db.execute('DROP ROLE sde_ch36_client')
    print('scoped read/edit/insert allowed; cross-scope read hidden; forged insert/move and membership write denied; no DELETE grant; revocation effective; admin bypass observed')
```

The executed checks allowed Alice to read, edit, and insert within location 10. They hid location 11 and the other business, rejected forged scope and movement, denied membership creation and DELETE, and returned no rows without an identity. Bob saw his own location. After Alice's membership was removed, a new request returned no rows. The privileged administrative connection still saw all four document rows, demonstrating why that connection is unsuitable for testing an ordinary user's visibility.

These tests verify the local PostgreSQL mechanism and this fixture's policy. They do not verify JWT issuance or validation, actual API key handling, HTTP role selection, signed file access, Realtime authorization, pooling behavior, or recovery in a deployed Supabase project. Test those separately with real ordinary-user sessions and denial cases before relying on the complete integration.

## 3.6.4.8 Try finding the missing boundary

A prototype filters documents by location in JavaScript, uses an elevated server key for all database reads, and calls the filtered result “tenant isolation.” What must change?

A filter controlled by the client cannot establish authorization, and an elevated path can bypass the intended row policies. Define trusted membership, use ordinary-user context where RLS should enforce it, and keep any elevated server path responsible for explicit authorization. Test requests that omit the filter, change the location, forge a new row, and attempt to move a permitted row. Check both positive results and denied results, not merely whether requests succeed.

For an independent variation, Alice gains access to both locations. Should she be allowed to move document 7 between them? Our membership policy would permit the move because the destination is now authorized. If the product forbids moving documents, the policy does not encode that invariant. One solution limits which columns ordinary clients may update and exposes a separately reviewed move operation if needed; another enforces an immutable scope with a database mechanism. RLS permission and business immutability are different rules.

Supabase can remove much of the repetitive work around a PostgreSQL application. The engineering responsibility remains to connect identity, data, files, and business operations so that every boundary enforces the promise the user actually relies on.

## Sources

- [Supabase: Architecture](https://supabase.com/docs/guides/getting-started/architecture) — PostgreSQL foundation and integrated service boundaries; live documentation inspected on the verification date.
- [Supabase: API Keys](https://supabase.com/docs/guides/getting-started/api-keys) — publishable/secret keys, legacy terminology, role selection, and elevated access.
- [Supabase: Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security) — identity helpers, grants, and operation-specific policies.
- [PostgreSQL 18: Row Security Policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) — policy evaluation, default denial, privilege bypass, and operations outside RLS.
- [Supabase: Storage Access Control](https://supabase.com/docs/guides/storage/security/access-control) — object access through Storage policies.
- [Supabase: Postgres Changes](https://supabase.com/docs/guides/realtime/postgres-changes) — Realtime change subscription and authorization considerations.
- [Supabase: pgvector](https://supabase.com/docs/guides/database/extensions/pgvector) — vector storage and similarity extension support.
- [Supabase: Edge Functions](https://supabase.com/docs/guides/functions) — function execution environment and runtime.
- [PostgREST 14: Transactions](https://docs.postgrest.org/en/v14/references/transactions.html) — transaction boundaries of individual API requests.
- [Supabase: Database Connections](https://supabase.com/docs/guides/database/connecting-to-postgres) — direct versus pooled paths and session/transaction pooling distinctions.
- [Supabase: Database Backups](https://supabase.com/docs/guides/platform/backups) — backup scope and exclusion of Storage file objects.

Verification limitation: the full Supabase stack and hosted services were not executed. Platform claims were checked against official documentation; the local PostgreSQL policy experiment was executed.

Verified on: 2026-12-12

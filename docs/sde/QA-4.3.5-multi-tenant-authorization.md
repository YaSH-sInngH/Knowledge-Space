<a id="topic-4-3-5"></a>
# 4.3.5 Multi-tenant authorization

Guide is document 7 for Acme. Private is document 7 for Beta. Alice is an Acme editor, and a new background summarizer asks the database for “document 7.” Its query is valid SQL and its user is authenticated, yet the result can belong to the wrong customer. The request lost the boundary that gave the number its meaning.

This page covers [4.3.5](README.md#topic-4-3-5). A tenant is a customer or organization whose resources share an administrative boundary. Start with [4.3.4](QA-4.3.4-role-based-access-control-rbac.md#topic-4-3-4) for role decisions and [3.2.4](QA-3.2.4-multi-tenancy-tenant-id-schema-per-tenant-and-rls.md#topic-3-2-4) for shared tables, schemas, and row-level security. Here the focus is how an authenticated request establishes tenant authority and carries it through a backend and a GenAI workflow.

## 4.3.5.1 Turn a requested tenant into an authorized tenant

Adding a tenant header does not solve the problem. Alice can type `beta` into a header just as easily as `acme`. The selected tenant is an input to authorization. The server must verify that the authenticated subject currently has the required membership and action permission there before creating trusted request context.

The model begins with this small function:

```python
def tenant_from_membership(subject, requested):
    memberships = {('alice', 'acme'), ('bob', 'beta')}
    if (subject, requested) not in memberships:
        raise PermissionError('not a member')
    return requested
```

The membership set is a trusted fixture, not data received from the request. Alice requesting Beta is rejected before a database tenant setting is established. In a real service this lookup uses authoritative membership state and the action policy developed in 4.3.4. A person may belong to several tenants; the chosen tenant must still be explicit and authorized for the current action.

After selection, the document identity is `(tenant, id)`. Acme's `(acme,7)` and Beta's `(beta,7)` are distinct keys. Make the tenant part of list filters, lookup predicates, and write conditions, not just object creation. Composite foreign keys are also needed when tenant-owned rows reference each other: a child with Acme's tenant must not point to Beta's parent. The constraint mechanism was developed in 3.2.4; authorization and referential integrity solve complementary problems.

A UUID or hard-to-guess document number reduces accidental discovery but does not establish authority. A leaked link, a support log, or a legitimate cross-customer user can reveal an identifier. A secure object lookup must still restrict what the caller may access.

## 4.3.5.2 Give the database a second enforcement point

Application predicates are necessary, but the summarizer's missing filter suggests a second boundary. PostgreSQL row-level security, RLS, applies a policy to ordinary row reads and modifications. Our application role has table privileges but sees only rows whose tenant matches the transaction's authorized tenant setting.

The central schema fragment is:

```sql
CREATE POLICY tenant_boundary ON lesson.documents TO document_app
    USING (tenant = nullif(current_setting('app.tenant',true),''))
    WITH CHECK (tenant = nullif(current_setting('app.tenant',true),''));
```

`current_setting` reads the transaction context. Its second argument allows a missing setting to yield NULL instead of throwing an error. `nullif(value,'')` also maps an empty setting to NULL. A comparison with NULL does not become true, so missing context exposes no rows. This is fail closed: inability to establish the boundary does not mean all tenants are allowed.

`USING` restricts existing rows that may be read or targeted. `WITH CHECK` restricts the resulting row from an insertion or update. Both matter. Restricting reads alone would not prevent an Acme operation from creating a Beta row. The reference enables RLS and forces owner participation where applicable, but the executing role is deliberately a non-owner without superuser or BYPASSRLS privileges.

Table owners normally bypass RLS unless FORCE ROW LEVEL SECURITY applies. Superusers and BYPASSRLS roles bypass it even with FORCE. Our privileged setup connection therefore does not represent the application. The test queries the application role's flags and actually opens a separate connection as that role. Passing a test as a superuser would tell us almost nothing about the intended application boundary.

## 4.3.5.3 Follow one connection through two customers

A connection pool reuses database connections. If tenant context remains on a connection after Alice's request, Bob's next request may inherit Acme's setting. Set it locally to a transaction, and perform the protected queries inside that same transaction.

```python
with app.transaction():
    app.execute("SELECT set_config('app.tenant',%s,true)", (trusted,))
    rows = titles(app)
```

This construction fragment uses psycopg's parameter binding: `trusted` is a value, not SQL text. The final `true` makes the setting transaction-local. Setting it in a separate autocommitted statement would end its lifetime before the subsequent query; using a session-wide setting would create a cleanup obligation across requests. Neither is the behavior we want.

```text
connection borrowed
      |
BEGIN -> set local Acme -> query -> COMMIT
      |
no local tenant -> no visible rows
      |
BEGIN -> set local Beta -> query -> COMMIT
      |
no local tenant -> no visible rows
```

With Acme selected, an intentionally unfiltered `SELECT id,title` returns only `(7,Guide)`. A lookup for 8 returns nothing because only Beta owns 8. An update targeting 8 affects zero rows. An insertion explicitly naming Beta fails the policy. After commit, the same connection sees no rows until a new tenant is authorized and set. The reference repeats the boundary after rollback too.

A nested `app.transaction()` becomes a savepoint inside the surrounding transaction. The test uses one around the deliberately forbidden insert so its expected database error can be recovered without leaving the outer transaction aborted. That recovery is test scaffolding; an actual request may instead roll back its whole unit of work.

## 4.3.5.4 Carry the boundary where SQL cannot follow

An RLS policy protects its configured tables, not every later copy of their data. A cache keyed by `document:7` can still return Beta's text to Alice. At minimum, namespace by tenant and document; where visibility differs within a tenant, include the relevant authorization context or revalidate before serving the cached value. Permission revocation also changes whether an old cached result remains deliverable.

An asynchronous job should identify a stored job, tenant, resource, and the authority under which execution is permitted. A bare `document_id=7` message is ambiguous. Do not let workers accept arbitrary tenant/actor combinations merely because a message arrived on an internal queue. Establish who may publish, validate job state, and decide whether to recheck current membership at execution. If a durable delegation permits execution after the initiating user's role changes, make that policy explicit and bounded.

For retrieval-augmented generation, retrieved source text becomes part of a model's input. Retrieve within the caller's authorized tenant and document-access boundary before sending text to a model. Filtering unauthorized citations only after generation is too late: private content may already have influenced the answer or been sent to an external provider. Recheck deliverability of stored answers and citations when permissions change; old conversation memory and summaries are also copies requiring an access policy.

This architecture sketch shows where the same authority must be carried, rather than claiming every component understands PostgreSQL settings:

```text
verified caller -> authorized tenant + action
                           |
          +----------------+---------------+
          v                v               v
   scoped repository   scoped cache   authorized job
          |                                |
       RLS rows                      scoped retrieval
                                           |
                                    model + result store
```

The model's generated tool arguments are untrusted proposed inputs. If it asks to fetch `(beta,7)`, the tool must apply Alice's existing trusted authority, not switch tenant because the generated text requested it. Backend authorization stays outside the model's discretion.

## 4.3.5.5 Run the restricted-role experiment

Save the following as `tenant_rls.py` and the helper in the next section as `tenant_lab.py`, in the same directory. Install `psycopg[binary]==3.3.10`, ensure Docker is available with the `postgres:18` image, then run `python tenant_rls.py`. Tested with CPython 3.13.11, psycopg 3.3.10, and the local image's PostgreSQL 18.1. The tag can move; the script prints the actual server version, and these results concern 18.1, not an assertion that it is the latest patch.

```python file=tenant_rls.py
import psycopg
from psycopg.conninfo import make_conninfo
from tenant_lab import TenantLab


SCHEMA = '''
CREATE ROLE document_app LOGIN NOSUPERUSER NOBYPASSRLS;
CREATE SCHEMA lesson;
CREATE TABLE lesson.documents (
    tenant text NOT NULL, id integer NOT NULL, title text NOT NULL,
    PRIMARY KEY (tenant,id));
INSERT INTO lesson.documents VALUES
    ('acme',7,'Guide'), ('beta',7,'Private'), ('beta',8,'Budget');
ALTER TABLE lesson.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE lesson.documents FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_boundary ON lesson.documents TO document_app
    USING (tenant = nullif(current_setting('app.tenant',true),''))
    WITH CHECK (tenant = nullif(current_setting('app.tenant',true),''));
GRANT USAGE ON SCHEMA lesson TO document_app;
GRANT SELECT,INSERT,UPDATE,DELETE ON lesson.documents TO document_app;
'''


def tenant_from_membership(subject, requested):
    memberships = {('alice', 'acme'), ('bob', 'beta')}
    if (subject, requested) not in memberships:
        raise PermissionError('not a member')
    return requested


def titles(db):
    return db.execute('SELECT id,title FROM lesson.documents ORDER BY id').fetchall()


def main():
    try:
        tenant_from_membership('alice', 'beta')
    except PermissionError:
        pass
    else:
        raise AssertionError('untrusted tenant accepted')
    with TenantLab() as lab:
        lab.db.execute(SCHEMA)
        conninfo = make_conninfo(lab.conninfo(), user='document_app')
        with psycopg.connect(conninfo, autocommit=True) as app:
            role = app.execute('SELECT rolsuper,rolbypassrls FROM pg_roles '
                               'WHERE rolname=current_user').fetchone()
            assert role == (False, False)
            assert titles(app) == []
            trusted = tenant_from_membership('alice', 'acme')
            with app.transaction():
                app.execute("SELECT set_config('app.tenant',%s,true)", (trusted,))
                assert titles(app) == [(7, 'Guide')]
                assert app.execute('SELECT title FROM lesson.documents WHERE id=8').fetchall() == []
                assert app.execute("UPDATE lesson.documents SET title='bad' WHERE id=8").rowcount == 0
                try:
                    with app.transaction():  # nested savepoint recovers expected failure
                        app.execute("INSERT INTO lesson.documents VALUES ('beta',9,'bad')")
                except psycopg.errors.InsufficientPrivilege:
                    pass
                else:
                    raise AssertionError('cross-tenant write accepted')
                try:
                    with app.transaction():
                        app.execute("UPDATE lesson.documents SET tenant='beta',id=99 WHERE id=7")
                except psycopg.errors.InsufficientPrivilege:
                    pass
                else:
                    raise AssertionError('tenant-changing update accepted')
                assert app.execute("DELETE FROM lesson.documents WHERE id=8").rowcount == 0
                assert titles(app) == [(7, 'Guide')]
            assert titles(app) == []  # same connection, new transaction boundary
            with app.transaction():
                app.execute("SELECT set_config('app.tenant',%s,true)",
                            (tenant_from_membership('bob', 'beta'),))
                assert titles(app) == [(7, 'Private'), (8, 'Budget')]
            assert titles(app) == []
            try:
                with app.transaction():
                    app.execute("SELECT set_config('app.tenant','acme',true)")
                    raise RuntimeError('request aborted')
            except RuntimeError:
                pass
            assert titles(app) == []
        assert lab.db.execute('SELECT count(*) FROM lesson.documents').fetchone()[0] == 3
        print('PostgreSQL', lab.db.info.server_version)
    print('membership, read/write RLS, connection reuse and rollback checks passed')


if __name__ == '__main__':
    main()
```

The executed output reported `PostgreSQL 180001` followed by `membership, read/write RLS, connection reuse and rollback checks passed`. PostgreSQL's numeric version 180001 identifies 18.1. This confirms restricted-role read/write behavior and context removal at the tested transaction boundaries. It does not test a web framework's middleware, an external connection pooler, object storage, cache isolation, vector database filters, or a model provider.

## 4.3.5.6 Fixture lifecycle and the boundary it does not provide

The helper below is executable setup, not application deployment configuration. It creates a uniquely named disposable container with networking disabled, initializes a temporary database, and shares a Unix socket directory with the host. Local trust authentication and permissive temporary socket-directory access are only for this isolated teaching fixture on a trusted local machine; they are not production authentication. No existing database is modified. Cleanup closes tracked connections, removes this container, and removes its temporary directory.

```python file=tenant_lab.py
import secrets
import subprocess
import tempfile
from pathlib import Path
import time
import psycopg
from psycopg.conninfo import make_conninfo


class TenantLab:
    def __enter__(self):
        self.name='sde-auth-'+secrets.token_hex(5)
        self.directory=tempfile.TemporaryDirectory(prefix='pg-auth-')
        self.socket=Path(self.directory.name)
        self.socket.chmod(0o777)
        self.connections=[]
        try:
            self.docker('run','--rm','-d','--network','none',
                '--label','textbook.lesson=4.3','--name',self.name,
                '--tmpfs','/tmp',
                '-v',f'{self.socket}:/var/run/postgresql',
                '--entrypoint','sleep','postgres:18','infinity')
            self.docker('exec',self.name,'install','-d','-o','postgres','-g','postgres','/tmp/lesson-primary')
            self.docker('exec','-u','postgres',self.name,'initdb','-D','/tmp/lesson-primary',
                '-A','trust','--no-locale','-E','UTF8')
            self.docker('exec','-u','postgres',self.name,'pg_ctl','-D','/tmp/lesson-primary',
                '-l','/tmp/lesson-primary.log','-w','-t','15','-o',
                '-k /var/run/postgresql -c max_connections=40 -c max_prepared_transactions=10','start')
            deadline=time.monotonic()+15
            while True:
                try:
                    self.db=self.connect()
                    break
                except psycopg.OperationalError:
                    if time.monotonic()>=deadline:
                        raise
                    time.sleep(0.05)
            return self
        except BaseException:
            self.__exit__(None,None,None)
            raise

    def docker(self,*args):
        result=subprocess.run(['docker',*args],text=True,capture_output=True,timeout=30)
        if result.returncode:
            raise RuntimeError(result.stderr[-2000:])
        return result.stdout.strip()

    def conninfo(self,database='postgres',application='tenant_lesson'):
        return make_conninfo(host=str(self.socket),user='postgres',dbname=database,
            application_name=application,connect_timeout=3,
            options='-c statement_timeout=5000 -c lock_timeout=2000')

    def connect(self,database='postgres',application='tenant_lesson'):
        db=psycopg.connect(self.conninfo(database,application),autocommit=True)
        self.connections.append(db)
        return db

    def __exit__(self,*unused):
        for db in self.connections:
            db.close()
        try:
            self.docker('rm','-f',self.name)
        finally:
            self.directory.cleanup()
```

A custom PostgreSQL tenant setting is not cryptographic proof of membership. Code running with the application connection can set another value. This RLS design helps contain missing predicates under a correctly established request context; it does not protect against arbitrary SQL execution by that role or a fully compromised application. Prevent SQL injection, restrict database privileges, and keep tenant selection inside trusted code. Similarly, RLS is not a substitute for restrictions on administrative operations such as TRUNCATE or for auditing privileged bypasses.

## 4.3.5.7 Try finding the next copy of Private

**Exercise:** RLS tests pass, but Alice receives a previously generated summary of Beta's document 7. The summary cache uses only `document_id`. Where did the database boundary stop helping, and what should be changed?

**Explanation:** Beta's authorized request placed Private's derived content in a shared cache entry. Alice's later request reused that entry without a tenant-bound identity and permission check, so PostgreSQL was not consulted at all. Scope the cache key and stored metadata, enforce visibility before delivery, and invalidate or revalidate results when permissions change. A tenant prefix alone does not handle per-document restrictions within the same tenant.

**Implementation variation:** Add a stored job table and a result cache with `(tenant,document_id)` keys. Submit Acme and Beta jobs for 7, revoke Alice before execution, and specify whether her job cancels or proceeds under a stored delegation. Test queue forgery and result delivery as separate boundaries. Explain why merely copying a tenant string into every data structure is insufficient unless each entry point establishes who may choose it.

A tenant boundary has to survive every place where a resource is named or copied. Database policies make one important boundary harder to omit; the backend's larger job is to preserve the same meaning through caches, jobs, retrieval, and generated results.

## Sources

- [PostgreSQL 18: Row Security Policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) — read/write policy semantics, default deny, owner and privileged-role bypasses, FORCE, and operations outside row policies.
- [PostgreSQL 18: Configuration Settings Functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET) — current_setting and transaction-local set_config behavior.
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — composite identities and foreign-key integrity complementary to authorization.
- [OWASP Multi-Tenant Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) — trusted tenant context, storage, cache, and cross-service isolation concerns.

Verified on: 2026-12-13

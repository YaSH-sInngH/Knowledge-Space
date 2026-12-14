<a id="topic-4-9-11"></a>
# 4.9.11 Least privilege

Acme's summary worker needs to read Guide and insert its derived summary. Its database credential can also delete documents, read unrelated credentials, and alter the schema. A single query-construction bug or compromised worker now carries far more authority than the feature requires.

This hypothetical worker develops [4.9.11](README.md#topic-4-9-11). Least privilege means granting only the operations, resources, and duration needed for an assigned responsibility. [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1) governs which object the caller may use; here we reduce the service's underlying capability as well.

## 4.9.11.1 Derive capabilities from the actual work

Follow one successful job: the worker reads a tenant-scoped immutable document, computes a summary, and inserts the result. That path needs neither role administration nor raw payment credentials. An administrator account is convenient during setup but is a poor default runtime identity because every path inherits administrative consequences.

Separate migration, application API, summary worker, and operational identities where their responsibilities differ. Use narrowly scoped object-store prefixes, provider operations, secret access, and network egress in addition to database permissions. Read-only does not mean harmless: access to all tenants' private documents can still be a severe disclosure. Least privilege includes data scope and purpose, not merely denying DELETE.

## 4.9.11.2 State the database grants and their limits

For an existing production worker role, a policy might begin with schema usage, selected document columns, and insertion of summary columns. This is illustrative PostgreSQL SQL, not an executed migration:

```sql
GRANT USAGE ON SCHEMA app TO summary_worker;
GRANT SELECT (tenant,id,body) ON app.documents TO summary_worker;
GRANT INSERT (tenant,document,output) ON app.summaries
TO summary_worker;
```

These grants must be evaluated with existing privileges, role inheritance, PUBLIC grants, ownership, sequence access where required, function privileges, and defaults for future objects. A new narrow GRANT does not remove a broad existing one. The worker should not be the table owner, superuser, or a BYPASSRLS role when tenant RLS is meant to constrain it. Verify the effective runtime identity and policies, not only the deployment variable naming that identity.

A table privilege allows classes of SQL actions. It does not automatically restrict document rows to Acme. Bind authorized tenant context and use the application/RLS mechanisms already developed in 4.3.5. Functions executing with elevated privileges need controlled search paths and explicit review; a broadly callable privileged function can restore capabilities the table grants tried to remove.

## 4.9.11.3 Execute a constrained path and forbidden alternatives

The self-contained lab uses SQLite's authorizer callback to allow specific SQL actions on one connection. It allows reads from documents/summaries, inserts into summaries, transaction control, and the upper function. Everything else is denied by default. This is a real SQLite statement-authorization check, not an emulation of PostgreSQL roles or RLS.

```python
if database=='main' and action==sqlite3.SQLITE_INSERT and first=='summaries':
    return sqlite3.SQLITE_OK
return sqlite3.SQLITE_DENY
```

This partial branch is one part of policy. The callback receives action code and object information while SQLite prepares statements. Reading credentials has no matching allow rule and fails. Updating documents, dropping tables, or attaching another database also fails. The normal scoped read and summary insertion still succeed, so the policy is tested for both allowed work and denied excess authority.

The host Python process remains trusted. Code that can replace the callback or open the database file with another unrestricted connection can bypass this connection-local mechanism. A compromised Python process requires OS/container/database principal boundaries beyond this demonstration. Do not present the callback as a sandbox for arbitrary model-generated Python.

## 4.9.11.4 Reduce a model tool to a narrow capability

Expose an operation such as summarize_authorized_document rather than arbitrary SQL, arbitrary file paths, or arbitrary HTTP requests. Tool arguments select data within trusted context; the tool implementation enforces authority and business constraints. A model's decision to invoke a tool is not permission to exceed that capability. Separate read-only retrieval from write/transfer/payment tools and require the declared confirmation policy for consequential actions.

Credentials should be short-lived where supported, scoped to the intended workload, and inaccessible to unrelated processes. Inspect effective permissions after deployment and after changes to grants or role inheritance. Audit denials and successful privileged actions without logging secret values.

**Exercise:** The worker cannot DELETE but can read every credential row. Is it minimally privileged? **Solution:** No; data disclosure is excess authority too. **Variation:** Move summary insertion into a privileged stored function. **Worked solution:** Grant only the intended function execution and constrain its inputs/context, but verify its ownership, search path, SQL, tenant checks, and effective privileges. Test a foreign tenant and an unexpected operation through the real runtime role; the function's existence does not prove confinement.

## 4.9.11.5 Attempt the permitted and forbidden SQL paths

Save `privileges.py` and run `python privileges.py`. This example was executed with CPython 3.13.11 and SQLite 3.45.1. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=privileges.py
import sqlite3


def policy(action, first, second, database, trigger):
    if action in (sqlite3.SQLITE_SELECT,sqlite3.SQLITE_TRANSACTION):
        return sqlite3.SQLITE_OK
    if database=='main' and action==sqlite3.SQLITE_READ and first in {'documents','summaries'}:
        return sqlite3.SQLITE_OK
    if database=='main' and action==sqlite3.SQLITE_INSERT and first=='summaries':
        return sqlite3.SQLITE_OK
    if action==sqlite3.SQLITE_FUNCTION and second=='upper':
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def main():
    with sqlite3.connect(':memory:') as db:
        db.executescript('''CREATE TABLE documents(tenant TEXT,id INTEGER,body TEXT,PRIMARY KEY(tenant,id));
            CREATE TABLE summaries(tenant TEXT,document INTEGER,output TEXT,PRIMARY KEY(tenant,document));
            CREATE TABLE credentials(token TEXT);
            INSERT INTO documents VALUES ('acme',7,'Guide'),('beta',7,'Private');
            INSERT INTO credentials VALUES ('synthetic-private-token');''')
        db.set_authorizer(policy)
        body=db.execute('SELECT upper(body) FROM documents WHERE tenant=? AND id=?',('acme',7)).fetchone()[0]
        with db:
            db.execute('INSERT INTO summaries VALUES (?,?,?)',('acme',7,body))
        assert db.execute('SELECT output FROM summaries WHERE tenant=? AND document=?',('acme',7)).fetchone()==('GUIDE',)
        for statement in ('SELECT token FROM credentials',"UPDATE documents SET body='changed'",
                          'DROP TABLE documents',"ATTACH DATABASE ':memory:' AS other"):
            try:
                db.execute(statement)
            except sqlite3.DatabaseError:
                pass
            else:
                raise AssertionError('excess authority allowed')
        assert db.execute('SELECT body FROM documents WHERE tenant=? AND id=?',('beta',7)).fetchone()==('Private',)
    print('PASS: permitted worker path, denied credential read/mutation/DDL/attachment')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: permitted worker path, denied credential read/mutation/DDL/attachment`. Only the standard library is needed. The test verifies a connection-local SQLite policy and preserves both tenants' source data. PostgreSQL effective grants, RLS, IAM, filesystem/process isolation, provider scopes, and model-tool integration remain untested.

A feature should receive the capability it needs to finish its job, not the administrator's ability to do anything nearby. Test the legitimate path and the forbidden alternatives under the identity that will actually run them.

## Sources

- [OWASP: Database Security](https://cheatsheetseries.owasp.org/cheatsheets/Database_Security_Cheat_Sheet.html) — separated identities and restricted runtime permissions.
- [PostgreSQL 18: GRANT](https://www.postgresql.org/docs/18/sql-grant.html) and [Row Security Policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) — table/column grants and RLS qualifications; PostgreSQL SQL on this page is illustrative.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — authorizer callback action codes, denial behavior, and connection scope used in the executed lab.

Verified on: 2026-12-13

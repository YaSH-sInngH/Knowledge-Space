<a id="topic-4-9-5"></a>
# 4.9.5 SQL injection

Acme adds title search. A developer constructs SQL by placing the submitted title between quotes. A title containing SQL punctuation changes the predicate, and the search returns Beta's rows too. The database did not confuse tenants; the application gave untrusted text permission to become part of its query language.

This hypothetical search develops [4.9.5](README.md#topic-4-9-5). Use [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1) for scoped authorization. Injection and authorization are separate: parameterizing a globally unscoped query does not make it tenant-safe.

## 4.9.5.1 Expose the change from value to syntax

The intentionally unsafe scratch query concatenates a submitted title after a quoted title predicate. The fixture payload closes that quote, adds OR 1=1, and comments out the remaining quote. A condition intended to mean “Acme and matching title” becomes one whose always-true alternative includes other tenants. The experiment performs only a read against synthetic in-memory data.

Preventing multiple statements does not stop this example: it changes the meaning of one SELECT. Stripping semicolons, rejecting a few keywords, or hoping malicious inputs cause syntax errors does not preserve the boundary. Legitimate titles also contain apostrophes, so deleting quote characters corrupts data rather than providing a principled defense.

## 4.9.5.2 Let the driver bind values

Write the query structure yourself and pass untrusted values separately through the driver's parameter API. In Python sqlite3 the value placeholders are question marks:

```python
statement = 'SELECT tenant,id,title FROM documents WHERE tenant=? AND title=?'
rows = db.execute(statement, (tenant, title)).fetchall()
```

Tenant comes from the authorized request context, and title remains a string value. The attack text is compared as a literal title and finds no row; it cannot add an OR branch. A legitimate O'Reilly title works without manually escaping its apostrophe. Driver placeholder styles vary: Psycopg uses its own bound-parameter interface, so do not mechanically paste SQLite punctuation into every library.

Do not quote the placeholder or use Python interpolation to replace it yourself. Parameter binding separates data from query structure; a hand-built string with “escaped parameters” is not that API. An ORM can use bindings for ordinary expressions while still allowing unsafe raw SQL construction. Review raw fragments, migrations, reporting tools, and stored procedures that build dynamic statements.

## 4.9.5.3 Handle query structure through a closed mapping

A user may choose a sort mode, but a value placeholder does not stand in for a SQL column name or direction. ORDER BY a bound string is not the same as selecting a trusted identifier. The fixture maps public choices title and newest to fixed complete sort fragments authored by the application.

```python
sorts = {'title': 'title ASC,id ASC', 'newest': 'id DESC'}
```

Reject an unknown choice before constructing SQL. Concatenating a fragment from this closed mapping is different from concatenating caller text. For dynamic identifiers genuinely needed by a production query, use the driver's identifier composition facility with an authorized set of choices; value binding alone does not authorize which table may be selected.

LIKE searches introduce another distinction: bound percent and underscore remain pattern operators, not SQL injection. If the product promises literal substring search, escape pattern metacharacters using a declared ESCAPE policy. If it promises wildcard search, bound resource use and authorization still matter. Our runnable function deliberately uses equality so pattern semantics do not hide the injection boundary.

## 4.9.5.4 Limit the impact if another path is wrong

A runtime database identity should have only the permissions needed by this service. It should not normally drop schemas, create roles, or access unrelated tenant datasets through privileged bypass. Least privilege limits consequences; it does not excuse unsafe SQL. Error messages must not expose private query parameters or connection strings, and logs must not retain arbitrary search input by default.

**Exercise:** A bound title query omits tenant filtering. Is it protected? **Solution:** It may resist injection while still returning a foreign document through a valid query. Restore the authorization predicate or a verified RLS boundary.

**Variation:** Accept a list of document IDs. **Worked solution:** Validate permitted IDs and construct a driver-supported collection expression or the correct number of bound placeholders. Bind each value; do not join raw submitted strings into an IN clause. Include tenant/action scope, reject an oversized list, and test a mixed authorized/foreign selection under the declared all-or-partial policy.

## 4.9.5.5 Reproduce the query and its correction

Save `sql_boundaries.py` and run `python sql_boundaries.py`. This example was executed with CPython 3.13.11 and SQLite 3.45.1. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=sql_boundaries.py
import sqlite3


def search(db, tenant, title, order='title'):
    sorts = {'title': 'title ASC,id ASC', 'newest': 'id DESC'}
    if order not in sorts:
        raise ValueError('unsupported sort')
    statement = 'SELECT tenant,id,title FROM documents WHERE tenant=? AND title=? ORDER BY ' + sorts[order]
    return db.execute(statement, (tenant,title)).fetchall()


def main():
    with sqlite3.connect(':memory:') as db:
        db.executescript('''CREATE TABLE documents(tenant TEXT,id INTEGER,title TEXT);
            INSERT INTO documents VALUES ('acme',7,'Guide'),('beta',8,'Private');''')
        db.execute('INSERT INTO documents VALUES (?,?,?)', ('acme',9,"O'Reilly")); db.commit()
        payload = "' OR 1=1 --"
        # Deliberately unsafe read-only query against synthetic scratch data.
        exposed = db.execute("SELECT tenant,id,title FROM documents WHERE tenant='acme' AND title='" + payload + "'").fetchall()
        assert any(row[0] == 'beta' for row in exposed)
        assert search(db,'acme',payload) == []
        assert search(db,'acme',"O'Reilly") == [('acme',9,"O'Reilly")]
        assert search(db,'acme','Private') == []
        try:
            search(db,'acme','Guide','title; DROP TABLE documents')
        except ValueError:
            pass
        else:
            raise AssertionError('sort injection accepted')
        assert db.execute('SELECT count(*) FROM documents').fetchone() == (3,)
    print('PASS: reproduced boolean injection, bound literal values, tenant predicate, trusted sort map')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: reproduced boolean injection, bound literal values, tenant predicate, trusted sort map`. Only the standard library is needed. The test demonstrates the unsafe read, safe literal comparison, ordinary apostrophes, cross-tenant refusal, and sort rejection. It does not test PostgreSQL privileges, ORM raw-query paths, network protocols, or production query plans.

The important distinction is who writes the query's grammar. Let callers provide values while trusted application code and driver APIs retain control of structure.

## Sources

- [OWASP: SQL Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html) — prepared/bound queries, structural allowlists, and least privilege.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — parameter substitution and driver execution semantics.
- [Psycopg 3: SQL composition](https://www.psycopg.org/psycopg3/docs/api/sql.html) — production comparison for composing identifiers separately from values; not executed here.

Verified on: 2026-12-13

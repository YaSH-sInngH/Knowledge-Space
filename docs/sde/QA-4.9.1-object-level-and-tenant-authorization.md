<a id="topic-4-9-1"></a>
# 4.9.1 Object-level and tenant authorization

Alice is signed in to Acme and changes Guide's title. Replacing the document number in the request with another valid number should not let her edit Beta's private material. Authentication answered who sent the request; it did not answer whether that person may perform this action on this object.

This hypothetical document editor develops [4.9.1](README.md#topic-4-9-1). [4.3.5](QA-4.3.5-multi-tenant-authorization.md#topic-4-3-5) established tenant context and PostgreSQL row-level security. Here we put subject, action, object, and current membership into an implementation decision instead of assuming a logged-in user or a guessed-resistant identifier provides permission.

## 4.9.1.1 Follow the identifier to its owner

Acme's document 7 and Beta's document 7 are different objects: their identities are `(tenant,id)`. A tenant header is a selector supplied by the client, not authority. Resolve the authenticated subject independently, then verify membership in the requested tenant and permission for the requested action. A viewer may read Guide while an editor may rename it; membership alone is insufficient.

A plausible broken implementation fetches document 7 globally and checks only that Alice has some editor role. It combines facts from different scopes. The corrected decision requires the role and object to refer to the same tenant. Opaque UUIDs reduce discovery but cannot replace this relation: a legitimate share, support trace, or search result may disclose an ID.

## 4.9.1.2 Make the mutation carry its authorization premise

The runnable model performs one conditional UPDATE. Its target is selected by tenant and ID. An EXISTS subquery asks whether this subject has an editor membership in **that row's tenant**. EXISTS is true when at least one matching row exists; it need not return membership content.

```sql
UPDATE documents SET title=?
WHERE tenant=? AND id=? AND EXISTS (
  SELECT 1 FROM members m
  WHERE m.subject=? AND m.tenant=documents.tenant
    AND m.role='editor'
)
RETURNING title
```

For Alice/acme/7, the membership matches, one title changes, and RETURNING yields Release Guide. For Alice/beta/7, there is no qualifying membership and no row changes. For reader/acme/7, membership exists but role does not qualify. Returning None deliberately does not distinguish foreign, missing, or forbidden objects in this small core. A real HTTP adapter needs its declared 403/404 policy and safe error representation.

This SQLite statement evaluates authorization and mutation at its database decision boundary. It does not promise immediate cancellation of a request already authorized while another transaction revokes membership. Production isolation, lock ordering, and any strict revocation serialization policy need explicit analysis. The experiment tests revocation committed before the next mutation.

## 4.9.1.3 Carry the same rule into lists, workers, and model tools

A list query must filter authorized objects before pagination, not fetch all tenants and hide rows after serialization. Bulk updates must authorize every target or define an explicit partial-result policy. Relationship changes need checks on both old and new parents: authorization to edit Guide does not authorize moving it into Beta's folder.

A model-generated tool argument is another untrusted selector. Bind tenant and action permissions from server context and scope the repository query; the model's prompt is not an authorization mechanism. Background jobs must state whether they execute under current user authority or an explicitly granted service capability. Cached results, object-store download links, and retrieval indexes must preserve the same tenant boundary outside SQL.

Database RLS can provide a second boundary, but a service-role credential may bypass it. The earlier 4.3.5 experiment uses a real restricted PostgreSQL role; the local script here does not emulate or test RLS. Composite foreign keys preserve tenant relationships, while permission checks decide who may create them. Neither substitutes for the other.

## 4.9.1.4 Try changing the parent instead of the title

**Exercise:** Alice can edit Guide. The request also includes folder_id pointing to Beta. Is the title authorization enough?

**Solution:** No. Validate the proposed destination under the same tenant and the required move/create permission. Use a tenant-preserving relationship constraint as a second enforcement point. Test unchanged title/parent on refusal, not only the returned error.

**Variation:** Remove Alice's membership after she queues a summary. **Worked solution:** Decide the execution authority policy first. Under current-user authority, recheck before the protected action and reject the queued job without reading private content. Under a retained service grant, record its scope and revocation/expiry rules explicitly. A queued user ID is not a perpetual grant.

## 4.9.1.5 Run scoped reads and mutation refusals

Save `authorization.py` and run `python authorization.py`. This example was executed with CPython 3.13.11 and SQLite 3.45.1. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=authorization.py
import sqlite3


def change(db, subject, tenant, document, title):
    # subject comes from authentication; tenant/document are untrusted selectors.
    with db:
        row = db.execute('''UPDATE documents SET title=? WHERE tenant=? AND id=? AND EXISTS
            (SELECT 1 FROM members m WHERE m.subject=? AND m.tenant=documents.tenant
             AND m.role='editor') RETURNING title''', (title, tenant, document, subject)).fetchone()
    return None if row is None else row[0]


def main():
    with sqlite3.connect(':memory:') as db:
        db.executescript('''CREATE TABLE members(subject TEXT,tenant TEXT,role TEXT,
            PRIMARY KEY(subject,tenant));
            CREATE TABLE documents(tenant TEXT,id INTEGER,title TEXT,PRIMARY KEY(tenant,id));
            INSERT INTO members VALUES ('alice','acme','editor'),('reader','acme','viewer'),('bob','beta','editor');
            INSERT INTO documents VALUES ('acme',7,'Guide'),('beta',7,'Private');''')
        assert change(db,'alice','acme',7,'Release Guide') == 'Release Guide'
        for who,tenant,doc in [('alice','beta',7),('reader','acme',7),('alice','acme',8)]:
            assert change(db,who,tenant,doc,'Forbidden') is None
        assert db.execute("SELECT title FROM documents WHERE tenant='beta'").fetchone() == ('Private',)
        with db:
            db.execute("DELETE FROM members WHERE subject='alice'")
        assert change(db,'alice','acme',7,'Revoked') is None
    print('PASS: object/tenant/role checks and current membership revocation')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: object/tenant/role checks and current membership revocation`. The tests verify allowed editing, cross-tenant refusal, viewer refusal, missing-object refusal, unchanged Beta data, and a subsequent denial after membership removal. Only the standard library is needed. HTTP authentication, PostgreSQL RLS, concurrent revocation, storage URLs, and model-tool integration remain untested.

An object's identifier locates it; a scoped relationship authorizes an action on it. Keep that distinction in the statement that actually reads or changes the protected state.

## Sources

- [OWASP: Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) — deny-by-default, per-request checks, and object/relationship-based decisions.
- [PostgreSQL 18: Row Security Policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) — RLS enforcement and privileged-role qualifications; not executed by this SQLite model.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — bound statements, transaction context, and returned rows.

Verified on: 2026-12-13

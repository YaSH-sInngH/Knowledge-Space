<a id="topic-4-10-4"></a>
# 4.10.4 Attempt cross-tenant reads and writes

Acme and Beta both call their first uploaded Guide document number 7. Alice can edit Acme's copy. She changes the tenant selector in her request to Beta and keeps the same document number. If the service trusts that selector, a perfectly valid login becomes a route into another customer's data.

This hypothetical drill makes the boundary from [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1) observable through HTTP. It reuses the server and client from [4.10.1](QA-4.10.1-concurrently-retry-an-order-request.md#topic-4-10-1), but the policy under test concerns document reads and edits. The earlier order endpoint remains a separate fixture with its own simplified purchaser mapping; this lesson does not claim that document-role revocation controls every inherited route.

## 4.10.4.1 Separate identity, selection, and permission

A credential identifies a subject, the actor making a request. A route such as `/tenants/beta/documents/7` selects an object. Membership records decide whether that subject may act on that tenant's object. Keeping these facts separate prevents a client-controlled selector from becoming evidence of authority.

Our synthetic credentials map `alice`, `bob`, and `reader` to subjects. Current database rows make Alice an editor in Acme, Bob an editor in Beta, and Reader a viewer in Acme. An editor may read and change a title; a viewer may read only. Neither role grants permission in another tenant.

```text
credential -> subject alice
route      -> tenant beta, document 7
database   -> alice has no beta membership
result     -> no document returned or changed
```

The diagram follows three independent inputs to a denied decision. Mapping a valid token directly to an unconditional document lookup would skip the database fact. A hidden field or `X-Tenant` header supplies another selector, not another permission.

Use two tenants with the same document ID because globally distinct fixture IDs can conceal a query that forgot to include tenant. Add Beta-only document 8 as well: testing only a shared number would leave uncertainty about access to foreign objects without a local counterpart.

## 4.10.4.2 Put the permission in the query that acts

For reads, the SQL joins documents to membership using the tenant and restricts the subject and allowed roles. The result is either an authorized title or no row. We do not load Beta's title and rely on later serialization to hide it.

For writes, a conditional update both selects the object and requires editor membership. This partial predicate contains the important relationship:

```sql
WHERE tenant=? AND id=? AND EXISTS (
  SELECT 1 FROM members WHERE subject=? AND tenant=?
  AND role='editor')
```

The first two parameters select Beta's document 7. The next two ask whether Alice currently has editor membership in Beta. They are bound separately even though the tenant value repeats. `EXISTS` is true when that subquery finds a matching membership. Since it finds none, the update changes zero rows; there is no point at which an unauthorized title is provisionally written and repaired later.

The handler starts `BEGIN IMMEDIATE` for edits, performs the conditional update, and commits before responding. In this SQLite harness that serializes writers, including membership deletions. Our explicit revocation test commits the membership deletion before issuing the next request. It does not establish a universal ordering policy for in-flight requests and revocations across production databases or caches. Read authorization is decided by the statement's view of current committed data, rather than a claim that a response can never overlap a later revocation.

Before SQL sees the selected document number, validate its representation and range. Python integers can grow beyond SQLite's signed 64-bit integer range. Our document IDs are positive, so the supported maximum is `2**63-1`, or `9223372036854775807`; `**` means exponentiation in Python. Require one to 19 ASCII decimal digits before conversion, then enforce the positive range. This prevents an oversized selector from reaching SQL and raising an unhandled binding error.

The relevant partial branch runs immediately after route parsing:

```python
tenant, document_id = parts[2], int(parts[4])
if not 1 <= document_id <= 2**63-1:
    return self.reply(404, {'error':'missing'})
```

The earlier route checks have already bounded the digit count, so `int` receives a short decimal string. An out-of-range selector returns the same 404 as an unknown document, for both reads and writes. A representable ID still has to pass the membership-scoped query; numeric validity supplies no authority.

We allow only the JSON field `title`, with a nonempty string of at most 80 characters. A body containing `tenant` is rejected rather than copied into the row. This prevents mass assignment: updating database attributes simply because the caller supplied fields with matching names. It also keeps the exercise focused on editing, rather than silently supporting document transfers that require checks on two parents.

## 4.10.4.3 Require denial without collateral changes

Save the following complete file as `tenant_drill.py` beside `order_drill.py`. Python 3.13 and the standard library suffice. Run `python tenant_drill.py`. It opens an isolated temporary database and a loopback HTTP server, with no production account access.

The first positive requests establish that each tenant can see its own document 7. Then Alice attacks Beta and Bob attacks Acme using both GET, the read method, and PATCH, the partial-update method. A viewer attempts a write, an unauthenticated request attempts a read, and a body attempts to change the tenant. The tests also send a misleading tenant header. Additional GET and PATCH cases cover zero, a negative selector, the largest supported integer as an absent document, the next integer beyond that limit, and a 100-digit selector. Each must return 404 and leave every document unchanged.

Our explicit disclosure policy returns the same HTTP 404 response, meaning no visible resource was found, for an absent document and for an unauthorized document. Missing credentials receive HTTP 401 with the bearer challenge supplied by the harness. A malformed update receives HTTP 400. A different application may distinguish permission denial using HTTP 403; choosing 404 here reduces one direct existence signal but does not prove that timing or every other observation is indistinguishable.

Before and after the denied batch, `documents` reads all rows as a test administrator. Equality proves that neither tenant was modified. That privileged inspection is part of the test, not an application endpoint accessible to Alice. A valid edit then changes only Acme's title, and a fixed expected snapshot verifies Beta's two titles remain intact. Positive checks matter: an implementation that denies everything can pass an exclusively negative security suite.

Finally, the test removes Alice's membership and repeats the read and write. Both must fail and leave the last authorized title untouched. This catches authorization cached indefinitely in a still-recognized credential.

```python file=tenant_drill.py
"""Real HTTP authorization checks against current fixture memberships."""
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from order_drill import Handler, connect, initialize, request, serve


def initialize_tenants(path):
    with closing(connect(path)) as db:
        db.executescript('''
        CREATE TABLE members(subject TEXT, tenant TEXT, role TEXT,
                             PRIMARY KEY(subject,tenant));
        INSERT INTO members VALUES ('alice','acme','editor'),
                                   ('bob','beta','editor'),
                                   ('reader','acme','viewer');
        CREATE TABLE documents(tenant TEXT, id INTEGER, title TEXT,
                               PRIMARY KEY(tenant,id));
        INSERT INTO documents VALUES ('acme',7,'Acme Guide'),
                                     ('beta',7,'Beta Guide'),
                                     ('beta',8,'Beta Plans');
        ''')


class Tenants(Handler):
    SUBJECTS = {'Bearer alice':'alice', 'Bearer bob':'bob',
                'Bearer reader':'reader'}

    def document(self, write=False):
        subject = self.SUBJECTS.get(self.headers.get('Authorization'))
        if subject is None:
            return self.reply(401, {'error':'credentials'})
        parts = urlsplit(self.path).path.split('/')
        if (len(parts) != 5 or parts[1] != 'tenants'
                or parts[3] != 'documents' or not parts[4].isascii()
                or not parts[4].isdigit() or len(parts[4]) > 19):
            return self.reply(404, {'error':'missing'})
        tenant, document_id = parts[2], int(parts[4])
        if not 1 <= document_id <= 2**63-1:
            return self.reply(404, {'error':'missing'})
        title = None
        if write:
            try:
                body = json.loads(self.raw())
                if (not isinstance(body,dict) or set(body) != {'title'}
                        or not isinstance(body['title'],str)
                        or not 1 <= len(body['title']) <= 80):
                    raise ValueError('fields')
                title = body['title']
            except (ValueError,UnicodeError):
                return self.reply(400, {'error':'body'})
        with closing(connect(self.server.path)) as db:
            if write:
                db.execute('BEGIN IMMEDIATE')
                changed = db.execute('''UPDATE documents SET title=?
                    WHERE tenant=? AND id=? AND EXISTS (
                      SELECT 1 FROM members WHERE subject=? AND tenant=?
                      AND role='editor')''',
                    (title,tenant,document_id,subject,tenant)).rowcount
                db.commit()
                if not changed:
                    return self.reply(404, {'error':'missing'})
                return self.reply(200, {'title':title})
            row = db.execute('''SELECT d.title FROM documents d
                JOIN members m ON m.tenant=d.tenant
                WHERE d.tenant=? AND d.id=? AND m.subject=?
                AND m.role IN ('viewer','editor')''',
                (tenant,document_id,subject)).fetchone()
        if row is None:
            return self.reply(404, {'error':'missing'})
        self.reply(200, {'title':row[0]})

    def do_GET(self):
        self.document()

    def do_PATCH(self):
        self.document(write=True)


def documents(path):
    with closing(connect(path)) as db:
        return db.execute('SELECT * FROM documents ORDER BY tenant,id').fetchall()


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'app.db'
        initialize(path)
        initialize_tenants(path)
        with serve(path,Tenants) as base:
            acme = '/tenants/acme/documents/7'
            beta = '/tenants/beta/documents/7'
            assert request(base,acme,method='GET') == (200,{'title':'Acme Guide'})
            assert request(base,beta,method='GET',token='bob') == (200,{'title':'Beta Guide'})
            before = documents(path)
            for actor,route in [('alice',beta),('bob',acme)]:
                assert request(base,route,method='GET',token=actor) == (404,{'error':'missing'})
                assert request(base,route,{'title':'stolen'},method='PATCH',token=actor)[0] == 404
            assert request(base,'/tenants/beta/documents/8',method='GET')[0] == 404
            assert request(base,acme,method='GET',token=None)[0] == 401
            assert request(base,acme,method='GET',token='reader')[0] == 200
            assert request(base,acme,{'title':'stolen'},method='PATCH',token='reader')[0] == 404
            assert request(base,acme,{'title':'stolen','tenant':'beta'},method='PATCH')[0] == 400
            assert request(base,beta,method='GET',extra={'X-Tenant':'acme'})[0] == 404
            for identifier in ('0','-1','9223372036854775807',
                               '9223372036854775808','9'*100):
                route = '/tenants/acme/documents/'+identifier
                assert request(base,route,method='GET') == (404,{'error':'missing'})
                assert request(base,route,{'title':'stolen'},method='PATCH') == (404,{'error':'missing'})
            assert documents(path) == before
            assert request(base,acme,{'title':'Revised'},method='PATCH') == (200,{'title':'Revised'})
            assert documents(path) == [('acme',7,'Revised'),('beta',7,'Beta Guide'),('beta',8,'Beta Plans')]
            with closing(connect(path)) as db:
                db.execute("DELETE FROM members WHERE subject='alice' AND tenant='acme'")
            before = documents(path)
            assert request(base,acme,method='GET')[0] == 404
            assert request(base,acme,{'title':'revoked'},method='PATCH')[0] == 404
            assert documents(path) == before
    print('tenant drill passed: scoped reads, writes, roles, revocation')


if __name__ == '__main__':
    main()
```

The saved implementation was executed successfully with Python 3.13.11 and SQLite 3.45.1. Expected output:

```text
tenant drill passed: scoped reads, writes, roles, revocation
```

The run exercises actual HTTP routing, the fixture subject mapping, current membership queries, and durable document state. It does not verify real token validation, PostgreSQL row-level security, object-store download URLs, search indexes, background jobs, or a model tool's separate access path. Those boundaries need the same kind of targeted tests in the system that implements them. The local server and synthetic tokens are testing scaffolding, not production security components.

## 4.10.4.4 Try transferring instead of editing

Suppose a feature request adds `tenant` to the accepted PATCH fields. Alice can edit Acme's document, so a developer permits moving it to Beta after checking only the old parent. Why is this insufficient, and what additional test would reveal the problem?

Editing an object in Acme does not grant permission to create or move an object into Beta. Require an authorized source action and an authorized destination action, preserve tenant-consistent relationships, and handle an existing destination document 7 explicitly. Add a transfer attempt from Alice to Beta, assert denial, and compare both tenants' complete snapshots. Do not merely assert that the original lookup succeeded.

For a smaller exercise, replace the read query with `SELECT title FROM documents WHERE id=?`. Predict which of the existing tests fails and why the result may depend on which row SQLite returns first. The correct query must encode tenant and membership; relying on insertion order cannot restore authorization.

A tenant boundary is a relationship checked at the action, not a label carried in the request. The strongest denial test observes both the caller's answer and the untouched data on the other side.

## Sources

- [OWASP: Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) — deny by default, check permissions on each request, enforce object relationships, and test authorization logic.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — the fixture's writer serialization and transaction boundaries; not a PostgreSQL authorization guarantee.
- [HTTP Semantics, RFC 9110, section 15.5.5](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.5) — the meaning of 404 and its permitted use to conceal a forbidden resource's existence.

- [SQLite: Datatypes, storage classes](https://www.sqlite.org/datatype3.html#storage_classes_and_datatypes) — SQLite integer representation, including its signed eight-byte limit; the fixture uses the positive part of that range for document IDs.

Verified on: 2026-12-13

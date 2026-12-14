<a id="topic-4-10-1"></a>
# 4.10.1 Concurrently retry an order request

Acme buys one Guide processing credit. Its browser times out, and eight retry attempts reach the service together. A successful HTTP response from every attempt would be reassuring only if the database still contained one purchase. Eight polite responses can conceal eight charges.

This hypothetical drill puts the identity rules from [4.7.3](QA-4.7.3-idempotency-key-scope-and-expiry.md#topic-4-7-3) behind a real local HTTP endpoint. Acme starts with 20 balance units; one Guide credit costs seven. The shared stock contains five credits. After eight copies of one purchase, Acme must have 13 units, stock must be four, and exactly one order and one delivery intent must exist. An intent is a durable instruction to perform later work; it is not proof that the work has finished.

## 4.10.1.1 Make the dangerous interleaving visible

The tempting implementation checks whether `k7` exists, creates an order if it does not, and finally records the key. Two handlers can both finish the check before either records its result:

```text
handler A: key absent ----- create order 1 --- record k7
handler B: key absent ----- create order 2 --- conflict
```

The late uniqueness conflict cannot undo a charge already committed elsewhere. We need the decision, balance change, stock change, order, saved response, and delivery intent to share one transaction. A transaction groups changes so that committing exposes the whole group and rolling back discards it.

Our SQLite fixture starts `BEGIN IMMEDIATE` before the lookup. SQLite permits one writer at a time; this statement obtains the write transaction before we decide whether a purchase is new. A second handler waits within the configured timeout, then sees the first handler's committed receipt. This is deliberately SQLite-specific coordination. A PostgreSQL implementation needs its own locking and conflict-handling design rather than a copied statement.

Each handler opens its own connection. Sharing a Python connection or putting a lock around the client would hide the database boundary we want to exercise. The HTTP server uses separate request threads, while the database arbitrates their writes.

## 4.10.1.2 Remember the purchase before answering

The endpoint implements only `create_order`, so its retained identity is `(tenant, key)` with the operation fixed by routing. Acme's `k7` and Beta's `k7` are independent. The tenant comes from a deliberately synthetic credential mapping in the harness, never from the JSON body. This fixture gives each tenant one purchasing identity; it does not establish safe replay permissions for a tenant containing different user roles.

Before touching SQL, validate the accepted fields. The body must contain only `sku` and `quantity`, the SKU must be `guide`, and quantity must be an actual integer between one and five. Python treats a Boolean as an integer subtype, so `type(quantity) is int` intentionally rejects `True`. Unknown fields, including caller-supplied prices or tenants, fail with HTTP 400, meaning the request is invalid.

The normalized meaning is `['guide', 1, 'price-v1']`. It remembers the validated quantity and the server's pricing policy. Compare meanings rather than raw JSON bytes: whitespace and object-key ordering do not change a purchase. In a larger service, this representation must include every accepted input that changes the obligation, and its versioning must survive deployments.

This partial branch from `accept` makes the replay decision before checking today's balance:

```python
if prior:
    db.commit()
    if prior[0] != meaning:
        return 409, {'error': 'key_conflict'}
    return 201, json.loads(prior[1])
```

`prior[0]` is the saved meaning; `prior[1]` is the saved receipt. HTTP 409 reports a conflict with the retained identity. HTTP 201 reports creation; here it is the stored historical creation response. Replaying that response does not create another order. Checking the wallet first would incorrectly reject a legitimate retry after the customer spent the remaining balance elsewhere.

For a new request, `UPDATE wallet ... WHERE balance>=?` subtracts seven only when funds exist. Its `rowcount` tells us whether a row changed. The stock update similarly requires enough units. Both changes remain provisional: if either update affects no row, `rollback()` discards both. Otherwise `lastrowid` captures the new order's database identity, which becomes the receipt's `order` and the delivery table's `order_id`.

The mutations begin with this partial fragment from `accept`:

```python
paid = db.execute('UPDATE wallet SET balance=balance-? '
                  'WHERE tenant=? AND balance>=?',
                  (7*quantity,tenant,7*quantity)).rowcount
```

For quantity one and tenant Acme, the three bound values are `(7, 'acme', 7)`. The predicate requires at least seven balance units; the assignment subtracts seven from that same row. If Acme has six, `paid` becomes zero. SQL parameters keep values separate from the SQL expression rather than interpolating caller text into a command.

Now add the stock decision and its rollback branch, another partial fragment:

```python
stocked = db.execute('UPDATE stock SET units=units-? '
                     'WHERE sku=? AND units>=?',
                     (quantity,'guide',quantity)).rowcount
if not paid or not stocked:
    db.rollback()
    return 409, {'error': 'unavailable'}
```

With stock zero and balance 20, `paid` is one and the provisional balance is 13, but `stocked` is zero. The condition therefore takes the rollback path, restoring 20 before returning. A plausible replacement of `rollback()` with `commit()` would charge for a rejected purchase. Only after both decisions succeed do we add the order, retained receipt, and delivery intent, then commit together.

Follow `k7` through those statements. Balance changes from 20 to 13, stock from five to four, order 1 appears, and delivery `(1, NULL)` records unfinished work. The receipt is serialized into the request row before commit. Later handlers read that row and skip every mutation. Keeping the identity row indefinitely is an intentional fixture policy; the expiration trade-off belongs to 4.7.3.

## 4.10.1.3 Send overlapping requests and inspect what survived

Use Python 3.13 with its standard library. Save the complete implementation below as `order_drill.py` in a scratch directory and run `python order_drill.py`. It binds only a loopback address and uses a temporary SQLite file. `ThreadingHTTPServer` is a test harness, not a production web server; the hard-coded bearer strings simulate authenticated identities and are not a security implementation.

`serve` is a context manager: entering starts the local server and yields its address; leaving shuts it down and joins its thread. Port zero lets the operating system choose an available port. `request` sends actual HTTP, catches HTTP error responses so tests can inspect them, and returns the status and decoded JSON. SQL connections are wrapped in `closing` because transaction completion alone does not close a connection.

The retry helper places eight client threads at a `Barrier`. A barrier waits until every participant arrives before releasing them. It increases overlap without guessing a sleep duration. It does not force a particular order of database statements, enumerate every possible schedule, or measure production capacity.

The first assertions compare all eight responses to the same fixed receipt, then independently inspect wallet, stock, orders, and delivery. A response-only assertion could pass even if the server accidentally created extra orders and returned a cached receipt. Conversely, counting orders alone could miss repeated balance deductions.

The remaining cases change one condition at a time. Quantity two under `k7` conflicts without mutation. Boolean quantity is rejected. Missing credentials receive HTTP 401, meaning authentication is required. Beta can use its own `k7`; Acme can make another legitimate purchase with `k8`. Acme then has six units, so `k9` must fail. The stock update executes provisionally in that path, but the rollback restores it: final stock stays two, rather than falling to one.

```python file=order_drill.py
"""Loopback-only correctness fixture; Python 3.13, standard library."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def connect(path):
    return sqlite3.connect(path, timeout=10, isolation_level=None)


def initialize(path):
    with closing(connect(path)) as db:
        db.executescript('''
        CREATE TABLE wallet(tenant TEXT PRIMARY KEY, balance INTEGER
                            NOT NULL CHECK(balance >= 0));
        INSERT INTO wallet VALUES ('acme',20),('beta',20);
        CREATE TABLE stock(sku TEXT PRIMARY KEY, units INTEGER
                           NOT NULL CHECK(units >= 0));
        INSERT INTO stock VALUES ('guide',5);
        CREATE TABLE orders(id INTEGER PRIMARY KEY, tenant TEXT NOT NULL,
                            quantity INTEGER NOT NULL);
        CREATE TABLE requests(tenant TEXT, key TEXT, meaning TEXT NOT NULL,
                              receipt TEXT NOT NULL, PRIMARY KEY(tenant,key));
        CREATE TABLE delivery(order_id INTEGER PRIMARY KEY,
                              provider_ref TEXT);
        ''')


def accept(path, tenant, key, body):
    if (not isinstance(body, dict) or set(body) != {'sku', 'quantity'}
            or body['sku'] != 'guide' or type(body['quantity']) is not int
            or not 1 <= body['quantity'] <= 5 or not key or len(key) > 80):
        return 400, {'error': 'invalid_order'}
    quantity = body['quantity']
    # Include the trusted price-policy version in the normalized meaning.
    meaning = json.dumps(['guide', quantity, 'price-v1'])
    with closing(connect(path)) as db:
        db.execute('BEGIN IMMEDIATE')
        try:
            prior = db.execute('SELECT meaning,receipt FROM requests '
                               'WHERE tenant=? AND key=?', (tenant,key)).fetchone()
            if prior:
                db.commit()
                if prior[0] != meaning:
                    return 409, {'error': 'key_conflict'}
                return 201, json.loads(prior[1])
            paid = db.execute('UPDATE wallet SET balance=balance-? '
                              'WHERE tenant=? AND balance>=?',
                              (7*quantity,tenant,7*quantity)).rowcount
            stocked = db.execute('UPDATE stock SET units=units-? '
                                 'WHERE sku=? AND units>=?',
                                 (quantity,'guide',quantity)).rowcount
            if not paid or not stocked:
                db.rollback()
                return 409, {'error': 'unavailable'}
            order = db.execute('INSERT INTO orders(tenant,quantity) VALUES (?,?)',
                               (tenant,quantity)).lastrowid
            receipt = {'order': order, 'quantity': quantity}
            db.execute('INSERT INTO requests VALUES (?,?,?,?)',
                       (tenant,key,meaning,json.dumps(receipt)))
            db.execute('INSERT INTO delivery VALUES (?,NULL)', (order,))
            db.commit()
            return 201, receipt
        except BaseException:
            db.rollback()
            raise


class Handler(BaseHTTPRequestHandler):
    # Synthetic credentials are a test seam, never production authentication.
    TOKENS = {'Bearer alice': 'acme', 'Bearer bob': 'beta'}

    def log_message(self, *args):
        pass

    def reply(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        if status == 401:
            self.send_header('WWW-Authenticate', 'Bearer')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def raw(self):
        length = int(self.headers.get('Content-Length', '0'))
        if not 0 < length <= 8192:
            raise ValueError('length')
        return self.rfile.read(length)

    def do_POST(self):
        if self.path != '/orders':
            return self.reply(404, {'error': 'missing'})
        tenant = self.TOKENS.get(self.headers.get('Authorization'))
        if tenant is None:
            return self.reply(401, {'error': 'credentials'})
        try:
            body = json.loads(self.raw())
        except (ValueError, UnicodeError):
            return self.reply(400, {'error': 'body'})
        self.reply(*accept(self.server.path, tenant,
                           self.headers.get('Idempotency-Key', ''), body))


@contextmanager
def serve(path, handler=Handler):
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    server.path = str(path)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def request(base, route, body=None, token='alice', key='k7', method='POST',
            extra=None, raw=None):
    headers = {'Content-Type': 'application/json', 'Idempotency-Key': key}
    if token is not None:
        headers['Authorization'] = f'Bearer {token}'
    headers.update(extra or {})
    data = raw if raw is not None else (
        json.dumps(body).encode() if body is not None else None)
    req = Request(base+route, data=data, headers=headers, method=method)
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response)


def concurrent_retry(base, count=8):
    start = Barrier(count)
    def send(_):
        start.wait(timeout=10)
        return request(base, '/orders', {'sku':'guide','quantity':1})
    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(send, range(count)))


def snapshot(path):
    with closing(connect(path)) as db:
        return {
            'wallet': db.execute('SELECT * FROM wallet ORDER BY tenant').fetchall(),
            'stock': db.execute('SELECT * FROM stock').fetchall(),
            'orders': db.execute('SELECT * FROM orders ORDER BY id').fetchall(),
            'delivery': db.execute('SELECT * FROM delivery ORDER BY order_id').fetchall(),
        }


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'app.db'
        initialize(path)
        with serve(path) as base:
            replies = concurrent_retry(base)
            assert replies == [(201, {'order':1,'quantity':1})]*8
            assert snapshot(path) == {
                'wallet':[('acme',13),('beta',20)], 'stock':[('guide',4)],
                'orders':[(1,'acme',1)], 'delivery':[(1,None)]}
            before = snapshot(path)
            assert request(base,'/orders',{'sku':'guide','quantity':2})[0] == 409
            assert request(base,'/orders',{'sku':'guide','quantity':True})[0] == 400
            assert request(base,'/orders',{'sku':'guide','quantity':1},token=None)[0] == 401
            assert snapshot(path) == before
            assert request(base,'/orders',{'sku':'guide','quantity':1},token='bob')[0] == 201
            assert request(base,'/orders',{'sku':'guide','quantity':1},key='k8')[0] == 201
            before = snapshot(path)
            assert request(base,'/orders',{'sku':'guide','quantity':1},key='k9')[0] == 409
            assert snapshot(path) == before
            assert before['wallet'] == [('acme',6),('beta',13)]
            assert before['stock'] == [('guide',2)]
    print('order drill passed: concurrent replay, conflict, scope, rollback')


if __name__ == '__main__':
    main()
```

The saved script was executed successfully with Python 3.13.11 and SQLite 3.45.1. Expected output is:

```text
order drill passed: concurrent replay, conflict, scope, rollback
```

The run establishes these observed outcomes for this fixture. It does not exercise database failover, a dropped response on the wire, a real authentication system, or a deployment's production database. We simulate a client unsure of the outcome by submitting the same identity repeatedly, rather than claiming to have severed an established connection.

## 4.10.1.4 Try breaking one boundary

Before changing the code, predict what happens if the replay lookup moves below the balance check. Then extend `main` to repeat Acme's original `k7` after `k8` has reduced its balance to six. What response and state should the test require?

The answer is the original `(201, {'order': 1, 'quantity': 1})`, with no changes to any snapshot field. This is a retry of an accepted purchase, not a request to spend another seven units. A funds check performed first would return 409 and break the retained response contract even though it avoided an extra charge.

For a second variation, purchase quantity five on a fresh database. Funds are insufficient, while stock is sufficient. Assert the entire initial snapshot is unchanged afterward. This catches code that rolls back the wallet decision but accidentally commits inventory consumption.

A retry test asks two questions together: did the caller recover its answer, and did the system avoid creating another obligation? The answer becomes convincing when independent durable state agrees with the responses.

## Sources

- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) — write serialization, `BEGIN IMMEDIATE`, commit, rollback, and possible busy failures; SQLite behavior rather than a portable SQL guarantee.
- [Python 3.13: http.server](https://docs.python.org/3.13/library/http.server.html) — threaded request handling and the module's production-use limitation.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — connection setup, parameter binding, cursor results, and connection lifecycle.

Verified on: 2026-12-13

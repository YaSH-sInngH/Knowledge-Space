<a id="topic-5-5-1"></a>
# 5.5.1 Tier 1 (first): URL shortener

Acme prints a small code on conference handouts linking to its public Guide manual. The manual moves the following week. Reprinting the handouts is impossible, so the link must name something more stable than the current destination. This design starts with one stored mapping, then follows what happens when links collide, creation replies disappear, and a popular link is disabled.

## 5.5.1.1 Give the printed name one durable meaning

A URL shortener stores an indirection: a short public code identifies a record that names a longer destination. The redirect endpoint reads that record and sends the client to its destination. The key product decision comes before any storage choice: can destinations change, and can a previously printed code ever be reused?

For this hypothetical service, codes are globally unique, destinations may be edited by an authorized tenant administrator, and disabled codes are never reassigned. Reassignment would let an old printed handout acquire an unrelated meaning. Public redirect access is separate from authenticated creation and editing. A hard-to-guess link is not an authorization mechanism for private Guide documents.

The external interface could be `POST /links`, `GET /s/{code}`, and an authorized update/disable operation. Creation takes a caller intent key as well as the destination. Its response contains the accepted code. A redirect returns a Location field identifying the destination; no page fetch by our server is needed merely to redirect a browser.

```text
create -> mapping database <- authorized edit
                 ^
                 |
visitor -> redirect lookup -> Location -> destination
```

A mutable mapping favors a temporary redirect policy such as HTTP 302 Found. Permanent redirects can persist in clients or intermediaries beyond the service's immediate control. Explicit cache directives still matter; choosing 302 alone is not an instant revocation protocol. HTTP method behavior also matters if requests beyond ordinary GET are allowed: 307 and 308 preserve methods under their defined semantics.

## 5.5.1.2 Estimate the read path before distributing ownership

Assume, for planning only, 100,000 links created daily and ten million redirects daily. That is about 1.16 creations and 116 redirects per second on average. A tenfold redirect peak is about 1,160 per second; one hot link may dominate independently of that average. If a retained mapping averages 300 bytes before database/index overhead, a year adds about 10.95 billion raw bytes. These are arithmetic inputs to capacity testing, not measured performance or a provider sizing claim.

Begin with an indexed database keyed by code and stateless redirect processes. Creation volume does not by itself justify sharding. A cache can offload a hot lookup, but every cached copy must respect the chosen destination-change and disable policy. If disable must apply immediately, a stale cached active mapping is unacceptable without an authoritative gate. If a bounded delay is acceptable, state and test that bound across all serving layers.

Keep analytics off the critical redirect transaction where possible. A click counter that writes synchronously on every redirect can make a read-heavy service write-heavy and create a hot row. An asynchronous analytics event trades immediate completeness for lower redirect coupling; record sampling, drops, and deduplication semantics honestly.

## 5.5.1.3 Derive allocation from the collision that can happen

A random code avoids a central numeric allocator, but randomness reduces collision probability rather than removing it. Use a database unique key as the final arbiter. The partial allocation step is:

```python
inserted = db.execute(
    'INSERT INTO links(code,tenant,destination) VALUES (?,?,?) '
    'ON CONFLICT(code) DO NOTHING', (code, tenant, destination)).rowcount
```

If zero rows were inserted, the candidate was already taken. Generate another candidate under a bounded attempt budget. Do not catch every database exception as a collision; storage failures and other constraint violations require different handling.

Nine random bytes provide 72 bits before URL-safe encoding. Under independent uniform generation, approximate collision probability after n allocations is `n(n-1)/(2*2^72)` when small. That estimate informs code length but never replaces uniqueness enforcement. The chosen length is illustrative, not a security recommendation for an access credential.

The test deliberately generates `taken` twice, then `fresh`. Observing that recovery is stronger than generating a few random strings and declaring collisions impossible. The destination is not unique: two deliberate links to the same manual may represent different campaigns.

## 5.5.1.4 Preserve the accepted code across request retries

Creation can commit and lose its reply. Store `(tenant, request key, original destination, accepted code)` with the mapping. A matching retry returns that code; changed meaning under the same key is a conflict. Later authorized retargeting changes the mapping, not the historical creation receipt. The receipt still identifies the same accepted link.

The fixture serializes SQLite writers with `BEGIN IMMEDIATE`. Its final primary keys preserve mapping and caller identity. [5.4.1](QA-5.4.1-idempotent-consumers-and-idempotency-keys.md#topic-5-4-1) explains the full acceptance and retention reasoning; a deployed PostgreSQL version should use the concurrency semantics of that engine rather than copy SQLite's transaction command.

## 5.5.1.5 Run a mapping lifecycle

Python 3.13 and standard-library SQLite are sufficient. The file is a callable storage fixture, not a public HTTP application. It deliberately allows only two synthetic HTTPS destination hosts; a general public shortener needs an explicit phishing, abuse, ownership, and URL-validation policy. Parsing a URL is not proof it is trustworthy.

Runnable file: [url_shortener.py](code/5.5.1/url_shortener.py). From `docs/sde`, run `python code/5.5.1/url_shortener.py`. The complete file is reproduced below.

```python file=url_shortener.py
"""Mapping allocation fixture, not a public redirect server."""
from contextlib import closing
from pathlib import Path
import secrets
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE links(code TEXT PRIMARY KEY NOT NULL, tenant TEXT NOT NULL,
                           destination TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE requests(tenant TEXT NOT NULL,key TEXT NOT NULL,destination TEXT,code TEXT,
                              PRIMARY KEY(tenant,key));
        ''')


def create(path, tenant, key, destination, generate=lambda: secrets.token_urlsafe(9)):
    if any(type(value) is not str or not value for value in (tenant,key,destination)):
        raise ValueError('nonempty identity and destination required')
    parsed = urlsplit(destination)
    if parsed.scheme != 'https' or parsed.hostname not in {'docs.acme.example', 'help.acme.example'} or parsed.port not in {None,443}:
        raise ValueError('destination outside this demonstration allowlist')
    if parsed.username or parsed.password or any(ord(c)<32 or ord(c)==127 for c in destination):
        raise ValueError('invalid destination')
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT destination,code FROM requests WHERE tenant=? AND key=?',
                               (tenant, key)).fetchone()
            if prior:
                if prior[0] != destination:
                    raise ValueError('key reused with a different destination')
                return prior[1]
            for _ in range(5):
                code = generate()
                inserted = db.execute('INSERT INTO links(code,tenant,destination) VALUES (?,?,?) '
                                      'ON CONFLICT(code) DO NOTHING', (code, tenant, destination)).rowcount
                if inserted:
                    db.execute('INSERT INTO requests VALUES (?,?,?,?)', (tenant, key, destination, code))
                    return code
            raise RuntimeError('allocation attempts exhausted')


def resolve(path, code):
    with closing(sqlite3.connect(path)) as db:
        row = db.execute('SELECT destination FROM links WHERE code=? AND active=1', (code,)).fetchone()
    return (404, None) if row is None else (302, row[0])


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'links.db'
        setup(path)
        old = 'https://docs.acme.example/guide/r1'
        first = create(path, 'Acme', 'request-1', old, generate=lambda: 'taken')
        candidates = iter(['taken', 'fresh'])
        second = create(path, 'Acme', 'request-2', old, generate=lambda: next(candidates))
        assert first == 'taken' and second == 'fresh'
        try:
            create(path,'Acme','request-1','https://help.acme.example/different')
        except ValueError:
            pass
        else:
            raise AssertionError('changed creation meaning was accepted')
        assert create(path, 'Acme', 'request-1', old) == first
        assert resolve(path, first) == (302, old)
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute('UPDATE links SET destination=? WHERE code=?',
                           ('https://help.acme.example/guide/r2', first))
        assert resolve(path, first) == (302, 'https://help.acme.example/guide/r2')
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute('UPDATE links SET active=0 WHERE code=?', (first,))
        assert resolve(path, first) == (404, None)
        assert resolve(path, 'unknown') == (404, None)
    print('collision retry, creation replay, redirect, retargeting, and disable passed')


if __name__ == '__main__':
    main()
```


The executed checks force a collision, replay one creation, resolve its original destination, edit that destination, disable the code, and reject an unknown code. State progresses from `taken -> old manual` to `taken -> new manual` and then to no active resolution. The historical creation key continues naming the same code rather than allocating another one.

Execution used CPython 3.13.11 and SQLite 3.45.1. No HTTP server, cache hierarchy, browser redirect cache, or load test was run. The SQL update in the test stands for an already-authorized administrative operation; the fixture does not implement its authentication layer.

## 5.5.1.6 Let changed requirements expose the next boundary

Custom aliases turn allocation into a user-visible claim: two tenants cannot both own the same public alias under this global namespace. A conflict should return a useful application response, not silently change the requested name. Tenant-scoped aliases require a tenant-qualified hostname or path in resolution so the public lookup remains unambiguous.

Previewing destinations introduces server-side fetching, a different security boundary from redirecting. That fetcher must control destinations, redirects, network egress, and response size to avoid reaching private infrastructure. Keep it isolated from the simple mapping path. Link deletion also needs retained disable state and an explicit cache policy; deleting and reusing codes can violate old printed references.

For recovery, back up mappings and test restoration. Asynchronous click analytics can be reconstructed only if its event history is retained; redirect availability should not depend on the analytics pipeline being healthy. Monitor unknown/disabled resolutions, allocation conflicts, origin lookup latency, and cache freshness separately.

## 5.5.1.7 Try the seemingly helpful optimization

A colleague proposes using a destination hash as the only creation identity. What happens when two campaign managers intentionally create different links to the same manual?

Their distinct intents collapse. A destination-derived candidate can be a design choice for content deduplication, but campaign identity and request idempotency remain separate requirements. Use a caller intent key and let separate accepted mappings share a destination.

For another exercise, permanently cache the redirect and then retarget the code. The server's new row cannot force every client to discard its old redirect immediately. Define the mutable-link cache contract before promising the printed code always follows the latest edit.

The printed code is valuable because its name survives changes behind it. Preserving that value requires more than a short string: allocation, replay, editing, caching, and retirement must all agree on what the name is allowed to mean.

## Sources

- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#name-302-found) — Redirect and method semantics; June 2022.
- [Python 3.13 secrets](https://docs.python.org/3.13/library/secrets.html) — URL-safe random byte tokens and distinction from simulation randomness.
- [PostgreSQL 18 INSERT](https://www.postgresql.org/docs/18/sql-insert.html) — Targeted conflict handling used when adapting allocation to PostgreSQL; the executed fixture uses SQLite.
- [Python 3.13 urllib.parse](https://docs.python.org/3.13/library/urllib.parse.html) — URL decomposition and documented validation limitations.

Verified on: 2026-12-15

<a id="topic-4-3-2"></a>
# 4.3.2 Refresh tokens

Alice is editing Guide when her two-minute access credential expires. Requiring a password every two minutes would interrupt ordinary work. Making that same credential valid for a month would give a thief a month of API access. Acme needs a way to renew short-lived access while retaining a server-side decision about whether renewal is still permitted.

This page covers [4.3.2](README.md#topic-4-3-2). Begin with [4.3.1](QA-4.3.1-sessions-vs-jwt.md#topic-4-3-1): a valid signed access token does not automatically consult current login state. We will build a local renewal-state model, then make competing refresh requests expose the failure that a sequential happy-path example hides. Acme and Alice remain hypothetical.

## 4.3.2.1 Give renewal a different credential

An access token is presented to the document API to request work. A refresh token is presented to the authorization service to obtain new access tokens. Those recipients and powers differ. The document API must not accept a refresh token as a document credential, even if both are strings or both happen to use the same serialization format.

Acme chooses opaque random refresh handles. The server records a digest, an account, a client application, an expiry, and whether renewal remains enabled. The client is the application requesting tokens, not necessarily the person using it. A refresh token is still valuable: stealing it may allow repeated acquisition of new access tokens. Store it using protections appropriate to the deployment; a browser backend can keep it server-side rather than exposing it to page scripts. A cookie-based refresh endpoint still needs CSRF defenses. Never send the handle in a URL or log it.

When a request arrives, the server first identifies its record, validates client binding and expiry, checks the account and grant policy, and only then issues new credentials. Our runnable model assumes the account remains enabled and grants remain unchanged; a real renewal service must evaluate those current conditions too. Knowing a public client's identifier is not client authentication. Confidential clients, which can protect credentials on a server, need their configured authentication at the token endpoint in addition to possession of a refresh handle.

Longer lifetime does not mean unlimited lifetime. Our family has one fixed absolute expiry. An idle-expiry extension could additionally track the last successful renewal, but should not accidentally move the absolute deadline forever. Dates and durations here are illustrative integer seconds supplied by the test.

## 4.3.2.2 Use rotation to leave evidence of reuse

Suppose Alice receives R0. If every refresh returns access while leaving R0 valid, Alice and a thief can both renew indefinitely without producing an obvious state conflict. Rotation replaces R0 with R1 after one successful use. Retaining the fact that R0 was consumed makes later reuse visible.

```text
family F: active
R0 unused -> consume R0 + create R1 -> R1 unused
R0 reused -> revoke family F
R1 presented -> reject because F is revoked
```

A token family groups the descendants of one renewal grant. Revoking this family need not revoke Alice's unrelated login on another device. Conversely, account suspension may require revoking all her families. The identity of the revocation target is part of the policy, not a detail that token randomness decides.

We retain consumed digests until their family can no longer authorize renewal. Deleting R0 immediately would turn its reuse into an unknown token, losing the connection to R1. Retention requires bounded storage and cleanup. Keeping raw bearer tokens is unnecessary for detecting this relationship.

The decisive transition has two writes: mark R0 used and insert R1. They must commit together. Marking R0 first and crashing before inserting R1 would strand Alice. Inserting R1 first without consuming R0 could create several valid successors. The database transaction must protect both the decision and its resulting state.

## 4.3.2.3 Let two clients arrive together

Our SQLite experiment starts `BEGIN IMMEDIATE`, which obtains the write transaction before reading token state. SQLite permits one writer at a time. The second connection waits, then observes what the first committed; it does not independently read “unused” and later overwrite that fact. This is a small reproducible serialization mechanism, not a design for a geographically distributed token service.

The schema has one `families` row for the shared expiry and revocation flag, and one `handles` row per generated digest, with a `used` flag and a family identifier. Their join lets an old handle find its current family state. The connection uses `isolation_level=None` so the driver does not begin an implicit transaction; the function explicitly owns BEGIN, commit, and rollback. The test's barrier makes each caller wait until both are ready, then releases them together. The construction fragments below occur inside that transaction:

```python
if used:
    db.execute('UPDATE families SET revoked=1 WHERE id=?', (family,))
    db.commit()
    return 'replay', None
```

Committing before returning matters. Raising an authentication exception inside a transaction wrapper that rolls back exceptions would undo the revocation we intended to preserve. The outward request would fail while the stolen family remained usable. Our function returns a status after the security state is durable; an HTTP adapter can then translate that status into the protocol's error response without exposing internal family details.

For the first legitimate use, the other path runs:

```python
new = secrets.token_urlsafe(32)
db.execute('UPDATE handles SET used=1 WHERE hash=?', (digest(raw),))
db.execute('INSERT INTO handles VALUES (?,?,0)', (digest(new), family))
db.commit()
```

`new` is the raw successor returned only after commit. The digest is what the server retains. If insertion fails, rollback restores R0 to unused. The full reference injects a failure at exactly this boundary and verifies that a later attempt can still rotate R0.

Now submit R0 from two connections. One returns `ok` with R1. The second sees used R0, returns `replay`, and revokes F. R1 then fails too. The winner's response does not promise its token will remain usable after another request changes server state. This strict policy sacrifices availability when legitimate requests race, because the server cannot reliably distinguish that race from a thief reusing a stolen handle.

## 4.3.2.4 Account for lost responses

A network interruption after commit can leave Alice holding only R0 while the server has already created R1. Retrying R0 looks like replay. Client-side single-flight renewal, meaning one in-progress refresh shared by concurrent callers, prevents many accidental duplicates but cannot eliminate every lost-response ambiguity.

A grace period that accepts R0 again is a different security policy. If each accepted replay generates another successor, it can create competing branches and extend the thief's access. A carefully designed retry protocol would need explicit request binding, bounded retention, and an analysis of which stolen evidence can reproduce the success. Do not add a delay and call it equivalent to strict one-time rotation.

OAuth's security best practice requires replay protection for refresh tokens issued to public clients through rotation or sender constraint. Sender constraint binds use to an additional cryptographic proof, such as a client's key, rather than possession of the token alone. It changes theft assumptions and deployment complexity; it is not the same as recording a client name. Our experiment implements rotation, not that alternative.

Revoking F stops later refreshes in this model. It does not erase already-issued access tokens from independent API verifiers. Immediate removal of that access needs the state check or other mechanism discussed in 4.3.1. Also distinguish an authorization-server revocation endpoint from simply deleting local browser storage: only the former can change the server's decision.

## 4.3.2.5 Run the transaction and replay checks

Save as `refresh.py` and run `python refresh.py`. Tested on CPython 3.13.11 and SQLite 3.45.1, standard library only. Each competing call opens its own database connection. A barrier releases the two callers together; the database serializes their writes. The temporary files are created and removed by the program. The schema is intentionally minimal: it has no account table, HTTP endpoint, client-secret validation, access-token minting, or cleanup worker.

```python file=refresh.py
import hashlib
import secrets
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def connect(path):
    return sqlite3.connect(path, isolation_level=None, timeout=5)


def setup(path):
    with closing(connect(path)) as db:
        db.executescript('''
        CREATE TABLE families (
            id TEXT PRIMARY KEY, subject TEXT NOT NULL,
            client TEXT NOT NULL, expires INTEGER NOT NULL,
            revoked INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE handles (
            hash BLOB PRIMARY KEY, family TEXT NOT NULL,
            used INTEGER NOT NULL DEFAULT 0);
        ''')
        family, raw = secrets.token_hex(16), secrets.token_urlsafe(32)
        db.execute('INSERT INTO families VALUES (?,?,?,?,0)',
                   (family, 'alice', 'web-client', 100))
        db.execute('INSERT INTO handles VALUES (?,?,0)', (digest(raw), family))
    return raw


def rotate(path, raw, client, now, fail=False):
    db = connect(path)
    try:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('''SELECT h.family,h.used,f.client,f.expires,f.revoked
            FROM handles h JOIN families f ON f.id=h.family
            WHERE h.hash=?''', (digest(raw),)).fetchone()
        if row is None:
            db.commit()
            return 'invalid', None
        family, used, owner, expires, revoked = row
        if owner != client or revoked or now >= expires:
            db.commit()
            return 'invalid', None
        if used:
            db.execute('UPDATE families SET revoked=1 WHERE id=?', (family,))
            db.commit()  # persist revocation before reporting replay
            return 'replay', None
        new = secrets.token_urlsafe(32)
        db.execute('UPDATE handles SET used=1 WHERE hash=?', (digest(raw),))
        if fail:
            raise RuntimeError('injected failure before successor insertion')
        db.execute('INSERT INTO handles VALUES (?,?,0)', (digest(new), family))
        db.commit()
        return 'ok', new
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def main():
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / 'tokens.db'
        original = setup(path)
        assert rotate(path, original, 'wrong-client', 1)[0] == 'invalid'
        try:
            rotate(path, original, 'web-client', 1, fail=True)
        except RuntimeError:
            pass
        else:
            raise AssertionError('failure was not injected')
        gate = Barrier(2)
        def contender():
            gate.wait(timeout=5)
            return rotate(path, original, 'web-client', 2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(contender) for _ in range(2)]
            results = [f.result(timeout=10) for f in futures]
        assert sorted(status for status, _ in results) == ['ok', 'replay']
        successor = next(raw for status, raw in results if status == 'ok')
        assert rotate(path, successor, 'web-client', 3)[0] == 'invalid'
        with closing(connect(path)) as db:
            assert db.execute('SELECT count(*) FROM handles').fetchone()[0] == 2
            assert db.execute('SELECT revoked FROM families').fetchone()[0] == 1
        path2 = Path(root) / 'expiry.db'
        expiring = setup(path2)
        assert rotate(path2, expiring, 'web-client', 100)[0] == 'invalid'
        assert rotate(path2, 'unknown', 'web-client', 1)[0] == 'invalid'
    print('rotation rollback, concurrent replay, family revocation, expiry passed')


if __name__ == '__main__':
    main()
```

The executed output was `rotation rollback, concurrent replay, family revocation, expiry passed`. The program verifies that an injected partial rotation rolls back, exactly one concurrent caller rotates R0, reuse revokes the family, the returned successor is subsequently rejected, and expired, unknown, and wrong-client handles fail. Internally different failure statuses explain the experiment; a real token endpoint should return its defined OAuth error without revealing unnecessary account or token existence information.

These checks establish behavior for local SQLite transactions and these threads. They do not verify a provider's refresh-token behavior, failover durability, device storage, or browser coordination. Database unavailability must not be translated into successful renewal; an operational failure should remain distinguishable internally from an invalid credential.

## 4.3.2.6 Try recovering without weakening the rule

**Exercise:** A teammate proposes deleting a used token's row after rotation to reduce storage. What security observation disappears? What is the earliest safe cleanup boundary under this lesson's policy?

**Explanation:** Reuse becomes indistinguishable from a random unknown handle, so the service cannot find and revoke its active family. Keep enough consumed-handle evidence while that family could still renew. After absolute expiry and any deliberate retention interval, cleanup can remove it because no descendant remains renewable under this policy.

**Implementation variation:** Add per-account suspension and separate logout-one-device from logout-all-devices. Test two independent families for Alice. Revoking the first must leave the second renewable; suspension must reject both. Put the account-policy read and rotation in a transaction with a stated concurrency relationship to suspension. Merely checking a cached Boolean before starting the transaction leaves a race you must explain.

A refresh token gives convenience a server-controlled continuation point. Rotation becomes useful only when the old token's history survives and the decision to revoke that history commits as reliably as the decision to issue its successor.

## Sources

- [RFC 9700, section 4.14: Refresh Token Protection](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14) — January 2025; replay detection, rotation, sender constraint, binding, and expiry considerations.
- [RFC 7009: OAuth 2.0 Token Revocation](https://www.rfc-editor.org/rfc/rfc7009.html) — August 2013; server-side token revocation and related-grant effects.
- [SQLite Transaction documentation](https://www.sqlite.org/lang_transaction.html) — write serialization and BEGIN IMMEDIATE behavior underlying the local experiment.
- [Python 3.13 sqlite3 documentation](https://docs.python.org/3.13/library/sqlite3.html) — explicit transaction control, parameter binding, and connection APIs used here.

Verified on: 2026-12-13

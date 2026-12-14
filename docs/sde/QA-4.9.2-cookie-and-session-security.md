<a id="topic-4-9-2"></a>
# 4.9.2 Cookie and session security

Alice signs in on a shared workstation. Closing the tab does not necessarily invalidate her server session, and a copied cookie can outlive the visible browser window. Acme needs to decide how long the credential remains usable, when it changes, and what the browser may do with it.

This hypothetical login develops [4.9.2](README.md#topic-4-9-2). [4.3.1](QA-4.3.1-sessions-vs-jwt.md#topic-4-3-1) introduced server sessions versus JWTs. Here we turn the server-session path into expiration, rotation, and cookie-emission decisions. Authentication itself is assumed successful before session issuance.

## 4.9.2.1 Make the cookie a reference, not the account record

A session is server-retained authenticated context. Its browser cookie contains an opaque random reference, not Alice's password, role configuration, or editable tenant authority. Anyone possessing a bearer session reference can generally act with its authority, so its secrecy matters even though it looks meaningless.

Generate a new unpredictable token with secrets.token_urlsafe(32), which requests 32 random bytes before URL-safe encoding. The fixture stores a SHA-256 digest instead of the raw token. This reduces exposure from a read of the session table for high-entropy tokens; hashing does not make a leaked browser cookie harmless or encrypt session metadata. Production session IDs must be bounded and validated at the HTTP boundary; this core accepts its own generated ASCII tokens.

## 4.9.2.2 Rotate the credential when authority changes

Accepting an attacker-selected pre-login ID after authentication allows session fixation: the attacker already knows the credential that later becomes privileged. Issue a fresh random token after login and relevant privilege changes. Delete the old matching session in the same transaction as inserting the replacement. The model does not reuse a caller's chosen value as the new token.

In issue, previous identifies the old token and subject restricts its deletion to the authenticated account. If insertion fails, the transaction rolls the deletion back too. The replacement is returned only after commit. Concurrent logout/login or session-transfer policies need their own rules; the basic in-memory checks do not prove them. The additional file-backed regression below verifies the specific overlapping-activity schedule; it does not establish a general distributed logout policy.

Logout must invalidate server state, not merely remove the current browser's copy. Cookie deletion must use the matching name/path/domain scope. A stolen copy can otherwise remain usable. Store session references outside URLs to avoid routine history, referrer, and log exposure.

## 4.9.2.3 Keep idle and absolute time separate

Idle expiry limits time since accepted activity; absolute expiry limits total lifetime regardless of activity. Our illustrative session starts at 100 with absolute expiry 400 and an idle allowance of 60 seconds. A request at 120 updates last to 120 but leaves expiry 400. At 180, the exact idle boundary is closed and the row is deleted.

```python
if now >= expires or now - last >= 60:
    db.execute('DELETE FROM sessions WHERE hash=?', (digest(token),))
    return None
```

The complete lookup explicitly executes BEGIN IMMEDIATE before reading. Under Python's default legacy SQLite transaction control, entering with db alone does not begin a transaction for SELECT. The explicit write transaction protects the loaded state through the decision and update; its context commits or rolls back on exit. The update additionally uses max(last,now), making the stored activity monotonic even if this assignment is reused elsewhere. Call this helper on a connection without an already-open transaction, or integrate its decision into an explicitly owned outer transaction. Once deletion commits, a clock reading of 179 cannot resurrect the expired credential. The model also refuses a clock earlier than recorded activity. Real distributed stores need a chosen time authority, transactional updates, and defined clock-skew behavior; a browser's clock is not that authority.

Activity can keep the session within idle limits but never slide its absolute expiry. These values are teaching choices, not general recommendations. Set policy according to risk, usability, reauthentication requirements, and the ability to revoke credentials across replicas and caches.

## 4.9.2.4 Give the browser narrower handling rules

Secure restricts cookie transmission to secure contexts under browser rules; it does not protect an already compromised endpoint. HttpOnly prevents ordinary script access through document.cookie, but an XSS payload can still make authenticated requests. SameSite restricts some cross-site cookie sending; it is additional protection rather than a complete CSRF policy.

The __Host- prefix requires Secure, Path=/, and no Domain attribute in supporting browsers. Omitting Domain avoids deliberately sharing this session with sibling hosts. Cookie paths are routing scope, not a security isolation boundary. The fixture emits those attributes with Python's SimpleCookie; it does not run a browser or establish HTTPS.

**Exercise:** Repeated activity occurs just before every idle deadline. Should the session survive past time 400? **Solution:** No; the independent absolute condition still rejects it. **Variation:** Delete only the browser cookie at logout. **Worked solution:** Test an independently copied token against the server. It remains accepted until server invalidation/expiry, proving why clearing one client's storage is insufficient. Revoke server state, then clear the correctly scoped cookie.

## 4.9.2.5 Check rotation and both expiration limits

Save `sessions.py` and run `python sessions.py`. This example was executed with CPython 3.13.11 and SQLite 3.45.1. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=sessions.py
import hashlib
from http.cookies import SimpleCookie
import secrets
import sqlite3
import tempfile
from pathlib import Path
from threading import Event, Thread


def digest(token):
    return hashlib.sha256(token.encode('ascii')).hexdigest()


def issue(db, subject, now, previous=None):
    token = secrets.token_urlsafe(32)
    with db:
        if previous is not None:
            db.execute('DELETE FROM sessions WHERE hash=? AND subject=?', (digest(previous), subject))
        db.execute('INSERT INTO sessions VALUES (?,?,?,?)', (digest(token), subject, now + 300, now))
    return token


def lookup(db, token, now):
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT subject,expires,last FROM sessions WHERE hash=?', (digest(token),)).fetchone()
        if row is None:
            return None
        subject, expires, last = row
        if now < last:
            return None  # fail closed on this clock anomaly
        if now >= expires or now - last >= 60:
            db.execute('DELETE FROM sessions WHERE hash=?', (digest(token),))
            return None
        db.execute('UPDATE sessions SET last=max(last,?) WHERE hash=?', (now, digest(token)))
    return subject


def cookie(token):
    jar = SimpleCookie(); jar['__Host-session'] = token
    item = jar['__Host-session']
    item['secure'] = True; item['httponly'] = True
    item['path'] = '/'; item['samesite'] = 'Lax'; item['max-age'] = 300
    return item.OutputString()


def overlapping_activity():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'sessions.db'
        with sqlite3.connect(path) as db:
            db.execute('CREATE TABLE sessions(hash TEXT PRIMARY KEY,subject TEXT,expires INTEGER,last INTEGER)')
            token = issue(db,'alice',100)
        older_read = Event(); release_older = Event(); newer_attempted = Event()
        results = []; errors = []
        class PausedConnection(sqlite3.Connection):
            def execute(self, statement, parameters=()):
                cursor = super().execute(statement,parameters)
                if statement.startswith('SELECT subject'):
                    assert self.in_transaction  # regression: the protected read must already own a transaction
                    older_read.set()
                    if not release_older.wait(5):
                        raise TimeoutError('test synchronization timeout')
                return cursor
        def older():
            try:
                with sqlite3.connect(path,timeout=5,factory=PausedConnection) as db:
                    results.append(lookup(db,token,150))
            except Exception as exc:
                errors.append(exc)
        def newer():
            try:
                with sqlite3.connect(path,timeout=5) as db:
                    newer_attempted.set()
                    results.append(lookup(db,token,155))
            except Exception as exc:
                errors.append(exc)
        a = Thread(target=older); b = Thread(target=newer)
        a.start()
        try:
            assert older_read.wait(5)
            b.start()
            assert newer_attempted.wait(5)
        finally:
            release_older.set()
            a.join(6)
            if b.ident is not None:
                b.join(6)
        assert not a.is_alive() and not b.is_alive() and not errors
        assert results == ['alice','alice']
        with sqlite3.connect(path) as db:
            assert db.execute('SELECT last FROM sessions').fetchone() == (155,)
            assert lookup(db,token,211) == 'alice'


def main():
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE sessions(hash TEXT PRIMARY KEY,subject TEXT,expires INTEGER,last INTEGER)')
        old = issue(db, 'alice', 100)
        assert lookup(db,old,120) == 'alice'
        new = issue(db,'alice',120,previous=old)
        assert old != new and lookup(db,old,121) is None
        assert lookup(db,new,180) is None  # exact idle boundary
        assert lookup(db,new,179) is None  # deleted expiry cannot resurrect
        token = issue(db,'alice',100)
        for now in (159,218,277,336,395):
            assert lookup(db,token,now) == 'alice'
        assert lookup(db,token,400) is None  # absolute lifetime never slides
        header = cookie(token)
        for flag in ('Secure','HttpOnly','SameSite=Lax','Path=/','Max-Age=300'):
            assert flag in header
        assert 'Domain=' not in header
    overlapping_activity()
    print('PASS: rotation, idle/absolute expiry, no resurrection, cookie attributes, overlapping activity')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: rotation, idle/absolute expiry, no resurrection, cookie attributes, overlapping activity`. Only the standard library is needed. The file-backed regression pauses the older request after its protected read, starts another connection for newer activity, then releases the first. It asserts last=155 and acceptance at 211; the older time cannot overwrite the newer activity. Thread events coordinate the schedule without relying on a sleep. Tests exercise server state and emitted strings; they do not establish browser enforcement, HTTPS, distributed concurrency, password verification, or middleware integration.

A session is authority with a lifetime, not just a browser convenience. Its server record and cookie handling must agree about when that authority starts, changes, and ends.

## Sources

- [OWASP: Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) — fixation, token lifecycle, idle/absolute expiry, and session handling.
- [MDN: Set-Cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie) — cookie attributes and __Host- prefix requirements; browser behavior is documented, not executed here.
- [Python 3.13: secrets](https://docs.python.org/3.13/library/secrets.html) and [http.cookies](https://docs.python.org/3.13/library/http.cookies.html) — random-token generation and emitted cookie syntax.

Verified on: 2026-12-13

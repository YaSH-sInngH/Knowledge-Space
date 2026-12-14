<a id="topic-4-9-9"></a>
# 4.9.9 Token expiry and revocation

Alice logs out, but a copied bearer token still reaches the document service. Its signature may remain valid and its expiry may be minutes away. The question is no longer whether the token was issued correctly; it is whether Acme can withdraw its authority before the originally promised end time.

This hypothetical credential incident develops [4.9.9](README.md#topic-4-9-9). [4.3.1](QA-4.3.1-sessions-vs-jwt.md#topic-4-3-1) established the difference between stored sessions and self-contained JWT claims. Here we model explicit revocation state and explain how that requirement changes verifier dependencies.

## 4.9.9.1 Validate the credential before applying its authority

For a JWT, decoding JSON is not verification. The verifier needs a trusted issuer/key source, an explicitly allowed algorithm, expected issuer and audience, required claims, temporal validation, and the intended token type/use. Do not let a header select an arbitrary algorithm or remote key location. A token valid for one service or purpose must not become a credential for another merely because both know the same issuer.

Expiry exp is the time after which a token must not be accepted; nbf can restrict when it becomes usable. Any permitted clock leeway deliberately changes the acceptance window and must be bounded and documented. A short lifetime reduces exposure but is not an immediate logout mechanism. The executable model below uses opaque server-stored tokens, not a handmade JWT verifier; JWT cryptography remains with maintained protocol libraries.

## 4.9.9.2 Give revocation an authoritative record

The fixture stores a token digest with subject, audience, one scope, issued time, expiry, issuance epoch, and revoked flag. Audience names the intended service. Scope names an allowed class of action; it does not identify every authorized document. Object-level authorization from [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1) still follows token acceptance.

The subject also has a current epoch, an integer generation for its credentials. Revoking one token sets its flag. Incrementing the subject epoch invalidates all tokens issued under earlier generations. This is useful for account-wide withdrawal, but every service claiming that guarantee must check the relevant current state. A JWT architecture can use analogous denylist or epoch lookups after cryptographic verification, at the cost of losing purely offline acceptance.

## 4.9.9.3 Trace the time and generation checks

A token issued at 100 expires at 160. At 159, a matching audience/scope can pass. At 160, check marks it revoked and returns no identity. Retaining that flag means a later clock reading of 159 does not resurrect the token. Time before its recorded issuance is refused too; these are conservative fixture choices rather than a complete distributed-time protocol.

```python
if revoked or not active or epoch!=current or now<issued or aud!=audience or granted!=scope:
    return None
```

This partial branch follows lookup and expiry handling. The token epoch is the generation retained at issuance; current is loaded from authoritative user state. Two tokens at epoch 0 can be revoked independently. After the user's current epoch becomes 1, both epoch-0 tokens fail even if their individual flags remain unchanged. A newly issued epoch-1 token can pass.

Follow two tokens issued at time 200. Both expire at 260 and carry epoch 0; the table evaluates them before that expiry unless stated otherwise:

| Retained token | Token epoch | Subject epoch | Revoked | Decision |
|---|---|---|---|---|
| First, before withdrawal | 0 | 0 | 0 | Accept matching audience/scope |
| First, individually revoked | 0 | 0 | 1 | Refuse |
| Second, still individually valid | 0 | 0 | 0 | Accept |
| Second, after account-wide epoch advance | 0 | 1 | 0 | Refuse generation mismatch |
| Replacement issued under epoch 1 | 1 | 1 | 0 | Accept while active and unexpired |
| Replacement after user becomes inactive | 1 | 1 | 0 | Refuse regardless of token epoch |

An expiry observation separately sets the token's revoked flag, so an earlier later-reported clock value cannot restore it. The epoch comparison invalidates older issuance generations without updating every token row. These are separate refusal causes rather than interchangeable names for one flag.

The single-connection test observes state committed before validation. It does not promise an already-running action stops instantly when another request revokes authority. Define the decision point, transaction isolation, and any operation-specific reauthorization requirement.

## 4.9.9.4 Choose propagation and refresh semantics honestly

A distributed verifier with a five-minute cache of revocation state cannot also promise universal immediate withdrawal. Bound cache lifetime, invalidate/push updates where required, and define outage behavior. Failing open on unavailable revocation state preserves availability by weakening the revocation guarantee; it is not an invisible optimization. Refresh-token rotation needs its own atomic family/reuse policy, as developed in [4.3.2](QA-4.3.2-refresh-tokens.md#topic-4-3-2).

OAuth token revocation is a protocol with endpoint/client semantics; RFC 7009 does not make every unrelated resource server instantly consult that endpoint. Short-lived access tokens, introspection, session stores, denylist state, and generation checks are different architectural choices. Removing a signing key can invalidate many tokens but is a broad key-management action, not a substitute for ordinary per-user logout.

**Exercise:** A locally verified JWT still has a valid signature after logout. Does that prove logout failed everywhere? **Solution:** It proves only that signature validity did not change. Acceptance depends on expiry and the verifier's configured revocation/session policy. **Variation:** Promise a ten-second revocation bound. **Worked solution:** Account for propagation, caches, clock tolerance, and outage policy at every accepting service; test a copied token before and after revocation through each actual verifier. A database row update alone does not establish that fleet-wide bound.

## 4.9.9.5 Exercise withdrawal and temporal decisions

Save `token_lifecycle.py` and run `python token_lifecycle.py`. This example was executed with CPython 3.13.11 and SQLite 3.45.1. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=token_lifecycle.py
import hashlib
import secrets
import sqlite3


def hashed(token):
    return hashlib.sha256(token.encode('ascii')).hexdigest()


def issue(db, subject, now):
    token = secrets.token_urlsafe(32)
    with db:
        epoch = db.execute('SELECT epoch FROM users WHERE subject=? AND active=1',(subject,)).fetchone()
        if epoch is None:
            raise PermissionError('inactive subject')
        db.execute('INSERT INTO tokens VALUES (?,?,?,?,?,?,?,0)',
                   (hashed(token),subject,epoch[0],'documents','document:read',now,now+60))
    return token


def check(db, token, audience, scope, now):
    with db:
        row = db.execute('''SELECT t.subject,t.epoch,t.audience,t.scope,t.issued,t.expires,t.revoked,u.epoch,u.active
            FROM tokens t JOIN users u ON u.subject=t.subject WHERE t.hash=?''',(hashed(token),)).fetchone()
        if row is None:
            return None
        subject,epoch,aud,granted,issued,expires,revoked,current,active = row
        if now >= expires:
            db.execute('UPDATE tokens SET revoked=1 WHERE hash=?',(hashed(token),))
            return None
        if revoked or not active or epoch!=current or now<issued or aud!=audience or granted!=scope:
            return None
    return subject


def main():
    with sqlite3.connect(':memory:') as db:
        db.executescript('''CREATE TABLE users(subject TEXT PRIMARY KEY,epoch INTEGER,active INTEGER);
            CREATE TABLE tokens(hash TEXT PRIMARY KEY,subject TEXT,epoch INTEGER,audience TEXT,scope TEXT,
                issued INTEGER,expires INTEGER,revoked INTEGER);
            INSERT INTO users VALUES ('alice',0,1);''')
        token=issue(db,'alice',100)
        assert check(db,token,'documents','document:read',159)=='alice'
        assert check(db,token,'billing','document:read',120) is None
        assert check(db,token,'documents','document:write',120) is None
        assert check(db,token,'documents','document:read',160) is None
        assert check(db,token,'documents','document:read',159) is None
        first,second=issue(db,'alice',200),issue(db,'alice',200)
        with db:
            db.execute('UPDATE tokens SET revoked=1 WHERE hash=?',(hashed(first),))
        assert check(db,first,'documents','document:read',201) is None
        assert check(db,second,'documents','document:read',201)=='alice'
        with db:
            db.execute("UPDATE users SET epoch=epoch+1 WHERE subject='alice'")
        assert check(db,second,'documents','document:read',202) is None
        current=issue(db,'alice',203)
        assert check(db,current,'documents','document:read',204)=='alice'
        with db:
            db.execute("UPDATE users SET active=0 WHERE subject='alice'")
        assert check(db,current,'documents','document:read',205) is None
        try:
            issue(db,'alice',206)
        except PermissionError:
            pass
        else:
            raise AssertionError('inactive user received a new token')
    print('PASS: audience/scope, exact expiry, retained revocation, per-token and subject-wide invalidation')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: audience/scope, exact expiry, retained revocation, per-token and subject-wide invalidation`. Only the standard library is needed. Authentication precedes issue, and subject/permissions are trusted configuration in the fixture. JWT signatures, OAuth endpoints, refresh-family handling, concurrent revocation, distributed caches, and fleet propagation were not tested.

A token's original validity and its current authority are separate decisions. State the withdrawal guarantee first, then make every accepting component consult the evidence that guarantee requires.

## Sources

- [RFC 8725: JSON Web Token Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html), February 2020 — algorithm, issuer/audience, and token-use verification requirements.
- [RFC 7519: JSON Web Token](https://www.rfc-editor.org/rfc/rfc7519.html), May 2015 — registered temporal claims and their semantics.
- [RFC 7009: OAuth 2.0 Token Revocation](https://www.rfc-editor.org/rfc/rfc7009.html), August 2013 — revocation protocol and propagation considerations.
- [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — executed opaque-token lifecycle persistence.

Verified on: 2026-12-13

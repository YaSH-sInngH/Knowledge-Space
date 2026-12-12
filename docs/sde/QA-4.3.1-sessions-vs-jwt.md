<a id="topic-4-3-1"></a>
# 4.3.1 Sessions vs JWT

Alice signs out of our hypothetical Acme document service. The browser forgets its credential, but a copied credential still opens Guide from another client. “Logout succeeded” described a change in the browser; it said nothing about what the server would accept afterward. We need to decide where the continuing permission to act as Alice lives.

This page covers [4.3.1](README.md#topic-4-3-1). It replaces the deliberately fake bearer map in [4.2.1](QA-4.2.1-fastapi-dependency-injection.md#topic-4-2-1) with two real credential mechanisms. Use [4.1.3](QA-4.1.3-headers-and-cors.md#topic-4-1-3) for browser origins and cookies. Authentication establishes a caller's identity; authorization decides whether that caller may perform a particular action. Neither mechanism below, by itself, grants access to every document.

## 4.3.1.1 Remember Alice without repeating her password

After a separate login process has verified Alice, the server can generate an unpredictable random string and remember which account it represents. This is an opaque session identifier: its characters reveal no account information, and the server must look it up. A session is the continuing authenticated interaction represented by that record. The identifier is a bearer credential when whoever possesses it can use it without another proof.

The first unsafe attempt uses `alice` as the identifier. Anyone who guesses the name can impersonate her. We instead generate 32 random bytes using Python's secrets module, then encode them for transport. That provides 256 bits of random input; it does not mean every textual character contains eight bits of randomness. The server stores a SHA-256 digest as the lookup key so a read-only leak of this table does not directly disclose usable raw identifiers. This is suitable for high-entropy random handles, not a replacement for a deliberately expensive password-hashing algorithm.

The reference uses a dataclass, a small Python record whose annotated fields become constructor arguments. `Session(subject, now, now)` therefore records the subject, creation time, and last-seen time in that order. `rows` maps handle digests to these records; `key` is a static method because hashing a handle does not depend on a particular store instance. The essential construction fragment is:

```python
raw = secrets.token_urlsafe(32)
self.rows[self.key(raw)] = Session(subject, now, now)
```

`subject` is the stable account identifier. `created` remembers the beginning of this session; `seen` remembers the last accepted activity. Keeping both lets Acme enforce an absolute lifetime even if someone keeps sending requests. A sliding idle timeout alone would let that activity keep a stolen credential alive indefinitely.

Suppose the teaching policy is ten seconds idle and thirty seconds absolute. Issue at zero, accept at nine, then check at nineteen. The last activity was ten seconds ago, so the session has expired. Alternatively, activity at nine, eighteen, and twenty-seven keeps the idle gap small, but a check at thirty still fails the absolute limit. These are illustrative short durations, not recommended production values.

```python
if now - row.seen >= self.idle or now - row.created >= self.absolute:
    self.rows.pop(key)
    return None
row.seen = now
return row.subject
```

This fragment belongs inside `resolve`. Updating `seen` before the checks would erase the idle gap before measuring it. A missing or expired record returns no identity; the web adapter should translate missing or invalid credentials to HTTP 401, meaning authentication is required or failed, with an appropriate authentication challenge.

## 4.3.1.2 Make logout a server decision

Deleting the server record makes subsequent lookups fail, even if the caller retained the raw string. Rotate the identifier after authentication and privilege changes: invalidate the previous handle and issue a new one. This prevents an attacker from arranging a known pre-login identifier and keeping it after the victim authenticates, a failure called session fixation. The simple reference assumes login was already verified; it does not implement password verification or anonymous-session migration.

```text
random handle -> digest lookup -> active record -> Alice
                                  |
logout deletes record ------------+
next lookup -> no identity
```

The server record creates a useful revocation point and an availability dependency. Multiple API workers need a shared, appropriately protected session store or deliberate routing and consistency rules. A Python dictionary in one worker cannot revoke a session in another. Concurrent touch, expiry, rotation, and deletion need an atomic store operation; our single-process sequential model does not demonstrate that distributed contract.

A browser often transports this handle in a cookie. Use HTTPS, Secure to restrict transport to secure connections, and HttpOnly to prevent ordinary JavaScript from reading the cookie. SameSite limits when browsers attach cookies to cross-site requests; choose its policy around actual login and navigation requirements. A `__Host-` cookie additionally requires Secure, Path=/, and no Domain attribute in supporting browsers, limiting cookie scope manipulation.

These controls solve different problems. HttpOnly does not stop malicious script already running in the page from making authenticated requests. Automatically attached cookies also create cross-site request forgery, or CSRF, concerns: another site may cause a browser to send a state-changing request with its existing cookie. Use the framework's CSRF protection and origin checks as appropriate; SameSite and CORS are not interchangeable with those checks. CORS controls script access to responses, as 4.1.3 demonstrated. Never put a reusable session credential in a URL or application log.

## 4.3.1.3 Let another service verify a claim

Now Acme adds an independently deployed document API. Looking up every session centrally is possible, but the team wants this API to validate short-lived credentials locally. A JSON Web Token, JWT, carries claims: statements such as “the issuer identifies this subject for this audience until this time.” JWT is a format, not a complete login or logout protocol.

For the signed form used here, three dot-separated pieces carry a header, a payload, and a signature. Encoding makes the first two portable; it does not hide them. A signature detects modification and establishes that the holder of the signing key produced the signed bytes. Encryption, which protects confidentiality, is a separate mechanism. Do not put secrets in a readable signed payload.

Our issuer signs with an RSA private key using RS256, an RSA signature algorithm with SHA-256. The document API receives only the public key; it can verify signatures without acquiring the ability to mint tokens. A shared-secret algorithm can also authenticate tokens, but every service holding that shared verification secret can sign them. That changes the consequences of a compromised verifier.

The API must enforce its own validation policy. `iss` identifies the issuer, `aud` the intended audience, `sub` the subject, `exp` the expiry time, `nbf` the earliest acceptance time, and `iat` the issue time. Numeric times use seconds from the Unix epoch. Requiring a claim's presence and validating its value are separate operations. An application's profile must specify both.

```python
result = jwt.decode_complete(
    token, public, algorithms=['RS256'], issuer=ISSUER,
    audience=AUDIENCE,
    options={'require': ['sub', 'iss', 'aud', 'iat', 'nbf', 'exp', 'use']})
```

This is a construction fragment from the reference. The allowed algorithm and public key come from trusted configuration, never from a token's request to use some other algorithm. After library verification, we also require our custom `documents-access+jwt` header type and `use='access'`. These are this example's private application profile, not a claim to implement a standardized access-token profile. Purpose separation prevents a correctly signed token intended for a different use from becoming an API credential.

If an issuer rotates keys, select only among keys belonging to the configured trusted issuer, with a bounded cache and a deliberate overlap policy. A token's key identifier may help select a configured key; it must not authorize fetching an arbitrary URL supplied by an attacker. Replacing a trusted public key with an untrusted one would make impeccable signature mathematics verify the wrong authority.

## 4.3.1.4 Follow the copied credential after logout

A correctly signed token can remain acceptable until expiry even after the browser logs out. Our verifier performs no session lookup, so it cannot discover that a session record was removed. “Stateless verification” means the local acceptance decision uses the token and configured trust material; it does not mean the whole identity system has no state.

| Decision | Opaque server session | Locally verified signed JWT |
|---|---|---|
| Where identity data comes from | Server record | Verified claims |
| Revoke one login promptly | Remove or disable record | Add a state check or another revocation mechanism |
| Store unavailable | Lookup may fail | Local verification may continue with trusted cached keys |
| Permission changes | Can consult current state | Embedded permissions can remain stale |

A JWT can be transported in a cookie, and an opaque credential can be sent in an Authorization header. Cookie versus header is a transport decision, separate from opaque lookup versus signed claims. Both credentials can be stolen; short expiry bounds one exposure window but does not prevent theft.

For high-consequence actions, Acme may check current account status, membership, or a session version even when the access token is valid. That restores a state dependency intentionally. Returning HTTP 403 means an authenticated caller lacks permission; choosing HTTP 404 to conceal an inaccessible object's existence is a separate application policy. Token validity alone cannot answer either object-level question.

## 4.3.1.5 Run the two acceptance paths

Save the following as `credentials.py`. Tested with CPython 3.13.11, PyJWT 2.15.1, and cryptography 51.0.1. Install the exact dependencies with `python -m pip install 'PyJWT[crypto]==2.15.1' 'cryptography==51.0.1'`, then run `python credentials.py`. The RSA key exists only for this process; production signing keys require protected storage, distribution, and rotation. The session clock is injected for deterministic checks; the token library checks actual wall-clock time.

```python file=credentials.py
import hashlib
import secrets
import time
from dataclasses import dataclass

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa


@dataclass
class Session:
    subject: str
    created: int
    seen: int


class Sessions:
    def __init__(self, clock, idle=10, absolute=30):
        self.clock, self.idle, self.absolute = clock, idle, absolute
        self.rows = {}

    @staticmethod
    def key(raw):
        return hashlib.sha256(raw.encode()).digest()

    def issue(self, subject):
        raw = secrets.token_urlsafe(32)
        now = self.clock()
        self.rows[self.key(raw)] = Session(subject, now, now)
        return raw

    def revoke(self, raw):
        self.rows.pop(self.key(raw), None)

    def resolve(self, raw):
        key = self.key(raw)
        row = self.rows.get(key)
        now = self.clock()
        if row is None:
            return None
        if now - row.seen >= self.idle or now - row.created >= self.absolute:
            self.rows.pop(key)
            return None
        row.seen = now
        return row.subject


private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
public = private.public_key()
ISSUER, AUDIENCE = 'textbook-issuer', 'documents-api'


def mint(subject, **changes):
    now = int(time.time())
    claims = dict(sub=subject, iss=ISSUER, aud=AUDIENCE,
                  iat=now, nbf=now, exp=now + 120, use='access')
    claims.update(changes)
    return jwt.encode(claims, private, algorithm='RS256',
                      headers={'typ': 'documents-access+jwt'})


def verify(token):
    result = jwt.decode_complete(
        token, public, algorithms=['RS256'], issuer=ISSUER,
        audience=AUDIENCE,
        options={'require': ['sub', 'iss', 'aud', 'iat', 'nbf', 'exp', 'use']})
    claims = result['payload']
    if (result['header'].get('typ') != 'documents-access+jwt'
            or claims['use'] != 'access' or not claims['sub']):
        raise jwt.InvalidTokenError('wrong token purpose or subject')
    return claims['sub']


def rejected(token):
    try:
        verify(token)
    except jwt.InvalidTokenError:
        return
    raise AssertionError('invalid credential accepted')


def main():
    tick = [0]
    sessions = Sessions(lambda: tick[0])
    raw = sessions.issue('alice')
    tick[0] = 9
    assert sessions.resolve(raw) == 'alice'
    tick[0] = 19
    assert sessions.resolve(raw) is None  # idle boundary
    tick[0] = 0
    active = sessions.issue('alice')
    for t in (9, 18, 27):
        tick[0] = t
        assert sessions.resolve(active) == 'alice'
    tick[0] = 30
    assert sessions.resolve(active) is None  # absolute boundary
    tick[0] = 31
    old = sessions.issue('alice')
    sessions.revoke(old)
    new = sessions.issue('alice')
    assert sessions.resolve(old) is None
    assert sessions.resolve(new) == 'alice'
    token = mint('alice')
    assert verify(token) == 'alice'
    sessions.revoke(new)
    assert verify(token) == 'alice'  # no session lookup in verify
    rejected(mint('alice', aud='different-api'))
    rejected(mint('alice', iss='different-issuer'))
    rejected(mint('alice', exp=int(time.time()) - 1))
    rejected(mint('alice', use='refresh'))
    rejected(mint('alice', nbf=int(time.time()) + 60))
    rejected(mint(''))
    payload = jwt.decode(token, public, algorithms=['RS256'],
                         audience=AUDIENCE, issuer=ISSUER)
    rejected(jwt.encode(payload, private, algorithm='RS256', headers={'typ': 'JWT'}))
    payload.pop('exp')
    rejected(jwt.encode(payload, private, algorithm='RS256',
                        headers={'typ': 'documents-access+jwt'}))
    parts = token.split('.')
    parts[1] = parts[1][:-1] + ('A' if parts[1][-1] != 'A' else 'B')
    rejected('.'.join(parts))
    wrong = jwt.encode({'sub': 'alice'}, 'x' * 32, algorithm='HS256')
    rejected(wrong)
    print('session expiry/rotation and JWT rejection checks passed')


if __name__ == '__main__':
    main()
```

The executed result was `session expiry/rotation and JWT rejection checks passed`. The assertions exercise idle and absolute boundaries, old-handle rejection, logout, a modified payload, an unapproved algorithm, and wrong issuer, audience, purpose, expiry, and not-before time. The last logout comparison deliberately leaves a valid JWT acceptable, demonstrating exactly which state the verifier does not consult. It is not a browser-cookie, multi-worker store, key-rotation, or production identity-provider test.

## 4.3.1.6 Try changing the revocation requirement

**Exercise:** Alice's read-only token lasts two minutes, but account suspension must stop exports immediately. Would changing its lifetime to ten seconds meet the requirement? Propose where the export check belongs and what happens if its dependency is unavailable.

**Explanation:** Ten seconds still permits a nonzero interval after suspension. Check current account status and export permission at the server-side export boundary, using a shared authority with an explicit freshness contract. If that authority is unavailable, a sensitive export should fail closed: do not grant permission because a check failed. Define how already-running exports are canceled or prevented from releasing results; checking only at request entry cannot undo completed work.

**Implementation variation:** Add a session version to the account record and token, then reject a token whose version differs. Test one device logout separately from all-device logout. A per-account version naturally revokes all tokens for that account, so one-device revocation needs a session identity or another more specific record. Explain the extra read and consistency guarantee before calling this immediate revocation.

The important question is where the server can still change its mind after issuing a credential. A session lookup and a signed claim place that decision in different locations; a sound design chooses that location from the consequence of accepting stale authority.

## Sources

- [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) — identifier generation, lifecycle, renewal, expiry, and cookie protections.
- [RFC 7519: JSON Web Token](https://www.rfc-editor.org/rfc/rfc7519.html) — May 2015; claims and signed versus encrypted token representations.
- [RFC 8725: JSON Web Token Best Current Practices](https://www.rfc-editor.org/rfc/rfc8725.html) — February 2020; algorithm restrictions, issuer/audience validation, and separation of token uses.
- [PyJWT API Reference](https://pyjwt.readthedocs.io/en/stable/api.html) — documentation identifying version 2.15.1 when checked; decode requirements, validation options, and algorithm configuration used in the executed example.

Verified on: 2026-12-13

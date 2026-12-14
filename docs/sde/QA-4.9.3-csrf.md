<a id="topic-4-9-3"></a>
# 4.9.3 CSRF

Alice is signed in to Acme. She opens another page that submits a form to Acme's rename endpoint. Her browser may attach Acme's cookie even though she did not intend to rename Guide. The server sees a valid session but has not established that this state-changing request came through Acme's trusted interaction.

This hypothetical request develops [4.9.3](README.md#topic-4-9-3). Cross-site request forgery, CSRF, exploits automatically attached browser credentials to induce an unwanted action. Build on [4.9.2](QA-4.9.2-cookie-and-session-security.md#topic-4-9-2) for cookie handling and [4.1.3](QA-4.1.3-headers-and-cors.md#topic-4-1-3) for origins/CORS. Object authorization remains necessary after this request-intent check.

## 4.9.3.1 Distinguish sending a request from reading its response

A malicious page does not always need to read the result. A cross-site HTML form can cause a state-changing request even when the same-origin policy prevents its script from inspecting the response. CORS principally controls browser access to cross-origin responses and preflighted requests; it is not a general guarantee that no credentialed request can be sent.

An origin consists of scheme, host, and port. A site used by SameSite is a different browser concept; sibling subdomains can be same-site yet different-origin. Therefore a risky sibling host cannot be dismissed merely because the session cookie is SameSite. Keep GET/HEAD free of business mutations rather than expecting a token to rescue a destructive navigation.

## 4.9.3.2 Bind an unpredictable token to the actual session

A synchronizer token is an unpredictable value retained with the server session and exposed to legitimate pages through a controlled response. For a mutation, the browser application sends that token in an explicit field or header; the server compares it with this session's retained value. A token copied from another session must not pass.

In the fixture, alice and other are independently generated with secrets.token_urlsafe(32). Expected is trusted session state; submitted is untrusted request data. hmac.compare_digest performs the comparison without ordinary early-exit string equality. The adapter bounds the header and rejects non-ASCII values before using its ASCII token profile. Never place the token in URLs or ordinary logs. A static application-wide value would be guessable or shareable across users and would not establish this session binding.

## 4.9.3.3 Check a declared browser endpoint policy

This POST-only browser endpoint additionally requires an exact trusted Origin. It rejects missing Origin rather than silently assuming same-origin. That is a deliberate narrow policy: a production application supporting clients without Origin needs a carefully specified alternative, such as a validated Referer fallback under its documented rules, or a separately authenticated non-browser API. Do not disable the check on arbitrary header absence.

```python
if method != 'POST' or origin != ORIGIN:
    return False
```

This partial branch comes before token comparison. Alice's valid token with a hostile origin is denied. A trusted origin with another session's token is denied too. Both conditions must hold before the mutation is called. Origin is compared against server configuration, not an untrusted Host or arbitrary forwarded header. Establish that the configured proxy supplies trustworthy external origin information.

A custom-header/JSON-only policy can add useful browser barriers, but it depends on content-type enforcement and restrictive CORS configuration. Avoid alternate form endpoints that bypass it. SameSite=Lax/Strict can reduce cookie attachment but needs product-compatible navigation behavior. SameSite=None requires other robust protections. None of these checks authenticates a webhook sender.

## 4.9.3.4 Consider the attacker already inside the origin

XSS can execute script in Acme's origin, read an exposed synchronizer token, or send allowed requests. CSRF tokens do not cure XSS, and HttpOnly alone does not stop that script from acting through the browser's session. Sensitive actions may also need fresh authentication and explicit user confirmation, but those do not replace baseline CSRF protection.

**Exercise:** CORS denies a malicious page permission to read the rename response. Can the rename still happen? **Solution:** Yes, for a request shape the browser can send without a permitted preflight. Verify intent before mutation, regardless of whether the response is readable.

**Variation:** A mobile API uses explicit Authorization bearer headers rather than browser-ambient cookies. **Worked solution:** Analyze how credentials are attached before applying this browser model. An arbitrary page cannot simply read a separately protected mobile token. If the same route also accepts cookies, the cookie path still needs its declared CSRF policy. Test both authentication modes instead of assuming one eliminates the other's exposure.

## 4.9.3.5 Exercise the request-intent decision

Save `csrf.py` and run `python csrf.py`. This example was executed with CPython 3.13.11. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=csrf.py
import hmac
import secrets


ORIGIN = 'https://app.example'


def permit(method, origin, expected, submitted):
    # Called after a valid session lookup for this POST-only browser endpoint.
    if method != 'POST' or origin != ORIGIN:
        return False
    if type(submitted) is not str or not 1 <= len(submitted) <= 128 or not submitted.isascii():
        return False
    return hmac.compare_digest(expected, submitted)


def main():
    alice = secrets.token_urlsafe(32)
    other = secrets.token_urlsafe(32)
    changes = []
    def submit(method='POST', origin=ORIGIN, token=alice):
        if not permit(method,origin,alice,token):
            return 403
        changes.append('renamed')
        return 204
    assert submit() == 204
    for origin,token in [('https://evil.example',alice),(None,alice),(ORIGIN,None),(ORIGIN,other),(ORIGIN,'é')]:
        assert submit(origin=origin,token=token) == 403
    assert submit(method='GET') == 403
    assert changes == ['renamed']
    print('PASS: exact Origin, session-bound token, missing/non-ASCII denial, no rejected mutation')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: exact Origin, session-bound token, missing/non-ASCII denial, no rejected mutation`. Only the standard library is needed. This is an application decision model: it does not run a browser, parse real duplicate headers, configure CORS, verify proxy trust, or implement authentication. Production tests must exercise actual cookies, forms, preflights, and alternate routes.

A browser session establishes identity, not intent for every action another page can induce. Require the evidence your endpoint contract promises before allowing the side effect.

## Sources

- [OWASP: Cross-Site Request Forgery Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) — synchronizer tokens, Origin/Referer checks, SameSite, and custom-header qualifications.
- [MDN: Set-Cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie) — SameSite and browser cookie handling.
- [Python 3.13: hmac](https://docs.python.org/3.13/library/hmac.html) — compare_digest behavior and argument restrictions.

Verified on: 2026-12-13

<a id="topic-4-3-3"></a>
# 4.3.3 OAuth2

Alice wants an external editor to read Guide from Acme. Giving that editor her Acme password would let it impersonate her well beyond this task, and changing the password would disrupt every other login. We need Alice to delegate a limited ability without giving the editor the credential that establishes her full identity.

This page covers [4.3.3](README.md#topic-4-3-3), using [4.3.1](QA-4.3.1-sessions-vs-jwt.md#topic-4-3-1) for credential validation and [4.3.2](QA-4.3.2-refresh-tokens.md#topic-4-3-2) for renewal. OAuth 2.0 is an authorization framework for delegated access. OpenID Connect, OIDC, adds an interoperable identity layer for login. The two cooperate, but access delegation alone does not specify the identity assertions a login client needs.

## 4.3.3.1 Give each participant one job

Alice is the resource owner, the person able to authorize access to her protected resource. The editor is the client application. Acme's authorization server authenticates Alice and decides what delegation to grant; its resource server is the document API that accepts access tokens. One organization may run both servers, but their acceptance decisions remain distinct.

The editor requests a scope such as `documents:read`. A scope is a named boundary on delegated authority, not proof that Alice can read every document or a promise that the server will grant the whole request. The authorization server must apply policy and any required consent. The API then checks both the token's permitted operation and current object-level authorization. An attacker cannot acquire access to Beta's private document merely because an Acme token contains a broadly named read scope.

An authorization code is a short-lived intermediate credential exchanged for tokens. Keeping access tokens out of the browser redirect reduces one exposure path, but the code itself still needs protection. Our recommended flow is authorization code with Proof Key for Code Exchange, PKCE, using its S256 method. PKCE binds redemption to a secret created for this authorization attempt.

```text
editor -> browser -> authorization server
                        |
                  Alice authenticates
                  delegation approved
                        |
editor callback <- browser redirect with code
      |
      +-> token endpoint: code + verifier
      |
      +-> document API: access token
```

The browser carries the authorization interaction; the token endpoint performs a separate exchange. HTTPS protects transport in a real deployment. The diagram does not imply that a browser redirect authenticates whichever application receives it or that Alice's password travels through the editor.

## 4.3.3.2 Make an intercepted code insufficient

Before redirecting, the editor generates a random code verifier and computes its challenge. With S256, the challenge is SHA-256 of the verifier's ASCII bytes, encoded with URL-safe Base64 and with trailing padding removed. The challenge travels with the authorization request; the verifier stays with the initiating client transaction until redemption.

This complete helper appears again in the runnable reference:

```python
def challenge(verifier):
    return base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode()
```

`digest()` returns hash bytes. `urlsafe_b64encode` gives those bytes a transport-friendly representation, and `rstrip(b'=')` removes Base64 padding as required by this method. Hashing an arbitrary password is not what provides the protection: the verifier must have sufficient unpredictable randomness. Our generated 32-byte URL-safe verifier is 43 characters long, within PKCE's allowed length.

Suppose the editor starts with verifier V and sends challenge H(V). Acme records that challenge with the code. A thief who sees the code and H(V) cannot redeem it merely by presenting H(V) as the verifier: the server would compute H(H(V)), which does not match. The legitimate editor submits V; recomputation matches the recorded value. The test includes the RFC's published S256 input/output pair as well as a wrong-verifier denial.

The model's redemption path performs this check while holding the code-store lock:

```python
if not secrets.compare_digest(grant.challenge, challenge(verifier)):
    raise ValueError('invalid grant')
```

This partial fragment shows only the proof comparison; the reference combines it with client, redirect, and expiry checks. `compare_digest` compares the two challenge strings without a content-dependent early exit. Only after all checks pass does `del self.codes[key]` consume the code. Keeping lookup, checks, and deletion under one lock prevents two threads from redeeming the same stored grant. A real authorization server needs the corresponding atomic shared-store operation, not this process-local lock.

PKCE does not establish that a server application is the registered confidential client. Such a client also authenticates at the token endpoint using its configured mechanism. A public client, such as a distributed native application that cannot keep a shared embedded secret confidential, must not treat that embedded string as strong client authentication. PKCE protects an authorization attempt without pretending to solve that storage problem.

## 4.3.3.3 Return to the transaction that actually began

A correct code can still arrive at the wrong browser session. The client therefore remembers the expected authorization transaction, including a fresh unpredictable `state` value, the initiating browser session, the expected issuer, and the verifier. The callback must match that transaction before performing the exchange. State is a correlation and request-binding value, not a reusable user identity.

Our model keeps a transaction under its state key and checks the browser and issuer before deleting it:

```python
tx = self.pending.get(state)
if (tx is None or tx.browser != browser or tx.issuer != issuer
        or now >= tx.expires):
    raise ValueError('invalid authorization transaction')
del self.pending[state]
return tx.verifier
```

This is a fragment from `Client.callback`. An attacker cannot start an unrelated transaction and use its state in Alice's session. A transaction with an unexpected issuer also fails: confusing responses from different authorization servers can otherwise make the client exchange credentials with the wrong authority. The fixture supplies browser and issuer values directly; a real implementation must obtain them from protected session state and the protocol's validated issuer information, not from arbitrary user assertions.

The model consumes a valid callback before exchange. If exchange subsequently fails, it requires a fresh authorization attempt instead of making the callback reusable. That is a deliberate simple failure policy. Its in-memory client transaction store is sequential only; a real multi-worker client needs atomic one-time consumption and shared or securely bound state.

The redirect URI is a separate binding. Acme registers an exact callback address for the editor, validates it when issuing a code, and checks it again at redemption. A convenient prefix match could allow an attacker-controlled sibling or appended path. Native loopback redirect rules have protocol-specific exceptions; do not turn those into a general wildcard for web clients.

## 4.3.3.4 Keep login evidence separate from API authority

For “Sign in with Acme,” use OIDC's login semantics and a maintained client library. Its ID token tells the client about authentication, with that client as audience. The document API expects its own access credential. Accepting an ID token merely because its signature is valid skips this recipient and purpose distinction.

Validate the ID token under the provider's profile: signature and trusted keys, expected issuer and audience, expiry, and the authorization transaction's nonce when one was sent. A nonce is a fresh value binding authentication evidence to that request. Treat `(issuer, subject)` as the identity key across providers; an email string is not automatically a stable, globally unique account key. Obtain discovery metadata and keys from a configured trusted issuer, not from arbitrary URLs in unverified tokens.

Use a maintained provider SDK or OAuth/OIDC client rather than adapting this model into a real server. Configure exact redirects, request only necessary scopes, protect client credentials, and apply the refresh protections from 4.3.2. Modern OAuth security guidance rejects the resource-owner password-credentials grant and advises against access tokens in the implicit redirect flow. A workload's client-credentials flow is another case: the application acts with its own authorization, without an end-user delegation. Do not silently label it Alice's login.

## 4.3.3.5 Run a model of the bindings

Save as `oauth_model.py`; run `python oauth_model.py` on CPython 3.13.11, standard library only. This is executable protocol-state modeling, not an HTTP authorization server, OIDC validator, or production library. There is no password handling or real consent UI. The hard-coded approved scope stands in for an independently authorized grant. The code store's lock makes check-and-consume atomic within this process; its state disappears on exit.

```python file=oauth_model.py
import base64
import hashlib
import secrets
from dataclasses import dataclass
from threading import Lock


def challenge(verifier):
    return base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode('ascii')).digest()).rstrip(b'=').decode()


@dataclass(frozen=True)
class Grant:
    client: str
    redirect: str
    challenge: str
    expires: int
    scopes: frozenset[str]


class CodeStore:
    def __init__(self):
        self.codes = {}
        self.lock = Lock()
        self.clients = {'acme-editor': 'https://editor.example/callback'}

    def issue(self, client, redirect, proof, scopes, now):
        if self.clients.get(client) != redirect:
            raise ValueError('unregistered redirect')
        # Fixture stands in for an independently approved authorization grant.
        if not scopes <= {'documents:read'}:
            raise ValueError('scope not approved')
        code = secrets.token_urlsafe(32)
        with self.lock:
            self.codes[hashlib.sha256(code.encode()).digest()] = Grant(
                client, redirect, proof, now + 60, frozenset(scopes))
        return code

    def redeem(self, code, client, redirect, verifier, now):
        key = hashlib.sha256(code.encode()).digest()
        with self.lock:
            grant = self.codes.get(key)
            if (grant is None or now >= grant.expires
                    or grant.client != client or grant.redirect != redirect
                    or not secrets.compare_digest(grant.challenge, challenge(verifier))):
                raise ValueError('invalid grant')
            del self.codes[key]
            return grant.scopes


@dataclass(frozen=True)
class Transaction:
    browser: str
    issuer: str
    verifier: str
    expires: int


class Client:
    def __init__(self):
        self.pending = {}

    def begin(self, browser, now):
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.pending[state] = Transaction(browser, 'trusted-issuer', verifier, now + 60)
        return state, challenge(verifier)

    def callback(self, state, browser, issuer, now):
        tx = self.pending.get(state)
        if (tx is None or tx.browser != browser or tx.issuer != issuer
                or now >= tx.expires):
            raise ValueError('invalid authorization transaction')
        del self.pending[state]
        return tx.verifier


def deny(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('expected rejection')


def main():
    assert challenge('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk') == (
        'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM')
    server, client = CodeStore(), Client()
    redirect = 'https://editor.example/callback'
    state, proof = client.begin('alice-browser', 0)
    code = server.issue('acme-editor', redirect, proof, {'documents:read'}, 0)
    deny(lambda: client.callback(state, 'other-browser', 'trusted-issuer', 1))
    deny(lambda: client.callback(state, 'alice-browser', 'other-issuer', 1))
    deny(lambda: client.callback('invented-state', 'alice-browser', 'trusted-issuer', 1))
    deny(lambda: server.redeem(code, 'acme-editor', redirect, 'wrong-verifier', 1))
    verifier = client.callback(state, 'alice-browser', 'trusted-issuer', 1)
    deny(lambda: server.redeem(code, 'acme-editor', redirect + '/extra', verifier, 1))
    deny(lambda: server.redeem(code, 'other-client', redirect, verifier, 1))
    scopes = server.redeem(code, 'acme-editor', redirect, verifier, 1)
    assert scopes == frozenset({'documents:read'})
    deny(lambda: server.redeem(code, 'acme-editor', redirect, verifier, 2))
    deny(lambda: client.callback(state, 'alice-browser', 'trusted-issuer', 2))
    old = server.issue('acme-editor', redirect, proof, {'documents:read'}, 0)
    deny(lambda: server.redeem(old, 'acme-editor', redirect, verifier, 60))
    deny(lambda: server.issue('acme-editor', redirect + '/extra', proof, set(), 0))
    deny(lambda: server.issue('acme-editor', redirect, proof, {'documents:write'}, 0))
    print('PKCE, browser/issuer binding, redirect, scope and code replay checks passed')


if __name__ == '__main__':
    main()
```

The executed output was `PKCE, browser/issuer binding, redirect, scope and code replay checks passed`. With one code, wrong verifier, wrong client, and wrong redirect fail before the valid exchange; the valid exchange returns exactly the approved read scope; a second redemption fails because the code has been consumed. Unknown state, wrong browser, wrong issuer, expiry, and excessive requested scope are also rejected.

These results establish the stated model transitions and the S256 calculation. They do not verify actual browser navigation, provider metadata, TLS configuration, confidential-client authentication, token signatures, or an identity provider's interoperability. Those require a provider-specific integration test with the real maintained library and configuration.

## 4.3.3.6 Try separating three different proofs

**Exercise:** The callback has the correct state, the token endpoint accepts the verifier, and the resulting access token has the correct API audience. Which of those proves that Alice may read Beta's document 7?

**Explanation:** None does. State connects the callback to the initiating client transaction; PKCE connects redemption to that attempt's verifier; audience connects the credential to its intended API. The API still needs a verified identity, appropriate delegated scope, and authorization for the selected tenant and document. These checks complement each other rather than becoming substitutes.

**Implementation variation:** Design a two-provider login test. Attempt to complete a transaction begun with issuer A using a response from issuer B, even if the subject string matches. Require rejection before token exchange or identity creation, and describe how your framework obtains and checks the issuer. Add concurrent callback delivery and show that at most one exchange starts. A dictionary lookup followed by deletion without shared atomicity cannot establish that property across workers.

Delegation works by binding each piece of evidence to one recipient, one transaction, and one limited purpose. Understanding those bindings makes OAuth configuration a sequence of explainable checks rather than a collection of mysterious parameters.

## Sources

- [RFC 9700: Best Current Practice for OAuth 2.0 Security](https://www.rfc-editor.org/rfc/rfc9700.html) — January 2025; modern authorization-code protections, redirect validation, client authentication, issuer confusion, and discouraged grant patterns.
- [RFC 7636: Proof Key for Code Exchange](https://www.rfc-editor.org/rfc/rfc7636.html) — September 2015; S256 construction, verifier requirements, and Appendix B's test vector.
- [OpenID Connect Core 1.0, errata set 2](https://openid.net/specs/openid-connect-core-1_0.html) — December 15, 2023; identity-layer semantics, ID-token validation, audience, issuer, nonce, and subject identity.

Verified on: 2026-12-13

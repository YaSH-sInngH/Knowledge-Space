<a id="topic-5-3-3"></a>
# 5.3.3 API gateway

Guide's proxy can reach the application, but every new route now needs the same decisions: identify the caller, reject an oversized request, apply a traffic policy, and attach a trace identifier for investigation. Copying those decisions into five services creates five opportunities to configure them differently. Moving them to one entrance is attractive—until someone assumes that entrance knows which document Alice may read.

## 5.3.3.1 Give shared decisions a home

An **application programming interface**, or API, is the callable contract a service exposes. An **API gateway** is an entry component that applies policies to those calls and routes them onward. It often includes reverse-proxy and load-balancing behavior from [5.3.2](QA-5.3.2-reverse-proxy.md#topic-5-3-2), but its distinguishing responsibility is policy at the API boundary. A particular product may combine all three roles.

Start with Alice's request for Acme document 7. Authentication establishes who Alice is. Route authorization establishes whether that identity may invoke document-reading operations at all. Object authorization asks whether Alice may read this particular document in this tenant at this moment. These questions need different information.

A gateway can validate an identity provider's credential and a broad permission named `documents:read`. Such a permission is a **scope**: a label granting a class of operations. The label alone does not prove Acme membership. If Alice changes the path to Beta document 7, the same broad permission still exists. The application must check its authoritative tenant and object rules.

```text
caller -> gateway -> Guide document service
          identity    current tenant membership
          route scope document eligibility
          traffic     revision selection
```

Notice how little domain state the gateway needs in this design. It knows the permitted operation, while the application owns changing membership and document state. Duplicating that state at the edge would require an explicit freshness and revocation design.

## 5.3.3.2 Trace an authenticated request that must still fail

Use a tiny policy model before choosing a gateway product. We will map an opaque synthetic credential to Alice and her scope; it is not a cryptographic credential implementation. A real token verifier must validate the appropriate issuer, intended audience, signature, and validity times using a supported library or managed authorizer. Decoding a token's payload is insufficient.

The first decision is deliberately small:

```python
identity = credentials.get(token)
if identity is None:
    return 401, None
```

`credentials` represents an already verified identity lookup. Missing identity yields HTTP 401, meaning valid authentication credentials are required. After unpacking `identity` into `user` and `scopes`, the gateway rejects a missing permission with HTTP 403, meaning the operation is forbidden. It then passes the authenticated user to the application through a trusted internal interface.

The application still evaluates:

```python
if (user, tenant) not in memberships:
    return 403, None
```

For `('alice', 'Beta')`, that pair is absent even though `documents:read` is present. For Acme, it initially exists. Removing it makes the next Acme request fail without changing the synthetic credential. This demonstrates why broad credential validity and current membership are separate decisions.

Here is the complete Python 3.13 fixture. Save as `gateway_policy.py` and run it directly; there are no external dependencies.

Runnable file: [gateway_policy.py](code/5.3.3/gateway_policy.py). Run from `docs/sde` with `python code/5.3.3/gateway_policy.py`. The complete file is reproduced below.

```python file=gateway_policy.py
# Synthetic credentials: this is a policy model, not a token verifier.
credentials = {'alice-token': ('alice', frozenset({'documents:read'}))}
credentials['limited-token'] = ('alice', frozenset())
memberships = {('alice', 'Acme')}
objects = {('Acme', 7): 'Acme revision 2', ('Beta', 7): 'Beta revision 1'}

def gateway(token, tenant, document):
    identity = credentials.get(token)
    if identity is None:
        return 401, None
    user, scopes = identity
    if 'documents:read' not in scopes:
        return 403, None
    return backend(user, tenant, document)

def backend(user, tenant, document):
    if (user, tenant) not in memberships:
        return 403, None
    body = objects.get((tenant, document))
    return (404, None) if body is None else (200, body)

assert gateway('unknown', 'Acme', 7) == (401, None)
assert gateway('limited-token', 'Acme', 7) == (403, None)
assert gateway('alice-token', 'Acme', 7) == (200, 'Acme revision 2')
assert gateway('alice-token', 'Beta', 7) == (403, None)
memberships.remove(('alice', 'Acme'))
assert gateway('alice-token', 'Acme', 7) == (403, None)
print('identity, scope, cross-tenant denial, membership revocation passed')
```


The fixture's assertions were executed with Python 3.13.11. They check policy composition, including membership revocation. They do not test a deployed gateway, encrypted internal identity propagation, signature verification, or concurrent changes. In production, callers must not be able to bypass the gateway and inject its trusted identity metadata. Network restrictions and authenticated service communication must make that trust boundary concrete; a header name alone does not do so.

As a documented product example, Amazon API Gateway's HTTP API JWT authorizer validates configured token properties and can enforce route scopes. A JSON Web Token, abbreviated JWT, carries signed claims; a signature protects those claims from alteration under the verifier's trust configuration. That managed feature still cannot infer Guide's current object permissions. Avoid treating an identity token intended for signing into a client as automatically suitable for calling an API; the issuer, audience, and required scopes must express the intended use.

## 5.3.3.3 A traffic target is not a spending ledger

Now an authorized tenant submits many model requests. An edge traffic policy can reject excess submissions with HTTP 429, meaning too many requests. That can protect the application's entrance. It does not establish how many model calls are currently active or how much money the tenant has consumed.

Suppose four gateway replicas each keep an independent allowance of ten requests. A tenant can receive forty admissions if traffic reaches all four. Sharing state can change this result, but then admission depends on the shared state's consistency, expiry, and failure policy. A purchased gateway feature also needs its documented guarantee examined: AWS describes its HTTP API throttles as best-effort targets, not guaranteed request ceilings.

Guide's strict model-call budget therefore belongs to a durable, coordinated admission mechanism near the operation that consumes it. A request can pass the gateway yet be refused because the model pool is full. This is not contradictory policy; the components answer different questions. Later rate-limiter lessons develop the arithmetic behind traffic admission without claiming it replaces a financial ledger.

The gateway itself can become a shared failure boundary. Configuration changes should be reviewed and rolled out with a recovery path; routing every service through it makes a bad policy widely consequential. Keep domain workflows out of the edge when they would force it to know every service's transaction rules.

## 5.3.3.4 Try changing the trust boundary

Alice's token remains valid for another hour, but Acme removes her membership now. A colleague proposes caching a successful document response at the gateway under `/documents/7`. What two independent errors can follow?

The key omits the tenant and can collide with Beta's document 7. Even a tenant-qualified key may replay content after membership removal if serving it bypasses authorization. Fixing key identity does not fix permission freshness. Keep authorization on the serving path, or specify and enforce a bounded authorization lease whose consequences the product accepts.

For a second exercise, move `memberships` into the gateway model and let the backend trust every call. Explain the new obligation. Every entry path must then enforce that check, and every membership change must reach the gateway with a defined revocation bound. Centralization has moved responsibility; it has not removed it.

A gateway is valuable when it gives shared entrance decisions one reliable home. It stays understandable when the application still owns the facts needed to decide what a particular caller may do to a particular object.

## Sources

- [AWS HTTP API JWT authorizers](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-jwt-authorizer.html) — Configured credential validation and route scopes; current service documentation, no hosted configuration executed.
- [AWS HTTP API throttling](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html) — Best-effort traffic targets and HTTP 429 behavior; not a hard spending guarantee.

- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#name-status-codes) — authentication and forbidden-response status meanings; June 2022.

Verified on: 2026-12-15

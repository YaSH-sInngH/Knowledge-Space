<a id="topic-5-7-1"></a>
# 5.7.1 End every design with security and multi-tenancy considerations

Guide's design review ends with a reassuring sentence: “Every database query includes the tenant.” The new export worker nevertheless sends Acme's manual to someone whose membership was revoked after they queued the job. Its query was scoped correctly. Its authority was old.

The final security pass must follow the complete operation, including shortcuts and delayed work. We will review a hypothetical private-document export and use each discovered failure to ask what the architecture must enforce. This final pass consolidates decisions made throughout design; security cannot first appear after those decisions are fixed.

## 5.7.1.1 Follow one piece of private data across its boundaries

A **tenant** is a customer organization whose data and administrative authority have a defined boundary. **Authentication** establishes who the caller is; **authorization** decides whether that caller may perform this operation on this object now. A **trust boundary** is a point where data or authority passes between components with different assumptions about who may control it.

Alice belongs to Acme; Bob belongs to Beta. Both tenants have a document named `manual`. An export request crosses the identity boundary, selects a source, creates delayed work, loads content, and publishes a result. A tenant predicate in the database protects only one step. Cache keys, queue messages, result storage, download routes, and support tools must preserve the same scope.

```text
caller -> identity + permission -> export intent
                                      |
                                   worker
                                      |
                       current source + permission
                                      |
                        cache/content -> publication
```

The queue arrow crosses time as well as a component boundary: an earlier decision may no longer authorize the later action. [5.5.10](QA-5.5.10-multi-tenant-saas.md#topic-5-5-10) established scoped storage and current access checks. Here we use that foundation to review the whole design rather than repeat its SQL schema.

Start with assets and harmful outcomes. The asset is private source content, including copied exports and model context. The unwanted outcomes are unauthorized disclosure, unauthorized modification, and resource exhaustion that blocks other customers. A **threat model** connects those outcomes to actors, entry points, and assumptions. It becomes useful when it produces a specific test or design correction instead of a generic list of attacks.

## 5.7.1.2 Ask who supplied each identity

A request saying `tenant=acme` selects a scope; it does not prove Acme membership. Establish the subject through a verified identity mechanism, then check its permission for the requested tenant and document. Treat tenant IDs inside jobs the same way: only a trusted producer may create the envelope, and the worker must know which principal or service authority it represents.

For this reduced fixture, an active tenant grant permits export of every ready document in that tenant. Per-document roles, operator privileges, and service identities need additional policy in a full application. Our partial authorization lookup is:

```python
version = self.grants.get((context.subject, context.tenant))
if version is None:
    raise PermissionError("scope unavailable")
```

`context` carries subject and tenant together. Its frozen data class prevents ordinary attribute reassignment but does not authenticate either field. The fixture calls this method with trusted synthetic identities; a real HTTP or message adapter must establish them before this boundary. Default refusal makes an absent grant an error rather than an implicit public-access fallback.

A pooled database, separate schemas, and separate databases offer different isolation and operating costs. Dedicated databases can reduce the effect of some query mistakes, but a shared export bucket or privileged support tool can still cross customer boundaries. Record which component enforces which property, including the least privilege of worker and operator credentials. Encryption protects certain storage or transport exposures; it does not decide whether an authenticated application may disclose a row.

## 5.7.1.3 Expose the stale-authority path before fixing it

An understandable worker trusts the queued request because enqueue already checked permission. At time zero Alice queues revision 2 under grant version 1. At time one an administrator revokes her grant. At time two the worker uses the old permission and sends the export. No forged SQL parameter was necessary.

The job therefore remembers both the immutable source revision and the authorization generation at acceptance. A **generation** is a version number changed when relevant authority changes. Before loading private bytes, the worker gets the current values and compares them:

```python
if (grant, revision) != (job.grant_version, job.revision):
    raise PermissionError("queued authority or source changed")
```

After revocation, current authorization fails entirely. If Alice is later regranted access at version 2, her old job still refuses because version 2 differs from the accepted version 1. This is a conservative policy: regrant permits a fresh export, not resurrection of every old queued operation. A product can choose different replay semantics, but it must choose them explicitly.

Document changes also matter. A job accepted for revision 2 must not silently export revision 3. Logical deletion or an unready source causes refusal before a body read. The cache uses `(tenant, document, revision)`, but the current authorization check precedes even a cache hit. A namespace prevents accidental mixing; it does not make stale access legitimate.

## 5.7.1.4 Locate the actual revocation boundary

The saved example executes sequentially without an `await`, thread switch model, or remote publication. Its current checks and append are one modeled operation snapshot. It demonstrates the chosen rules; it does not prove that a production worker cannot be revoked between checking and uploading.

That gap forces a concrete architecture decision. A real service may stage output privately, then atomically publish an eligible result pointer under the current authorization/source version. The download endpoint checks current access again. This protects later retrieval, while a stronger requirement to prevent any external disclosure after revocation needs enforcement at that actual disclosure boundary. Already delivered bytes cannot be retracted by changing a local flag.

Record how current policy is obtained and what happens if its authority is unavailable. Serving stale positive decisions during an outage trades confidentiality for availability. For these private exports we choose refusal. That choice has a cost in failed work, which the reliability lesson must count rather than hide as a security exception.

## 5.7.1.5 Stress the shared resources as well as the data

Acme can flood the export queue without reading Beta's documents and still make Beta's service unusable. This is a **noisy neighbor** problem: one tenant consumes shared capacity disproportionately. Define per-tenant admitted work, fair scheduling, file-size limits, bounded retries, and a global safety limit at the actual expensive resource. A per-request rate limit alone does not bound a backlog of accepted large exports.

The design review should also follow deletion through caches, indexes, generated artifacts, backups, and provider retention. Those are different lifecycles; a successful logical deletion cannot imply immediate erasure from every copy. For GenAI, retrieved text and model-generated tool arguments remain untrusted input. Tools need independently enforced permissions and bounded destinations even if the model sounds confident. Use the earlier assistant boundary in [5.5.15](QA-5.5.15-enterprise-assistant.md#topic-5-5-15) when reasoning about that path.

A compact review artifact can name each boundary, its enforcer, a negative test, and remaining uncertainty. For example, “worker publication: current grant and source generation; test revocation after enqueue; remote publication race requires transaction design.” That is evidence a reviewer can challenge. “Tenant isolation supported” is too vague to evaluate.

## 5.7.1.6 Run the warm-cache and delayed-job cases

The Python 3.13 standard-library fixture stores synthetic documents in memory. It first warms both tenants' cache entries, then checks forged scope, revoked access, regrant with a newer generation, changed revision, and logical deletion. Rejected revoked work must not increase body reads or published results.

Runnable file: [export_boundary.py](code/5.7.1/export_boundary.py). From `docs/sde`, run `python code/5.7.1/export_boundary.py`. The complete saved file follows.

```python file=export_boundary.py
"""Sequential authorization-snapshot fixture; no identity provider or external I/O."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Context:
    subject: str
    tenant: str


@dataclass(frozen=True)
class Export:
    context: Context
    document: str
    revision: int
    grant_version: int


class Guide:
    def __init__(self):
        self.grants = {("alice", "acme"): 1, ("bob", "beta"): 1}
        self.documents = {("acme", "manual"): (2, True, "Acme private"),
                          ("beta", "manual"): (1, True, "Beta private")}
        self.cache, self.published = {}, []
        self.body_reads = 0

    def authorize(self, context, document):
        version = self.grants.get((context.subject, context.tenant))
        if version is None:
            raise PermissionError("scope unavailable")
        row = self.documents.get((context.tenant, document))
        if row is None or not row[1]:
            raise PermissionError("source unavailable")
        return version, row[0]

    def enqueue(self, context, document):
        grant, revision = self.authorize(context, document)
        return Export(context, document, revision, grant)

    def run(self, job):
        grant, revision = self.authorize(job.context, job.document)
        if (grant, revision) != (job.grant_version, job.revision):
            raise PermissionError("queued authority or source changed")
        key = (job.context.tenant, job.document, revision)
        if key not in self.cache:
            self.body_reads += 1
            self.cache[key] = self.documents[key[:2]][2]
        body = self.cache[key]
        self.published.append((job.context.subject, key, body))
        return body


def denied(operation):
    try:
        operation()
    except PermissionError:
        return
    raise AssertionError("operation should have been denied")


if __name__ == "__main__":
    app = Guide()
    alice, bob = Context("alice", "acme"), Context("bob", "beta")
    assert app.run(app.enqueue(alice, "manual")) == "Acme private"
    assert app.run(app.enqueue(bob, "manual")) == "Beta private"
    denied(lambda: app.enqueue(Context("alice", "beta"), "manual"))
    job = app.enqueue(alice, "manual")
    before = (app.body_reads, len(app.published))
    del app.grants[("alice", "acme")]
    denied(lambda: app.run(job))
    assert (app.body_reads, len(app.published)) == before
    app.grants[("alice", "acme")] = 2
    denied(lambda: app.run(job))
    fresh = app.enqueue(alice, "manual")
    assert app.run(fresh) == "Acme private"
    app.documents[("acme", "manual")] = (3, True, "New private")
    denied(lambda: app.run(fresh))
    current = app.enqueue(alice, "manual")
    app.documents[("acme", "manual")] = (3, False, "New private")
    denied(lambda: app.run(current))
    print("tenant separation, warm-cache revocation, regrant, revision, deletion checks passed")
```

## 5.7.1.7 Try moving authorization after the cache lookup

Exercise: return a cached body immediately when its key exists, and authorize only misses. Which test should fail? Then add an external upload after `authorize` and identify the new uncertainty.

Solution: the warmed Acme entry would let Alice's revoked job publish, violating the unchanged publication count. The external upload creates an interval in which authority can change after the check. Choose a publication protocol and access-controlled result boundary that meet the stated revocation semantics; do not claim this sequential test verifies them.

As a design exercise, trace a tenant offboarding request through queued exports, completed artifacts, support access, and provider copies. For each, state the enforceable deadline and how a failed cleanup remains visible. The solution is a set of separately owned lifecycle obligations, not a promise that deleting one membership row erases every retained byte.

The final security review follows every place a design can remember authority or copy data. A defensible design names where permission becomes current, where it is enforced, and which copies remain beyond that boundary.

## Sources

- [OWASP Multi-Tenant Application Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) — Tenant context, shared-resource isolation, asynchronous work, and offboarding guidance; live guidance checked on the verification date.
- [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) — Default refusal, least privilege, and permission checks at operation boundaries.
- [Python 3.13 Data Classes](https://docs.python.org/3.13/library/dataclasses.html) — Frozen record syntax used for context and export intent; it provides no authentication.

Verified on: 2026-12-17

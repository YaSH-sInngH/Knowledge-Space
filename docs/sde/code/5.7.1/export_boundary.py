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

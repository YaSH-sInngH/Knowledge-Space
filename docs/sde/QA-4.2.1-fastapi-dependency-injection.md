<a id="topic-4-2-1"></a>
# 4.2.1 FastAPI dependency injection

Guide is visible to Acme but not Beta. The first route reads a tenant from a request, opens a repository, retrieves a document, and closes the repository. A second route copies that sequence and accidentally forgets the tenant filter. A third opens another connection just to record an audit event. Repetition has become a correctness problem, not merely untidy code.

Our hypothetical document service needs an explicit way to construct the same request context for cooperating components. This page covers [4.2.1](README.md#topic-4-2-1). Use [4.1.1's HTTP vocabulary](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1) and [2.5.5's resource ownership](QA-2.5.5-sync-and-async-client-lifecycles.md#topic-2-5-5) as prerequisites. FastAPI is a Python web framework that uses function signatures to declare request inputs and required collaborators.

## 4.2.1.1 Make construction a visible dependency

A dependency is something a function needs to do its work. Dependency injection, DI, supplies that collaborator from outside rather than making the function construct or locate everything itself. A document lookup needs a repository; the repository needs an authorized tenant. Expressing those relationships separately makes it possible to inspect and replace the construction path.

FastAPI's Depends declaration tells the framework to resolve a callable and pass its result into a parameter. It is not a global variable lookup and does not turn every Python call into a framework request. A direct unit test can still construct a Repository and call its ordinary title method without an HTTP server or dependency resolver.

Start with the tenant decision. The fixture maps two hard-coded bearer strings to tenants. A bearer credential is presented in Authorization; possession of one of these fixture strings selects an identity here. This is a test adapter, not real token verification. Missing or unknown credentials produce HTTP 401, an authentication failure, with the required WWW-Authenticate challenge. A real implementation must validate its actual identity mechanism before returning a trusted tenant.

The repository then accepts the trusted tenant in its constructor and uses `(tenant, document_id)` for every lookup. Acme's document 7 and Beta's document 7 can have different titles. Acme requesting document 8 receives HTTP 404, meaning no visible document was found, even though the fixture contains Beta's document 8. DI supplies context; the repository's query predicate supplies the actual data restriction. Merely injecting a tenant would not prevent a later unscoped query.

## 4.2.1.2 Read the graph before reading the route

The route needs a repository both directly and through an audit collaborator. The graph describes their construction requirements:

```text
auth header -> tenant -> repository -> document handler
                              |
                              +-> audit collaborator
```

The two paths reach the same repository dependency. With the same dependency callable and ordinary cache settings, FastAPI reuses its result within this request. That gives the handler and audit collaborator one context instead of opening two independent repositories. It does not cache the result across unrelated requests.

The declaration fragment is:

```python
repo: Annotated[Repository, Depends(repository)]
```

Annotated attaches framework metadata to the underlying Python type. Repository says what object the parameter expects; Depends names how the framework obtains it. Pass the callable `repository`, not `repository()`: calling it while defining the route would perform construction at import time rather than request resolution. If repository itself declares Depends(tenant), FastAPI resolves that prerequisite first.

In the executed request, the trace is open, handler, close. The handler receives a Repository for Acme. The audit dependency returns that identical object, which the route verifies with `repo is audit`. On the next Beta request, construction runs again and produces a different object with Beta's context. Request reuse is therefore an ownership rule for one graph resolution, not an application singleton.

FastAPI also permits `use_cache=False` at a dependency declaration. Our small counter route deliberately requests one ordinary value and one uncached value. It receives 1 and 2. That is useful evidence that a second call can be requested, but disabling caching on a database session merely to “refresh” data can create independent transaction contexts and multiply connection use. Choose that change for a reason, not as a performance superstition.

## 4.2.1.3 Pair acquisition with cleanup

A dependency using yield has a setup phase, supplies its value once, and later runs its cleanup phase. This is the framework's resource-owning pattern; a plain return supplies a value without that paired exit sequence.

```python
try:
    yield repo
finally:
    events.append('close')
```

This construction fragment records cleanup instead of closing a real database connection. The finally block also runs when the handler raises a normal request error after acquisition, as our 404 case demonstrates. Catching an exception and silently swallowing it would change failure behavior; perform cleanup and propagate the error unless a deliberately chosen translation is needed.

Cleanup timing is version-sensitive. The tested FastAPI 0.121.0 supports yield-dependency scopes. The default request scope keeps the dependency alive through response handling; function scope ends it after the path-operation function finishes and before the response is sent. A streaming response may need its dependency while iterating, so closing it at function return can be too early. [4.2.3](README.md#topic-4-2-3) will inspect the ownership boundary with concrete response events. Do not assume every historical FastAPI release had the same behavior.

A repository session is also not automatically a transaction policy. Closing a session, committing business work, and responding successfully are different decisions. Define the commit boundary so a post-response cleanup failure cannot retroactively invalidate a success already delivered. The transaction mechanisms in [3.4.1](QA-3.4.1-acid.md#topic-3-4-1) still apply under a framework.

## 4.2.1.4 Execute the graph and replace one boundary

Save `dependencies_lab.py` and run it in a virtual environment with CPython 3.13.11. Install the tested stack with `python -m pip install fastapi==0.121.0 starlette==0.49.3 pydantic==2.12.4 httpx==0.28.1`. These are tested versions, not a latest-release recommendation. TestClient drives the application in process through its server/application interface; no real socket, identity provider, or database is used.

The dataclass decorator supplies Repository's initializer from its tenant field. The dictionary is only fixture data. The lists created and events expose construction count and cleanup order to the tests; they would not be a safe production audit store. The route is async, while the tiny tenant/audit callables are ordinary functions. FastAPI handles ordinary dependency callables through its thread execution machinery; an ordinary helper you call yourself inside an async function is not automatically moved to another thread.

```python file=dependencies_lab.py
from dataclasses import dataclass
from typing import Annotated
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient

app = FastAPI()
events = []
created = []
rows = {('acme',7):'Acme Guide',('beta',7):'Beta Guide',('beta',8):'Private'}


def tenant(authorization:Annotated[str|None,Header()] = None):
    known = {'Bearer fixture-acme':'acme','Bearer fixture-beta':'beta'}
    if authorization not in known:
        raise HTTPException(401,'Invalid fixture credential',headers={'WWW-Authenticate':'Bearer'})
    return known[authorization]


@dataclass
class Repository:
    tenant:str

    def title(self,document):
        value = rows.get((self.tenant,document))
        if value is None:
            raise HTTPException(404,'Document not found')
        return value


async def repository(customer:Annotated[str,Depends(tenant)]):
    repo = Repository(customer)
    created.append(repo)
    events.append('open')
    try:
        yield repo
    finally:
        events.append('close')


def audited(repo:Annotated[Repository,Depends(repository)]):
    return repo


@app.get('/documents/{document}')
async def document(document:int,repo:Annotated[Repository,Depends(repository)],audit:Annotated[Repository,Depends(audited)]):
    events.append('handler')
    return {'title':repo.title(document),'same_repository':repo is audit}


fresh_calls = []
def fresh():
    fresh_calls.append(1)
    return len(fresh_calls)


@app.get('/fresh')
def fresh_route(a:Annotated[int,Depends(fresh)],b:Annotated[int,Depends(fresh,use_cache=False)]):
    return [a,b]


if __name__ == '__main__':
    with TestClient(app) as client:
        assert client.get('/documents/7').status_code == 401
        acme = {'Authorization':'Bearer fixture-acme'}
        beta = {'Authorization':'Bearer fixture-beta'}
        assert client.get('/documents/7',headers=acme).json() == {'title':'Acme Guide','same_repository':True}
        assert len(created)==1 and events==['open','handler','close']
        assert client.get('/documents/7',headers=beta).json()['title']=='Beta Guide'
        assert len(created)==2 and created[0] is not created[1]
        assert client.get('/documents/8',headers=acme).status_code==404
        assert events[-1]=='close'
        assert client.get('/fresh').json()==[1,2]
        app.dependency_overrides[tenant] = lambda:'beta'
        try:
            assert client.get('/documents/8').json()['title']=='Private'
        finally:
            app.dependency_overrides.clear()
        assert client.get('/documents/7').status_code==401
    print('tenant graph; request cache; cleanup after 404; uncached call; override isolation verified')
```

The executed checks observed one repository for the handler/audit graph, a new repository for a second tenant's request, cleanup after an error, and two requested evaluations in the uncached counter route. Missing credentials were rejected before the document operation succeeded.

The final test changes `app.dependency_overrides[tenant]` to a fixed Beta resolver. The key is the original dependency callable, not its string name. This deliberately bypasses authentication only for the test and lets the repository boundary be tested independently. Finally clears the override; the next unauthenticated request must return 401 again. Leaving a global override installed can contaminate later tests and, if misconfigured outside tests, alter a real application's trust boundary.

## 4.2.1.5 Try a dependency that shares too much

Suppose Repository is cached globally with its tenant field after the first request. What happens when Beta arrives? **Explanation:** the shared object can still carry Acme's scope. Per-request dependency caching did not authorize global caching of request context. Keep identity/session ownership request-scoped; only genuinely application-wide, safely shared resources belong at application lifetime.

For a larger variation, make both the handler and audit collaborator perform writes. Should two independent repository dependencies each commit? **Solution reasoning:** first decide whether the two writes form one business transaction. If so, share an explicit unit of work and commit once after both succeed; inject a failure after the first write and verify both roll back. DI can assemble that owner but cannot infer atomicity from two independently constructed sessions. Do not confuse matching Python types with a shared transaction.

Dependency injection makes construction inspectable and ownership replaceable. Its value appears when the graph preserves the same identity and resource boundaries the business operation needs.

## Sources

- [FastAPI: Dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/) — signature declarations, callable resolution, and Annotated/Depends construction.
- [FastAPI 0.121.0: Sub-dependencies](https://raw.githubusercontent.com/fastapi/fastapi/0.121.0/docs/en/docs/tutorial/dependencies/sub-dependencies.md) — pinned explanation of graph resolution, request caching, and use_cache=False.
- [FastAPI 0.121.0: Dependencies with yield](https://raw.githubusercontent.com/fastapi/fastapi/0.121.0/docs/en/docs/tutorial/dependencies/dependencies-with-yield.md) — paired cleanup and request/function scope behavior in the tested release.
- [FastAPI: Testing dependencies with overrides](https://fastapi.tiangolo.com/advanced/testing-dependencies/) — override keys and test-specific substitution.

Verified on: 2026-12-13

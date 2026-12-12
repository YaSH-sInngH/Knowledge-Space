<a id="topic-4-2-8"></a>
# 4.2.8 FastAPI vs Django: argue both sides

The document service receives two requests from the business. Operators need a controlled interface for correcting ownership and investigating failed jobs. Product engineers need a streamed answer endpoint with a strict deadline and reusable provider clients. One engineer proposes rewriting everything in FastAPI because it is async; another says Django already has everything the service could need.

Neither claim has yet described the full operation. This hypothetical decision exercise covers [4.2.8](README.md#topic-4-2-8). Use the executed FastAPI lessons [4.2.1](QA-4.2.1-fastapi-dependency-injection.md#topic-4-2-1)–[4.2.4](QA-4.2.4-fastapi-background-tasks-vs-celery.md#topic-4-2-4) and Django/DRF lessons [4.2.5](QA-4.2.5-django-drf-orm-and-serializers.md#topic-4-2-5)–[4.2.7](QA-4.2.7-django-channels-and-multiple-settings-files.md#topic-4-2-7) as evidence. This is a conceptual architecture comparison; it adds no benchmark and claims no universal performance winner.

## 4.2.8.1 Name the work before selecting the framework

The ownership-correction operation needs trusted identity, tenant-aware permissions, validated edits, relational constraints, audit history, and a transaction boundary. Its user interface needs forms or API clients, search, and operational access control. The streamed-answer operation needs bounded admission, async-compatible I/O, provider/client lifetime, cancellation, an application event protocol, and clear accounting for accepted work.

The same service also needs migrations, deployment, observability, tests, dependency updates, and a recovery process. Choosing a request handler selects only part of that system. Existing data models, team knowledge, security review, and operational tooling can dominate the cost of replacing one framework with another.

Separate existing work from speculative future work. A required backoffice now is different from a possible second client next year. Likewise, a measured event-loop blockage is different from the intuition that “async must be faster.” Write a representative operation and its acceptance criteria before assigning framework preferences.

## 4.2.8.2 Make the strongest FastAPI case

For an API-focused boundary, FastAPI gives a direct relationship between typed Python signatures, Pydantic models, dependency graphs, and generated OpenAPI descriptions. The dependency mechanism can assemble request identity, services, and resource owners without copying construction into every handler. [4.2.1](QA-4.2.1-fastapi-dependency-injection.md#topic-4-2-1) made that graph observable rather than relying on a global request object.

The streamed-answer endpoint fits naturally when its provider calls and other I/O have suitable async clients. Lifespan can own one reusable client per application process, and a request/iterator can own the shorter-lived operation. The developer can choose an ORM, queue, identity integration, and deployment structure to match the surrounding platform rather than adopting a larger bundled application model.

Those choices are also obligations. FastAPI does not supply a complete relational model/migration system or a Django-style administrative application merely because a Pydantic model describes input. Teams must select, integrate, test, and operate the missing pieces. A consistent internal platform can make that freedom inexpensive; a small team assembling every integration independently may pay for it repeatedly.

The schema boundary also does not solve authorization. A correctly typed document ID can still refer to another tenant's document. The tenant-scoped repository in 4.2.1 and response filtering in 4.2.2 supplied distinct protections. An OAuth helper or dependency declaration is plumbing for a policy, not evidence that the policy covers every resource.

FastAPI accepts both ordinary and async handlers/dependencies. Ordinary framework-invoked callables can use thread execution, while async callables must avoid blocking their event loop. A synchronous SDK called directly inside an async handler still blocks until something explicitly delegates it. Async is a concurrency interface for suitable waiting operations, not automatic CPU parallelism or automatic cancellation of an external provider's billable work.

The strong FastAPI argument is therefore about a good fit for the team's typed API boundaries and I/O ownership, supported by its chosen surrounding platform. It is not “a smaller framework removes the need for those platform decisions.”

## 4.2.8.3 Make the strongest Django case

Django integrates models, migrations, authentication/session tools, forms, an administrative application, and conventions for a complete web application. DRF adds API serializers, views, permissions, and other API tools. For ownership correction and relational job operations, those established pieces can reduce the amount of integration the team must invent and maintain.

The ORM makes business data and constraints inspectable through a shared model layer. Migrations let the team evolve that layer under the phased deployment reasoning from Chapter 3. The administrative application can provide a useful operator interface quickly, provided staff permissions, tenant scoping, audit needs, and dangerous actions are designed deliberately. Default admin access control is not a complete multi-tenant backoffice policy.

DRF's serializers and permission mechanisms expose separate validation and access decisions. In [4.2.5](QA-4.2.5-django-drf-orm-and-serializers.md#topic-4-2-5), an explicit QuerySet and relationship-loading plan preserved representation while reducing SQL calls. Django's convenience did not choose that plan automatically, but it gave the team standard mechanisms to express and inspect it.

The integrated model also carries costs. Serializers can hide expensive relationship traversals; signals can hide side effects; middleware and application initialization introduce ordering constraints. The ordinary save and bulk-write traces in [4.2.6](QA-4.2.6-django-middleware-and-signals.md#topic-4-2-6) showed why conventions still need precise boundaries. A large feature set is valuable only when the project uses it coherently rather than treating defaults as a finished policy.

Django is not limited to synchronous deployment. Django 5.2 supports async views and an ASGI application; Channels adds long-lived protocol handling. Async ORM methods cover supported operations, while Django 5.2's transactional work still needs the documented synchronous transaction approach rather than assuming an async view provides async transactions. Keep a transactional unit in a synchronous function and call it through an appropriate adapter when that is the required boundary.

Sync middleware around async views can introduce adaptation and change how requests consume threads. Evaluate the actual installed stack. A production service with a well-designed synchronous request path may be an excellent fit for its workload, while a heavily adapted mixed path deserves measurement. The strong Django argument is that integrated capabilities and existing expertise can shorten the path to a coherent system, not that every included mechanism is automatically correct or free.

## 4.2.8.4 Hold the business contract constant

Compare one authenticated, tenant-scoped ownership edit and one bounded streamed answer. Require the same stored invariants, public representation, accepted-work identity, and error behavior. Otherwise a comparison can reward whichever implementation silently omits authorization, persistence, or retries.

```text
same operation + same correctness requirements
                   |
        two framework implementations
                   |
  observe dependencies, queries, waiting, ownership
```

For the edit, inspect when identity becomes trusted, which query constrains the tenant, how input fields are whitelisted, and what rolls back on a conflicting write. For the stream, inspect when the provider client opens/closes, how slow consumers affect buffers, what a disconnect cancels, and whether job acceptance remains recoverable.

Count database calls and result sizes rather than merely comparing route line counts. Count process-level model/client memory and database connections rather than assuming one async worker has one active request. Measure response start and complete delivery separately for a stream. Use a representative workload with stated versions, concurrency, warm/cold state, and errors before making a latency or throughput claim.

The earlier experiments establish local mechanisms, not a head-to-head performance result. Seven versus two SQL queries in a Django fixture says relationship loading mattered in that fixture. A FastAPI dependency reused within one request says construction was cached in that graph. Neither observation alone ranks the frameworks' end-to-end performance.

| Requirement | FastAPI argument | Django/DRF argument |
|---|---|---|
| Typed API boundary with chosen platform components | Direct signatures, models, and dependency graph | Serializer/view conventions with integrated application features |
| Relational operator workflows | Add or integrate the needed administration/tools | Models, migrations, forms/admin, and established permission hooks |
| Long-lived I/O interaction | Async client/lifespan/stream ownership fits directly | Async views/ASGI or Channels with reviewed sync/async boundaries |
| Existing team/platform investment | Attractive when integrations and operational patterns already exist | Attractive when the existing application/data platform is coherent |
| Main risk to investigate | Missing or inconsistent surrounding integrations | Implicit queries/hooks and mixed execution boundaries |

These are conditional arguments. A team can reasonably keep a Django core and expose a separate FastAPI inference boundary, but a split introduces authentication propagation, deployment, tracing, versioning, and distributed failure work. Two frameworks are not automatically the balanced compromise.

## 4.2.8.5 Defend a decision under a changed requirement

First argue for a Django-based implementation when the service already has its data model, migrations, and operator application there. **Solution reasoning:** keep those transaction/ownership boundaries intact and add the required endpoint with an execution model matched to its I/O. Prototype the actual stream and middleware path before declaring a separate service necessary. Explain how tenant-scoped permissions apply to both the API and the operator interface.

Now argue for a FastAPI boundary when the organization already operates reusable identity, database, queue, and deployment libraries and the new service is mostly a bounded provider-facing API. **Solution reasoning:** demonstrate the dependency/lifespan graph, state which platform components supply the omitted capabilities, and show that work accounting and recovery do not depend on a web process surviving. Name the operational cost of a new boundary rather than claiming that modularity makes it disappear.

For an independent challenge, the service spends most of its CPU time in Python preprocessing before invoking a model. Does switching to async handlers remove the bottleneck? **Explanation:** no. Async waiting helps other work progress when execution yields; it does not make CPU work yield automatically. Profile the preprocessing and choose an appropriate process/native execution strategy under a measured capacity budget. A framework rewrite without changing that mechanism may preserve the same bottleneck and add migration risk.

The framework decision is a statement about which responsibilities the team wants bundled and which it can integrate well. A defensible choice survives an honest account of the strongest alternative and the work neither framework can do on the team's behalf.

## Sources

- [FastAPI: Features](https://fastapi.tiangolo.com/features/) — typed API, Pydantic/OpenAPI integration, dependency mechanisms, and framework scope; concrete examples in earlier units use FastAPI 0.121.0.
- [Django 5.2: Overview](https://docs.djangoproject.com/en/5.2/intro/overview/) and [Administrative application](https://docs.djangoproject.com/en/5.2/ref/contrib/admin/) — integrated models/application tools and admin's intended scope.
- [Django 5.2: Asynchronous support](https://docs.djangoproject.com/en/5.2/topics/async/) — ASGI/async views, adaptation, async ORM boundaries, and synchronous transaction guidance.
- [DRF: Permissions](https://www.django-rest-framework.org/api-guide/permissions/) — permission hooks and object/list authorization qualifications, supports the ownership distinctions; no execution of a DRF permission class is claimed by the earlier serializer fixture.

Verified on: 2026-12-13

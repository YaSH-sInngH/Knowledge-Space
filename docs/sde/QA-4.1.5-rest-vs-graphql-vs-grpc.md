<a id="topic-4-1-5"></a>
# 4.1.5 REST vs GraphQL vs gRPC

The document dashboard now needs Guide's title, its owner's display name, and its two most recent jobs. A mobile screen needs only the title. Meanwhile an internal Python worker wants a typed way to submit processing and receive progress. One interface can serve all three, but forcing every caller into the same interaction can shift work and complexity to the wrong boundary.

This hypothetical design discussion covers [4.1.5](README.md#topic-4-1-5). Use the HTTP semantics from [4.1.1](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1), response-sharing rules from [4.1.3](QA-4.1.3-headers-and-cors.md#topic-4-1-3), and contract evolution from [4.1.4](QA-4.1.4-api-versioning-pagination-and-errors.md#topic-4-1-4). This is a conceptual design lesson: the query and schema fragments illustrate contracts; they are not complete runnable servers or measured performance comparisons.

## 4.1.5.1 Compare choices at the right level

REST, Representational State Transfer, is an architectural style. GraphQL defines a typed query language and execution model. gRPC is a remote procedure call framework: a client invokes a named service operation through a defined request/response contract. They are not three interchangeable encodings of a JSON object.

A REST-oriented HTTP API commonly exposes resources through methods such as GET, PUT, and POST. GraphQL is often carried over HTTP, with the requested field selection inside an operation document. Native gRPC commonly carries typed messages over HTTP/2. JSON and Protocol Buffers are representation/serialization choices: they specify how structured values are encoded, not the complete application interaction.

A JSON endpoint does not become REST merely because its route contains a noun. A GraphQL endpoint does not automatically reduce database queries. A binary gRPC message does not establish lower end-to-end latency. To compare them, hold the application task constant and follow who chooses the response shape, how work is resolved, and how failure is communicated.

## 4.1.5.2 Start with independently addressable resources

Our first dashboard design retrieves a document, its owner, and recent jobs through resource-oriented HTTP requests. These are illustrative exchanges for the hypothetical contract:

```text
GET /documents/guide
  -> title + owner link + recent-jobs link
GET /users/42
  -> display name
GET /documents/guide/jobs?limit=2
  -> recent job representations
```

Three requests are a property of this chosen design, not a minimum imposed by REST. The service could provide an embedded owner summary, an expanded representation, or a dashboard resource if that better matches a stable use case. Such aggregation can reduce client round trips while increasing representation coupling and cache-invalidation work.

The architectural constraints explain why REST emphasizes more than route spelling. Client/server separation lets interfaces evolve independently. Stateless interactions put the information needed to interpret a request in that interaction rather than requiring an invisible conversational session on one particular server. Stateless does not mean the service stores no accounts or documents. Each request must carry the context needed to interpret it without depending on the server remembering an earlier conversational step. Checking supplied credentials against stored account data differs from requiring private per-client workflow context to interpret a request.

Cache constraints make reuse explicit. A layered system allows intermediaries without requiring a client to know every component behind the immediate interface. A uniform interface includes resource identification, manipulation through representations, self-descriptive messages, and hypermedia controls: representations tell clients about available transitions through links or controls whose semantics they understand. Optional code-on-demand permits transferring executable behavior. Fielding's original REST style includes these constraints; many production APIs adopt only some of them and are more precisely described as resource-oriented HTTP APIs.

For Guide, a returned status link can tell the client where to observe accepted work rather than making it construct a private server URL pattern. The client still needs to understand the link relation and supported representation. Hypermedia does not mean a client can infer arbitrary business meaning from any unfamiliar link.

This design fits stable resource access and existing HTTP caching/conditional-request mechanisms. Its cost appears when each client needs a different combination of fields. Returning an owner and every job to a title-only mobile client over-fetches, meaning it transfers more than that client needs. Requiring additional requests for the dashboard under-fetches for that screen. Neither is fixed solely by changing the serialization format.

## 4.1.5.3 Let the caller describe the shape, then account for its cost

GraphQL supplies a schema describing available types and fields. The client sends a selection of fields it needs, and execution produces a correspondingly shaped result. Assume our schema exposes `document`, `owner`, and a bounded jobs field. This illustrative operation asks for the dashboard's shape:

```graphql
query Dashboard($id: ID!) {
  document(id: $id) {
    title
    owner { displayName }
    jobs(first: 2) { id state }
  }
}
```

`$id` is a variable supplied separately from the operation text. `ID!` means the variable has the schema's ID type and cannot be null. The nested selection describes relationships the schema has chosen to expose; it does not grant permission to arbitrary database joins. The schema determines whether jobs is directly a list or a richer paginated connection. This fragment assumes a list and does not claim a universal pagination shape.

A resolver is the server-side operation that supplies a field's value. One resolver can load Guide, another its owner, and another its jobs. A single network request therefore can still perform several backend operations. On a list of 50 documents, independently resolving each owner can recreate [3.3.5's N+1 query problem](QA-3.3.5-n-plus-one-queries-causes-detection-and-fixes.md#topic-3-3-5): one document-list query followed by many owner lookups. Batch loading, deduplication, and query planning address backend work; field selection alone does not.

A flexible schema also exposes a workload language. Nested lists, repeated aliases, and large requested page sizes can make a small operation document expensive. Define field-level authorization, bounded pagination, request-size and execution budgets, and complexity controls appropriate to the resolver costs. A depth limit alone cannot bound the cost of a very wide query or an enormous shallow list. Instrument resolver/backend work, not merely the number of HTTP requests.

GraphQL's failure model needs deliberate client handling. If owner is nullable and fetching it fails, the result may contain Guide's title, an owner value of null, and an errors entry identifying the failing field path. A non-null field cannot simply remain null: the failure propagates to the nearest nullable boundary, potentially removing a larger portion of data. Partial success is a schema property callers must understand, not a reason to ignore errors whenever data exists.

Query, mutation, and subscription describe different operation kinds. Mutation root fields execute serially within that GraphQL operation, but this is not a database transaction or an all-or-nothing promise across their side effects. Subscriptions describe event-result delivery; their network transport is a separate decision. [2.3.7](QA-2.3.7-sse-websocket-polling-and-http.md#topic-2-3-7) provides the streaming/reconnection context.

The GraphQL core specification does not prescribe HTTP status handling. A separate GraphQL-over-HTTP working draft addresses transport behavior, including response media types and error distinctions. Treat it as a working draft and verify the implementation's contract; “GraphQL always returns 200” is too broad. A cache also needs an explicit strategy for operation identity, variables, user scope, and invalidation. A single endpoint does not make caching impossible, but ordinary URL-only caching assumptions no longer describe every result.

## 4.1.5.4 Give internal operations an explicit typed boundary

The processing worker's question is different: “submit this job, then watch its progress using a generated client.” gRPC defines named services and methods, commonly from Protocol Buffers schemas. A compiler generates message and client/server interface code so Python and another supported language can share a machine-checkable boundary.

This illustrative proto3 fragment names a service with a unary read and a server-streaming watch. Request and response messages are shown so the signatures have concrete meaning; compiling it and implementing its handlers are outside this conceptual comparison.

```protobuf
syntax = "proto3";
package documents.v1;
message GetRequest { string document_id = 1; }
message Document { string title = 1; }
message WatchRequest { string job_id = 1; }
message JobEvent { int64 sequence = 1; string state = 2; }
service Documents {
  rpc GetDocument(GetRequest) returns (Document);
  rpc WatchJob(WatchRequest) returns (stream JobEvent);
}
```

Unary means one request message and one response message. Server streaming means one request followed by a sequence of response messages. Client streaming reverses that shape; bidirectional streaming permits a sequence in both directions. A stream's message boundaries are application-visible, unlike the arbitrary byte chunks an ordinary socket read supplies.

The numbers after the field names are wire identities. In this schema, title is field 1. Reusing that number for an unrelated meaning can cause an old client to interpret new bytes incorrectly even when a source-level name looks sensible. Preserve field numbers and reserve deleted numbers/names as appropriate. Type compatibility, field presence, defaults, and semantic changes still need review; generated code does not eliminate contract evolution.

The `documents.v1` namespace can help organize a versioned contract, but it does not itself define a migration policy. As in 4.1.4, coordinate old/new callers, adapters, and retirement. Metadata can carry authentication or tracing information; the service must still authorize the document and job rather than trust a tenant identifier merely because it arrived in a typed request.

RPCs also have deadlines, cancellation, and terminal status. A deadline bounds how long a caller waits; cancellation must be observed and propagated by the implementation where supported. Neither proves an already committed side effect was undone. A deadline-exceeded retry of a purchase still needs [4.1.2's operation identity](QA-4.1.2-http-idempotency.md#topic-4-1-2).

Native gRPC success is not determined by HTTP status alone: its final RPC status and metadata, commonly carried in trailers, matter. Monitoring only HTTP 200 responses can hide failed RPCs. Browser integration also needs an explicit transport design, such as gRPC-Web or a gateway; a native gRPC client contract is not automatically something ordinary browser fetch can consume unchanged.

## 4.1.5.5 Choose by following the operation through its failure boundary

| Question in our scenario | Resource-oriented HTTP | GraphQL | gRPC |
|---|---|---|---|
| Who shapes the result? | Server representation, possibly negotiated/expanded | Client selection within the schema | Defined response message and method |
| Stable document retrieval | Direct resource and HTTP validators fit naturally | A query selects the required fields | A unary method returns a typed message |
| Varied dashboard screens | Add or expand representations deliberately | Field selection can serve different shapes | Add response fields or methods deliberately |
| Internal progress stream | Define an HTTP event protocol | Define subscription transport and replay | Server-streaming RPC supplies message framing |
| Work that remains | Authorization, bounds, versioning, retries | Same, plus resolver cost/partial errors | Same, plus RPC status/deadline handling |

The table is a mapping of design effort, not a speed ranking. For our current hypothetical service, resource-oriented HTTP is a reasonable browser-facing baseline because the workflow already has document, job, and cursor contracts. A GraphQL aggregation layer becomes attractive when materially different client views justify its schema and resolver governance. A gRPC worker boundary becomes attractive when generated contracts and streaming RPCs fit the internal deployment. Those are conditional design judgments, not measured recommendations to replace an existing stack.

All three can cooperate. A browser-facing API may call an internal gRPC service, which reads PostgreSQL. The public response-sharing policy, RPC authorization, database transaction, and worker retry protocol each supply different properties. Crossing another interface does not move every guarantee to that interface.

## 4.1.5.6 Try the measurement before the migration

A proposal says that GraphQL will reduce 51 SQL queries to one because the browser will make one request. What evidence is missing? **Explanation:** trace resolvers and count backend calls for a representative document list. One network exchange can still contain one list query and 50 owner queries. Compare the same authorized result and apply batching or a joined loader before attributing an improvement to the interface style.

For a substantial variation, design the internal WatchJob stream's recovery rule. **Solution reasoning:** include a stable job identity and event sequence, retain a defined history or provide a current-state resynchronization, and let a reconnect specify its last applied position. Test duplicate delivery, a gap after retention expires, and a deadline after a committed event. Streaming RPC framing does not retain history or deduplicate application processing. Keep those responsibilities explicit whichever interface carries the stream.

An interface earns its place by making the caller's useful operation clear and its costs governable. Choose the contract you can explain through selection, execution, evolution, and failure—not the acronym that promises to remove those decisions.

## Sources

- [Roy Fielding: Architectural Styles and the Design of Network-based Software Architectures, Chapter 5](https://ics.uci.edu/~fielding/pubs/dissertation/rest_arch_style.htm) — 2000 dissertation; original REST constraints and their architectural motivation.
- [GraphQL Specification, September 2025 edition](https://spec.graphql.org/September2025/) — typed selections, execution, resolver results, mutation ordering, and error/null propagation.
- [GraphQL over HTTP, working draft](https://http-spec.graphql.org/draft/) — transport-specific behavior distinct from the core language specification; draft status checked on the verification date.
- [gRPC: Core concepts, architecture and lifecycle](https://grpc.io/docs/what-is-grpc/core-concepts/) — service methods, unary and streaming calls, metadata, deadlines, cancellation, and RPC status.
- [gRPC-Web: Official project](https://github.com/grpc/grpc-web) — the distinct browser-client protocol and proxy integration boundary referenced in the comparison.
- [Protocol Buffers: Language Guide, proto3](https://protobuf.dev/programming-guides/proto3/) — field-number identity, schema evolution, and reserved fields used in the illustrative contract.

Verified on: 2026-12-12

# Backend Engineering

# Table of Contents (Basic to Advanced, Language-Agnostic)

---

## PART 0: Foundations

### Chapter 1: How the Web and Networks Work

- Client-server model, request-response cycle
- IP addresses, ports, sockets, packet routing
- TCP vs UDP (handshake, reliability, flow and congestion control)
- DNS resolution, DNS caching, TTL
- HTTP/1.1, HTTP/2, HTTP/3 (QUIC), methods, status codes, headers, cookies, caching headers
- TLS/SSL basics, HTTPS
- WebSockets, long polling, short polling, server-sent events
- Proxies (forward vs reverse), web server vs application server

### Chapter 2: Operating System and Linux Essentials

- Processes, threads, memory, file descriptors, signals
- File system, permissions, users and groups
- Command line navigation, piping, searching (grep-style tools), shell scripting basics
- Package management
- Sockets and I/O models (blocking, non-blocking, multiplexing)
- Containers as isolated Linux processes (namespaces, cgroups)

### Chapter 3: Programming and Computer Science Fundamentals (Language-Agnostic)

- Variables, types, control flow, functions, error handling, exceptions
- Data structures (arrays, maps, sets, linked lists, trees, heaps, graphs)
- Algorithms and complexity (Big-O), sorting, searching, hashing
- Modules, packages, dependency management
- Object-oriented programming concepts (classes, interfaces, inheritance, polymorphism, encapsulation, abstraction)
- Functional programming concepts (immutability, pure functions, higher-order functions)
- Serialization formats (JSON, XML, YAML, Protocol Buffers, Avro, MessagePack)

### Chapter 4: Version Control and Collaboration

- Git model: commits, branches, merging, rebasing, stash, conflict resolution
- Pull requests, code review practice
- Branching strategies (trunk-based development, Git Flow)
- Semantic versioning, changelogs, monorepo vs polyrepo

---

## PART 1: Databases

### Chapter 5: Database Fundamentals

- [5.1 Data vs information, DBMS roles, file storage vs database storage](p1c5.1-data-information.md)
- [Block, object, and file storage](p1c5.2-block-object-and-file-storage.md)
- [Relational model: tables, rows, keys (primary, foreign, composite, surrogate), constraints](https://)
- [SQL basics: SELECT, INSERT, UPDATE, DELETE, filtering, sorting, aggregation, GROUP BY, HAVING](https://)
- [Joins (inner, outer, cross, self), subqueries, CTEs, window functions, views](https://)
- [Data types, NULL semantics, DDL vs DML vs DCL vs TCL](https://)

### Chapter 6: Data Modeling and Schema Design

- Entity-relationship modeling
- Normalization (1NF to BCNF) and denormalization
- One-to-one, one-to-many, many-to-many relationships
- Schema migrations and versioning
- Soft deletes, audit columns, temporal data
- Multi-tenancy data models
- Designing for access patterns

### Chapter 7: Indexing and Query Optimization

- How indexes work (B-tree, hash, bitmap, covering, composite, partial, full-text)
- Query planner, EXPLAIN plans, statistics
- Index selection trade-offs (read speed vs write cost)
- N+1 query problem, pagination strategies (offset, keyset/cursor)
- ORM benefits and pitfalls, raw queries, query builders
- Connection pooling

### Chapter 8: Transactions and Concurrency Control

- ACID properties
- Isolation levels and anomalies (dirty read, non-repeatable read, phantom read, write skew)
- Locking (pessimistic vs optimistic), deadlocks
- MVCC
- Savepoints, transaction boundaries in application code
- Idempotent writes

### Chapter 9: NoSQL Databases

- Key-value stores
- Document databases
- Wide-column stores
- Graph databases
- Time-series databases
- Search engines (inverted indexes, relevance scoring)
- Vector databases (embeddings, similarity search, hybrid search)
- SQL vs NoSQL: choosing based on data shape and access pattern
- Polyglot persistence

### Chapter 10: Caching

- Caching layers (client, CDN, application, database)
- Cache patterns: cache-aside, read-through, write-through, write-behind
- Eviction policies (LRU, LFU, TTL)
- Cache invalidation, stampede/thundering herd, cache penetration
- Distributed caching, in-memory data stores
- Semantic caching for LLM calls

### Chapter 11: Storage Engine Internals

- B-tree based vs LSM-tree based engines
- Write-ahead log (WAL), checkpoints, crash recovery
- Page structure, buffer pool, compaction
- Row-oriented vs column-oriented storage
- In-memory databases

### Chapter 12: Replication, Partitioning, and Sharding

- Leader-follower, multi-leader, leaderless replication
- Synchronous vs asynchronous replication, replication lag, read replicas
- Horizontal vs vertical partitioning
- Sharding strategies (range, hash, directory, geo), resharding, hot spots, consistent hashing
- Cross-shard queries and transactions

### Chapter 13: Distributed Databases and Consensus

- CAP theorem, PACELC
- Consistency models (strong, linearizable, sequential, causal, eventual)
- Consensus algorithms (Paxos, Raft), leader election, failure detection, gossip
- Two-phase commit, three-phase commit, distributed transactions
- NewSQL and distributed SQL, globally distributed databases (clock-based consistency)
- Cloud-native and disaggregated storage-compute databases

### Chapter 14: Data Platform Concepts

- OLTP vs OLAP
- Data warehouses, data lakes, lakehouses
- ETL vs ELT, batch vs stream processing
- Change data capture (CDC)
- Backup, restore, point-in-time recovery, disaster recovery, retention, archival
- Database operations: monitoring, capacity planning, upgrades, zero-downtime migrations

---

## PART 2: System Design, High-Level Design (HLD)

### Chapter 15: System Design Fundamentals

- [HLD vs LLD (scope, audience, outputs)](./p2c151.md)
- [Functional vs non-functional requirements](./p2c152.md)
- [Scalability (vertical vs horizontal), availability, reliability, fault tolerance, maintainability, latency vs throughput](./p2c153.md)
- [SLI, SLO, SLA, error budgets](./p2c154.md)
- [Back-of-the-envelope estimation (QPS, storage, bandwidth, memory)](./p2c155.md)
- [A framework for design problems: clarify requirements, estimate scale, high-level architecture, component breakdown, data flow, storage, consistency model, bottlenecks, trade-offs, future scaling](./p2c156.md)

### Chapter 16: API Design

- [REST principles, resource modeling, idempotency, safe methods](./p2c161.md)
- [Versioning, pagination, filtering, sorting, error formats, rate-limit headers](./p2c162.md)
- [OpenAPI specification, API-first design](./p2c163.md)
- [GraphQL (schemas, resolvers, N+1, batching)](./p2c164.md)
- [gRPC and Protocol Buffers, streaming RPC](\./p2c165.md)
- [WebSockets and server-sent events for real-time APIs](./p2c165.md)
- [Webhooks](./p2c167.md)
- [Idempotency keys, retries, timeouts](./p2c168.md)
- [Backward compatibility and deprecation policy](./p2c169.md)

### Chapter 17: Load Balancing, Proxies, and Traffic Management

- [Layer 4 vs Layer 7 load balancing](./p2c17-Load-Balancing-Proxies-and-Traffic-Management.md#32-layer-4-versus-layer-7-in-motion)
- [Algorithms (round robin, least connections, consistent hashing, weighted)](./p2c17-Load-Balancing-Proxies-and-Traffic-Management.md#33-algorithms-how-the-balancer-chooses)
- [Health checks, sticky sessions, session management](./p2c17-Load-Balancing-Proxies-and-Traffic-Management.md#34-health-checks-and-keeping-bad-servers-out)
- [Reverse proxy, API gateway, service mesh basics](./p2c17-Load-Balancing-Proxies-and-Traffic-Management.md#36-reverse-proxies-gateways-and-meshes-in-practice)
- [CDN and edge delivery](./p2c17-Load-Balancing-Proxies-and-Traffic-Management.md#37-cdn-and-edge-delivery)
- [Rate limiting (token bucket, leaky bucket, fixed/sliding window)](./p2c17-Load-Balancing-Proxies-and-Traffic-Management.md#38-rate-limiting-the-algorithms)
- [Throttling, backpressure, load shedding](./p2c17-Load-Balancing-Proxies-and-Traffic-Management.md#39-throttling-backpressure-and-load-shedding)

### Chapter 18: Resilience Patterns

- [Timeouts, retries with exponential backoff and jitter](./p2c18-Resilience-Patterns.md#1-the-opening-headache-and-timeouts)
- [Circuit breaker, bulkhead, fallback, graceful degradation](./p2c18-Resilience-Patterns.md#3-circuit-breakers-and-bulkheads)
- [Redundancy, failover, multi-AZ and multi-region design](./p2c18-Resilience-Patterns.md#5-redundancy-failover-multi-az-and-multi-region-design)
- [Health checks, heartbeats](./p2c18-Resilience-Patterns.md#6-health-checks-and-heartbeats)
- [Idempotency and exactly-once illusions](./p2c18-Resilience-Patterns.md#7-idempotency-and-the-exactly-once-illusion)
- [Dead letter queues](./p2c18-Resilience-Patterns.md#8-dead-letter-queues)
- [Chaos and failure-mode thinking](./p2c18-Resilience-Patterns.md#9-chaos-and-failure-mode-thinking)

### Chapter 19: Large-Scale Design Case Studies

- [URL shortener](./p2c19.md#2-case-study-1-url-shortener)
- [rate limiter](./p2c19.md#3-case-study-2-rate-limiter)
- [key-value store](./p2c19.md#4-case-study-3-key-value-store)
- [Chat and messaging system](./p2c19.md#5-case-study-4-chat-and-messaging-system)
- [notification system](./p2c19.md#6-case-study-5-notification-system)
- [News feed / timeline](./p2c19.md#7-case-study-6-news-feed-and-timeline)
- [social graph](./p2c19.md#8-case-study-7-social-graph)
- [File storage and sharing](./p2c19.md#9-case-study-8-file-storage-and-sharing)
- [video streaming](./p2c19.md#10-case-study-9-video-streaming)
- [Ride-hailing / location services](./p2c19.md#11-case-study-10-ride-hailing-and-location-services)
- [search autocomplete](./p2c19.md#12-case-study-11-search-autocomplete)
- [Payment system](./p2c19.md#13-case-study-12-payment-system)
- [ticket/seat booking (concurrency-safe)](https://)
- [Web crawler](./p2c19.md#15-case-study-14-web-crawler)
- [distributed ID generator](./p2c19.md#16-case-study-15-distributed-id-generator)
- [distributed lock service](./p2c19.md#17-case-study-16-distributed-lock-service)
- [Systems that include LLM RAG components](./p2c19.md#18-case-study-17-systems-with-llm-and-rag-components)

### Chapter 20: Advanced Distributed Systems Concepts


- [The Opening Hook and the Method](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#1-the-opening-hook-and-the-method)
- [Time, Clocks and Ordering](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#2-time-clocks-and-ordering)
- [Leases, Fencing and Coordination Services](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#3-leases-fencing-and-coordination-services)
- [Quorums, Read Repair and Anti-Entropy](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#4-quorums-read-repair-and-anti-entropy)
- [Consistency Versus Availability](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#5-consistency-versus-availability)
- [Probabilistic Data Structures](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#6-probabilistic-data-structures)
- [CRDTs and Conflict Resolution](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#7-crdts-and-conflict-resolution)
- [Multi-Region Active-Active Design](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#8-multi-region-active-active-design)
- [Takeaway](./P2c20-QA-Advanced-Distributed-Systems-Concepts.md#9-takeaway)

---

## PART 3: Low-Level Design (LLD)

### Chapter 21: Object-Oriented Design Foundations

- [The Opening Hook and the Method](./p2c21-QA-Object-Oriented-Design-Foundations.md#1-the-opening-hook-and-the-method)
- [Objects, Classes and Encapsulation](./p2c21-QA-Object-Oriented-Design-Foundations.md#2-objects-classes-and-encapsulation)
- [Constructors and Keeping Objects Valid](./p2c21-QA-Object-Oriented-Design-Foundations.md#3-constructors-and-keeping-objects-valid)
- [Abstraction: Interfaces and Abstract Types](./p2c21-QA-Object-Oriented-Design-Foundations.md#4-abstraction-interfaces-and-abstract-types)
- [Polymorphism](./p2c21-QA-Object-Oriented-Design-Foundations.md#5-polymorphism)
- [Inheritance and Its Limits](./p2c21-QA-Object-Oriented-Design-Foundations.md#6-inheritance-and-its-limits)
- [Association, Aggregation and Composition](./p2c21-QA-Object-Oriented-Design-Foundations.md#7-association-aggregation-and-composition)
- [Procedural Versus Object-Oriented Thinking](./p2c21-QA-Object-Oriented-Design-Foundations.md#8-procedural-versus-object-oriented-thinking)
- [Takeaway](./p2c21-QA-Object-Oriented-Design-Foundations.md#9-takeaway)

### Chapter 22: UML and Modeling

<!-- - Class diagrams, object diagrams
- Sequence diagrams, activity diagrams, state diagrams, use case diagrams
- Database schema design at LLD level (tables, indexes, constraints)
- API contracts at class/module level -->

- [The Opening Hook and the Method](./p2c22-QA-UML-and-Modeling.md#1-the-opening-hook-and-the-method)
- [Class and Object Diagrams: What Exists and How It Connects](./p2c22-QA-UML-and-Modeling.md#2-class-and-object-diagrams-what-exists-and-how-it-connects)
- [Sequence Diagrams: Who Calls Whom, and in What Order](./p2c22-QA-UML-and-Modeling.md#3-sequence-diagrams-who-calls-whom-and-in-what-order)
- [Use Case and Activity Diagrams: Goals, Steps and Branches](./p2c22-QA-UML-and-Modeling.md#4-use-case-and-activity-diagrams-goals-steps-and-branches)
- [State Diagrams: What a Thing May Do Next](./p2c22-QA-UML-and-Modeling.md#5-state-diagrams-what-a-thing-may-do-next)
- [Database Schema Design at the LLD Level](./p2c22-QA-UML-and-Modeling.md#6-database-schema-design-at-the-lld-level)
- [API Contracts at the Class and Module Level](./p2c22-QA-UML-and-Modeling.md#7-api-contracts-at-the-class-and-module-level)
- [Keeping Diagrams Honest](./p2c22-QA-UML-and-Modeling.md#8-keeping-diagrams-honest)
- [Takeaway](./p2c22-QA-UML-and-Modeling.md#9-takeaway)

### Chapter 23: Design Principles

<!-- - SOLID (single responsibility, open-closed, Liskov substitution, interface segregation, dependency inversion)
- GRASP, DRY, KISS, YAGNI
- Law of Demeter, composition over inheritance
- Coupling and cohesion, modularity and interfaces
- Dependency injection and inversion of control -->

- [The Opening Hook and the Method](./p2c23-QA-Design-Principles.md#1-the-opening-hook-and-the-method)
- [Single Responsibility, Coupling and Cohesion](./p2c23-QA-Design-Principles.md#2-single-responsibility-coupling-and-cohesion)
- [Open-Closed: Extending Without Editing](./p2c23-QA-Design-Principles.md#3-open-closed-extending-without-editing)
- [Liskov Substitution and Interface Segregation](./p2c23-QA-Design-Principles.md#4-liskov-substitution-and-interface-segregation)
- [Dependency Inversion, Dependency Injection and Inversion of Control](./p2c23-QA-Design-Principles.md#5-dependency-inversion-dependency-injection-and-inversion-of-control)
- [DRY, KISS and YAGNI: Principles That Pull Against Each Other](./p2c23-QA-Design-Principles.md#6-dry-kiss-and-yagni-principles-that-pull-against-each-other)
- [GRASP: Deciding Who Does the Work](./p2c23-QA-Design-Principles.md#7-grasp-deciding-who-does-the-work)
- [Law of Demeter, Composition Over Inheritance and Modularity](./p2c23-QA-Design-Principles.md#8-law-of-demeter-composition-over-inheritance-and-modularity)
- [Takeaway](https://)

### Chapter 24: Design Patterns

<!-- - Creational: Singleton, Factory, Abstract Factory, Builder, Prototype
- Structural: Adapter, Decorator, Proxy, Facade, Composite, Bridge, Flyweight
- Behavioral: Strategy, Observer, Command, State, Template Method, Chain of Responsibility, Iterator, Mediator, Visitor
- Anti-patterns and when not to use patterns -->

- [The Opening Hook and the Method](./p2c24-QA-Design-Patterns.md#1-the-opening-hook-and-the-method)
- [Creational Patterns I: Singleton, Factory Method and Abstract Factory](./p2c24-QA-Design-Patterns.md#2-creational-patterns-i-singleton-factory-method-and-abstract-factory)
- [Creational Patterns II: Builder and Prototype](./p2c24-QA-Design-Patterns.md#3-creational-patterns-ii-builder-and-prototype)
- [Structural Patterns I: Adapter, Facade and Proxy](./p2c24-QA-Design-Patterns.md#4-structural-patterns-i-adapter-facade-and-proxy)
- [Structural Patterns II: Decorator, Composite, Bridge and Flyweight](./p2c24-QA-Design-Patterns.md#5-structural-patterns-ii-decorator-composite-bridge-and-flyweight)
- [Behavioral Patterns I: Strategy, State and Template Method](./p2c24-QA-Design-Patterns.md#6-behavioral-patterns-i-strategy-state-and-template-method)
- [Behavioral Patterns II: Observer, Command and Mediator](./p2c24-QA-Design-Patterns.md#7-behavioral-patterns-ii-observer-command-and-mediator)
- [Behavioral Patterns III: Chain of Responsibility, Iterator and Visitor](./p2c24-QA-Design-Patterns.md#8-behavioral-patterns-iii-chain-of-responsibility-iterator-and-visitor)
- [Anti-Patterns and When Not to Use Patterns](./p2c24-QA-Design-Patterns.md#9-anti-patterns-and-when-not-to-use-patterns)
- [Takeaway](./p2c24-QA-Design-Patterns.md#10-takeaway)

### Chapter 25: Concurrency in LLD

- Thread-safe class design, immutability
- Locks, semaphores, atomic operations, concurrent collections
- Race conditions, deadlocks, livelocks, starvation
- Producer-consumer, reader-writer, thread pools
- Preventing double booking and lost updates

### Chapter 26: Error Handling, Validation, and Logging in Code

- Exceptions vs error values, failure propagation
- Input validation, invariants, defensive programming
- Logging levels, structured logging, correlation IDs
- Configuration management in code

### Chapter 27: LLD Case Studies

- Parking lot, elevator system, library management
- Movie ticket booking, ATM, vending machine
- Rate limiter, cache (LRU), logger framework
- Chess/board game, splitwise-style expense sharing
- Notification service, task scheduler, in-memory file system

---

## PART 4: Asynchronous Programming and Messaging

### Chapter 28: Concurrency vs Parallelism, Sync vs Async

- Blocking vs non-blocking, CPU-bound vs I/O-bound work
- Processes vs threads vs coroutines vs green/virtual threads
- Context switching costs

### Chapter 29: Concurrency Models

- Single-threaded event loop
- Shared-memory threads with locks
- Communicating Sequential Processes (CSP / channels)
- Actor model, supervision trees
- Software Transactional Memory
- Reactive streams and backpressure
- Choosing and mixing models

### Chapter 30: Async Programming Mechanics

- Callbacks, promises/futures, async/await
- Event loop, task scheduling, cooperative multitasking
- Cancellation, timeouts, error propagation
- Structured concurrency (task groups, scoped task lifetimes)
- Pitfalls: blocking the event loop, forgotten awaits, orphan tasks, unbounded concurrency
- Offloading CPU-bound work to worker pools

### Chapter 31: Background Jobs and Task Queues

- Job queues, workers, scheduling (delayed, recurring)
- Retries, backoff, idempotent jobs, job deduplication
- Priorities, concurrency limits, visibility timeouts
- Workflow engines and durable execution
- Scheduled and cron-style jobs

### Chapter 32: Messaging Fundamentals

- Message queues vs publish/subscribe vs streams
- Producers, consumers, brokers, topics, queues, exchanges, routing
- Point-to-point vs fan-out
- Message formats, schemas, schema registry, schema evolution
- Acknowledgements, prefetch, ordering, partitions, consumer groups
- Delivery semantics: at-most-once, at-least-once, exactly-once
- Idempotent consumers, deduplication, dead letter queues, poison messages

### Chapter 33: Event Streaming Platforms

- Log-based brokers, partitions, offsets, retention, compaction
- Consumer groups and rebalancing
- Stream processing (windowing, joins, stateful processing)
- Comparing brokers and routers (log-based streaming, traditional queues, lightweight messaging, managed cloud queues and pub/sub)
- Change data capture into streams

### Chapter 34: Event-Driven Patterns

- Events vs commands vs queries
- Event notification, event-carried state transfer
- Event sourcing, snapshots, projections
- CQRS and read models
- Transactional outbox and inbox patterns
- Saga pattern (choreography vs orchestration, compensating actions)
- Process managers, per-aggregate ordering
- Eventual consistency in practice

### Chapter 35: Real-Time Communication

- WebSockets, server-sent events, long polling at scale
- Pub/sub fan-out, presence, connection management
- Streaming APIs, gRPC streams
- Push notifications

---

## PART 5: Software Architecture

### Chapter 36: Architecture Fundamentals

- Architecture vs design, architectural drivers, quality attributes
- Layered (N-tier) architecture, MVC and related presentation patterns
- Twelve-factor app principles
- Architecture decision records (ADRs), trade-off analysis
- Conway's Law, team topology and architecture

### Chapter 37: Clean, Hexagonal, and Onion Architectures

- Dependency rule, ports and adapters
- Separating domain from infrastructure
- Testability benefits and costs

### Chapter 38: Domain-Driven Design

- Strategic DDD: ubiquitous language, bounded contexts, context maps, subdomains
- Tactical DDD: entities, value objects, aggregates, repositories, domain services, domain events
- Anti-corruption layers

### Chapter 39: Monoliths and Modular Monoliths

- Monolith strengths and failure modes
- Modular monolith: enforced module boundaries, published interfaces, boundary tests
- Team size and system complexity as decision factors

### Chapter 40: Microservices

- Service decomposition, boundaries, sizing
- Inter-service communication (sync vs async), API gateway, BFF pattern
- Data ownership, database-per-service, distributed data consistency
- Service discovery, configuration, service mesh
- Distributed tracing, versioning, contract management
- Migration from monolith (strangler fig)
- Operational cost and when not to adopt

### Chapter 41: Serverless and Cloud-Native Architecture

- Functions as a service, event triggers, cold starts
- Managed services, backend-as-a-service
- Cost modeling, limits, vendor trade-offs
- Edge computing and edge-native design

### Chapter 42: Data Architecture Patterns

- Data mesh, data products
- Lambda and Kappa architectures
- Shared database vs database-per-service
- API composition, materialized views

### Chapter 43: Multi-Tenancy and SaaS Architecture

- Tenant isolation models (shared, schema-per-tenant, database-per-tenant)
- Tenant-aware authorization, billing, quotas
- Noisy-neighbor mitigation

### Chapter 44: AI-Integrated Backend Architecture

- Integrating LLMs through backend services
- Retrieval-augmented generation (RAG) pipelines, embeddings, vector stores
- Semantic caching, circuit breakers and fallbacks for model calls
- AI agents as architectural components, model-serving workloads
- Cost, latency, and reliability considerations

### Chapter 45: Architecture Evolution and Governance

- Evolutionary architecture, fitness functions
- Technical debt management, refactoring at scale
- Choosing patterns by complexity, team size, and testability needs
- Documentation (C4 model, diagrams as code)

---

## PART 6: DevOps and Deployment

### Chapter 46: DevOps Foundations

- DevOps culture, shared ownership, lifecycle
- SDLC models, Agile
- DORA metrics
- Networking and Linux for operations
- Scripting for automation

### Chapter 47: Containers

- Container images, layers, registries
- Writing container build files, multi-stage builds, image hardening
- Container networking and storage
- Running containers locally with multi-container setups

### Chapter 48: Container Orchestration

- Orchestrator architecture (control plane, nodes)
- Pods, deployments, services, ingress, config and secrets, volumes
- Scaling (horizontal, vertical, event-driven autoscaling)
- Packaging and templating (Helm, Kustomize)
- Scheduling, resource requests and limits, probes
- Operators and custom resources

### Chapter 49: CI/CD

- Continuous integration, continuous delivery vs continuous deployment
- Pipelines as code, caching, artifact management
- Trunk-based development, feature flags
- Environments (dev, staging, production, ephemeral/preview)
- Database migrations in pipelines

### Chapter 50: Deployment Strategies

- Recreate, rolling, blue-green, canary, shadow, A/B
- Progressive delivery, automated rollback
- Zero-downtime deployments and schema changes
- Release management, versioning

### Chapter 51: Infrastructure as Code and GitOps

- Declarative vs imperative provisioning
- State management, modules, drift detection
- Cloud-resource management through the orchestrator
- GitOps principles, reconciliation controllers, configuration drift handling
- Policy as code

### Chapter 52: Cloud Fundamentals

- Compute, storage, networking, identity services
- Regions, availability zones, VPCs, subnets, security groups
- Managed databases, queues, caches, object storage
- Shared responsibility model
- Cost optimization and FinOps

### Chapter 53: Observability

- Four signals: metrics, logs, traces, profiles
- OpenTelemetry instrumentation
- Metrics systems and dashboards, log aggregation, distributed tracing backends
- Alerting design, symptom vs cause alerts
- eBPF-based observability
- Health endpoints, synthetic monitoring

### Chapter 54: Site Reliability Engineering

- SLIs, SLOs, error budgets
- Incident response, on-call, runbooks, postmortems
- Capacity planning, load and scalability planning
- Disaster recovery (RTO, RPO), backup verification
- Toil reduction and automation

### Chapter 55: Platform Engineering

- Internal developer platforms (IDPs), developer portals
- Golden paths, self-service infrastructure
- Developer experience metrics
- AI-assisted operations (AIOps)

---

## PART 7: Security and Authentication

### Chapter 56: Security Fundamentals

- CIA triad, threat modeling (STRIDE-style analysis), attack surface
- Defense in depth, least privilege, secure by design
- Security in the SDLC (shift-left)
- Compliance and regulation basics

### Chapter 57: Cryptography Essentials

- Hashing, salting, key stretching, password hashing algorithms
- Symmetric vs asymmetric encryption, digital signatures
- Key management, rotation, hardware security modules
- TLS in depth, certificate lifecycle, mTLS
- Encryption at rest and in transit

### Chapter 58: Authentication

- Passwords, credential storage, MFA, account recovery
- Sessions and cookies (flags, rotation, fixation, CSRF defenses)
- Token-based authentication, JWT structure, signing algorithms, JWKS, validation pitfalls, refresh and revocation
- Passkeys, WebAuthn, FIDO2, passwordless flows
- Single sign-on, SAML, identity providers
- Machine-to-machine authentication, API keys, service accounts

### Chapter 59: OAuth 2.x and OpenID Connect

- OAuth 2.0 roles, grant types, scopes, consent
- Authorization code flow with PKCE, device flow
- OAuth 2.1 consolidation (draft status, mandatory PKCE, exact redirect matching)
- OpenID Connect: ID tokens, userinfo, discovery
- Token storage and exchange, federation

### Chapter 60: Authorization

- RBAC, ABAC, ReBAC, ACLs
- Policy engines and policy as code
- Object-level and function-level authorization
- Multi-tenant and hierarchical permissions
- Zero trust principles (per-request verification, continuous validation)

### Chapter 61: Application and API Security

- OWASP Top 10:2025: Broken Access Control, Security Misconfiguration, Software Supply Chain Failures, Cryptographic Failures, Injection, Insecure Design, Authentication Failures, Software or Data Integrity Failures, Security Logging and Alerting Failures, Mishandling of Exceptional Conditions
- OWASP API Security Top 10 (2023): BOLA, Broken Authentication, Broken Object Property Level Authorization, Unrestricted Resource Consumption, BFLA, Unrestricted Access to Sensitive Business Flows, SSRF, Security Misconfiguration, Improper Inventory Management, Unsafe Consumption of APIs
- Input validation and output encoding, SQL/NoSQL/command injection, XSS, CSRF, SSRF, deserialization flaws
- CORS, security headers, rate limiting and abuse prevention, DDoS basics
- File upload security, secure error handling

### Chapter 62: Secrets and Configuration Security

- Secrets managers, environment injection, rotation
- Secret scanning, preventing leaks in repositories and logs
- Secure configuration baselines

### Chapter 63: Supply Chain and Infrastructure Security

- Dependency management and vulnerability scanning
- SBOMs (SPDX, CycloneDX)
- SLSA levels, build provenance, artifact signing and transparency logs
- Container and image scanning, runtime security
- Infrastructure-as-code scanning, cloud security posture
- Network segmentation, firewalls, WAF, service mesh security

### Chapter 64: Security Testing and Operations

- SAST, DAST, IAST, dependency scanning, fuzzing
- Penetration testing, bug bounty, threat-driven testing
- Security logging, audit trails, SIEM, incident response
- Privacy by design, data protection, data retention and deletion
- Securing AI and LLM-integrated components (prompt injection, model and supply-chain integrity)

---

## PART 8: Testing and Quality Assurance

### Chapter 65: Testing Fundamentals

- Why test, test levels and types, verification vs validation
- Test pyramid, test trophy, choosing the shape for the system
- Test design techniques: equivalence partitioning, boundary value analysis, decision tables
- Test doubles: mocks, stubs, fakes, spies
- Testable design, determinism, flaky test handling

### Chapter 66: Unit Testing

- Structure (arrange-act-assert), naming, isolation
- Test data builders and factories
- Testing pure logic, error paths, edge cases
- TDD and BDD workflows

### Chapter 67: Integration Testing

- Testing with real dependencies in containers (databases, caches, brokers)
- Service virtualization and external HTTP mocking
- Database integration tests, migration tests
- Message queue and event-driven testing

### Chapter 68: API and Contract Testing

- API testing: status codes, schema, validation, auth, retries
- Consumer-driven contract testing
- OpenAPI and GraphQL schema validation
- Schema-based and property-based API testing

### Chapter 69: End-to-End, System, and Acceptance Testing

- E2E scope and keeping suites thin
- Smoke, regression, sanity, UAT
- Test environments, ephemeral environments, test data management
- Testing in production, feature-flag testing, shadow traffic

### Chapter 70: Advanced Test Techniques

- Property-based testing
- Fuzz testing
- Mutation testing (mutation score, scope, use on AI-generated tests)
- Snapshot and golden-file testing
- Testing concurrency and async code
- Testing distributed systems and eventual consistency

### Chapter 71: Performance Testing

- Load, stress, spike, endurance/soak tests
- Defining performance budgets, percentiles, latency distributions
- Benchmarking, profiling, bottleneck analysis
- Capacity and scalability validation

### Chapter 72: Resilience and Chaos Testing

- Steady-state hypotheses, fault injection
- Network latency, node and pod failure, dependency outage experiments
- Game days, disaster recovery drills

### Chapter 73: Quality Engineering Practices

- Code review, static analysis, linting, formatting
- Code coverage (line, branch) and its limits
- Continuous testing in CI/CD (per-PR, nightly, release gates)
- Quality metrics, defect lifecycle, bug triage
- Shift-left and shift-right testing
- Documentation quality, changelogs, release notes
- AI-assisted testing, human review of generated tests

---

## PART 9: Capstone

### Chapter 74: Putting It All Together

- Designing a system end to end: requirements, HLD, LLD, schema, APIs
- Implementation with async processing and messaging
- Security and authentication integration
- Tests at all levels, CI/CD pipeline, deployment strategy
- Observability, SLOs, and operational readiness
- Review against architecture decisions and trade-offs

---

## PART 10: Question Bank

### Chapter 75: Question Bank, Basic (100 Questions)

#### Foundations and Networking

1. What happens between typing a URL in a browser and seeing the page?
2. What is DNS, and how does name resolution work?
3. What is the difference between TCP and UDP?
4. What is the difference between HTTP and HTTPS?
5. What are the HTTP methods GET, POST, PUT, PATCH, and DELETE, and when is each used?
6. What do the status code classes 2xx, 3xx, 4xx, and 5xx mean?
7. What is the difference between a process and a thread?
8. What is a cookie, and how does it differ from a session?
9. What is the difference between stateless and stateful systems?
10. What is a reverse proxy?
11. What is the client-server model?
12. What is a port, and what is a socket?

#### Databases

1. What is a database, and why not store data in plain files?
2. What is the difference between a primary key and a foreign key?
3. What is the difference between SQL and NoSQL databases?
4. What is normalization?
5. What do the ACID properties stand for?
6. What is the difference between an inner join and a left join?
7. What is an index, and why does it speed up reads?
8. What is the difference between WHERE and HAVING?
9. What is the difference between DELETE, TRUNCATE, and DROP?
10. What is a transaction?
11. What is NULL, and how does it behave in comparisons?
12. What is a view?
13. What is a connection pool, and why is it used?
14. What is a cache, and why is it used?
15. What are the four main types of NoSQL databases?

#### APIs and System Design Basics

1. What is an API?
2. What is REST?
3. What does idempotent mean, and which HTTP methods are idempotent?
4. What is the difference between PUT and PATCH?
5. What is pagination, and why is it needed?
6. What is API versioning?
7. What is rate limiting?
8. What is the difference between horizontal and vertical scaling?
9. What is a load balancer?
10. What is a CDN?
11. What is the difference between latency and throughput?
12. What is availability, and how is it measured (the "nines")?
13. What is the difference between functional and non-functional requirements?
14. What is a single point of failure?
15. What is a webhook?

#### Low-Level Design

1. What are the four pillars of object-oriented programming?
2. What is the difference between a class and an object?
3. What is the difference between inheritance and composition?
4. What is the difference between an interface and an abstract class?
5. What is polymorphism?
6. What does each letter of SOLID stand for?
7. What do DRY, KISS, and YAGNI mean?
8. What is a design pattern?
9. What is the Singleton pattern, and what is its main drawback?
10. What is dependency injection?

#### Asynchronous Programming and Messaging

1. What is the difference between synchronous and asynchronous execution?
2. What is the difference between blocking and non-blocking I/O?
3. What is the difference between concurrency and parallelism?
4. What is a race condition?
5. What is a deadlock?
6. What are callbacks and promises/futures?
7. What is a message queue?
8. What is the difference between a queue and publish/subscribe?
9. What are a producer and a consumer?
10. What is a background job?

#### Architecture

1. What is a monolithic architecture?
2. What are microservices?
3. What is a layered (N-tier) architecture?
4. What is MVC?
5. What is an API gateway?
6. What is serverless computing?
7. What are a few of the twelve-factor app principles?
8. What is separation of concerns?

#### DevOps and Deployment

1. What is CI/CD?
2. What is a container, and how does it differ from a virtual machine?
3. What is the difference between an image and a container?
4. What is infrastructure as code?
5. What are dev, staging, and production environments?
6. What is a Git branch, and what does merging do?
7. What is a rolling deployment?
8. What are logs, metrics, and traces?
9. What is a health check?
10. What is a container orchestrator used for?

#### Security and Authentication

1. What is the difference between authentication and authorization?
2. Why are passwords hashed, and how is hashing different from encryption?
3. What is a salt?
4. What is a JWT?
5. What is OAuth in one sentence?
6. What is SQL injection, and how is it prevented?
7. What is cross-site scripting (XSS)?
8. What is cross-site request forgery (CSRF)?
9. What does TLS protect against?
10. What is the principle of least privilege?

#### Testing and Quality Assurance

1. What is the difference between unit, integration, and end-to-end tests?
2. What is the test pyramid?
3. What is test-driven development (TDD)?
4. What is the difference between a mock, a stub, and a fake?
5. What is a regression test?
6. What is code coverage?
7. What is a smoke test?
8. What is load testing?
9. What makes a test flaky?
10. What is the purpose of code review?

---

### Chapter 76: Question Bank, Medium (100 Questions)

#### Databases

1. Explain the transaction isolation levels and which anomaly each one prevents.
2. How does a B-tree index work, and why does column order matter in a composite index?
3. What is the difference between clustered and non-clustered indexes?
4. How do you diagnose a slow query using an execution plan?
5. What is the N+1 query problem, and how do you fix it?
6. When do you choose optimistic locking over pessimistic locking?
7. What are the trade-offs between offset pagination and keyset (cursor) pagination?
8. How do you add or rename a column with zero downtime?
9. How do you decide between normalizing and denormalizing a schema?
10. How do you model a many-to-many relationship that carries extra attributes?
11. What is MVCC at a high level, and what problem does it solve?
12. Compare cache-aside, write-through, and write-behind caching.
13. What are the main cache invalidation strategies?
14. How do synchronous and asynchronous replication differ, and what does replication lag break (for example read-your-writes)?
15. What are the main sharding strategies, and what are the downsides of hash versus range sharding?
16. When would you choose a document store, a relational database, or a wide-column store?

#### APIs and High-Level Design

1. What makes an API RESTful, and what are the common violations?
2. How would you design a consistent error response format?
3. How would you design idempotency keys for a payment endpoint?
4. How do you choose between REST, GraphQL, and gRPC?
5. How do you handle long-running operations (async request-reply, polling, webhooks)?
6. Compare the token bucket and sliding window rate limiting algorithms.
7. What is the difference between L4 and L7 load balancing, and what algorithms are used?
8. What are the drawbacks of sticky sessions, and how do you externalize session state?
9. How does CDN caching work, and how do cache-control headers affect it?
10. What are ETags and conditional requests?
11. How would you estimate storage and QPS for a service with 10 million daily active users?
12. Explain the CAP theorem accurately, including common misconceptions.
13. Compare strong and eventual consistency with examples.
14. How do you design for high availability (redundancy, failover, multi-AZ)?
15. Compare WebSockets, server-sent events, and long polling.
16. What approaches exist for generating short keys in a URL shortener?

#### Low-Level Design

1. Explain the Liskov substitution principle with an example of a violation.
2. What is the difference between the Strategy and State patterns?
3. Where is the Observer pattern useful in backend systems?
4. Compare Factory, Abstract Factory, and Builder.
5. What is the difference between Decorator and Proxy?
6. How would you design a thread-safe LRU cache?
7. How would you design a parking lot system (classes and relationships)?
8. What is the difference between dependency inversion and dependency injection?
9. How would you model an order lifecycle as a state machine?
10. How would you design a rate limiter class with pluggable algorithms?

#### Asynchronous Programming and Messaging

1. How does an event loop handle many connections on one thread, and what blocks it?
2. When would you use async/await versus threads?
3. What is structured concurrency, and why does it help?
4. How do you size a thread pool for CPU-bound versus I/O-bound work?
5. Give an example of a race condition and ways to prevent it.
6. What are the conditions for deadlock, and how can it be prevented?
7. Explain at-most-once, at-least-once, and exactly-once delivery, and how exactly-once is approximated in practice.
8. How do you implement an idempotent consumer?
9. What is a dead letter queue, and how do you handle poison messages?
10. How do partitions, ordering guarantees, and consumer groups work in a log-based broker?
11. When would you choose a traditional queue over a log-based broker?
12. Why use exponential backoff with jitter for retries?
13. What is backpressure, and how can it be handled?
14. What problem does the transactional outbox pattern solve?
15. Compare saga choreography and orchestration.
16. What are visibility timeouts, retries, and deduplication in a job queue?

#### Architecture

1. When do you choose a modular monolith over microservices?
2. Explain hexagonal architecture (ports and adapters).
3. What is the dependency rule in clean architecture?
4. What is an aggregate in DDD, and what role do invariants play?
5. What is the relationship between a bounded context and a microservice?
6. When is CQRS worth its cost?
7. What are the consequences of database-per-service for joins and reporting?
8. Compare an API gateway, a service mesh, and a backend-for-frontend.
9. What is the strangler fig migration pattern?
10. What are serverless cold starts and platform limits?

#### DevOps and Deployment

1. What are the benefits of multi-stage container builds?
2. What is the difference between resource requests and limits?
3. What is the difference between liveness, readiness, and startup probes?
4. Compare blue-green, canary, and rolling deployments.
5. What are the principles of GitOps?
6. What are state and drift in infrastructure-as-code tools?
7. How should secrets be handled in CI/CD pipelines?
8. How do feature flags relate to trunk-based development?
9. What are SLI, SLO, SLA, and error budget?
10. What are the three observability signals, and how are they correlated?
11. How do you run database migrations safely in a pipeline?
12. What signals can drive horizontal autoscaling?

#### Security and Authentication

1. Compare session-based and token-based authentication.
2. What are the common JWT pitfalls (algorithm confusion, revocation, storage)?
3. Walk through the OAuth 2.0 authorization code flow with PKCE.
4. What is the difference between OAuth 2.0 and OpenID Connect?
5. Compare RBAC and ABAC.
6. What is BOLA/IDOR, and how is it prevented?
7. What is CORS, and why does it exist?
8. How should secrets and keys be stored and rotated?
9. Why use slow, adaptive password hashing algorithms?
10. What is SSRF, and how is it mitigated?

#### Testing and Quality Assurance

1. When do you use a mock versus a fake?
2. How do you test code that depends on a database (containerized dependencies)?
3. What is consumer-driven contract testing?
4. Compare the test pyramid and the test trophy.
5. How do you handle flaky tests?
6. Compare line coverage, branch coverage, and mutation score.
7. Give an example of property-based testing.
8. What is the difference between load, stress, soak, and spike tests?
9. How do you test asynchronous message consumers?
10. How do you test in production safely (feature flags, shadow traffic)?

---

### Chapter 77: Question Bank, Advanced (100 Questions)

#### Database Internals and Distributed Data

1. Compare B-tree and LSM-tree engines in terms of write, read, and space amplification.
2. Describe write-ahead logging and the steps of crash recovery.
3. Compare snapshot isolation and serializable isolation, including write skew and serializable snapshot isolation.
4. How does MVCC garbage collection (vacuuming) cause operational issues?
5. How do cardinality estimation errors in the query planner hurt performance?
6. How do you choose a shard key and reshard without downtime?
7. Explain consistent hashing with virtual nodes.
8. How do you provide read-your-writes and monotonic reads over replicas?
9. How does leader election work during failover, and how is split brain prevented?
10. How can multi-leader replication conflicts be resolved (last-write-wins, CRDTs, custom merge)?
11. Why is two-phase commit blocking, and what are the alternatives?
12. Explain Raft: leader election, log replication, and safety.
13. Compare Paxos and Raft.
14. How do globally distributed SQL databases achieve external consistency (clock-based approaches, hybrid logical clocks)?
15. When do column stores outperform row stores (compression, vectorized execution)?

#### Distributed Systems Concepts

1. Compare linearizability, sequential consistency, and causal consistency.
2. When do you use logical, vector, or hybrid logical clocks?
3. What does R + W > N guarantee, and where does it fail (sloppy quorums, hinted handoff)?
4. How do anti-entropy, Merkle trees, and read repair work?
5. How do gossip protocols and failure detectors (such as phi-accrual) work?
6. Why are lock-with-TTL schemes unsafe, and how do leases and fencing tokens fix this?
7. Which CRDT types exist, and when are they appropriate?
8. What does "exactly-once" realistically mean (effectively-once processing)?
9. How do you handle hot keys and hot partitions in caches and databases?
10. How do you mitigate cache stampedes (request coalescing, probabilistic early expiration)?
11. Why does tail latency matter, and how do fan-out amplification and hedged requests affect it?
12. How do load shedding, admission control, and adaptive concurrency limits work?
13. What are retry storms and metastable failures?
14. How do queueing theory basics (Little's law) help in capacity planning?
15. What are the challenges of multi-region active-active (conflicts, failover, data residency)?
16. Compare disaster recovery strategies by RTO and RPO (backup-restore, pilot light, warm standby, active-active).
17. What is cell-based architecture, and how does it limit blast radius?
18. How do you design idempotent APIs that survive retries and partial failures?
19. What are the failure modes of service discovery and health-check propagation?
20. How do you migrate a data store with zero downtime (dual writes, backfill, verification)?

#### Concurrency and Low-Level Design

1. Explain memory models, happens-before, and visibility.
2. How do lock-free structures and compare-and-swap work, and what is the ABA problem?
3. How do you analyze and reduce lock contention (lock striping, sharding)?
4. How can reader-writer locks cause starvation?
5. Compare the actor model and CSP regarding failure and supervision.
6. Compare virtual/green threads with async programming.
7. How do you propagate cancellation, timeouts, and deadlines across layers?
8. How do bounded queues and thread pool rejection policies affect stability?
9. How do you design an extensible plugin architecture without violating the open-closed principle?
10. When do rich domain models and anemic models each fail?

#### Asynchronous Programming and Messaging

1. How do idempotent producers and transactions give exactly-once semantics in a log-based broker?
2. How do you mitigate consumer rebalancing problems (static membership, cooperative rebalancing)?
3. How does partition key choice affect skew, ordering, and throughput?
4. What is log compaction, and what are its use cases?
5. Explain event time versus processing time, watermarks, and late data.
6. What are the windowing types, and how does stateful stream processing recover (checkpoints)?
7. Why are stream joins expensive in state?
8. How do event sourcing snapshots, schema upcasting, and replay work?
9. How do you rebuild CQRS projections and handle eventual consistency in the UX?
10. Compare outbox with CDC against a polling publisher, including ordering.
11. How does the inbox pattern work, and how do you bound deduplication storage?
12. What are the failure modes of sagas (compensation failure, pivot transactions, isolation anomalies)?
13. What are schema registry compatibility modes (backward, forward, full)?
14. How do retry topics and DLQ replay strategies work?
15. When do durable execution and workflow engines beat hand-rolled sagas?

#### Architecture

1. What are evolutionary architecture and fitness functions?
2. Explain context mapping patterns (anti-corruption layer, shared kernel, customer-supplier, conformist).
3. How do you split a shared database during monolith decomposition, and what are the hazards?
4. What is a distributed monolith, and how do you fix one?
5. How does aggregate size affect consistency boundaries?
6. Compare a data mesh with a centralized warehouse.
7. How do you evolve APIs across many consumers (tolerant reader, compatibility rules)?
8. Compare multi-tenancy isolation models and their trade-offs.
9. Compare backend-for-frontend and GraphQL federation.
10. What failure, cost, and latency concerns arise when integrating LLM/RAG components into a backend?

#### DevOps, SRE, and Platform

1. How do scheduling, requests, limits, QoS classes, and eviction interact in an orchestrator?
2. Explain the control loop/reconciliation pattern and operators.
3. How does progressive delivery use automated analysis and rollback criteria?
4. What is the expand/contract pattern for schema changes?
5. How do you handle infrastructure state locking, corruption, drift remediation, and module design?
6. How do SLSA levels, provenance, and artifact signing protect pipelines?
7. How do burn-rate alerts on SLOs work?
8. What is metric cardinality explosion, and how is it mitigated?
9. Compare head-based and tail-based tracing sampling.
10. How should incident response be structured (roles, mitigation versus root cause, blameless postmortems)?
11. How do you approach cloud cost optimization (FinOps) for a backend?
12. What are golden paths and internal developer platforms?

#### Security and Authentication

1. How do you threat-model a service (STRIDE-style)?
2. What changed in OAuth 2.1 versus 2.0, and why is PKCE required for all clients?
3. How do DPoP and mTLS-bound tokens work, and how do refresh token rotation and reuse detection help?
4. Describe the WebAuthn registration and authentication ceremonies, and the account recovery problem for passkeys.
5. How do you apply zero trust to service-to-service traffic (mTLS, workload identity)?
6. How do you build authorization at scale (policy engines, relationship-based access control, permission caching)?
7. What are common cryptographic failures (nonce reuse, key rotation, envelope encryption)?
8. How do SBOMs, dependency confusion, typosquatting, and signing relate to supply chain security?
9. What is mishandling of exceptional conditions (OWASP 2025 A10), and when should a system fail open versus closed?
10. How do you prevent cross-tenant data leakage (row-level security, tenant-scoped queries)?

#### Testing and Quality Assurance

1. How do you interpret surviving mutants and choose a mutation testing scope?
2. How do you test distributed systems (fault injection, deterministic simulation, consistency checkers)?
3. How do consumer-driven contracts apply to asynchronous messaging?
4. What is coordinated omission, and how should percentiles be reported in performance tests?
5. How do you design a chaos experiment (steady-state hypothesis, blast radius)?
6. How do you test database migrations and backward compatibility during rolling deploys?
7. How do you make tests deterministic with respect to time, randomness, and concurrency?
8. How do you assess the quality of AI-generated code and tests (assertion quality, mutation checks)?

---

### Chapter 78: Question Bank, Complex and Thinking (100 Questions)

#### Debugging and Incident Scenarios

1. p99 latency spiked while averages stayed normal. How do you investigate?
2. A service has low CPU, yet requests time out. What could be causing it?
3. Memory grows slowly until the process is killed. What is your approach?
4. After a deploy, the error rate rose only for some users. How do you find the cause?
5. The database connection pool is exhausted at peak traffic. What are the candidate root causes?
6. A queue backlog keeps growing even though consumers are running. How do you diagnose it?
7. Duplicate orders appear occasionally. Trace the possible causes across every layer.
8. Intermittent deadlocks occur only in production. How do you reproduce and fix them?
9. Cache hit rate dropped suddenly. What do you check?
10. Users see stale data right after writing. What are your options?
11. A scheduled job runs twice in a multi-instance deployment. Why, and how do you fix it?
12. A database server's disk fills up every night. How do you investigate?
13. A retry storm took down a downstream service. How should it have been prevented?
14. A query is fast at first but slow once the table grows. Why did the plan change?
15. A third-party API starts failing. How do you keep your system working?
16. A rolling deployment causes errors because old and new versions coexist. Why does this happen?
17. Clock skew between servers causes bugs. Give examples and a design that tolerates skew.
18. Dashboards are green but customers report failures. What is missing?
19. An expired certificate caused an outage. What systemic prevention would you add?
20. A thundering herd follows a cache restart. What do you do?

#### Trade-off and Decision Questions

1. Monolith or microservices for a six-person startup? Defend your choice.
2. For a multi-feature product, choose SQL or NoSQL per feature and justify.
3. Choose between consistency and availability for bank transfers versus social media likes.
4. What criteria decide synchronous versus asynchronous communication between two services?
5. Build or buy authentication?
6. Choose a message broker (queue versus log) for a workload that needs replay.
7. When does caching hurt rather than help?
8. Normalize or denormalize for a read-heavy reporting use case?
9. Optimistic or pessimistic locking under high contention?
10. Strict schemas or flexible JSON for event contracts?
11. REST, gRPC, or GraphQL for a system serving mobile clients and internal services?
12. Soft delete, hard delete, or archival under compliance requirements?
13. Orchestrator or a simpler managed platform for a small team?
14. Multi-region now or later?
15. Explain eventual consistency to a product manager and design the UX around it.
16. Self-hosted or managed database?
17. Rewrite or refactor a legacy system?
18. Event sourcing or CRUD with an audit log?
19. Push or pull (polling) for partner integrations?
20. At what point do you move from vertical scaling to horizontal scaling for a database?

#### Scaling and Evolution Scenarios

1. Traffic grows 10x in three months. What do you change first?
2. A system works at 1k requests per second. What breaks first at 10k, 100k, and 1M?
3. The database is the bottleneck. What is your ordered list of remedies before sharding?
4. You must shard a live database. What is your plan?
5. How do you sequence an incremental migration from a monolith to microservices?
6. How do you migrate a database engine with zero downtime?
7. How do you support many more tenants when one tenant is 100x larger than the rest?
8. How do you design for flash-sale style traffic spikes?
9. How do you cut the cloud bill by 30% without hurting reliability?
10. Global users complain about latency. What are your options and their costs?
11. How do you make a 20-hour batch pipeline finish in two hours?
12. How do you evolve a public API without breaking thousands of integrators?
13. How do you add real-time features to a request-response system?
14. What changes (and what costs) are needed to go from 99.9% to 99.99% availability?
15. How do you design for data residency laws across regions?
16. How do you add search to an existing relational application?
17. How do you handle a viral hot item (celebrity post or hot product)?
18. How do you send 100 million notifications at campaign time?
19. A new feature needs a cross-service transaction. What are your options?
20. How do you introduce LLM features without destabilizing the core backend?

#### Data and Consistency Puzzles

1. Two users book the last seat at the same moment. Give the solution across all layers.
2. How do you keep a transfer between accounts on different shards correct?
3. How do you prevent inventory overselling in flash sales?
4. How do you count unique visitors at huge scale if approximate answers are acceptable?
5. How do you guarantee a single charge when payment retries hit a flaky provider?
6. Events need ordering across partitions. How do you achieve it?
7. How do you resolve merge conflicts in offline-first sync?
8. How do you guarantee an event is published if and only if the database commit happened?
9. How do you backfill a new column across billions of rows safely?
10. How do you detect and repair divergence between two data stores?
11. How do you maintain a real-time top-K leaderboard at scale?
12. How do you deduplicate at-least-once events arriving from multiple sources?
13. How do time zones, daylight saving, and leap seconds affect scheduling and billing?
14. How do you honor a deletion request across backups, caches, logs, and event streams?
15. Eventual consistency causes user-visible anomalies. How do you reconcile them?

#### Security and Failure Thought Experiments

1. An attacker obtains a read-only snapshot of a database replica. What is the impact, and what limits it?
2. A JWT signing key leaks. What is your response plan?
3. How do you limit the blast radius of an insider with production access?
4. How do you design authentication for third-party developers, mobile apps, and internal admins together?
5. How do you prevent account enumeration while keeping the UX friendly?
6. What are the threats in a password reset flow, and how do you design it?
7. Scrapers and bots abuse your API with valid accounts. What are your defenses?
8. A dependency you use is compromised. How do you detect and respond?
9. How do you prove tenant A can never read tenant B's data?
10. Secrets are found in git history. What are the steps?
11. Which components should fail open and which should fail closed, and why?
12. How do you design tamper-evident audit logging?
13. An LLM feature takes user input and calls internal tools. What are the threats and mitigations?

#### Engineering Judgement

1. You inherit an undocumented, critical system. What do you do in the first 30 days?
2. Two teams disagree on service boundaries. How do you resolve it?
3. How do you decide what not to build and what not to test?
4. How do you define SLOs for a new service with no history?
5. A production incident hits at 3 AM. What are your first ten minutes?
6. How do you reduce flaky tests and a culture of ignoring failures?
7. How do you estimate a project with high uncertainty?
8. When is technical debt worth taking on, and how do you track and repay it?
9. A pull request has a major design flaw and the deadline is tight. What do you do?
10. How do you evaluate a new technology before adopting it?
11. How do you design a system to be operable and on-call friendly?
12. What would you monitor on day one of a new system, and why?

---

### Chapter 79: Question Bank, Famous Interview Questions (100 Questions)

#### Core Backend and HTTP

1. What happens between sending an HTTP request and receiving a response?
2. What is the difference between stateless and stateful architecture?
3. What is idempotency, and why does it matter for APIs?
4. What is the difference between synchronous and asynchronous request handling?
5. What are race conditions, and how do you prevent them?
6. What is the difference between horizontal and vertical scaling?
7. Monolith versus microservices: how do you choose?
8. What is the difference between GET and POST?
9. What is connection pooling?
10. What is backpressure, and how do you handle it?
11. What is the difference between 4xx and 5xx errors, and how do you handle each?
12. How does the HTTPS/TLS handshake work?

#### API Design

1. What makes an API RESTful, and what are common violations?
2. How do you design pagination for large collections?
3. REST versus GraphQL: when to use which?
4. What is gRPC, and when would you choose it?
5. How do you version an API with breaking changes?
6. How do you make payment or order endpoints idempotent?
7. How do you implement rate limiting?
8. How do you handle long-running operations without blocking clients?
9. What is the difference between authentication and authorization?
10. What is the difference between PUT and PATCH?

#### Databases

1. SQL versus NoSQL: how do you choose?
2. Explain ACID.
3. What are database indexes, and what are their trade-offs?
4. How do you diagnose a slow SQL query?
5. What are the sharding strategies?
6. What is the difference between synchronous and asynchronous replication?
7. What is the N+1 query problem?
8. What are the transaction isolation levels?
9. How do you model many-to-many relationships?
10. How do you perform zero-downtime schema migrations?
11. What are deadlocks, and how are they resolved?
12. What is the difference between clustered and non-clustered indexes?
13. When do you normalize, and when do you denormalize?
14. When do you use a relational database versus a key-value store?

#### Caching, Messaging, and Distributed Systems

1. Why use a message queue instead of direct synchronous service calls?
2. RabbitMQ versus Kafka: how do they differ?
3. What are dead-letter queues?
4. What are the cache invalidation strategies?
5. What is the circuit breaker pattern?
6. How do you achieve exactly-once message processing?
7. What is event sourcing?
8. Explain the CAP theorem.
9. What are the load balancing algorithms?
10. How would you handle one million concurrent users?

#### Famous System Design Problems

1. Design a URL shortener.
2. Design an API rate limiter.
3. Design a pub/sub system.
4. Design a content delivery network (CDN).
5. Design a web crawler.
6. Design a distributed cache.
7. Design an authentication and single sign-on platform.
8. Design a chat / real-time messaging system.
9. Design a news feed / timeline.
10. Design a proximity service (nearby places).
11. Design typeahead / search suggestions.
12. Design a video streaming service.
13. Design a ride-sharing service (including driver matching).
14. Design a recommendation service.
15. Design a file sharing and sync service.
16. Design a social network / message board.
17. Design a ChatGPT-style service.
18. Design a code deployment system.
19. Design a collaborative editing service (Google Docs-style).
20. Design a mapping service (Google Maps-style).
21. Design a payment gateway.
22. Design a food delivery service.
23. Design a distributed locking service.
24. Design a coordination service (ZooKeeper-style).
25. Design a distributed storage system (Bigtable-style).
26. Design an online multiplayer game system.
27. Design a video conferencing system.
28. Design a distributed task scheduler.
29. Design Pastebin.
30. Design a ticketing system.
31. Design an e-commerce website.
32. Design an ATM system.
33. Design a parking lot system (low-level design).
34. Design a stock exchange.
35. Design a multi-channel notification service.
36. Design an electronic voting system.
37. Design a real-time leaderboard.
38. Design reliable webhook processing.
39. Design a feature flag service at scale.
40. Design content deduplication at high volume.
41. Design a distributed unique ID generator.
42. Design a metrics and monitoring system.
43. Design an elevator system (low-level design).
44. Design an expense-sharing application (low-level design).

#### Other Famous Concept and Behavioral Questions

1. Explain SOLID with examples.
2. What is the difference between a process and a thread, and what is a deadlock?
3. How does JWT authentication work, and what are its drawbacks?
4. Explain the OAuth 2.0 flow.
5. Explain the testing pyramid and what to mock.
6. What CI/CD pipeline would you build for a service?
7. Compare blue-green and canary deployments.
8. Compare containers and virtual machines, and explain what an orchestrator does.
9. How would you secure a REST API (OWASP-based answer)?
10. Tell me about a time you debugged a production incident.
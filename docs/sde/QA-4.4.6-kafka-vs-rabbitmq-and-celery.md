<a id="topic-4-4-6"></a>
# 4.4.6 Kafka vs RabbitMQ/Celery

Acme needs two things that sound like messaging: “summarize Guide” and “Guide revision 3 was committed.” The first should reach a worker able to perform one obligation. The second may interest search, usage accounting, and a future audit reader that does not exist yet. Choosing a platform before distinguishing those requirements can either discard needed history or turn a simple work queue into an unnecessarily complicated replay system.

This page covers [4.4.6](README.md#topic-4-4-6). It draws on [4.4.1](QA-4.4.1-celery-tasks-retries-and-idempotency.md#topic-4-4-1), [4.4.3](QA-4.4.3-rabbitmq-acknowledgements-redelivery-and-dead-letter-queues.md#topic-4-4-3), and [4.4.5](QA-4.4.5-kafka-concepts.md#topic-4-4-5). This is a design lesson: its workloads and capacity figures are explicitly hypothetical, while the linked earlier lessons contain the executed experiments. It does not claim a comparative throughput benchmark.

## 4.4.6.1 Put the products on the right layers

RabbitMQ and Kafka provide broker/server capabilities. Celery is a Python task framework that defines invocation, worker execution, retry, routing, and optional result handling over supported messaging transports. RabbitMQ and Celery can therefore be parts of one system. They are not three mutually exclusive replacements for the same component.

```text
application -> Celery task API -> RabbitMQ -> Celery worker
application -> Kafka producer -> Kafka -> event consumer
```

These diagrams show common shapes, not a rule forbidding other combinations. A Kafka consumer can execute jobs, and RabbitMQ can distribute events to independent queues. Celery supports multiple brokers with different feature support. Check the versioned support matrix and actual transport behavior rather than assuming that changing one broker URL preserves acknowledgements, scheduling, routing, and failure semantics. In Celery 5.7.0, that matrix labels RabbitMQ stable and Kafka experimental, with different monitoring and remote-control support. This is a version-specific integration assessment, not a ranking of the underlying servers.

A command asks a recipient to perform an operation, such as `summarize(job7)`. An event states a fact, such as `document_revision_committed(event93,acme,7,3)`. That difference is about meaning and ownership, not JSON shape. Several systems may legitimately react to the event; the same command being executed independently by several systems may instead create duplicate summaries or charges.

Both need stable identities, versioned payload contracts, authorization, bounded size, and clear retention. Avoid copying private document bodies into every message when a protected reference and immutable revision suffice. A retained event log also creates a data-retention obligation that survives the original request.

## 4.4.6.2 Start with one obligation and competing workers

In Acme's first stage, the application retains job 7 and an outbox intent in one database transaction. A relay publishes a Celery task through RabbitMQ. One available worker executes the task, stores the result under job 7, then completes its delivery under the configured acknowledgement policy.

This fits an obligation whose normal lifecycle is pending, delivered, completed, and retired. Celery supplies task registration, invocation metadata, selected retries, and worker execution. RabbitMQ supplies queues, routing, delivery tracking, and confirms. The database supplies the business result and unique operation identity. The outbox supplies retained intent across the database/publication gap. Calling the whole combination “Celery guarantees delivery” would hide which component must be investigated when something disappears.

For short notifications and long model work, separate routes and worker capacity can prevent a few expensive jobs from monopolizing every worker. Prefetch must fit the execution model. A result backend can retain task results, but it is not automatically the authoritative customer-facing job ledger. A SUCCESS entry in one store does not prove every independently required side effect completed.

RabbitMQ can also route one event to several queues, each with its own consumers and acknowledgements. Search and usage should have separate queues if both need every event; placing their consumers on the same ordinary queue instead makes them compete for deliveries. An ordinary acknowledged queue does not retain completed history for a new reader to replay months later.

That last qualification is about the selected queue model, not the whole RabbitMQ product. RabbitMQ streams provide retained append-only consumption with different protocols and operational behavior. Evaluate them if retained replay is required and RabbitMQ is already part of the environment. Do not compare Kafka logs with an ordinary RabbitMQ queue and then declare that RabbitMQ has no retained-stream capability.

## 4.4.6.3 Change the requirement to independent replay

Now the search team changes its indexing algorithm and needs seven days of document-change history without disturbing usage accounting. A Kafka topic with independent conventional groups naturally represents this requirement: search can reset or create a group within retained history, while usage keeps its own committed positions.

Partition by the required ordering key, such as `(tenant,document)`, and reason about skew and partition count. More consumers can increase parallelism only within the selected consumption model and its assignment constraints. A conventional group's ordered progress must not skip unfinished work; retrying one bad record can hold later records in that partition behind it.

A retry topic or dead-letter topic can move problematic work aside, but then processing order changes. If revision 4 is processed before the repaired revision 3, a projection must reject stale updates, merge safely, or deliberately preserve ordering by pausing. “Put failures on another topic” is an ordering decision, not a free reliability upgrade.

Kafka 4.4's share groups add record-level sharing and acknowledgement behavior suited to some messaging workloads. They change the parallelism and delivery analysis from conventional groups, so a categorical claim that Kafka cannot be used for work distribution is inaccurate. They also do not supply Celery's Python task-registration and execution conventions by themselves. Verify server/client support and the chosen model's retry, locking, and recovery rules before treating it as a task framework.

For Acme, retained replay must be justified by actual consumers, a recovery horizon, and data policy. If the only requirement is one weekly report from authoritative SQL rows, introducing an event-log platform may add operations without solving a missing capability. Conversely, a short-lived queue alone does not satisfy a genuinely independent historical rebuild.

## 4.4.6.4 Compare mechanisms rather than slogans

| Question | RabbitMQ ordinary queues with Celery | Kafka conventional consumer groups |
|---|---|---|
| What does a consumer normally complete? | A delivered task/message obligation | Progress through a partition log |
| How is work shared? | Competing consumers of a queue, with configured routing/prefetch | Partition assignments within a group |
| How do two independent systems see events? | Separate bound queues | Separate consumer groups |
| How is a completed delivery revisited? | Needs another retained source, replay publication, or a different model such as streams | Seek/reset within still-retained log history |
| What identifies recovery progress? | Outstanding delivery state plus application job state | Committed positions per group and partition plus application state |
| What provides business idempotency? | Destination constraints or cooperating effect protocol | Destination constraints or a correctly scoped Kafka transaction |
| What schedules Python task retries? | Celery policy and its broker transport | Consumer/application workflow unless another framework supplies it |

These are selected model comparisons, not a complete feature matrix. Exact queue type, Kafka group model, client library, platform version, and deployment configuration can change the trade-offs. Neither column establishes an external model call exactly once.

RabbitMQ's publisher confirm and Kafka's producer acknowledgement both concern publication under their configured storage policy; neither is a downstream business-completion receipt. RabbitMQ consumer acknowledgement retires an outstanding delivery, while a conventional Kafka offset commit records a resume point. The crash between a database effect and either progress operation can repeat the effect unless the destination handles that repeat.

## 4.4.6.5 Estimate capacity before changing the broker

Suppose eight workers each perform one ten-second job at a time. With identical service times and no overhead, their upper service capacity is eight divided by ten jobs per second, or forty-eight per minute. If arrivals are sixty per minute, backlog grows by twelve jobs per minute while those assumptions hold. After ten minutes that is about 120 additional waiting jobs, even if every broker operation is instantaneous.

These are illustrative calculations, not measurements. Real service times vary, failures consume capacity, resource contention can reduce throughput, and model-provider quotas can impose a lower limit. Replacing RabbitMQ with Kafka does not make a fixed worker fleet complete more provider work than those constraints allow. More workers may only increase rate-limit errors or connection exhaustion.

Use admission policy from [4.3.7](QA-4.3.7-rate-limiting-and-abuse-prevention.md#topic-4-3-7), bounded queueing, deadlines, and differentiated capacity. Measure end-to-end completion age, not just broker message rate. A deployment test should include realistic payload size, processing cost, acknowledgement policy, persistence/replication settings, and recovery load. A headline benchmark with a different durability policy cannot answer this workload's capacity question.

Retention creates another budget. If hypothetical events average one kilobyte and arrive at one million per day, seven days contain roughly seven gigabytes of unreplicated payload using decimal units, before headers, indexes, replication, compression, and operational headroom. Specify whether replay requires all versions or only latest state before choosing compaction or deletion policy. Retained private data must also fit tenant isolation, access controls, and deletion requirements.

## 4.4.6.6 Add a second system only at a useful boundary

Acme may keep Celery/RabbitMQ for requested summarization while publishing committed document changes to Kafka for independent projections. The application database remains authoritative for the job and result. On result commit, it also retains an event intent; a relay publishes that event with stable identity.

```text
request
   |
   v
DB: job + task intent
   |
   v
task relay -> RabbitMQ -> Celery worker
                              |
                              v
                   DB: result + event intent
                              |
                              v
                         event relay
                              |
                              v
                            Kafka
                              |
                              +-> search
                              |
                              +-> usage
```

Each DB box represents a local transaction retaining the indicated state and intent. Both can use the same application database; the flow does not claim one global transaction across all boxes. Relays can publish twice after uncertain progress, so consumers still deduplicate or apply version-conditional effects. Give each relay a recoverable cursor or per-intent state and monitor oldest unpublished age.

This design adds two broker ecosystems, operational access policies, storage and retention settings, failure modes, client dependencies, and on-call procedures. It is justified only if the responsibilities it separates are valuable enough. A smaller system may use one platform plus a retained database source, accepting the limits of that design. A larger system may benefit from specialized work queues and retained logs while keeping their business boundaries explicit.

Do not independently update the job, publish its task, publish an event, and hope retries make the four steps coherent. Name which facts commit together and which owners repair incomplete handoffs. If a Kafka consumer creates a Celery job, its database job identity or retained dispatch intent must also tolerate replay after an uncertain Kafka offset commit.

## 4.4.6.7 Plan recovery before signing the decision

Walk the proposed design through concrete failures. A producer loses its publication response: retain the intent and allow a repeated publication with stable identity. A worker loses its connection after result commit: redeliver or replay safely at the effect boundary. A poison payload repeats: bound attempts, retain failure context, and fix the cause before authorized replay. A reader falls behind retention: report missing history and restore from a snapshot/archive or authoritative source instead of silently calling the rebuild complete.

Also test operational scope. A single broker cannot establish replicated failover. An in-memory task transport cannot establish process-independent durability. The successful local RabbitMQ and Redis experiments in the earlier lessons establish particular transitions, while the Kafka offset model establishes application bookkeeping only. A platform decision should distinguish those observations from documented features and planned integration tests.

A practical review artifact records the chosen command/event identities, ordering key, consumer topology, effect store, publication policy, progress policy, retry deadline, retention horizon, and recovery owner. Write these as consequences of the scenario and its failures, not a generic list of guaranteed properties. The design should let an engineer answer “which component remembers job 7 now?” at every interrupted handoff.

## 4.4.6.8 Try defending a choice when the requirement changes

**Exercise:** Search and usage consumers share one ordinary RabbitMQ queue. The team says both systems see every event because the exchange receives every event. What should change?

**Explanation:** The queue's consumers compete; exchange receipt does not duplicate each queue delivery to every consumer. Give the systems independent bound queues if both need each event, or choose independent retained-log groups/stream subscriptions if replay is also required. State how long an offline subscriber's obligations or history must remain retained before claiming the revised design meets recovery needs.

**Design variation:** Acme has only forty reports per day, an existing PostgreSQL database, and no independent historical readers. A proposal introduces Kafka, RabbitMQ, and Celery for “future scale.” Defend a smaller initial design, then specify the requirement that would justify each additional component.

**Solution reasoning:** Begin from retained jobs, bounded execution, duplicate-safe results, and a recoverable dispatch mechanism. Existing team capability and infrastructure can make Celery with one supported broker reasonable, while a bounded database-owned job runner may suffice in a smaller deployment if its ownership and recovery are implemented. Introduce retained event-log infrastructure when independent replay/consumers or measured operational needs justify it, not merely because a future workload could exist. Then revisit retention, partitioning, and effects with evidence from that changed requirement.

A broker choice becomes defensible when it follows the lifecycle of the information: an obligation to finish, a fact to retain, or both. The most useful design makes those lifecycles and their interrupted handoffs understandable to the engineer who must recover them.

## Sources

- [Celery 5.7.0: Backends and Brokers](https://docs.celeryq.dev/en/v5.7.0/getting-started/backends-and-brokers/index.html) and [Tasks](https://docs.celeryq.dev/en/v5.7.0/userguide/tasks.html) — framework-versus-broker roles, transport support differences, retries, and execution behavior.
- [RabbitMQ 4.4: Consumer Acknowledgements and Publisher Confirms](https://www.rabbitmq.com/docs/confirms) and [Streams](https://www.rabbitmq.com/docs/streams) — ordinary delivery handoffs and the distinct retained-stream model.
- [Apache Kafka 4.4: Design](https://kafka.apache.org/44/design/design/) — retained-log consumption, conventional and share groups, ordering, progress, and transactional boundaries.
- [AWS Prescriptive Guidance: Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html) — retained intent across database/publication boundaries and repeat-safe downstream processing.

Verified on: 2026-12-13

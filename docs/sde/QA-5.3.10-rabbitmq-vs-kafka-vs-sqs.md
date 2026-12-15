<a id="topic-5-3-10"></a>
# 5.3.10 RabbitMQ vs Kafka vs SQS

Guide accepts a document revision and schedules ingestion. Later, analytics also wants every accepted-revision event, including last week's events so a new calculation can be rebuilt. The first requirement asks for distributing unfinished work. The second asks for retaining a history that independent readers can revisit. Comparing broker names before separating those requirements produces an expensive argument with no decision criterion.

## 5.3.10.1 Start with what completion should remove

A **message broker** accepts messages and mediates their delivery. A work queue distributes tasks among consumers: once processing is successfully recorded and delivery acknowledged, the task no longer needs to remain available in that queue. A retained event log keeps records according to retention policy while consumers remember their own progress. Reading does not inherently remove the record.

Guide's ingestion workers compete for tasks because one completed ingestion is enough. Analytics and search-index rebuilding are independent consumers of facts because each needs its own progress. Sending all three through one competing queue would let analytics take a message that ingestion then never sees.

```text
accepted revision -> ingestion work -> one worker
                 -> retained facts -> analytics progress
                                   -> search progress
```

This is a responsibility diagram, not a demand for two products. A product can support more than one model. RabbitMQ has streams as well as queues, and Kafka versions have evolving consumption features. Compare the exact interface and version you intend to operate rather than reducing products to slogans.

## 5.3.10.2 Compare a specific baseline

For this comparison, RabbitMQ refers to its documented 4.4 exchanges and acknowledged queues, with streams identified separately. Kafka refers to 4.1's ordinary partitioned topics and consumer groups. SQS refers to AWS's current Standard and FIFO queue documentation. This is a conceptual selection exercise; no three-product benchmark or deployment was executed.

| Baseline | Where progress lives | Natural Guide question |
|---|---|---|
| RabbitMQ acknowledged queue | Broker delivery/ack state | Which worker should receive this task? |
| Kafka topic and consumer group | Retained log plus group offsets | Which records has this reader processed? |
| SQS queue | Service visibility and deletion | Which managed task delivery is available? |

RabbitMQ's **exchange** routes a publication to bound destinations according to its type and bindings. A fanout exchange can put a copy into separate ingestion and analytics queues, so each has independent work. Acknowledging one copy does not acknowledge the others. Ordinary queues are not automatically a retained archive for a future consumer. RabbitMQ streams provide a distinct retained, repeatedly readable structure when that model is needed.

Kafka divides a topic into **partitions**, ordered append-only histories. An **offset** identifies a position within one partition. In an ordinary consumer group, partitions are assigned among consumers, while another group can independently read the same retained records. Adding group members beyond available partitions does not keep increasing ordinary group parallelism. There is no single order across all partitions merely because they share one topic name.

SQS provides a managed queue service: Guide does not operate the broker nodes, but still owns its consumer correctness, permissions, monitoring, retention choices, and retry policy. Standard queues allow duplicate and out-of-order deliveries. FIFO, meaning first in, first out, supports ordering within message groups and deduplication behavior under its documented rules. Choose a message group from the entity whose operations require ordering, rather than grouping every tenant into one accidental global bottleneck.

## 5.3.10.3 Acknowledgement is not external completion

A publisher confirmation says something about acceptance by the broker under its configuration. A consumer acknowledgement says something about a delivery's handling. Neither proves that a model provider was called exactly once or that Guide's SQL update and message publication were atomic.

Trace ingestion: a worker updates SQL, then crashes before acknowledging. Redelivery can repeat the handler. Acknowledge first instead, and a crash can lose the opportunity to perform the SQL update. This is why the [4.8.1 outbox and inbox lesson](QA-4.8.1-transactional-outbox-and-inbox.md#topic-4-8-1) retains message intent with domain state and records consumer deduplication with the protected effect.

Kafka transactions can coordinate supported topic reads, writes, and offset updates, but an arbitrary external SQL database or model API does not join that transaction automatically. Likewise, SQS FIFO's deduplication and “exactly-once processing” terminology must not be stretched into a guarantee that a worker cannot repeat an external side effect after a crash. The visibility and delete lifecycle still matters. The next lesson walks through that failure boundary in detail.

## 5.3.10.4 Let a changed requirement decide

If Guide only needs ingestion tasks and its team already operates RabbitMQ safely, acknowledged queues with tested retention and recovery can be a reasonable candidate. If its infrastructure is AWS-centered and reducing broker operations is valuable, SQS may fit, subject to required ordering, latency, payload, retention, and regional constraints. If multiple readers must replay retained revision facts, Kafka's topic/group model deserves evaluation; RabbitMQ streams deserve consideration too.

These are conditional candidates, not measured performance rankings. “Kafka is always faster” and “managed means no operations” ignore workload and responsibility. Capacity testing must include payload sizes, partitions or queues, acknowledgement settings, replication, slow consumers, failures, and recovery. Durability settings that differ make a throughput comparison misleading.

Retention also needs a product decision. If search rebuilding begins after the retained history has expired, no broker can recreate the missing facts from absent records. Guide needs a retained source snapshot or another reconstruction path. Keeping events forever has storage, privacy, and deletion consequences; event metadata should not casually contain raw private document bodies.

## 5.3.10.5 Try the selection conversation

A requirement says, “Two workers must split ingestion, while a future audit service must read every accepted event from the start of its retained history.” Would putting all three consumers in one ordinary Kafka group satisfy it?

No. The audit service would compete for assigned partitions rather than independently observing the whole history. Give audit independent group progress, and specify enough retention for its start point. The same reasoning applies to putting audit on an ingestion competing queue.

For another exercise, a team chooses SQS FIFO and removes the inbox table because duplicates “cannot happen.” What failure should you ask them to demonstrate? Crash after the SQL effect but before deleting the delivery, then resume consumption. They must show how the effect stays singular on redelivery, rather than citing producer deduplication as proof about consumer side effects.

Choose the message lifecycle before choosing the broker. The right comparison asks what must remain after a reader finishes, who needs independent progress, and what happens when the reader dies between its effect and its acknowledgement.

## Sources

- [RabbitMQ exchanges](https://www.rabbitmq.com/docs/exchanges) — Routing and fanout baseline; documentation version 4.4.
- [RabbitMQ streams](https://www.rabbitmq.com/docs/streams) — Retained, nondestructive repeated reading; documentation version 4.4.
- [Kafka 4.1 design](https://kafka.apache.org/41/design/design/) — Partitions, group progress, retention model, and transaction scope.
- [SQS Standard queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/standard-queues.html) — Duplicate and out-of-order delivery behavior.
- [SQS FIFO queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-fifo-queues.html) — FIFO groups and documented deduplication terminology.
- [SQS visibility timeout](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html) — Receive/delete lifecycle and redelivery caveats.

Verified on: 2026-12-15

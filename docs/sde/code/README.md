# Runnable textbook examples

Each complete lesson example is saved under its study-unit directory. The lesson links to the file and reproduces its complete contents, in addition to the smaller explained fragments used to develop it. Keep the runnable file and complete inline block identical when revising either one.

Run commands from `docs/sde` using Python 3.13. Standard-library examples need no third-party Python packages. They create temporary data or use loopback interfaces as described in their lessons. The PostgreSQL registration lab additionally requires a working Docker daemon and an already downloaded `postgres:18` image; it creates and removes an isolated disposable container and its anonymous volumes. It never pulls an image implicitly.

Check numbering, local links, diagrams, and exact inline/file equality:

```sh
python code/check_examples.py
```

Execute every saved example too, including the PostgreSQL lab:

```sh
python code/check_examples.py --run
```

Select a group or unit with `--prefix 5.4` or `--prefix 5.4.9`. Topic 5.4.8 is conceptual and has no executable example. Passing these focused examples does not establish production deployment guarantees; each lesson states the evidence and limits specific to its experiment.

Run the 5.5 design-catalogue examples independently:

```sh
python code/check_examples.py --prefix 5.5 --run
```

The voice-platform lesson includes both a control-state example and a separate four-case test file. All examples use synthetic data; provider adapters and deployment limits are identified in the corresponding lesson.

Run the low-level design examples independently:

```sh
python code/check_examples.py --prefix 5.6 --run
```

Run the non-functional design examples independently:

```sh
python code/check_examples.py --prefix 5.7 --run
```

Run the distributed-systems depth examples independently:

```sh
python code/check_examples.py --prefix 5.10 --run
```

The 5.10 consensus examples are scheduled protocol-rule models. Unit 5.10.9 uses local SQLite transactions, and 5.10.11 starts child processes and exits them abruptly against temporary SQLite files. These checks do not run a production consensus cluster, real broker, or external provider.

Run the architectural-judgment examples independently:

```sh
python code/check_examples.py --prefix 5.11 --run
```

Unit 5.11.2 is conceptual and has no runnable example. Units 5.11.1 and 5.11.4 exercise local SQLite transactions; 5.11.3 computes a synthetic scheduling/cache-cost model rather than a production performance measurement.

Run the scenario-precision examples independently:

```sh
python code/check_examples.py --prefix 5.12 --run
```

Both 5.12 examples calculate hypothetical workload records. They generate no network load and establish neither measured throughput nor a deployed latency objective.

## Example index

- 5.3.1: [balancing_trace.py](5.3.1/balancing_trace.py) — [lesson](../QA-5.3.1-l4-vs-l7-load-balancers-and-balancing-algorithms.md).
- 5.3.2: [proxy_trace.py](5.3.2/proxy_trace.py) — [lesson](../QA-5.3.2-reverse-proxy.md).
- 5.3.3: [gateway_policy.py](5.3.3/gateway_policy.py) — [lesson](../QA-5.3.3-api-gateway.md).
- 5.3.4: [cache_race.py](5.3.4/cache_race.py) — [lesson](../QA-5.3.4-caching-layers-eviction-and-invalidation.md).
- 5.3.6: [replica_trace.py](5.3.6/replica_trace.py) — [lesson](../QA-5.3.6-replication.md).
- 5.3.7: [shard_route.py](5.3.7/shard_route.py) — [lesson](../QA-5.3.7-sharding-and-partitioning.md).
- 5.3.8: [index_plan.py](5.3.8/index_plan.py) — [lesson](../QA-5.3.8-indexing.md).
- 5.3.11: [redelivery.py](5.3.11/redelivery.py) — [lesson](../QA-5.3.11-queue-stream-ordering-acknowledgement-redelivery-and-dlq.md).
- 5.3.12: [event_replay.py](5.3.12/event_replay.py) — [lesson](../QA-5.3.12-polling-sse-and-websocket.md).
- 5.3.13: [blob_publish.py](5.3.13/blob_publish.py) — [lesson](../QA-5.3.13-blob-storage.md).
- 5.3.14: [inverted_search.py](5.3.14/inverted_search.py) — [lesson](../QA-5.3.14-inverted-index-search-concept.md).
- 5.3.15: [token_bucket.py](5.3.15/token_bucket.py) — [lesson](../QA-5.3.15-token-bucket-rate-limiting.md).
- 5.3.16: [leaky_schedule.py](5.3.16/leaky_schedule.py) — [lesson](../QA-5.3.16-leaky-bucket-rate-limiting.md).
- 5.3.17: [sliding_window.py](5.3.17/sliding_window.py) — [lesson](../QA-5.3.17-sliding-window-rate-limiting.md).
- 5.3.18: [id_layout.py](5.3.18/id_layout.py) — [lesson](../QA-5.3.18-id-generation.md).
- 5.3.19: [hash_ring.py](5.3.19/hash_ring.py) — [lesson](../QA-5.3.19-consistent-hashing.md).
- 5.3.20: [bloom_check.py](5.3.20/bloom_check.py) — [lesson](../QA-5.3.20-bloom-filter.md).
- 5.3.21: [fencing_trace.py](5.3.21/fencing_trace.py) — [lesson](../QA-5.3.21-distributed-locks.md).
- 5.4.1: [retained_identity.py](5.4.1/retained_identity.py) — [lesson](../QA-5.4.1-idempotent-consumers-and-idempotency-keys.md).
- 5.4.2: [webhook_duplicates.py](5.4.2/webhook_duplicates.py) — [lesson](../QA-5.4.2-deduplication-and-webhook-duplicate-handling.md).
- 5.4.3: [outbox_race.py](5.4.3/outbox_race.py) — [lesson](../QA-5.4.3-outbox-pattern-and-enqueue-before-commit-race.md).
- 5.4.4: [completion_crash.py](5.4.4/completion_crash.py) — [lesson](../QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md).
- 5.4.5: [retry_budget.py](5.4.5/retry_budget.py) — [lesson](../QA-5.4.5-retries-with-backoff-and-jitter.md).
- 5.4.6: [deadline_and_effect.py](5.4.6/deadline_and_effect.py) — [lesson](../QA-5.4.6-timeouts.md).
- 5.4.7: [breaker_state.py](5.4.7/breaker_state.py) — [lesson](../QA-5.4.7-circuit-breaker.md).
- 5.4.9: [registration_races.py](5.4.9/registration_races.py) — [lesson](../QA-5.4.9-unique-constraints-row-locks-and-optimistic-locking-for-concurrent-registrations.md).
- 5.4.10: [ownership_cutover.py](5.4.10/ownership_cutover.py) — [lesson](../QA-5.4.10-monolith-to-microservices-migration-strangler-pattern-and-shared-data-dependencies.md).
- 5.5.1: [url_shortener.py](5.5.1/url_shortener.py) — [lesson](../QA-5.5.1-url-shortener.md).
- 5.5.2: [admission_service.py](5.5.2/admission_service.py) — [lesson](../QA-5.5.2-rate-limiter.md).
- 5.5.3: [notification_state.py](5.5.3/notification_state.py) — [lesson](../QA-5.5.3-notification-service.md).
- 5.5.4: [revision_pipeline.py](5.5.4/revision_pipeline.py) — [lesson](../QA-5.5.4-file-upload-and-processing-pipeline.md).
- 5.5.5: [scheduler_claims.py](5.5.5/scheduler_claims.py) — [lesson](../QA-5.5.5-job-scheduler-and-task-queue.md).
- 5.5.6: [conversation_log.py](5.5.6/conversation_log.py) — [lesson](../QA-5.5.6-chat-and-real-time-updates.md).
- 5.5.7: [wallet_journal.py](5.5.7/wallet_journal.py) — [lesson](../QA-5.5.7-payments-wallet-and-fund-transfer.md).
- 5.5.8: [seat_holds.py](5.5.8/seat_holds.py) — [lesson](../QA-5.5.8-booking-system.md).
- 5.5.9: [order_flow.py](5.5.9/order_flow.py) — [lesson](../QA-5.5.9-e-commerce-order-flow.md).
- 5.5.10: [tenant_boundaries.py](5.5.10/tenant_boundaries.py) — [lesson](../QA-5.5.10-multi-tenant-saas.md).
- 5.5.11: [feed_projection.py](5.5.11/feed_projection.py) — [lesson](../QA-5.5.11-news-feed.md).
- 5.5.12: [prefix_generations.py](5.5.12/prefix_generations.py) — [lesson](../QA-5.5.12-autocomplete.md).
- 5.5.13: [id_ranges.py](5.5.13/id_ranges.py) — [lesson](../QA-5.5.13-unique-id-service.md).
- 5.5.14: [event_windows.py](5.5.14/event_windows.py) — [lesson](../QA-5.5.14-event-and-analytics-ingestion.md).
- 5.5.15: [assistant_boundary.py](5.5.15/assistant_boundary.py) — [lesson](../QA-5.5.15-enterprise-assistant.md).
- 5.5.16: [answer_cache.py](5.5.16/answer_cache.py) — [lesson](../QA-5.5.16-high-volume-chatbot.md).
- 5.5.17: [document_validation.py](5.5.17/document_validation.py) — [lesson](../QA-5.5.17-document-intelligence-pipeline.md).
- 5.5.18: [tests/test_turns.py](5.5.18/tests/test_turns.py) — [lesson](../QA-5.5.18-voice-agent-platform.md).
- 5.5.18: [voice_turns.py](5.5.18/voice_turns.py) — [lesson](../QA-5.5.18-voice-agent-platform.md).
- 5.5.19: [durable_actions.py](5.5.19/durable_actions.py) — [lesson](../QA-5.5.19-agent-workflow-engine.md).
- 5.5.20: [dataset_publication.py](5.5.20/dataset_publication.py) — [lesson](../QA-5.5.20-end-to-end-data-pipeline.md).
- 5.6.1: [report_service.py](5.6.1/report_service.py) — [lesson](../QA-5.6.1-solid.md).
- 5.6.2: [composed_delivery.py](5.6.2/composed_delivery.py) — [lesson](../QA-5.6.2-composition-vs-inheritance.md).
- 5.6.3: [retrieval_strategy.py](5.6.3/retrieval_strategy.py) — [lesson](../QA-5.6.3-strategy-pattern.md).
- 5.6.4: [export_factory.py](5.6.4/export_factory.py) — [lesson](../QA-5.6.4-factory-pattern.md).
- 5.6.5: [local_observers.py](5.6.5/local_observers.py) — [lesson](../QA-5.6.5-observer-pattern.md).
- 5.6.6: [document_states.py](5.6.6/document_states.py) — [lesson](../QA-5.6.6-state-pattern.md).
- 5.6.7: [thread_safety.py](5.6.7/thread_safety.py) — [lesson](../QA-5.6.7-thread-safety-basics.md).
- 5.6.8: [parking_lot.py](5.6.8/parking_lot.py) — [lesson](../QA-5.6.8-parking-lot-from-scratch.md).
- 5.6.9: [lru_cache.py](5.6.9/lru_cache.py) — [lesson](../QA-5.6.9-lru-cache-from-scratch.md).
- 5.6.10: [rate_limiter.py](5.6.10/rate_limiter.py) — [lesson](../QA-5.6.10-rate-limiter-from-scratch.md).
- 5.6.11: [expense_ledger.py](5.6.11/expense_ledger.py) — [lesson](../QA-5.6.11-splitwise-ledger-from-scratch.md).
- 5.6.12: [seat_booking.py](5.6.12/seat_booking.py) — [lesson](../QA-5.6.12-bookmyshow-lld-from-scratch.md).
- 5.7.1: [export_boundary.py](5.7.1/export_boundary.py) — [lesson](../QA-5.7.1-security-and-multi-tenancy-design-review.md).
- 5.7.2: [request_evidence.py](5.7.2/request_evidence.py) — [lesson](../QA-5.7.2-observability.md).
- 5.7.3: [cost_model.py](5.7.3/cost_model.py) — [lesson](../QA-5.7.3-cost.md).
- 5.7.4: [slo_budget.py](5.7.4/slo_budget.py) — [lesson](../QA-5.7.4-reliability-and-slos.md).
- 5.10.1: [history_orders.py](5.10.1/history_orders.py) — [lesson](../QA-5.10.1-linearizability-vs-serializability.md).
- 5.10.2: [causal_visibility.py](5.10.2/causal_visibility.py) — [lesson](../QA-5.10.2-eventual-causal-and-session-consistency.md).
- 5.10.3: [quorum_sets.py](5.10.3/quorum_sets.py) — [lesson](../QA-5.10.3-replication-quorums-and-partitions.md).
- 5.10.4: [election_votes.py](5.10.4/election_votes.py) — [lesson](../QA-5.10.4-leader-election-and-consensus.md).
- 5.10.5: [leader_write_boundary.py](5.10.5/leader_write_boundary.py) — [lesson](../QA-5.10.5-leader-election-vs-write-safety.md).
- 5.10.6: [consensus_log_trace.py](5.10.6/consensus_log_trace.py) — [lesson](../QA-5.10.6-small-consensus-log-trace.md).
- 5.10.7: [clock_orders.py](5.10.7/clock_orders.py) — [lesson](../QA-5.10.7-physical-vs-logical-clocks.md).
- 5.10.8: [ordered_projection.py](5.10.8/ordered_projection.py) — [lesson](../QA-5.10.8-ordering-scope-and-event-delivery.md).
- 5.10.9: [lease_fences.py](5.10.9/lease_fences.py) — [lesson](../QA-5.10.9-leases-and-fencing-tokens.md).
- 5.10.10: [locked_side_effect.py](5.10.10/locked_side_effect.py) — [lesson](../QA-5.10.10-limits-of-distributed-lock-side-effect-safety.md).
- 5.10.11: [crash_boundaries.py](5.10.11/crash_boundaries.py) — [lesson](../QA-5.10.11-commit-publish-consume-ack-crash-boundaries.md).
- 5.10.12: [uncertain_outcomes.py](5.10.12/uncertain_outcomes.py) — [lesson](../QA-5.10.12-boundary-guarantees-and-reconciliation.md).
- 5.11.1: [quota_invariant.py](5.11.1/quota_invariant.py) — [lesson](../QA-5.11.1-business-invariants-and-consistency-boundaries.md).
- 5.11.3: [component_evidence.py](5.11.3/component_evidence.py) — [lesson](../QA-5.11.3-justify-queues-caches-and-service-splits.md).
- 5.11.4: [projection_migration.py](5.11.4/projection_migration.py) — [lesson](../QA-5.11.4-migration-path-when-constraints-change.md).
- 5.12.1: [workload_dimensions.py](5.12.1/workload_dimensions.py) — [lesson](../QA-5.12.1-scale-time-peaks-payloads-concurrency-and-mix.md).
- 5.12.2: [explicit_scenarios.py](5.12.2/explicit_scenarios.py) — [lesson](../QA-5.12.2-replace-vague-scale-claims-with-explicit-assumptions.md).

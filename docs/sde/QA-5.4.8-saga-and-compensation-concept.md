<a id="topic-5-4-8"></a>
# 5.4.8 Saga and compensation (concept)

Acme buys a large Guide import. The billing service reserves 100 credits, the storage service allocates an upload namespace, and the ingestion service rejects the requested import because its file manifest is invalid. Each service committed its own work. Keeping the credits reserved forever is wrong, but a database rollback in the ingestion service cannot undo the billing transaction. We need a recoverable business response to partial completion.

## 5.4.8.1 Replace one long transaction with named local decisions

A **saga** coordinates a sequence of local transactions whose completed steps may require business compensation if the overall workflow cannot finish. Each local transaction has its own atomicity boundary. Other operations can observe committed intermediate states, so the saga does not provide the isolation of one transaction spanning every service.

A **compensation** is a new operation that amends the business effect of an earlier completed step. Releasing reserved credits is compensation for a reservation. It is not deleting the original ledger history or pretending no reservation ever happened. If an operation has irreversible consequences, compensation may provide a different acceptable outcome rather than restore every previous byte.

The original García-Molina and Salem paper introduced sagas for long-lived transactions and compensating actions. The modern multi-service interpretation carries the same central issue: once local commits are exposed, recovery must understand their meaning. Calling a sequence of HTTP requests a saga does not supply recovery automatically.

## 5.4.8.2 Walk Acme's partial import forward, then backward

Give the workflow a stable identity, `import-A7`. Billing reserves credits under `(import-A7, reserve)` and returns a reservation identity. Storage allocates a namespace under `(import-A7, allocate)`. The coordinator remembers both completed outcomes before asking ingestion to accept the manifest.

```text
reserve credits -> allocate namespace -> accept import
      |                   |                   |
      |                   |          confirmed rejection
      |                   v
      |          delete unused namespace
      v
release reservation -> workflow compensated
```

In this specific scenario, deleting the unused namespace precedes releasing the reservation because the allocation has no independent value and no import was accepted. Reverse completion order is a common starting point, not a universal law: real dependencies determine which compensations can run in parallel or which must wait.

| Durable coordinator observation | Next obligation |
|---|---|
| Reservation confirmed | Allocate namespace |
| Namespace confirmed | Ask ingestion to accept manifest |
| Ingestion rejection confirmed | Request unused-namespace cleanup |
| Namespace cleanup confirmed | Release credit reservation |
| Reservation release confirmed | Mark workflow compensated |

A **coordinator** is the component remembering the workflow's state and deciding the next action. Its records must survive a restart. The next obligation should be transactionally retained with its state change, using an outbox or an equivalent verified mechanism; otherwise the coordinator can commit “cleanup required” and die before anyone knows to perform it.

The participants also retain their operation identities. If the release reply is lost, repeating `(import-A7, release)` must not refund twice. A compensation is itself subject to the idempotency, acknowledgement, and retry boundaries already developed in [5.4.1](QA-5.4.1-idempotent-consumers-and-idempotency-keys.md#topic-5-4-1) and [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4).

## 5.4.8.3 Do not compensate uncertainty as if it were rejection

Now change one event: ingestion does not reject; its response times out. It might have accepted the import and started consuming reserved resources. Immediately deleting the namespace and releasing credits could break an active import and grant free work.

The coordinator must distinguish confirmed rejection from ambiguous acceptance. Retain an `acceptance_unknown` state, query the ingestion operation under its stable identity, or retry using a supported idempotency contract. If the dependency cannot resolve the ambiguity, escalate or retain a reconciliation obligation rather than inventing failure. A timeout measures waiting, as [5.4.6](QA-5.4.6-timeouts.md#topic-5-4-6) demonstrated.

Late success is another hazard. A delayed acceptance notification can arrive after a cancellation request. Participants need a defined state machine deciding whether cancellation won, acceptance won, or a completed import now requires a separate business remedy. Delivery arrival order alone does not decide that race safely.

## 5.4.8.4 Compensation can fail too

Suppose namespace cleanup is temporarily unavailable. The coordinator remains in `compensating`, retains that obligation, and retries with a bounded policy. It must not claim `compensated` merely because it sent a request. If retries are exhausted, a durable `needs_attention` state can make the unresolved outcome visible to operators and the product.

Credit release also needs business checks. Releasing a reservation that was already consumed is not the same as refunding a completed charge. Model computation cannot be uncomputed, a sent email cannot be unread, and a downloaded private document cannot be pulled back from the recipient's memory. A compensation policy may refund money or revoke future access while preserving the history of what happened.

For Acme, reserve before irreversible work and postpone charging until an explicitly chosen acceptance boundary if the business supports that model. The point after which the workflow should complete forward rather than undo earlier steps is sometimes called a **pivot**. Its placement must follow actual business consequences, not a generic diagram.

Concurrent workflows create additional interference. If Acme starts two imports, a compensation must release only its own reservation and namespace. Setting the tenant's entire reserved balance to zero would destroy the other import's valid state. Use operation-scoped adjustments and participant-enforced conditions.

## 5.4.8.5 Choose who knows the workflow

With **orchestration**, a coordinator explicitly requests steps and records outcomes. This makes Acme's progress and compensation obligations easy to inspect but gives the coordinator recovery and availability responsibilities. With **choreography**, services react to events and emit further events. This can distribute ownership, but the overall workflow can become difficult to reconstruct and cyclic reactions need care.

Neither style eliminates durable identity or recovery. Events can repeat, arrive late, or be unavailable. Both need versioned contracts, traceable workflow identity, monitored pending age, and an operational way to resume or reconcile stuck work. A broker is transport; it does not decide whether releasing Acme's credits is now valid.

Prefer a local transaction when the invariant fits one service boundary. Splitting a simple registration across services and then adding a saga to reconstruct its former atomicity is a cost, not an automatic architectural improvement. The decision to distribute ownership should have a concrete reason such as independent operational scale, delivery, or organizational responsibility.

## 5.4.8.6 Try distinguishing rollback from repair

Acme's import was accepted and completed, but the final notification email failed. Should the system delete the imported documents and refund the consumed credits automatically?

Usually that is a different failure scope. Retrying the notification can preserve a successful import, while destructive compensation would undo valuable user work to repair a secondary message. The workflow's business contract must state which failure causes whole-operation compensation and which creates a smaller pending obligation.

For a second exercise, the release request succeeds but its reply disappears. The coordinator restarts in `compensating`. What durable evidence prevents a double refund? The billing participant's retained release identity and reservation state, plus the coordinator's stable retry identity. The coordinator's memory alone cannot protect billing after that memory is lost.

This is a conceptual study unit. Verification covers the original saga paper and first-party pattern guidance; no distributed workflow engine or participant deployment was executed. A production experiment would inject failure before and after every participant commit and reply, then verify the business state and outstanding recovery obligations after restart.

Compensation repairs the business consequences of completed work; it does not erase the fact that work became visible. A recoverable saga remembers both what happened and what still has to happen, even when the repair itself is interrupted.

## Sources

- [García-Molina and Salem: Sagas](https://www.cs.cornell.edu/andru/cs711/2002fa/reading/sagas.pdf) — Original 1987 paper on local transaction sequences, interleaving, and compensation; reproduced research paper.
- [Microsoft Azure Architecture Center: Saga](https://learn.microsoft.com/en-us/azure/architecture/patterns/saga) — Orchestration/choreography, compensable actions, and pivot concepts in distributed workflows.

Verified on: 2026-12-15

<a id="topic-5-1-1"></a>
# 5.1.1 From requirements to the "now it breaks" phase

Acme uploads a revised Guide manual. The upload returns successfully, but the answer service still quotes the previous instructions. An engineer suggests more API servers. Another suggests a cache. Neither suggestion addresses the question Acme is actually asking: when may a successful upload be treated as a promise that the new instructions are available?

We will design a hypothetical service that accepts tenant-owned documents and answers questions using their contents. A tenant is a customer organization whose data must remain isolated from other customers. Acme and Beta can use the same service without sharing manuals. The scenario extends the acceptance, recovery, and authorization boundaries investigated in [4.10](README.md#topic-4-10), but our task here is to arrive at an architecture and explain its limits, rather than implement another application.

The roadmap's sequence is a reasoning aid: clarify requirements, estimate scale, define the application programming interface (API), model data, construct the high-level design (HLD), investigate a difficult mechanism, find bottlenecks, defend trade-offs, and ask what happens when a crucial assumption fails. High-level design concerns major components, ownership, and communication. Low-level design (LLD) develops their internal interfaces, state transitions, and implementation details. These levels inform each other; a failed capacity estimate can send us back to the product requirements.

## 5.1.1.1 Give success a meaning before choosing components

Start with a plausible first attempt: receive a document, extract its text, update search, and generate a sample answer inside one HTTP request. HTTP is the request-and-response protocol used by the web. This attempt is easy to describe, but a slow dependency now holds the upload open. If the client gives up after storage succeeds, retrying might create another document. If we respond before search updates, an upload success can be mistaken for search readiness.

Those failures expose two distinct user operations. The customer wants to submit a revision reliably, then discover when that revision is usable. A functional requirement describes behavior such as uploading a revision, observing its status, asking a question with source citations, or deleting a document. A non-functional requirement constrains how that behavior must perform: response time, reliability, isolation, freshness, cost, or operational limits. Security also creates functional checks, so these categories need not be mutually exclusive.

For this worked design, assume stakeholders have supplied the following answers. These are scenario choices, not facts about an existing product. [5.1.2](README.md#topic-5-1-2) practices how to obtain and challenge such answers before drawing.

- Tenant editors upload and delete documents; tenant members may ask questions and read permitted sources. Uploads contain UTF-8 text exports, an encoding for representing Unicode text as bytes. The first release accepts files up to 20 decimal megabytes; PDF parsing and scanned-image recognition are outside scope.
- A successful upload promises a retained revision and a recoverable processing job. Search readiness is a separate status. At least 95% of accepted revisions should become searchable within five minutes, measured over 30 days; processing failures and missed deadlines count as misses.
- At least 99.9% of well-formed, authorized question attempts should receive a successful terminal response over 30 days. A response may honestly report insufficient evidence. Temporary overload, provider failure, and timeouts count against that target rather than disappearing from the denominator.
- At least 95% of those eligible question attempts should receive their successful terminal response within eight seconds. We measure from the service's receipt of the complete question to the complete response; browser networking is outside this particular measurement. Error responses are not successful fast answers.
- Tenant membership is checked for each operation. Deleted or superseded revisions cannot supply context for a newly started question. Data already sent to a provider cannot be recalled by a local deletion flag; provider retention and physical erasure need their own agreed policy.

A service level indicator (SLI) is a defined measurement, such as the fraction of accepted revisions ready within five minutes. A service level objective (SLO) is its target. These objectives do not establish that we can meet them. They give later experiments a question to answer. An eight-second mean would also be insufficient evidence for a tail objective: a percentile describes the proportion of observations at or below a value, while a mean combines their magnitudes.

Answer correctness needs a separate evaluation. A fast response citing a paragraph that does not support its claim is still wrong. For launch, agree on a reviewed collection of questions, acceptable supporting passages, and cases where the service should abstain. A source identifier in the response supplies traceability; it does not prove semantic support or make a language model incapable of inventing an answer.

## 5.1.1.2 Turn usage into the quantities that constrain the design

Assume 10,000 daily active users, each asking eight questions per day. A daily active user is someone who uses the service during that day; it is not the number simultaneously online. We therefore expect 80,000 questions per day. Dividing by 86,400 seconds gives about 0.93 questions per second, or QPS. Assume the busiest sustained interval is ten times that average: approximately 9.26 QPS. This peak factor is a planning assumption that real traffic measurements may overturn.

That number alone looks small. Now assume one model call per question, four seconds of mean time occupying a provider slot, and an account limit of 32 simultaneous calls. All three are hypothetical planning inputs, not provider documentation or measured performance.

Follow four arriving questions, spaced one second apart, when each call takes four seconds. The first remains active when the next three arrive. After the initial fill, roughly four calls overlap even though only one new question arrives each second. With a higher arrival rate, more calls must coexist to maintain the same departure rate.

For a stable flow and a consistently defined boundary, Little's Law relates mean number present to throughput and mean time spent there. If the boundary contains active provider calls but excludes our waiting queue, the planning relationship is:

```text
mean active calls = admitted calls/second * mean call seconds
                  = 9.26 * 4
                  = about 37.04
```

These are means, not a promise about maximum occupancy or the slowest request. We are estimating the active population needed to serve the offered peak without losing work. Since 32 slots cannot supply that population at the assumed service time, this offered load cannot be a stable, fully served flow through that limit. We must change the capacity, service time, workload, or product promise; we cannot simply apply a steady-state formula to an endlessly growing queue and call the design adequate.

In an idealized calculation where all 32 slots stay busy and each call occupies four seconds on average, capacity is eight completions per second. The difference from 9.26 arrivals is about 1.26 questions each second. After a minute at that sustained rate, roughly 75.56 questions accumulate. At eight completions per second, the tail of that waiting queue represents another 9.44 seconds before service. This constant-rate model omits warm-up, variation, retries, and scheduling, but already rules out casually claiming an eight-second response target for everyone.

A launch decision might provision a larger verified quota, reduce the peak requirement with stakeholders, or shorten calls through a tested change to the product. Even 48 available slots would only clear this mean-capacity objection; it would not demonstrate the latency objective. Admission control, a rule that limits accepted work to available capacity, protects the service while overloaded, but rejecting valid requests still harms the stated success SLO. A six-QPS cap is not a solution to a nine-QPS requirement unless that trade-off is explicitly accepted.

Uploads create different pressure. Assume 500 new revisions per day at an average original size of two decimal megabytes. That is one gigabyte per day and 365 gigabytes per 365-day year, before deletion. This counts originals only: extracted representations, search indexes, backups, logs, and replicas need additional budgets. A maximum file size is not an average, and daily totals hide onboarding bursts such as 400 revisions submitted together.

For generation cost, assume a budgeting worksheet uses 1,500 input tokens and 300 output tokens per question. A token is a model's unit of text processing; these token counts must be measured with the selected tokenizer and actual prompts. At 80,000 questions, the worksheet contains 120 million input tokens and 24 million output tokens per day. Under purely fictional rates of $0.20 and $0.80 per million respectively, that would be $43.20 per day for those calls. It excludes indexing, storage, retries, network traffic, and every other service. These rates are arithmetic examples, not price quotations.

## 5.1.1.3 Let the API expose the decisions the user needs

We now have a reason to separate acceptance, readiness, and answering. The API boundary is the set of requests and responses clients can rely on. It should reveal the actual lifecycle without requiring clients to know which queue or search engine we choose.

| Operation | Illustrative interface | Meaning of a successful result |
|---|---|---|
| Create a document | `POST /documents` with content and an idempotency key | HTTP 202 with a new document ID, revision 1, and a job ID |
| Correct an existing document | `POST /documents/{document_id}/revisions` with content, `base_revision`, and an idempotency key | HTTP 202 with that document's newly allocated revision and its job ID; not necessarily searchable |
| Observe processing | `GET /jobs/{job_id}` | Current authorized state: pending, processing, ready, or failed |
| Ask a question | `POST /questions` | HTTP 200 containing an answer and source revisions, or an explicit insufficient-evidence result |
| Delete a document | `DELETE /documents/{document_id}` | Logical removal is committed before the success response; new questions must exclude its revisions |

This is an interface sketch, not a complete wire specification. HTTP 202 means accepted for processing without asserting completion; HTTP 200 reports successful handling of the request. A temporary inability to serve a question can return HTTP 503, meaning service unavailable. The design must still count that outcome as a failure for eligible question attempts. The exact bodies, pagination, versioning, and error formats would be specified before implementation.

Acme's first manual submission creates document 7, revision 1, with job `job-41`. A second call to `POST /documents` means another document, even if its text is identical. A correction instead selects document 7 in the revision route. Its `base_revision` records the active revision the editor inspected before preparing the change. The server allocates the new revision number; the client does not choose it.

For example, the following request outline names the correction's three different identities. It is illustrative interface notation, not an executable HTTP client or the full upload format:

```text
POST /documents/7/revisions
Idempotency-Key: correction-A

base_revision: 1
content: corrected Guide text
```

Document 7 is the stable resource being changed. `base_revision: 1` is a condition on the state the editor expects. `correction-A` identifies this particular attempt to submit the correction, including any retries. The tenant and editor authority come from server context; none of these three supplied values grants permission by itself.

Suppose two editors both prepared changes against revision 1. For the proposed PostgreSQL 18 design, use a READ COMMITTED transaction and lock the document row before checking the base revision. READ COMMITTED is the isolation mode in which each statement observes committed data at its start; a locking read that waits for another writer returns the updated row after that writer commits. The row lock prevents a competing writer from changing the row while this decision is made. The first successful acceptance can allocate revision 2 and make it active. The next transaction then observes active revision 2 rather than its expected 1 and returns HTTP 409, a conflict with the resource's current state. It creates no revision, job, or success receipt. A database deadlock or a stronger isolation mode can instead require retrying an aborted transaction before making the application decision; those errors must not be reported as successful acceptance. The second editor must inspect the new state and decide whether to merge or resubmit; we do not silently overwrite the first correction. This is an application policy, not a requirement that every revision API must use the same conflict rule.

For a retry of an already accepted `correction-A`, perform authorized retained-receipt lookup before evaluating that old base revision again. If the request's validated meaning matches, return the original revision-2 receipt even though active revision is now 2 or later. Otherwise a successful correction followed by a lost response would incorrectly become a conflict on retry. A different payload under `correction-A` conflicts; a genuinely new correction needs a new key and a newly inspected base revision.

The authenticated server context supplies the tenant and current permissions. A document ID or a field supplied by a language model is only a selector, not authority. Job lookups, citation fetches, and deletion checks require the same scoping as direct document reads; see [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1).

The upload key identifies one intended submission. Repeating the same authorized key and validated meaning returns its retained acceptance receipt; changing the meaning conflicts. The identity must include the appropriate tenant, actor or replay policy, and operation. For a correction, the validated meaning also includes the selected document, base revision, and server-verified content identity; a key must not silently be reused to correct another document. It cannot be just a file hash: uploading identical text as a second legitimate document is not necessarily a retry. The retention decisions remain those developed in [4.7.3](QA-4.7.3-idempotency-key-scope-and-expiry.md#topic-4-7-3).

Question retries need a separate decision. Repeating a question may spend money again and produce a different answer. We must agree whether a retry returns a retained result, joins an ongoing attempt, or starts a fresh answer. The upload's idempotency policy does not automatically settle that product contract. For the first release, choose a retained question-attempt identity and a bounded result retention period; after expiry, require an explicit new attempt rather than silently promising indefinite replay.

## 5.1.1.4 Model facts that must survive a stopped process

Suppose the API stores the document row, returns 202, then stops before publishing work. A client can see an accepted revision that no worker will process. This tells us something about the data model before we choose a queue: acceptance must remember the obligation to publish.

A logical data model describes facts and relationships without pretending to be an executable migration. For this design, tenant-scoped document records remember ownership, the active revision, and a logical deletion flag. Revision records remember an immutable blob key, content identity, and processing state. Job records point to a particular tenant, document, and revision. A job for revision 1 must not silently become a job for revision 2 when a customer uploads an update.

Make those identities explicit before following the correction into storage. These are logical keys and relationships, not executable SQL or a complete migration:

| Retained fact | Identity and relationship |
|---|---|
| Document | `(tenant, document_id)`; owns the active-revision pointer and deletion flag |
| Immutable source revision | `(tenant, document_id, revision)`; belongs to that document and references its published upload |
| Processing job | `(tenant, job_id)`; references one exact source revision; acceptance creates one job per revision |
| Outbox event | `(tenant, event_id)`; carries the exact document, revision, and job identity across repeated publications |
| Request receipt | Authorized request scope plus operation and key; stores validated meaning and accepted revision/job response |
| Staged upload | `(tenant, upload_id)`; owns one never-reused object key, a publication deadline, and its lifecycle state |

Implement these identity fields as non-null keys, with tenant-consistent references between records. Document 7 in Beta is therefore a different resource from document 7 in Acme. A job's reference includes the tenant as well as document and revision; a foreign key, a database rule that requires a referenced row to exist, should preserve that whole relationship. Uniqueness of the revision key prevents two different revision-2 records for one tenant's document. Constraints preserve relationships; the editor and membership checks still decide who may create or change them.

Follow Acme's correction after its bytes are staged successfully. The acceptance transaction checks the current editor permission, locks `(acme, 7)`, and verifies that its active revision is still 1. It obtains exclusive decision access to the correction's staging record as described below. It then inserts immutable revision `(acme, 7, 2)`, changes the document's active pointer to 2, creates `(acme, job-42)` pointing to that exact revision, stores event `acme:7:2:accepted`, and retains the 202 receipt for `correction-A`. The staging publication and all these acceptance facts commit in the same SQL transaction. If any required decision fails, none of them becomes an accepted correction.

```text
document acme/7:       active=1 -> active=2
revision acme/7/2:     pending -> processing -> ready
job acme/job-42:       pending -> processing -> ready
outbox event:          acme:7:2:accepted
retry correction-A:   same revision 2, same job-42
```

The first arrow happens at acceptance. The later state changes belong to the worker's progress; they are not promises that the 202 response has already made the text searchable. A rejected competing correction may leave staged bytes to clean up, but it has no accepted revision or processing job. Retrying `correction-A` replays `job-42`; it does not allocate revision 3 or publish another logical acceptance event. A relay can still deliver that same event more than once.

For this baseline, acceptance makes the submitted revision the active one immediately. If revision 2 is still processing, a new question cannot fall back to revision 1; it may receive a processing or insufficient-evidence result. That choice favors freshness over answer availability during the gap.

The SQL transaction that accepts a revision updates that active-revision pointer and also stores its job, request receipt, and an outbox entry. An outbox is retained intent to publish work, as implemented in [4.8.1](QA-4.8.1-transactional-outbox-and-inbox.md#topic-4-8-1). Its event identity remains stable when a relay republishes after a lost confirmation. A relay is the component that reads those entries and sends the pending messages. Publication can repeat; consumers must not treat repetition as permission to create another revision or charge again.

Large file bytes live in blob storage, meaning storage addressed by object keys rather than relational rows. After authenticating the editor, the API reserves a staging record in SQL, with a server-chosen object key and a bounded publication lifetime. Reserving this record is preparation, not accepted document work, and does not create a processing job. The API enforces the byte bound and writes the content outside any long-held SQL transaction. Only after storage confirms completion and the server verifies the content identity does the acceptance transaction publish the authoritative reference. Blob storage and SQL are not one atomic transaction here; a failed acceptance can leave unused staged bytes.

Age and absence of a document reference do not, by themselves, make deletion safe. Suppose cleanup observes an old object with no reference. The uploader commits a reference a moment later, then cleanup deletes the object it inspected. A reference check was performed, but the accepted revision now points at missing bytes. The problem is the gap between checking and acting.

Both acceptance and cleanup must therefore make their decision against the same retained staging row under an exclusive row lock. The row begins in `staging`. Acceptance may change it to `published` only while its publication deadline has not expired; it makes that change in the same transaction as the revision reference and acceptance facts. Cleanup may change an expired `staging` row to `deleting`. It commits that claim before asking blob storage to delete anything. All code that publishes references must follow this rule; a separate path that inserts references without the staging decision would bypass the protection.

```text
                         acceptance transaction
staging + unexpired ----------------------------> published
   |
   | expired; cleanup transaction claims deletion
   v
deleting -> blob deletion attempted and retried
```

`published` and `deleting` are terminal decisions for this staging identity; this orphan-cleanup path never deletes a published object. Retention or deletion of an accepted document is a different lifecycle. The lock is held for the short SQL decision, not for the object write or deletion request. For the proposed PostgreSQL implementation, row-level locking supplies this serialization; the storage provider does not participate in that SQL commit.

Consider both orders. If acceptance locks the unexpired staging row first, it commits `published` together with the revision reference. Cleanup subsequently sees `published` and cannot claim deletion, even if its earlier candidate scan found no reference. If cleanup locks an expired row first, it commits `deleting`; a delayed uploader then fails the publication-state check and cannot create an accepted reference. If the uploader itself first notices expiry, it refuses publication rather than reviving the old identity. An expired attempt needs a new staging identity and object key before a new acceptance attempt can proceed. A retry of an already successful request instead finds its retained receipt before trying to republish a staging record.

A process can also stop after the deletion claim but before the blob deletion. Retain the `deleting` marker so cleanup can retry. A slow object write might finish after a deletion attempt, leaving orphan bytes again; it still cannot become a published reference. Never reuse that object key or reactivate the old staging record, and reconcile deletion again after outstanding writes settle. This protocol protects accepted references against orphan cleanup. A bounded physical-erasure promise additionally depends on the selected storage service's write completion, cancellation, and deletion behavior, which is not implemented or verified in this lesson.

The search index is derived data: a representation built to locate passages, which can be rebuilt from retained source revisions. Every indexed passage carries tenant, document, revision, and source location. Those fields let the answer path identify which manual supports a claim and refuse candidates from the wrong tenant or an obsolete revision. Calling an index derived does not make restoring it instantaneous; recovery time depends on the amount of retained content and available processing capacity.

## 5.1.1.5 Draw only the components the flow has earned

The problem has now created roles for an API, a relational database, blob storage, a work transport, a worker, and a search index. We can draw the write path because we can account for each arrow:

```text
browser -> Python API -> SQL: revision + job + outbox
               |                    |
               v                    v
           blob store         relay -> work queue
                                          |
                                          v
                                       worker
                                          |
                                          v
                                     search index
```

The API's blob arrow occurs before the acceptance commit; the diagram does not claim the stores commit together. The queue carries delivery attempts, while SQL retains the accepted obligation. The worker reads the referenced bytes, builds passages, publishes their indexed revision, and records readiness according to a verified visibility contract. This separation lets a stopped worker resume from retained job state rather than relying on the original HTTP request remaining alive.

The read path has a different critical resource:

```text
question -> API -> tenant-scoped search candidates
              |                  |
              |                  v
              |           SQL eligibility checks
              |                  |
              v                  v
        model provider <--- authorized source passages
              |
              v
     answer + source revision references
```

The API, rather than the model, enforces tenant and revision eligibility before sending passages. It validates that returned citation identifiers refer to the allowed source set and authorizes later source fetches too. Source text remains untrusted input, not authority to invoke tools or expose another tenant. These checks prevent some concrete boundary violations; they do not establish that every generated sentence is supported, which remains an evaluation and product-quality question.

At this point, independent services for every box are unnecessary. A modular Python application can own the API and domain rules, with a worker process for long-running ingestion. Splitting deployments later may isolate resources or ownership, but adds communication and operational costs. HLD is an account of responsibilities and failure boundaries, not a requirement to maximize the number of services.

## 5.1.1.6 Deep-dive where "ready" can become a lie

Return to Acme's complaint. Revision 1 is searchable. Acme submits revision 2, and a delayed revision-1 worker wakes up after the new work begins. If that worker updates a document-level `ready=True`, the dashboard can claim that the current manual is ready even though only the old text is indexed.

For Acme's new work, `job-42` names revision `(acme, 7, 2)` throughout processing. The worker stores indexed passages under identities that include tenant, document, revision, and passage identifier, so a redelivered revision-1 job cannot overwrite revision-2 entries merely because their passage positions match. After the index adapter establishes visibility for revision 2, the completion transaction marks that exact revision and `job-42` ready. The active pointer stays 2. A delayed revision-1 completion may update its own historical job record; it cannot mark revision 2 ready or switch the active pointer back to 1. A search candidate is eligible only if its tenant is authorized, its document is not deleted, and its revision matches the active, ready revision. An attempt to publish obsolete work must not overwrite the active revision's status. Likewise, a deletion marks the authoritative document ineligible for new questions even if stale index entries remain. SQL eligibility checks after candidate retrieval keep derived search results from deciding ownership or current visibility on their own. They must happen before any selected passage is sent to the model.

Now distinguish a successful index write from search visibility. Our design cannot assume that a write acknowledgment means every relevant query can retrieve the new revision. The selected index adapter must establish and test the visibility behavior used by the readiness transition. Until that contract is demonstrated, the state remains processing; naming the state ready cannot manufacture the guarantee.

This is the deep dive because a broad component diagram did not answer which revision a status described, what a delayed worker could overwrite, or how stale index data was excluded. The next implementation would need explicit transition conditions and tests: complete an old job after a newer revision, delete during processing, redeliver a job, and delay index visibility. Permission changes during an already running question also need an agreed observation boundary; our stated deletion rule covers newly started questions, not magical erasure of text already sent elsewhere.

## 5.1.1.7 Find the limiting resource and defend the compromise

The first capacity calculation points at model-call occupancy. Increasing API replicas leaves an account-wide 32-call quota unchanged and may only create more callers competing for it. A semaphore, a counter that permits only a bounded number of simultaneous entrants, can enforce a local concurrency limit. But one independent 32-slot semaphore in each of four replicas admits up to 128 calls. An account-wide budget needs coordinated admission, explicitly partitioned quotas, or another mechanism that respects the actual provider boundary.

A longer queue stores waiting demand, not more execution capacity. An answer cache can reduce repeated calls, but only when the question, tenant, permitted source revisions, and relevant generation settings allow reuse. A cache that ignores those identities risks returning another tenant's answer or an answer to an obsolete manual. A decision to add caching must explain both the repeated work it removes and when a stored answer becomes ineligible.

There is also a separate indexing budget. If a batch of 400 revisions arrives together and processing sustains two revisions per second, the last item takes about 200 seconds in a constant-rate model with no other work. That is below five minutes, but does not prove the freshness objective across variable sizes, failures, or concurrent batches. We should measure oldest accepted-job age, arrivals, completed revisions, provider occupancy, and unsuccessful question attempts. Queue length alone can look small while one repeatedly failing job remains old.

The initial design chooses asynchronous ingestion, tenant-scoped source eligibility, and a bounded answer path. It pays for those choices with a pending state, recoverable publication, stale-index filtering, and occasional explicit rejection under overload. If testing shows that the target peak cannot be served within the account budget, the launch promise or resource budget must change. A trade-off is a documented consequence accepted by the responsible stakeholders, not an unmeasured claim that the rejected requests do not matter.

## 5.1.1.8 Now it breaks: remove the assumption keeping the design alive

Make the model provider unavailable. The API should not keep every question waiting indefinitely, and workers should not consume all request-serving resources while they retry. Time limits, bounded attempts, and separate resource budgets are candidate mechanisms; their actual settings must be derived from the response deadline, failure behavior, and measured costs. A retry after a timeout can still correspond to a remote side effect, as [4.10.2](QA-4.10.2-crash-a-worker-after-an-external-side-effect.md#topic-4-10-2) demonstrated. A timeout is an observation about waiting, not proof that remote execution never occurred.

Next stop indexing for two minutes while the 400-revision batch arrives. With no work completed during that outage and two completions per second afterward, the last item finishes at 120 + 400/2 = 320 seconds. Under the simplified equal-item schedule, the 380th item, 95% of this batch, finishes at 310 seconds. That batch misses the five-minute freshness proportion, even though the normal drain estimate appeared acceptable. Whether the whole 30-day SLO is missed depends on the other accepted revisions in that window. Recovery capacity and backlog age belong in the design before an outage, not just in an incident document afterward.

A simple arithmetic check makes these consequences reproducible. The following partial fragment carries the question workload into provider occupancy:

```python
mean_qps = Fraction(daily_questions, seconds_per_day)
peak_qps = mean_qps * peak_factor
required_mean_active = peak_qps * mean_call_seconds
ideal_capacity_qps = Fraction(provider_slots, mean_call_seconds)
```

`Fraction` is Python's exact rational-number representation: `Fraction(80000, 86400)` retains the ratio instead of rounding it early. `peak_factor` changes the arrival rate, while `mean_call_seconds` changes how long each admitted call occupies its slot. Multiplying the two rates is not meaningful; multiplying arrivals per second by seconds per call gives a count of active calls. The code uses the one-call-per-question assumption to equate question and call rates.

The queue estimate then adds the unfinished difference, another partial fragment:

```python
excess_qps = max(Fraction(0), peak_qps - ideal_capacity_qps)
queued_after_minute = excess_qps * 60
tail_queue_seconds = queued_after_minute / ideal_capacity_qps
```

`max` keeps the backlog-growth estimate at zero when capacity exceeds the constant arrival rate. It does not claim real queues disappear under variable arrivals. Dividing the accumulated count by completions per second gives the idealized tail's waiting time. This calculation models planning rates only; it makes no network requests and measures no actual server.

Save the complete reference as `framework_estimates.py` and run `python framework_estimates.py` with Python 3.13 and its standard library. The fixed expected fractions provide a small check on the worksheet's arithmetic, not a load test of the architecture.

```python file=framework_estimates.py
"""Planning arithmetic only: Python 3.13, standard library."""
from fractions import Fraction


def estimates():
    users = 10_000
    questions_per_user = 8
    seconds_per_day = 86_400
    peak_factor = 10
    mean_call_seconds = 4
    provider_slots = 32

    daily_questions = users * questions_per_user
    mean_qps = Fraction(daily_questions, seconds_per_day)
    peak_qps = mean_qps * peak_factor
    required_mean_active = peak_qps * mean_call_seconds
    ideal_capacity_qps = Fraction(provider_slots, mean_call_seconds)

    # Fluid model: constant rates, all slots busy, no retries.
    excess_qps = max(Fraction(0), peak_qps - ideal_capacity_qps)
    queued_after_minute = excess_qps * 60
    tail_queue_seconds = queued_after_minute / ideal_capacity_qps

    # Decimal bytes; originals only, no compression or deletion.
    original_bytes_year = 500 * 2_000_000 * 365
    # A batch at t=0; processing unavailable for the first 120 seconds.
    last_document_seconds = 120 + Fraction(400, 2)
    return {
        'daily_questions': daily_questions,
        'mean_qps': mean_qps,
        'peak_qps': peak_qps,
        'required_mean_active': required_mean_active,
        'ideal_capacity_qps': ideal_capacity_qps,
        'queued_after_minute': queued_after_minute,
        'tail_queue_seconds': tail_queue_seconds,
        'original_bytes_year': original_bytes_year,
        'last_document_seconds': last_document_seconds,
    }


def main():
    result = estimates()
    # Fixed independently derived expectations, not recomputed formulas.
    assert result == {
        'daily_questions': 80_000,
        'mean_qps': Fraction(25, 27),
        'peak_qps': Fraction(250, 27),
        'required_mean_active': Fraction(1000, 27),
        'ideal_capacity_qps': Fraction(8),
        'queued_after_minute': Fraction(680, 9),
        'tail_queue_seconds': Fraction(85, 9),
        'original_bytes_year': 365_000_000_000,
        'last_document_seconds': Fraction(320),
    }
    print(f"peak questions/s: {float(result['peak_qps']):.2f}")
    print(f"required mean active calls: {float(result['required_mean_active']):.2f}")
    print(f"queued after one minute: {float(result['queued_after_minute']):.2f}")
    print(f"tail queue wait, seconds: {float(result['tail_queue_seconds']):.2f}")
    print('framework arithmetic checks passed')


if __name__ == '__main__':
    main()
```

The saved reference was executed with Python 3.13.11 and produced:

```text
peak questions/s: 9.26
required mean active calls: 37.04
queued after one minute: 75.56
tail queue wait, seconds: 9.44
framework arithmetic checks passed
```

The exercise establishes the displayed arithmetic under the stated constant-rate assumptions. No index, model provider, authentication service, queue implementation, cloud deployment, or quality evaluation was executed. Their capacity, visibility, recovery, retention, and cost contracts remain work for implementation and provider-specific verification.

## 5.1.1.9 Try changing the assumption rather than adding a box

Before calculating, predict which decision changes if the provider's mean call duration doubles from four seconds to eight while the 32-slot limit remains fixed. What happens to the required mean active population, ideal capacity, and one-minute backlog at the same offered peak?

The required mean active population doubles to about 74.07 calls. Ideal capacity halves to four completions per second. Backlog growth becomes about 5.26 questions per second, or 315.56 questions in a minute in this model. More API replicas do not change any of those three quantities. A more permissive queue makes the waiting obligation larger; it does not resolve the arithmetic.

For a second variation, assume indexing resumes after the two-minute outage at four revisions per second. The last of 400 equal revisions finishes at 220 seconds, and the 380th at 215 seconds. That schedule clears the five-minute threshold for this isolated batch. It is still not evidence for the full monthly objective or variable document sizes; define a workload experiment and observable readiness boundary before claiming that result in a deployed system.

For one final reasoning check, cleanup has selected an apparently unused staging object but has not locked its SQL row yet. An uploader publishes the unexpired staging record and commits the revision reference. May cleanup delete the object using its earlier selection?

No. Selection is only a list of candidates. Cleanup must lock and recheck the retained staging state; it now sees `published`, so no deletion claim is permitted. Reversing the order gives the opposite outcome: once cleanup has claimed an expired row as `deleting`, publication must fail, even if the object still exists physically. These are protocol walkthroughs, not executed database or storage integration tests.

A design framework earns its value when each decision follows from a user promise and each failure can be traced back to an assumption. The drawing is useful because we can now explain what every arrow must preserve, what each resource can sustain, and which promise changes when it cannot.

## Sources

- [Google SRE: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/) — definitions of indicators and objectives, user-relevant measurements, and the distinction between targets and observed behavior.
- [John D. C. Little: Little's Law as Viewed on Its 50th Anniversary](https://people.cs.umass.edu/~emery/classes/cmpsci691st/readings/OS/Littles-Law-50-Years-Later.pdf) — original-author discussion of mean population, throughput, residence time, and observation boundaries; Operations Research 59(3), 536–549, 2011, especially sections 1–2.
- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) — HTTP 200, 202, 409, and 503 response semantics; June 2022, sections 15.3.1, 15.3.3, 15.5.10, and 15.6.4.
- [Google SRE: Addressing Cascading Failures](https://sre.google/sre-book/addressing-cascading-failures/) — resource exhaustion, growing queues, missed deadlines, retries, and the need to examine overload and recovery.
- [PostgreSQL 18: Explicit Locking, row-level locks](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS) and [Transaction Isolation, Read Committed](https://www.postgresql.org/docs/18/transaction-iso.html#XACT-READ-COMMITTED) — the proposed serialization mechanism, updated-row observation after waiting, and aborted-transaction handling; its use here remains a design, not an executed integration.
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html) — composite uniqueness and foreign keys for preserving tenant-scoped revision identities and references.

Verified on: 2026-12-13

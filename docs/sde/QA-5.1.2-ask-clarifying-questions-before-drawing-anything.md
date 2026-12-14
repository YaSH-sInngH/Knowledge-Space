<a id="topic-5-1-2"></a>
# 5.1.2 Ask clarifying questions before drawing anything

“Build an assistant for our manuals. It should be fast, secure, and always up.” An engineer draws an API, a database, a search index, and a model provider. Halfway through the discussion, Acme explains that “assistant” means suggesting an answer for a support agent to review, while another stakeholder thought it meant changing customer accounts automatically. The same four boxes conceal two very different systems.

This hypothetical conversation returns to the Guide service designed in [5.1.1](QA-5.1.1-requirements-to-failure-analysis.md#topic-5-1-1). That lesson supplied stakeholder answers so we could follow a full design. Here we practice obtaining the answers, deciding which uncertainty matters first, and preserving disagreement rather than burying it under a drawing. The earlier clarification practice in [1.4.1](QA-1.4.1-restate-and-clarify-requirements.md#topic-1-4-1) concerned algorithm inputs and outputs; this lesson adds organizational authority, operating conditions, failures, and product consequences.

## 5.1.2.1 Ask for the user's action, not the preferred technology

The opening phrase “an assistant” does not tell us what the user does or what the service is allowed to do. A useful first question is: “Walk me through one support agent's task, from opening the page to deciding that the result is useful.” This invites an observable sequence instead of another adjective.

In our hypothetical meeting, the product owner answers: an editor uploads a manual, waits until it is searchable, and an agent asks a question. The service proposes an answer with references to the manual. The agent reads the references before using the suggestion. The service must not change accounts, place orders, or execute instructions found in a manual.

That answer removes a large ambiguity. We need document ingestion, retrieval, and answer generation. Retrieval means locating source passages relevant to the question; generation means producing the proposed wording. We do not need an autonomous tool-execution system for the first release. If a later requirement authorizes external actions, it introduces action permissions, confirmation rules, idempotency, and external side-effect recovery. It is a scope change, not just a more capable prompt.

Now ask who may perform each action. The customer names tenant editors who upload and delete manuals, and tenant members who ask questions and read permitted sources. A valid login by itself is insufficient: Alice can belong to Acme without having authority over Beta. This answer determines which relationships the data model must represent and where every read and mutation must enforce them, as [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1) demonstrated.

“Should we use a vector database?” is premature here. A vector is a numerical representation often used to compare text meaning; selecting that retrieval technique cannot decide which manuals the actor may search or whether suggestions may execute actions. First settle the task and authority. Then investigate which implementation supports them.

## 5.1.2.2 Spend questions on answers that change decisions

A meeting can drown in a questionnaire just as easily as a diagram. Ask the questions whose plausible answers would alter data ownership, request flow, capacity, or a costly commitment. A change that can be cheaply isolated later deserves less early attention than an unresolved rule about sending customer text to another organization.

For Guide, the next exchanges are deliberately concrete. These are authored examples, not quotations from an actual customer:

> Engineer: When the upload returns successfully, must the new manual already be searchable?
>
> Product owner: No. We can show a processing state, but the customer needs a visible failure if it never finishes. Most uploads should be searchable within five minutes.

This permits asynchronous ingestion: acceptance returns while a retained job continues processing. It also creates a status operation and a freshness measurement. “We can process it later” alone would not tell us how to recognize a stalled job or whether returning 202 satisfied the user's goal.

> Engineer: Does “fast answer” mean the first displayed word or the complete answer with its citations? What should the user see if the provider cannot answer in time?
>
> Product owner: The complete result matters. A partial sentence with no sources is not useful. Show a clear unavailable state rather than leaving the agent waiting indefinitely.

Now the latency boundary includes the model's full output and citation processing. Streaming the first word faster would not, by itself, meet that requirement. The unavailable state protects the user from endless waiting, but it remains an unsuccessful attempt for the success target. This distinction matters when someone later proposes to improve the dashboard by excluding overload rejections.

> Engineer: Can source text leave our service for an external model, and who approves its location, retention, and logging conditions?
>
> Security owner: An approved external provider is permitted for the planned document class, subject to an explicit review of those conditions. We have not approved an arbitrary substitute provider.

This is permission within the fictional scenario, not a factual claim about any provider. It allows us to investigate a provider integration but does not settle its contractual or technical conditions. Automatic fallback to another provider could violate the accepted boundary even if it improves availability. Unresolved conditions need a named owner and a decision deadline; a whiteboard arrow is not evidence that approval or a retention guarantee exists.

Each question has a consequence. The first changes when the upload may return, the second changes what must finish before the response deadline, and the third constrains where data may travel. Asking for a preferred queue brand would not have resolved any of them.

## 5.1.2.3 Replace adjectives with a measurement and an observation boundary

“Most uploads within five minutes” still leaves room for incompatible interpretations. Does the clock start when the user selects a file, after all bytes arrive, or after the processing job begins? If a job waits four minutes before starting, measuring only worker runtime hides most of the customer's wait.

For our baseline, start freshness at durable acceptance of the revision and end when the revision is available through the intended authorized search path. Count processing failures and overdue revisions as misses. Set the target proportion to at least 95% over 30 days, as stated in 5.1.1. That decision determines both instrumentation and acceptance tests; it is not established by measuring a parser's speed alone.

Similarly, the answer target measures from receipt of a complete valid question to a complete successful result. An eligible attempt is one that is well formed and authorized under the agreed API contract. We do not exclude a valid attempt merely because the service is overloaded. A successful insufficient-evidence response is allowed by the product, but generating it for every question would satisfy neither the intended usefulness nor a meaningful answer-quality evaluation.

That exposes the next clarification: “For which questions do you expect the manuals to contain an answer, and what evidence would make a proposed answer unacceptable?” Obtain a reviewed set of answerable questions, unanswerable questions, acceptable supporting passages, and examples of misleading citations. Reviewers need to assess unsupported claims and useful answer coverage, meaning how often the system answers cases it should be able to answer. Agree on release thresholds rather than treating a model's confident wording or a universal abstention policy as correctness.

We have not run that evaluation in this lesson and have not selected a model whose quality meets it. Until thresholds and results exist, answer quality is an explicit release decision still to be verified. Distinguishing an unanswered product question from a tested guarantee is part of responsible design.

A similar distinction applies to deletion. “Delete immediately” might mean that new questions exclude the manual, that already running questions stop using it, that every stored copy is physically removed, or that a third-party provider erases previously submitted text. These are different promises. The 5.1.1 baseline requires exclusion for newly started questions; handling an in-flight answer and physical retention must be separately agreed. A local metadata flag cannot demonstrate erasure elsewhere.

## 5.1.2.4 Ask about shape, not just totals

The customer says 10,000 people use Guide each day. That is enough to begin a usage conversation, not enough to size a server. Ask how many questions they ask, when they arrive, how they cluster by tenant, and how long the underlying work takes. Ten thousand users spread over a day differs from ten thousand requests arriving after one announcement.

For our working estimate, agree on eight questions per user per day and a ten-times-average sustained peak. Record those as estimates supplied for planning. The derived 9.26 questions per second is arithmetic; the assumption that this peak describes launch traffic needs evidence. Request counts should be aggregated over intervals relevant to the deadline and rate limits, not only by day. A one-second burst and a ten-minute plateau consume capacity differently.

Uploads require their own questions. How many revisions arrive in a day? What is their typical and maximum byte size? Do customers submit them individually, or import an entire manual collection at once? The hypothetical answer of 500 revisions per day, two megabytes on average, and a 400-revision onboarding batch exposes the backlog problem in 5.1.1. Merely asking about the maximum 20-megabyte file would not reveal the batch, while using the maximum as every file's average would overstate storage.

Tenant distribution matters for fairness as well as isolation. If Beta imports 400 revisions, can Acme's new manual wait behind all of them? A single global oldest-first queue may be a defensible starting policy only if that delay is acceptable. A requirement for independent per-tenant progress can motivate separate admission budgets or a scheduler that shares worker capacity. We should identify the requirement before promising that one queue policy serves everyone fairly.

Then ask about the constraining dependency. Is the model-call limit per application replica, per account, per tenant, or per region? Does the assumed four-second duration describe average active-call time or a latency percentile? The 32-call figure and four-second mean in 5.1.1 are provisional scenario inputs; the selected provider's documented limits and measured behavior must replace them before deployment. Adding API processes cannot increase an account-wide quota.

## 5.1.2.5 Make failure tolerance part of the product conversation

“When a dependency fails, should we retry?” is too vague. Ask what the user should observe and what must remain true. If a worker stops after acceptance, the job must remain discoverable and recoverable. If a provider cannot answer, the user must get a bounded failure rather than an indefinite spinner. If an old worker finishes after a replacement revision, it must not make obsolete content current.

Those answers differ from a requirement to survive a whole region's loss. A recovery time objective is the targeted time to restore an agreed service after a specified disaster. A recovery point objective is the maximum acceptable loss of recent data, expressed as a time interval. “Restore within an hour” and “lose no more than 15 minutes of data” describe different properties, and neither follows from saying that backups exist.

Ask which failure the objectives apply to, what counts as restored, and whether acknowledged document revisions may be lost. Rebuilding search from intact originals might restore a partial service while generated answering remains unavailable. The baseline in this lesson develops ordinary process-failure recovery; it does not establish regional recovery targets or demonstrate that any particular backup strategy meets them. A design claiming disaster tolerance needs a separate recovery plan and evidence.

Cost and delivery constraints can reverse otherwise attractive decisions. Does the budget permit another model call to double-check every answer? Can the team operate multiple databases and a custom scheduler? Which service has an owner available during an outage? Record budget, staffing, and launch-date assumptions alongside traffic assumptions. A system that depends on an unowned recovery procedure has not answered how the service will be restored.

There is a documented reason to ask about rare failures explicitly. Google's SRE account of its global Chubby lock service describes dependent systems assuming that its unusually high reliability meant it would not fail. Controlled outages exposed those dependencies. The lesson for this conversation is to ask what the product must do when a trusted dependency is absent, rather than letting infrequent failures become an unstated impossibility. This is a first-party example, not evidence that Guide has been tested that way.

## 5.1.2.6 Read back a working agreement and preserve what is unresolved

Once the high-impact uncertainties are bounded, read the proposed scope back in ordinary language. For Guide, a concise agreement could be:

> Tenant editors submit bounded text revisions and see processing status. Tenant members receive suggested answers with authorized source references, without external account-changing actions. Acceptance is separate from search readiness. New questions exclude deleted or superseded revisions. We size against the stated daily workload and onboarding batch, count valid overload failures against the success target, and keep provider approval and measured behavior explicit.

This is a hypothetical working agreement, not a substitute for the full API or a claim that every stakeholder concern has disappeared. It gives the design a coherent starting point. We can now draw the two flows from 5.1.1 because we know what completion means and which authority the arrows must preserve.

A small decision record helps separate different kinds of confidence:

| Item | Current status | Evidence or next action |
|---|---|---|
| Human-reviewed suggestions, no external actions | Agreed scenario scope | Product owner confirms the user journey |
| Upload acceptance separate from readiness | Agreed scenario behavior | Define acceptance receipt and observable ready state |
| 10,000 users, eight questions each, ten-times peak | Planning assumptions | Validate traffic shape before capacity claims |
| External provider permitted in principle | Conditional scope decision | Security owner reviews the selected provider's conditions |
| 32 calls and four-second mean | Hypothetical capacity inputs | Replace with provider documentation and measurements |
| Answer usefulness and supported claims | Evaluation required | Agree release thresholds and run the reviewed question set |
| Regional recovery and physical retention | Separate requirements unresolved | Responsible owners must settle targets and policy |

Do not label all these rows “requirements verified.” An agreed behavior is not a measured capability, an assumption is not a stakeholder commitment, and an unresolved policy is not permission to choose silently. Conversely, uncertainty does not mean no useful work can proceed. We can design recoverable acceptance while holding a specific provider selection open, provided we avoid claiming that the unreviewed dependency already meets the needed contract.

In an interview, the interviewer may decline to supply a number. State a reasonable provisional value, explain which decision depends on it, and continue conditionally. In a real project, unresolved authority, data-handling permission, or an indispensable provider contract can block that dependent decision. The right response is to name the owner and consequence, not ask indefinitely or invent agreement. “Before drawing anything” means before committing to an architecture whose meaning is still ambiguous; it does not forbid using a sketch later to clarify an agreed flow.

## 5.1.2.7 Try asking the question that changes the design

A stakeholder says: “When an editor uploads a correction, every support agent must use the new text immediately. No old answer may appear.” Give two clarifying questions before proposing a cache invalidation mechanism.

First ask what event starts “immediately”: upload initiation, durable acceptance, or completed indexing. If it means acceptance, asynchronous indexing cannot honestly promise that the corrected text is already retrievable. Second ask whether the rule applies only to newly started questions, to requests already generating, or also to previously displayed answers and retained conversation history. These interpretations create different cancellation, eligibility, and retention obligations. A cache change alone cannot settle them.

Suppose the stakeholder clarifies that acceptance must immediately prevent new questions from using revision 1, while revision 2 may remain pending. Explain the consequence. We can mark revision 1 ineligible at acceptance and return an insufficient-evidence or processing result until revision 2 is ready. That favors freshness over answer availability during the gap. This is the precise supersession rule chosen for the 5.1.1 baseline. Alternatively, continuing to serve revision 1 until revision 2 is ready favors availability but violates the newly clarified rule. The trade-off must be visible to the product owner.

For a second exercise, a colleague reports “99.99% of requests finished successfully” but excludes timeouts, provider errors, and overload rejections before computing the fraction. What should you ask before accepting the result?

Ask for the denominator and the classification of each excluded attempt, then compare them to the agreed eligible population and observation boundary. Invalid or unauthorized input can be excluded under the declared contract, but a valid question that failed because we lacked capacity cannot be silently removed. Recompute from the complete eligible set and check whether the target refers to successful completion, deadline attainment, answer quality, or some combination. A precise percentage can still answer the wrong question.

Good clarifying questions change what we are prepared to promise, not just how much detail we have collected. Once the user journey, authority, observation boundaries, and unresolved decisions are explicit, a diagram can explain the design rather than conceal the disagreement.

## Sources

- [Microsoft Azure Well-Architected Framework: Develop an architecture design specification](https://learn.microsoft.com/en-us/azure/well-architected/architect-role/architecture-design-specification) — business-rooted functional and non-functional decisions and iterative stakeholder refinement.
- [Google SRE Workbook: Implementing SLOs](https://sre.google/workbook/implementing-slos/) — user-oriented objectives, explicit good-event and total-event definitions, stakeholder agreement, and refinement based on evidence.
- [Google SRE: Service Level Objectives](https://sre.google/sre-book/service-level-objectives/) — measurement boundaries, success criteria, and the documented global Chubby planned-outage example.

- [Microsoft Azure Well-Architected Framework: Develop a disaster recovery plan](https://learn.microsoft.com/en-us/azure/well-architected/design-guides/disaster-recovery) — recovery time and recovery point definitions and the need to agree targets based on business consequences; terminology and criticality sections.

Verified on: 2026-12-13

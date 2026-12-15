<a id="topic-5-5-3"></a>
# 5.5.3 Tier 1 (first): notification service (email/SMS with retries and dedupe)

Guide finishes Acme's import and wants to notify Alice. The email provider accepts the message, but its reply is lost. A second send may produce two emails; refusing every retry may leave Alice uninformed when the first send never arrived. Later, a delivery callback arrives before an older “accepted” callback. Notification design is therefore a story about intent, external uncertainty, and changing delivery evidence—not just a queue of strings.

## 5.5.3.1 Define what the service accepts and what it can promise

A notification request identifies tenant, caller intent, recipient, channel, and a pinned template version with validated parameters. **Dedupe**, short for deduplication, recognizes repeats of one intended notification. Template version belongs to meaning: a retry must not silently render different content after a template deployment.

Accept durable notification intent and an outbox dispatch obligation together, then return an acceptance receipt. Do not claim the user read the message. Provider acceptance, recipient-server delivery, device delivery, and human attention are distinct outcomes, and email and SMS expose different evidence. Use status names whose definitions match the selected provider.

```text
business event -> notification intent + outbox
                         |
                         v
                  channel dispatcher -> provider
                         ^                 |
                         +-- verified events/reconciliation
```

Channel dispatchers isolate provider-specific credentials, rate rules, rendering, and callback verification. They should not be allowed to choose arbitrary tenants from unverified payload fields. Keep sensitive document contents out of email where a permission-checked application link serves the need better.

## 5.5.3.2 Size the burst that users will actually create

Assume a hypothetical 400-document import with one notification per document. Sending all 400 individually may be noisy and hit a channel's provider allowance; a per-import digest could reduce both traffic and user fatigue. This is a product choice before a throughput problem. If a dispatcher can safely submit ten messages per second, 400 submissions need at least 40 seconds even before retries or provider delay.

Separate transactional notifications, such as an import completion, from bulk campaigns so one queue's backlog does not delay urgent messages. Allocate per-tenant and per-channel budgets, bound pending age, and expire messages that no longer help the recipient. A twenty-minute-old one-time action can require different handling from a weekly digest.

A queue absorbs a burst but does not create provider capacity. Monitor enqueue-to-first-attempt delay, retries, ambiguous sends, provider acceptance, and delivery outcomes independently. Combining every successful provider API return into “delivered” inflates the service's apparent reliability.

## 5.5.3.3 Keep the irreversible boundary visible

The local intent identity can prevent two workers creating two logical jobs. It cannot unconditionally prevent a provider accepting the same send twice. [5.4.4](QA-5.4.4-closing-the-gap-between-job-success-and-acknowledgement.md#topic-5-4-4) explains that external gap. If the chosen provider supports a suitable idempotency contract, reuse its stable operation identity; otherwise retain `unknown` when acceptance is ambiguous and reconcile before blindly repeating.

A broker acknowledgement after local completion prevents unnecessary redelivery; it does not give the provider cross-system exactly-once semantics. Switching from provider A to B after an ambiguous timeout can create a duplicate even if each provider independently deduplicates its own calls. Cross-provider identity is not automatically shared.

Provider events need both signature verification and trusted correlation to the submitted message. [5.4.2](QA-5.4.2-deduplication-and-webhook-duplicate-handling.md#topic-5-4-2) distinguishes delivery and business identity. A message ID copied from an unauthenticated callback is not sufficient evidence of delivery.

## 5.5.3.4 Construct the decisions before adding adapters

Our serialized policy model uses `(tenant, key)` for notification intent and retains `(recipient, template)` as meaning. A repeated identity with changed meaning raises a conflict. The dispatch path rechecks current recipient consent before sending, so a queued request does not override a later opt-out.

The partial guard is:

```python
if not self.consent.get((identity[0], recipient), False):
    job['state'] = 'suppressed'
    return 'suppressed'
```

`identity[0]` selects the trusted tenant scope, and missing consent defaults to refusal under this demonstration policy. Actual lawful messaging requirements vary by channel and jurisdiction; this model teaches a current-permission decision rather than offering a legal compliance rule.

For a lost reply, state becomes `unknown`; dispatching that job again returns the same state without another send. A trusted reconciliation step supplies its correlated provider identity. A later delivered event can advance accepted to delivered, while an older accepted event cannot move it backward.

Runnable file: [notification_state.py](code/5.5.3/notification_state.py). From `docs/sde`, run `python code/5.5.3/notification_state.py`. The complete file is reproduced below.

```python file=notification_state.py
"""Serialized state model; deliberately sends no email or SMS."""
class Notifications:
    def __init__(self):
        self.jobs, self.events, self.consent = {}, {}, {('Acme', 'alice'): True}

    def accept(self, tenant, key, recipient, template):
        identity = (tenant, key)
        meaning = (recipient, template)
        if identity in self.jobs:
            if self.jobs[identity]['meaning'] != meaning:
                raise ValueError('request identity conflict')
            return identity
        self.jobs[identity] = {'meaning': meaning, 'state': 'pending', 'provider': None}
        return identity

    def dispatch(self, identity, lose_reply=False):
        job = self.jobs[identity]
        if job['state'] != 'pending':
            return job['state']
        recipient, _ = job['meaning']
        if not self.consent.get((identity[0], recipient), False):
            job['state'] = 'suppressed'
            return 'suppressed'
        # Synthetic external acceptance may precede a lost response.
        if lose_reply:
            job['state'] = 'unknown'
        else:
            job['provider'], job['state'] = 'provider-7', 'accepted'
        return job['state']

    def reconcile(self, identity, provider_id):
        job = self.jobs[identity]
        if job['state'] != 'unknown':
            raise ValueError('not awaiting reconciliation')
        job['provider'], job['state'] = provider_id, 'accepted'

    def event(self, identity, provider_id, event_id, state):
        job = self.jobs[identity]
        if provider_id != job['provider'] or state not in {'accepted', 'delivered', 'failed'}:
            raise ValueError('unmatched verified provider event')
        event_key = (provider_id, event_id)
        meaning = (identity,state)
        if event_key in self.events:
            if self.events[event_key] != meaning:
                raise ValueError('provider event identity conflict')
            return
        if job['state'] in {'delivered', 'failed'} and state != job['state']:
            if state == 'accepted':
                self.events[event_key] = meaning
                return
            raise ValueError('conflicting terminal facts require reconciliation')
        self.events[event_key] = meaning
        job['state'] = state


def main():
    service = Notifications()
    job = service.accept('Acme', 'import-ready:7', 'alice', 'ready-v2')
    assert service.accept('Acme', 'import-ready:7', 'alice', 'ready-v2') == job
    assert service.dispatch(job, lose_reply=True) == 'unknown'
    assert service.dispatch(job) == 'unknown'  # no blind resend
    service.reconcile(job, 'provider-7')
    service.event(job, 'provider-7', 'e1', 'delivered')
    service.event(job, 'provider-7', 'e1', 'delivered')
    service.event(job, 'provider-7', 'e2', 'accepted')
    assert service.jobs[job]['state'] == 'delivered'
    try:
        service.event(job,'provider-7','e1','failed')
    except ValueError:
        pass
    else:
        raise AssertionError('conflicting event identity was silently ignored')
    other = service.accept('Acme', 'import-ready:8', 'alice', 'ready-v2')
    service.consent['Acme', 'alice'] = False
    assert service.dispatch(other) == 'suppressed'
    print('intent replay, ambiguous send, reconciliation, late event, consent recheck passed')


if __name__ == '__main__':
    main()
```


Execution used CPython 3.13.11. The assertions cover intent replay, ambiguous-send blocking, explicit reconciliation, repeated delivery evidence, out-of-order accepted evidence, and dispatch-time consent removal. No email or SMS was sent. Conflicting meaning under a repeated provider event identity is also refused. State is deliberately in memory and serialized; a deployment needs durable state transitions and atomic event retention, not this dictionary as its storage authority.

The model's terminal-state rule is intentionally narrow. A real provider may report richer status sequences, partial recipient outcomes, or later complaints. Do not impose a generic linear ordering on every event type. For example, an email complaint after delivery is a new operational fact rather than proof that transport delivery never occurred.

## 5.5.3.5 Let the channel contract determine recovery

Amazon SES documents separate send, delivery, bounce, complaint, and related event records. Twilio documents message lifecycle status callbacks. These first-party examples support distinguishing evidence, not treating every provider as exposing the same state machine. Adapters should translate documented states into a retained internal history and avoid losing facts when a later event changes the current projection.

Retry only failures appropriate to the channel. A temporary provider outage can justify backoff and jitter; a permanently invalid recipient should not be retried forever. Put exhausted or conflicting work into a monitored recovery path with enough identity to investigate. Suppression lists, recipient preferences, and tenant authorization should be re-evaluated at the meaningful action boundary.

Template rendering also deserves isolation: escape values for the target channel, reject unsupported parameters, and pin the accepted version. Store a minimal audit record of request identity and outcomes while defining a retention policy for personal data and message bodies. Queue visibility should not become unrestricted access to private recipients.

## 5.5.3.6 Try the duplicate hidden by failover

Provider A times out after possible acceptance, so the dispatcher immediately sends through B. Can an internal dedupe row prove Alice receives only one message?

No. The row can prove one internal intent but not that A did nothing. Reconcile A or accept a clearly stated duplicate risk; automatic failover is safe only under the actual cross-boundary contract.

For another exercise, a delivery event is processed, then an older accepted event arrives. If code simply assigns the latest-arriving status, the message regresses to accepted. Retain event identity and provider-specific transition rules rather than interpreting arrival order as business time.

A notification service remembers why a message should exist and what evidence says happened to it. That separation lets it recover honestly when “accepted,” “delivered,” and “read” are very different promises.

## Sources

- [Amazon SES event contents](https://docs.aws.amazon.com/ses/latest/dg/event-publishing-retrieving-sns-contents.html) — Distinct send, delivery, bounce, complaint, and other event evidence.
- [Twilio: Track outbound message status](https://www.twilio.com/docs/messaging/guides/track-outbound-message-status) — Channel-specific lifecycle callbacks; no Twilio request was executed.
- [AWS: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — Stable intent and external-outcome ambiguity; provider support must be verified separately.

Verified on: 2026-12-15

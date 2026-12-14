<a id="topic-4-6-2"></a>
# 4.6.2 Twilio/LiveKit architecture: defend your Staffmind work

A browser test can talk to the assistant, but a caller using the business phone number hears silence. Restarting the FastAPI service might change nothing: the browser and telephone share an agent layer while reaching it through different transport and routing paths. Explaining that difference is the beginning of an architecture defense, and it gives the investigation a useful first boundary.

This hypothetical failure develops [4.6.2](README.md#topic-4-6-2) around inspected Staffmind source. Use [4.6.1](QA-4.6.1-webhooks-retries-signatures-and-duplicate-handling.md#topic-4-6-1) for webhook authenticity and delivery, [4.3.5](QA-4.3.5-multi-tenant-authorization.md#topic-4-3-5) for tenant authority, and [2.3.3](QA-2.3.3-timeouts-and-cancellation.md#topic-2-3-3) for cancellation boundaries.

The local backend checkout was clean at commit `ef9f81934798e7459bd06bece138645496b36eb9`, dated October 21, 2026, when inspected. Repository facts below concern that checkout. They do not prove what is deployed, who personally authored each component, or which production results were measured. Historical project notes were used to locate code, not to override the newer source. Personal ownership and production outcomes require your own corroborating changes, tests, or incident evidence.

## 4.6.2.1 Draw control requests separately from conversation audio

FastAPI handles application control: authenticate a user, authorize a business, create or find a call record, arrange a room, mint a scoped join credential, and dispatch an agent. A room is a realtime communication space. A participant is an entity joining that space, such as a browser, SIP caller, or agent; a track carries a published media stream.

The inspected browser call-start route authorizes business access, creates a LiveKit room, inserts a call row, creates a browser token, and explicitly dispatches the named agent when the LiveKit path is enabled. Dispatch asks an agent server to assign a worker to that room; creating a room alone is not the same operation. The route also retains a configurable legacy-worker branch, so an architecture explanation should name the active deployment path rather than assume every checkout runs one mode.

```text
browser -> FastAPI -> authorize business + call record
                |
                +-> LiveKit room + scoped join token
                |
                +-> named agent dispatch
```

Those are control operations. The live conversation uses another path:

```text
browser microphone -> LiveKit room -> agent session -> model
browser speaker    <- LiveKit room <- agent audio   <- model
```

WebRTC is a family of realtime communication protocols used for browser media. An HTTP request to create a room is not a transport for every audio frame. Separating these paths explains why a healthy API response can coexist with failed media permissions, missing tracks, unavailable agent capacity, or a failed model connection.

The source's sequential setup is not one distributed transaction. A room can exist before its call row or dispatch succeeds. Before claiming startup retries are safe, show a stable call-attempt identity, retained progress, and reconciliation or cleanup of partially created resources. The inspected sequence alone does not establish those properties. A compensating cleanup must also preserve the original error if deleting an orphan resource fails, as the cache cleanup review in [4.5.4](QA-4.5.4-cache-stampede.md#topic-4-5-4) demonstrated.

## 4.6.2.2 Follow the telephone branch to the same room

The public switched telephone network, PSTN, connects ordinary telephone callers. Twilio supplies telephony capabilities including numbers, call routing, and SMS. Session Initiation Protocol, SIP, establishes and controls telephone sessions between compatible systems. SIP signaling and the audio media are related but distinct: a successfully established session does not by itself prove that intelligible audio reaches the agent.

The inspected provisioning service creates per-number LiveKit inbound and outbound trunks and an individual-room SIP dispatch rule. A trunk is a configured connection/permission boundary for telephone sessions. The rule binds the inbound trunk, attaches business/location attributes, and names an agent in the room configuration. These are source-backed resource-creation operations; actual carrier origination settings, credentials, and deployed routing were not exercised.

```text
telephone -> carrier/Twilio -> LiveKit SIP -> room
                                              |
                                         agent worker
                                              |
                                      conversation model
```

Twilio Elastic SIP Trunking and Programmable Voice with TwiML are different integration arrangements. Do not claim the project uses a particular console configuration merely because both products can reach LiveKit. Draw the actual deployed number-to-trunk path and identify which system owns each routing decision. Current LiveKit documentation also shows a Twilio Voice integration path; it is a provider capability reference, not proof of this deployment's configuration.

Return to the silent caller. First determine whether the telephone call reached the expected trunk, whether a SIP participant joined the intended room, whether the correct agent was assigned, and whether audio tracks were published and consumed. Then inspect model/session errors and downstream tools. A browser success narrows the investigation, but does not eliminate room, agent, or model problems that depend on the telephone path's attributes or audio format.

For transfer, the inspected agent exposes a forwarding tool that resolves a contact under its business and calls the LiveKit SIP transfer operation. That is different from simply speaking “I am transferring you.” Verify the transfer result and downstream lifecycle before declaring the call successfully handed off. Provider acknowledgements, caller experience, and the application's terminal state are separate observations.

## 4.6.2.3 Carry call identity without making metadata the authority

The architecture needs several identities: the internal call ID, room name, participant identity, telephone/provider identifiers, business, and location. Each has a scope. A room identifies a communication session; it does not independently authorize a business operation. A phone number can help resolve an inbound route, while a caller's asserted identity still needs the policy appropriate to the requested tool action.

The inspected agent resolves context in a priority chain: job metadata, participant metadata, SIP attributes, then an active-number database lookup. The browser call-start route supplies call/business/location metadata in its explicit dispatch. These fallback paths help the agent initialize, but their trust differs according to who can populate or modify each source.

The inspected browser token helper sets `can_update_own_metadata=True`, and participant metadata is one fallback read by the agent. Therefore a blanket claim that participant metadata is immutable server authority is unsupported. This inspection does not establish an exploitable cross-tenant path: the effective path also depends on trusted dispatch metadata, room binding, and tool/database checks. To defend isolation, trace that full chain rather than treating the existence of a business_id string as proof.

A proposed safer application boundary is to resolve the authorized call record on the server and keep tenant/location scope immutable in the tool context. The offline example below obtains that context by joining call records to trusted membership. A model-proposed tool argument cannot change it. Its browser token disallows participant metadata changes; that is an illustrative hardening choice, not a description of the inspected helper's deployed grant.

```python
scope = authorized_scope(path, subject, call)
```

This construction fragment occurs before token creation. In the complete query, Alice can resolve Acme's active call 7 but cannot resolve Beta's call 8. The caller may select a call identifier; the join to authoritative membership determines whether that selection is allowed. Authentication of `subject` is assumed at the application's preceding boundary, not implemented by trusting a public request field named subject.

To construct `authorized_scope`, start with the records that must agree. The exercise stores Alice's membership as `('alice', 'acme', 'north')`. Call 7 is `('acme', 'north', 'room-acme-7', 'active')`; call 8 belongs to Beta's south location. Knowing either call ID is insufficient authority.

```sql
SELECT c.id,c.tenant,c.location,c.room FROM calls c
JOIN members m ON m.tenant=c.tenant AND m.location=c.location
WHERE m.subject=? AND c.id=? AND c.status='active'
```

This partial query uses `c` and `m` as short names for the two tables. The join keeps call/member pairs whose tenant **and** location agree. The `WHERE` conditions then require the authenticated subject, the selected call, and an active call state. The question marks are bound parameters, supplied as `(subject, call)` rather than interpolated SQL text.

With `('alice', 7)`, Alice's membership joins call 7 and all filters pass. The selected tuple is `(7, 'acme', 'north', 'room-acme-7')`. With `('alice', 8)`, Bob's membership could join call 8, but the Alice filter removes it; Alice's own membership cannot join Beta's call. No row survives. Omitting the subject filter would allow another member's authority to satisfy the query; joining only on tenant would also discard the location restriction this example intends to enforce.

Turn that difference into a control-flow decision before minting credentials:

```python
if row is None:
    raise PermissionError('no authorized active call')
return Scope(*row)
```

This fragment follows `fetchone()` in the complete helper. `None` means no permitted match, so the exception prevents `issue` from reaching token construction. Otherwise `*row` passes the four selected columns to the four `Scope` fields. `@dataclass(frozen=True)` supplies the field-based constructor and prevents ordinary reassignment such as changing `scope.tenant`; it is a programming guard, not a security sandbox. Trusted code must still control scope creation.

A booking tool must carry that scope into the actual database operation. Consider a caller who asks for a service ID that belongs to Beta. For a hypothetical `services(id,tenant,location)` table, the lookup would use the following illustrative SQL; this table is not part of the runnable fixture:

```sql
SELECT id FROM services
WHERE id=? AND tenant=? AND location=?
```

Binding `('svc_beta', 'acme', 'north')` yields no row when `svc_beta` belongs to `beta/south`. Binding `('svc_acme', 'acme', 'north')` yields `svc_acme` only if that resource belongs to the permitted location. The tenant and location come from `scope`, not from the model's service description. This lookup establishes resource scope; reserving a booking still needs its own conflict and business-rule checks. The following application fragment checks that proposed scope arguments agree before any such operation:

```python
if (tenant, location) != (scope.tenant, scope.location):
    raise PermissionError('tool cannot change call scope')
```

For call 7, `check_tool_target(scope, 'acme', 'north')` passes; `('acme', 'south')` fails even though the tenant matches, and `('beta', 'south')` fails too. The offline checks exercise both denied changes. This guard alone does not validate a service ID, reserve a slot, or handle a later membership revocation. The real repository operation must apply scoped predicates and the required current authorization; the immutable snapshot merely prevents a model argument from silently replacing the context.

The token then grants access to exactly the resolved room:

```python
.with_grants(api.VideoGrants(room_join=True, room=scope.room,
                            can_publish=True, can_subscribe=True,
                            can_update_own_metadata=False))
```

This is a method-chain fragment using the official SDK. Room access is necessary for media participation, while application tools still need current business/resource authorization. The example carries only an internal call reference in metadata and resolves authority from storage rather than letting a model or participant nominate a new tenant. The two-minute token lifetime is a fixture choice, not a verified Staffmind configuration or a guarantee about disconnecting an already joined participant.

## 4.6.2.4 Explain the model and tools actually present

The inspected customer-service entry point constructs an AgentSession with an OpenAI realtime model and preemptive generation enabled. A realtime speech-to-speech model can consume and produce audio within the conversation path; it should not be described as necessarily a separate speech-to-text, text-model, and text-to-speech chain. Those are another pipeline design with different latency, component ownership, and model choices. Verify the configured provider/model in the deployment before naming an exact model version; the inspected constructor relies partly on plugin configuration/defaults.

The agent constructs a business/location-specific assistant and exposes tools for activities such as service lookup, slot discovery, booking, and forwarding. Tool calling means the model proposes a named operation and arguments, while application code performs it. A friendly prompt is not a replacement for validation, scope checks, approval policy, or business constraints in those functions.

Source inspection also shows direct Supabase access using a service-role credential in agent helpers. That changes the authority boundary: database row-level security cannot simply be assumed to constrain a privileged service-role operation. The tool/repository path must enforce tenant and location conditions with trusted context. Direct access here means agent-to-Supabase client/API access; it does not mean an in-process SQL connection or an absence of network calls. Removing the FastAPI HTTP hop changes the path, but its actual latency benefit and consistency with backend rules require measurement and code review. Some inspected async tools also make synchronous Supabase execute calls. An async function declaration does not make that I/O nonblocking; investigate event-loop delay and use a properly bounded execution/client strategy where needed before assigning all observed delay to the model. The architecture trade-off is ownership of those checks, not a universal claim that bypassing an API is faster or safer.

An interview defense should follow one concrete booking from spoken request to validated arguments, scoped staff/service lookup, conflict-safe persistence, and external calendar or notification effects. Explain where confirmation is required and what an interrupted or duplicated request can change. Do not claim a unique booking row also deduplicates a separate provider call unless that provider or a reconciliation protocol cooperates.

## 4.6.2.5 Keep interruption separate from reversing an effect

Turn detection decides when the caller has stopped speaking enough for the system to respond. Voice activity detection, VAD, distinguishes speech-like activity from silence or background sound; conversation turn detection may need additional context. Interruptions let new caller speech stop or revise an ongoing response. These settings affect the balance between responsiveness, false interruption, and cutting off a caller who is merely pausing.

If the caller interrupts while the assistant reads a confirmation, audio generation/playback can stop. A booking already committed to the database does not roll back merely because speech stopped. A calendar request already sent may have an uncertain outcome after cancellation. Tie each tool's lifetime and operation identity to its business semantics, and make the next conversational turn inspect current authoritative state rather than assume cancellation erased the work.

Measure perceived latency at observable boundaries:

```text
t0: caller stops speaking
t1: system commits to end of caller turn
t2: first response audio is available
t3: caller device begins audible playback
```

The interval `t3-t0` is time to audible response under this measurement definition. Its parts reveal whether the delay is turn detection, model/tool execution, media transport, or playback. Use monotonic durations within one clock domain and a documented cross-system correlation method. Record the population and percentile if reporting a tail metric; a local model-call duration is not the caller's end-to-end experience.

No latency result is asserted here. The historical notes contain performance anecdotes, but they were not supported by a reproducible production trace in this review. To use one in an interview, retain the workload, measurement points, sample set, before/after conditions, and the specific change you owned.

## 4.6.2.6 Make post-call finalization safe under competing signals

The inspected agent finalizer saves transcripts, updates call state, and attempts summary generation. The backend's verified LiveKit webhook provides a room-finished backstop for calls that did not complete the ordinary agent path. These are two owners capable of observing the same lifecycle transition, so a late callback can repeat or race local finalization.

The source uses terminal-status checks, including preserving forwarded status on certain paths, but separate reads and later updates are not proof of an atomic transition. Another finalizer can change state between them. A proposed database boundary is a conditional update:

```python
result = db.execute("UPDATE calls SET status=? WHERE room=? "
                    "AND status IN ('initiating','active')", (status, room))
```

This fragment is the effect in the offline `finalize` helper. The predicate and assignment occur in one database statement. Once call 7 is forwarded, a late completed update changes zero rows. Two concurrent completions for call 9 produce one transition and one no-op. This verifies the example's local guard; it does not prove the inspected Staffmind finalizers already use it.

A complete domain model must also define competing meanings: an actual transfer, missed call, provider failure, and completed conversation can require precedence or intermediate states, rather than whichever status wins a race. Transcript persistence, recording completion, summary generation, and notification delivery can finish independently. Store their recoverable progress instead of treating one call-status string as proof all post-call work is complete.

A valid webhook authenticates the provider's message, not an arbitrary tenant chosen by its payload. Resolve the verified room against stored call identity, retain/deduplicate events as appropriate, and apply the domain transition. Recording and transcript access require their own authorization and retention policy. The local exercise does not fetch recordings, phone numbers, or private conversations.

## 4.6.2.7 Exercise provider and application boundaries offline

Save as `voice_boundaries.py`. Install `twilio==9.14.0 livekit-api==2.0.1 PyJWT==2.15.1`, then run `python voice_boundaries.py`. Executed with CPython 3.13.11 and SQLite 3.45.1. These are the exercise's SDK versions. The inspected project requirements include backend livekit-api 1.1.0 and an Agents `~=1.4` declaration; running this exercise does not upgrade or validate that project's deployment.

The Twilio signer and LiveKit token builder generate synthetic fixture credentials only. The SDK validators perform the checks. The SQLite scope and state-transition code is a proposed teaching model, not imported production application code. No call is placed, no number is purchased, and no room is created on a live service.

```python file=voice_boundaries.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from datetime import timedelta
import base64
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile

import jwt
from livekit import api
from twilio.request_validator import RequestValidator


KEY, SECRET = 'fixture-livekit-key', 'fixture-secret-' + 'x' * 40


@dataclass(frozen=True)
class Scope:
    call: int
    tenant: str
    location: str
    room: str


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
            CREATE TABLE members(subject TEXT,tenant TEXT,location TEXT,
                                 PRIMARY KEY(subject,tenant,location));
            CREATE TABLE calls(id INTEGER PRIMARY KEY,tenant TEXT,location TEXT,
                               room TEXT UNIQUE,status TEXT);
            INSERT INTO members VALUES ('alice','acme','north'),('bob','beta','south');
            INSERT INTO calls VALUES (7,'acme','north','room-acme-7','active'),
                                     (8,'beta','south','room-beta-8','active'),
                                     (9,'acme','north','room-acme-9','active');
        ''')


def authorized_scope(path, subject, call):
    with closing(sqlite3.connect(path)) as db:
        row = db.execute('''SELECT c.id,c.tenant,c.location,c.room FROM calls c
            JOIN members m ON m.tenant=c.tenant AND m.location=c.location
            WHERE m.subject=? AND c.id=? AND c.status='active' ''', (subject, call)).fetchone()
    if row is None:
        raise PermissionError('no authorized active call')
    return Scope(*row)


def issue(path, subject, call):
    scope = authorized_scope(path, subject, call)
    token = (api.AccessToken(KEY, SECRET)
             .with_identity(f'{subject}:call:{scope.call}')
             .with_ttl(timedelta(minutes=2))
             .with_grants(api.VideoGrants(room_join=True, room=scope.room,
                                         can_publish=True, can_subscribe=True,
                                         can_update_own_metadata=False))
             .with_metadata(json.dumps({'call_id': scope.call})).to_jwt())
    return token, scope


def scope_for_room(path, room):
    with closing(sqlite3.connect(path)) as db:
        row = db.execute('SELECT id,tenant,location,room FROM calls WHERE room=?', (room,)).fetchone()
    if row is None:
        raise PermissionError('unknown room binding')
    return Scope(*row)


def check_tool_target(scope, tenant, location):
    if (tenant, location) != (scope.tenant, scope.location):
        raise PermissionError('tool cannot change call scope')


def finalize(path, room, status):
    if status not in {'completed', 'forwarded', 'failed', 'missed'}:
        raise ValueError('invalid terminal state')
    with closing(sqlite3.connect(path, timeout=2)) as db:
        with db:
            result = db.execute("UPDATE calls SET status=? WHERE room=? "
                                "AND status IN ('initiating','active')", (status, room))
            return result.rowcount == 1


def main():
    # This validates a synthetic form webhook, not a real Twilio delivery.
    validator = RequestValidator('fixture-twilio-auth-token')
    url = 'https://voice.example/twilio/status'
    params = {'CallSid': 'CA_fixture', 'CallStatus': 'completed', 'SequenceNumber': '0'}
    signature = validator.compute_signature(url, params)
    assert validator.validate(url, params, signature)
    assert not validator.validate('https://wrong.example/twilio/status', params, signature)
    changed = dict(params, CallStatus='failed')
    assert not validator.validate(url, changed, signature)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'calls.db'
        setup(path)
        token, scope = issue(path, 'alice', 7)
        check_tool_target(scope, 'acme', 'north')
        claims = api.TokenVerifier(KEY, SECRET).verify(token)
        assert claims.video.room == 'room-acme-7'
        assert claims.video.can_update_own_metadata is False
        assert claims.identity == 'alice:call:7'
        try:
            api.TokenVerifier(KEY, 'different-secret-' + 'y' * 40).verify(token)
        except jwt.InvalidSignatureError:
            pass
        else:
            raise AssertionError('wrong signing key accepted')
        for attempt in (lambda: issue(path, 'alice', 8),
                        lambda: check_tool_target(scope, 'beta', 'south'),
                        lambda: check_tool_target(scope, 'acme', 'south'),
                        lambda: scope_for_room(path, 'invented-room')):
            try:
                attempt()
            except PermissionError:
                pass
            else:
                raise AssertionError('cross-scope operation accepted')
        raw = json.dumps({'event': 'room_finished', 'id': 'EV_fixture',
                          'room': {'name': scope.room}}, separators=(',', ':'))
        digest = base64.b64encode(hashlib.sha256(raw.encode()).digest()).decode()
        auth = (api.AccessToken(KEY, SECRET).with_sha256(digest)
                .with_ttl(timedelta(minutes=2)).to_jwt())
        receiver = api.WebhookReceiver(api.TokenVerifier(KEY, SECRET))
        try:
            receiver.receive(raw, token)  # a room token is not webhook evidence
        except Exception as exc:
            assert str(exc) == 'sha256 was not found in the token'
        else:
            raise AssertionError('room token accepted as webhook proof')
        expired = (api.AccessToken(KEY, SECRET).with_sha256(digest)
                   .with_ttl(timedelta(minutes=-10)).to_jwt())
        try:
            receiver.receive(raw, expired)
        except jwt.ExpiredSignatureError:
            pass
        else:
            raise AssertionError('expired webhook token accepted')
        event = receiver.receive(raw, auth)
        assert scope_for_room(path, event.room.name) == scope
        try:
            receiver.receive(raw + ' ', auth)
        except Exception as exc:  # SDK 2.0.1 raises plain Exception for a hash mismatch
            assert str(exc) == 'hash mismatch'
        else:
            raise AssertionError('changed webhook body accepted')
        assert finalize(path, scope.room, 'forwarded')
        assert not finalize(path, scope.room, 'completed')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: finalize(path, 'room-acme-9', 'completed'), range(2)))
        assert sorted(results) == [False, True]
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT status FROM calls WHERE id=7').fetchone()[0] == 'forwarded'
    print('Twilio URL/form checks; room grants; tenant/location binding; LiveKit body hash; terminal-state guard passed')


if __name__ == '__main__':
    main()
```

Executed output: `Twilio URL/form checks; room grants; tenant/location binding; LiveKit body hash; terminal-state guard passed`. The tests reject changed Twilio URL/form data, a wrong LiveKit signing key, cross-tenant call selection, changed tool scope, an unknown room, modified webhook bytes, an expired webhook token, and a room token lacking webhook body proof. They also verify the declared room-grant claims and the conditional terminal transition. Reading verified grant claims does not demonstrate that a live room server enforced those grants. The Twilio form check alone does not provide a Stripe-style signed delivery timestamp or duplicate suppression; apply the selected callback's event identity and lifecycle policy separately.

LiveKit API 2.0.1 raises a generic Exception for a body-hash mismatch, so the negative test checks that exact diagnostic inside the narrowly scoped receiver call. A real HTTP adapter must distinguish expected verification failures from its own processing/storage errors; wrapping the entire handler in a blanket exception-to-success conversion would lose accepted obligations.

The tests do not establish SIP negotiation, phone audio, agent/model behavior, interruption quality, deployed RLS/tool policy, failover, provider billing, or end-to-end latency. Those need the chosen project's integration environment and evidence. No production credentials are needed for this exercise.

## 4.6.2.8 Turn source knowledge into a defensible explanation

A concise architecture explanation can begin with the system's two entry paths: browser sessions use authenticated backend setup and room credentials; telephone calls enter through configured telephony/SIP routing. Both reach a room where an assigned agent runs a realtime conversation and authorized tools. Business data and post-call artifacts live outside the realtime media stream, with separate recovery responsibilities.

Then develop one path from a concrete caller and explain a decision you actually made. For example, describe the scoped context used by a booking tool and the failure case its query or constraint handles. Separate what you personally implemented from platform features, teammate work, and suggested improvements. Repository presence proves that code exists at a commit; it does not independently prove your authorship, ownership, deployment, or measured impact.

| Claim to prepare | Evidence needed before presenting it as your result |
|---|---|
| I implemented number provisioning and SIP dispatch | Your change/PR and a reproducible number-to-room configuration trace. |
| I protected business/location isolation | Scoped negative tests, credential/metadata trust analysis, and actual privileged query paths. |
| I reduced caller latency | Defined end-to-end measurement, before/after workload, and your causal change. |
| I fixed duplicate finalization | The failure interleaving, conditional state/effect change, and regression evidence. |

These are preparation prompts, not assertions that you performed those changes. A useful deep-dive answer follows request/audio movement, trusted identity, side effects, and one failure through the actual code. If a detail comes from a historical note rather than the inspected source or deployment, qualify its date and recheck it before relying on it.

## 4.6.2.9 Try diagnosing the first failed boundary

**Exercise:** Browser audio works, a telephone SIP participant appears in the correct room, and no agent participant appears. Is the first useful action to tune the model's VAD settings?

**Explanation:** First investigate assignment: dispatch rule/agent name, worker registration, capacity, and job initialization. The observed room lacks the agent needed to run the conversation, so model turn settings are downstream of the first missing boundary. After an agent joins, inspect tracks and session initialization before drawing a conclusion about model behavior.

**Implementation variation:** Reproduce a finalizer race against an isolated copy of the actual project schema, then introduce the chosen conditional transition and retained post-call work. Separately attempt participant-metadata changes and cross-location tool arguments under the real deployed grants. Report what the tests establish and which transport/production claims remain unverified. A sound result can identify a necessary improvement without retroactively claiming it was already part of your shipped work.

**Worked solution for the variation:** First force the unsafe interleaving in an isolated test database. Let finalizer A read call 7 as active, pause it, let transfer handler B write forwarded, and resume A's unconditional completed update. The final row becomes completed, losing the transfer outcome. Coordinate the pause with a test barrier or event so the test establishes this ordering instead of depending on timing luck. This is the behavior to demonstrate against the actual schema; the offline fixture does not import or test the project implementation.

Replace A's read-then-unconditional-write with the conditional statement from 4.6.2.6. If B has already committed forwarded, A updates zero rows and the final row stays forwarded. With two completed finalizers for active call 9, one updates a row and the other updates zero. Verify both the row counts and final stored status. This fixes that interleaving; it does not settle the opposite case where completion wins before a legitimate transfer. Define that domain precedence before choosing all allowed transitions.

Next make summary or notification work independently recoverable. For a first successful terminal transition, insert the chosen post-call intent with a unique `(call_id, work_kind)` key in the same transaction as the state change. In the Supabase-backed project, two ordinary client requests do not supply this transaction; implement the boundary in a database transaction/function or another verified atomic persistence operation. Inject failure between update and intent insertion: both must roll back. Inject failure after commit but before worker execution: the terminal row and pending intent must remain. If transcript/recording readiness is a prerequisite for that work, retain a waiting state or a separate artifact-ready trigger rather than generating a summary from incomplete data. Completion of a call and completion of its artifacts are different facts.

For the identity experiment, use an isolated integration environment with two tenants and two locations. Under the inspected helper's metadata grant, attempt a participant-metadata change and record whether the room server accepts it. Then inspect which context source the agent actually uses: trusted dispatch metadata may take priority, so an accepted metadata change alone does not demonstrate a tenant escape. Attempt an operation against a foreign resource and verify that the scoped repository query refuses it and leaves that resource unchanged. Repeat with a same-tenant, different-location resource; the offline example now explicitly checks that distinction too.

Under the proposed `can_update_own_metadata=False` grant, expect the server to reject participant metadata updates, then verify that expectation on a live test room. Reading a token claim in the offline test is insufficient evidence for that server behavior. Keep a receipt of the SDK/server versions, input identities, selected context, and final rows. These are expected investigation outcomes and solution criteria, not claims that a project-schema race or live-room experiment was performed here.

A convincing architecture defense follows one call closely enough to explain where media moves, where authority comes from, and who remembers unfinished effects. Evidence for your own changes then turns that technical understanding into a credible account of your responsibility.

## Sources

- [Staffmind call routes](../../../../gt-rahul/sam-backend/backend/app/routers/calls.py) and [LiveKit service](../../../../gt-rahul/sam-backend/backend/app/services/livekit_service.py) — local clean checkout at `ef9f81934798e7459bd06bece138645496b36eb9`; browser setup, dispatch, token grants, and verified room-finished backstop. These relative links require the sibling source checkout.
- [Staffmind number service](../../../../gt-rahul/sam-backend/backend/app/services/phone_number_service.py), [customer-service agent](../../../../gt-rahul/sam-backend/agent/agent.py), and [agent database helpers](../../../../gt-rahul/sam-backend/agent/supabase_helpers.py) — same commit; per-number SIP resources, context fallback, realtime AgentSession, tools, direct database credentials, and finalization paths. Code inspection does not verify live operation or personal authorship.
- [LiveKit rooms, participants, and tracks](https://docs.livekit.io/intro/basics/rooms-participants-tracks/), [SIP primer](https://docs.livekit.io/reference/telephony/sip-primer/), and [Agent dispatch](https://docs.livekit.io/agents/server/agent-dispatch/) — current platform concepts underlying the transport/control distinction; no deployment defaults are inferred.
- [LiveKit Twilio Voice integration](https://docs.livekit.io/telephony/accepting-calls/inbound-twilio/) and [Turns overview](https://docs.livekit.io/agents/logic/turns/) — current provider integration and turn/interruption concepts, distinct from evidence of Staffmind's configured behavior.
- [Twilio secure webhooks](https://www.twilio.com/docs/usage/webhooks/webhooks-security) and [Python SDK 9.14.0 validator source](https://raw.githubusercontent.com/twilio/twilio-python/9.14.0/twilio/request_validator.py) — selected form-webhook URL/parameter validation used in the exercise; other signature profiles need their matching configuration.
- [LiveKit Python access-token reference](https://docs.livekit.io/reference/python/livekit/api/access_token.html) and [webhook reference](https://docs.livekit.io/reference/python/livekit/api/webhook.html) — token grants, verification, and body-hash checks, cross-checked against installed livekit-api 2.0.1. Online reference versions can advance independently of the pinned fixture.
- [Supabase Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security) — privileged service-role behavior and why application scoping cannot be inferred from the presence of RLS alone.

Verified on: 2026-12-13

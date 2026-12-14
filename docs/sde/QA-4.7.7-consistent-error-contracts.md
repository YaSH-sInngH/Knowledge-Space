<a id="topic-4-7-7"></a>
# 4.7.7 Consistent error contracts

Acme's client retries every response containing the word “failed.” An invalid document name is retried repeatedly, a stale edit overwrites someone else's work after an automatic refresh, and a timed-out job submission gets a new request key. The server's error messages sounded reasonable to a human, but they did not tell software which decision had failed or what remained uncertain.

This hypothetical client develops [4.7.7](README.md#topic-4-7-7). Use [4.1.1](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1) for HTTP status classes and [4.1.4](QA-4.1.4-api-versioning-pagination-and-errors.md#topic-4-1-4) for the introductory error boundary. We now connect the domain distinctions from 4.7.1–4.7.6 to a consistent machine-readable contract without pretending that every failure deserves the same retry.

## 4.7.7.1 Preserve the difference that changes the caller's next action

A malformed request will not improve when resent unchanged. Insufficient credits require a balance or purchase decision. A request key reused for a different document requires inspecting logical identity; generating a new key automatically could create work the user did not intend. A stale edit requires reloading and deciding how to reconcile, not blindly overwriting the newest version.

A temporary dependency outage differs again. HTTP 503 Service Unavailable describes current service unavailability; it does not by itself prove that a previous attempt failed to commit. HTTP 500 Internal Server Error means an unexpected server failure, and that failure can also occur after a business commit. A caller recovering a submission needs its original operation identity and an outcome lookup/replay policy. A status code cannot erase the uncertainty described in [4.7.3](QA-4.7.3-idempotency-key-scope-and-expiry.md#topic-4-7-3).

| Failure in Acme's service | Status chosen here | Stable problem code | Caller decision |
|---|---|---|---|
| Invalid request structure | 400 | invalid_request | Repair the input |
| Invisible or missing document | 404 | document_unavailable | Stop without enumerating foreign resources |
| Insufficient balance | 409 | insufficient_credits | Resolve the balance condition |
| Same key, changed meaning | 409 | key_conflict | Inspect the operation identity |
| Stale If-Match | 412 | stale_version | Reload and decide how to merge |
| Required validator missing | 428 | precondition_required | Supply the validator |
| Request-rate limit reached | 429 | rate_limited | Wait under a bounded retry policy |
| Service unavailable | 503 | unavailable | Inspect acceptance/outcome before retrying |

HTTP 409 Conflict needs a domain discriminator because two conflicts can require opposite actions. HTTP 429 Too Many Requests identifies request-rate limiting. The exact mapping of our domain failures is application policy; status meanings and relevant headers follow the HTTP specifications. Authentication failures need their own policy too: a 401 response requires the appropriate WWW-Authenticate challenge, and this fixture does not implement an authentication layer.

## 4.7.7.2 Give machines an identity and humans an explanation

RFC 9457 Problem Details supplies a common error representation with media type `application/problem+json`. Its type identifies the kind of problem; title is a short human-facing summary; detail explains this occurrence; status describes the HTTP status; instance identifies a particular occurrence. Extensions may carry structured validation errors or a correlation identifier. Clients must ignore unrecognized extensions rather than reject otherwise usable problems.

Our example uses stable illustrative URNs such as `urn:acme:problem:key_conflict`. A URN is a URI identifier that need not be a retrievable web page. These identifiers are synthetic application contracts, not registered provider error codes. Production APIs should publish the meaning, status, extension shape, and recovery guidance for each supported problem type, using an appropriate documentation/identifier scheme.

The server must send the real HTTP status consistently with the problem's status member. A JSON status of 409 inside HTTP 200 still misleads clients, gateways, and metrics. RFC 9457 treats the body status as advisory; it is not a replacement for the protocol status line. A client encountering disagreement should treat the response as inconsistent rather than execute a dangerous recovery branch.

Titles and detail strings may be translated or improved. Client code should dispatch on documented problem identity, not English text. Nor should a public detail include database connection strings, SQL traces, tokens, private prompts, or another tenant's resource existence. A correlation ID lets an authorized operator find restricted diagnostics without handing those diagnostics to every caller.

## 4.7.7.3 Construct one safe boundary from distinct failures

Start with expected domain rejections. `Rejection` carries a known code and optional safe field errors. The catalog supplies status, title, detail, caller guidance, and any deliberate retry delay. A new domain code must be added to the catalog rather than becoming an arbitrary exception message copied into a response.

The renderer develops from that catalog lookup:

```python
status, title, detail, _, delay = SPECS[exc.code]
body = {'type': 'urn:acme:problem:' + exc.code, 'title': title,
        'status': status, 'detail': detail, 'instance': 'urn:uuid:' + request_id,
        'request_id': request_id}
```

This partial fragment takes no detail text from an unexpected exception. The underscore marks caller guidance used by the exercise's client catalog rather than emitted as an instruction that every client must obey. `request_id` is a server-generated UUID, a randomly generated identifier used here for correlation. Its presence proves correlation with this handler invocation, not authentication or successful job acceptance.

Set the content type and a no-store cache policy for these potentially sensitive responses. If the selected problem has a deliberate delay, add Retry-After. This fixture chooses three seconds for rate limiting and unavailability; that is an illustrative server hint, not a measured recovery estimate or a universal delay. A real HTTP adapter must emit those headers rather than merely return a Python dictionary.

Validation happens before calling the service. Its duplicate-field hook rejects ambiguous JSON; the shape check requires one bounded document string. The validation function deliberately knows how to translate parser failures into invalid_request. In contrast, an arbitrary ValueError raised by application code is not necessarily a caller mistake. Do not wrap the whole endpoint in a broad ValueError-to-400 conversion that hides a programming defect.

## 4.7.7.4 Keep unexpected failures observable without reflecting secrets

The handler has two different exception branches:

```python
except Rejection as exc:
    return problem(exc, request_id)
except Exception as exc:
    events.append((request_id, type(exc).__name__))
    return problem(Rejection('internal'), request_id)
```

These partial branches surround validation and the service call, not an entire distributed system. A known business rejection gets its intended problem type. An unexpected exception produces a restricted synthetic log receipt and a fixed 500 problem. The fixture logs only correlation and exception class so tests can establish the boundary. Production diagnostics may need a securely retained traceback and structured context with access control and redaction; “log everything” is not a safe substitute.

If the business transaction already committed before response serialization fails, returning this 500 does not undo the job. The caller must recover through retained operation identity. The injected service callback makes the error boundary executable without duplicating 4.7.3's ledger; this script itself provides no acceptance transaction, charging, or idempotency guarantee.

A gateway or framework may generate errors outside this handler. Invalid media types, authentication rejection, routing errors, body-size limits, and request-validation failures should be mapped consistently where the deployment permits. A reverse proxy can still return HTML or an empty response, so a resilient client needs a status-based fallback. The application cannot promise its serializer controls every upstream component.

## 4.7.7.5 Read the contract without treating it as permission to retry

The example's current client first checks the media type, parses the body, and verifies status consistency. It then recognizes a documented type and returns its configured action. A changed title and a new extension must leave that action unchanged. Unknown types fall back conservatively; a server error suggests inspecting outcome rather than creating a new purchase automatically.

```text
response -> usable problem details? -> known type -> action
                    |
                    +-> fallback from actual HTTP status
```

Retry-After is a waiting hint, not proof that repeating any method is safe or an instruction to retry indefinitely. Respect the caller's deadline, retry budget, and operation semantics. A POST retry must preserve its logical request identity when the endpoint supports that recovery contract. A stale If-Match rejection usually needs human or application merge reasoning instead of a retry loop that silently refreshes the validator.

The tests also retain a separate older-client fixture. Its `LEGACY_EXPECTED` literals preserve the problem identifiers, statuses, baseline titles, actions, and illustrative retry delays accepted by that client. They are intentionally not generated from the server catalog. Otherwise changing one shared constant could update both the response and its expected value, leaving a broken old client invisible to the test.

For key_conflict, the frozen expectation is type `urn:acme:problem:key_conflict`, status 409, and action inspect_identity. The test asks the current server for that failure and checks the response against those independent values. The older client selects its action from its own mapping. Translating the title or adding an extension leaves both clients' actions unchanged; an unknown future conflict uses the older client's conservative fallback. The title assertion checks the baseline fixture, not a requirement to parse English text or forbid localization. A deliberate baseline wording change may require updating the snapshot, while preserving the machine contract.

This is also a compatibility boundary. Adding an optional extension can work for a client that ignores it, but changing an existing problem type's meaning can break its action selection. Keep machine identity stable while revising human wording. Introduce a deliberately new documented type when the distinction changes what callers must do.

## 4.7.7.6 Execute the server/client contract checks

Save `error_contracts.py` and run `python error_contracts.py`. Executed with CPython 3.13.11 using only the standard library. `service` is an injected callable that either returns an acceptance receipt or raises a domain/unexpected failure; it represents the application boundary without running a web server. All problem identifiers and private-message strings are synthetic fixtures.

```python file=error_contracts.py
import json
import uuid


# status, stable title, safe detail, caller action, optional retry delay
SPECS = {
    'invalid_request': (400, 'Invalid request', 'Check the documented request fields.', 'repair_input', None),
    'too_large': (413, 'Request too large', 'Reduce the request body.', 'repair_input', None),
    'document_unavailable': (404, 'Document unavailable', 'The document is unavailable.', 'stop', None),
    'insufficient_credits': (409, 'Insufficient credits', 'This operation needs more available credits.', 'resolve_balance', None),
    'key_conflict': (409, 'Request key conflict', 'Use a key only for its original operation.', 'inspect_identity', None),
    'stale_version': (412, 'Precondition failed', 'Reload the document before deciding how to save.', 'reload_and_decide', None),
    'precondition_required': (428, 'Precondition required', 'Supply the document validator.', 'supply_validator', None),
    'rate_limited': (429, 'Request limit reached', 'Wait before another permitted attempt.', 'wait_with_policy', 3),
    'unavailable': (503, 'Service unavailable', 'Acceptance is temporarily unavailable.', 'inspect_outcome', 3),
    'internal': (500, 'Internal error', 'The request could not be completed normally.', 'inspect_outcome', None),
}


class Rejection(Exception):
    def __init__(self, code, errors=()):
        if code not in SPECS:
            raise ValueError('unknown problem code')
        self.code, self.errors = code, errors
        super().__init__(code)


def unique_object(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError('duplicate field')
        data[key] = value
    return data


def validate(raw):
    if len(raw) > 8192:
        raise Rejection('too_large')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise Rejection('invalid_request') from exc
    if (type(data) is not dict or set(data) != {'document'}
            or type(data.get('document')) is not str or not 1 <= len(data['document']) <= 64):
        raise Rejection('invalid_request', ({'pointer': '/document', 'code': 'invalid_document'},))
    return data


def problem(exc, request_id):
    status, title, detail, _, delay = SPECS[exc.code]
    body = {'type': 'urn:acme:problem:' + exc.code, 'title': title,
            'status': status, 'detail': detail, 'instance': 'urn:uuid:' + request_id,
            'request_id': request_id}
    if exc.errors:
        body['errors'] = list(exc.errors)
    headers = {'Content-Type': 'application/problem+json', 'Cache-Control': 'no-store'}
    if delay is not None:
        headers['Retry-After'] = str(delay)
    return status, headers, json.dumps(body, separators=(',', ':'))


def handle(raw, service, events):
    request_id = str(uuid.uuid4())  # server-generated, not reflected from arbitrary input
    try:
        data = validate(raw)
        result = service(data)
        return 202, {'Content-Type': 'application/json', 'X-Request-ID': request_id}, json.dumps(result)
    except Rejection as exc:
        return problem(exc, request_id)
    except Exception as exc:
        events.append((request_id, type(exc).__name__))  # synthetic restricted log receipt
        return problem(Rejection('internal'), request_id)


def client_action(response):
    status, headers, raw = response
    if headers.get('Content-Type', '').split(';')[0].strip() != 'application/problem+json':
        return 'inspect_outcome' if status >= 500 else 'stop'
    try:
        data = json.loads(raw)
        if type(data) is not dict or type(data.get('status')) is not int or data['status'] != status:
            return 'inspect_response'
        for code, spec in SPECS.items():
            if data.get('type') == 'urn:acme:problem:' + code and spec[0] == status:
                return spec[3]
    except (ValueError, TypeError):
        return 'inspect_response'
    return 'inspect_outcome' if status >= 500 else 'stop'


# Frozen older-client contract: deliberately independent of the server SPECS.
LEGACY_EXPECTED = {
    'urn:acme:problem:invalid_request': (400, 'Invalid request', 'repair_input', None),
    'urn:acme:problem:too_large': (413, 'Request too large', 'repair_input', None),
    'urn:acme:problem:document_unavailable': (404, 'Document unavailable', 'stop', None),
    'urn:acme:problem:insufficient_credits': (409, 'Insufficient credits', 'resolve_balance', None),
    'urn:acme:problem:key_conflict': (409, 'Request key conflict', 'inspect_identity', None),
    'urn:acme:problem:stale_version': (412, 'Precondition failed', 'reload_and_decide', None),
    'urn:acme:problem:precondition_required': (428, 'Precondition required', 'supply_validator', None),
    'urn:acme:problem:rate_limited': (429, 'Request limit reached', 'wait_with_policy', '3'),
    'urn:acme:problem:unavailable': (503, 'Service unavailable', 'inspect_outcome', '3'),
    'urn:acme:problem:internal': (500, 'Internal error', 'inspect_outcome', None),
}


def legacy_action(response):
    status, _, raw = response
    data = json.loads(raw)  # this fixture is given an already recognized problem response
    expected = LEGACY_EXPECTED.get(data.get('type'))
    if expected is None:
        return 'inspect_outcome' if status >= 500 else 'stop'
    if status != expected[0] or data.get('status') != status:
        return 'inspect_response'
    return expected[2]


def main():
    events = []
    def rejected(code):
        def service(data):
            raise Rejection(code)
        return service
    for identifier, (status, title, action, delay) in LEGACY_EXPECTED.items():
        code = identifier.rsplit(':', 1)[1]
        response = handle(b'{"document":"guide"}', rejected(code), events)
        data = json.loads(response[2])
        assert response[0] == data['status'] == status
        assert data['type'] == identifier and data['title'] == title
        assert response[1]['Content-Type'] == 'application/problem+json'
        assert response[1].get('Retry-After') == delay
        assert client_action(response) == legacy_action(response) == action
        data['title'] = 'Translated explanation'
        data['future_extension'] = {'ignored': True}
        translated = (response[0], response[1], json.dumps(data))
        assert client_action(translated) == legacy_action(translated) == action
    future = (409, {'Content-Type': 'application/problem+json'},
              json.dumps({'type': 'urn:acme:problem:future_conflict', 'status': 409}))
    assert legacy_action(future) == 'stop'
    invalid = handle(b'{"document":null}', lambda _: {}, events)
    assert json.loads(invalid[2])['errors'][0]['pointer'] == '/document'
    assert handle(b'{"document":"guide","document":"other"}', lambda _: {}, events)[0] == 400
    assert handle(b'x' * 8193, lambda _: {}, events)[0] == 413
    assert handle(b'not json', lambda _: {}, events)[0] == 400
    def broken(data):
        raise RuntimeError('fixture-private-dsn-and-token')
    failure = handle(b'{"document":"guide"}', broken, events)
    assert failure[0] == 500 and 'fixture-private' not in failure[2]
    assert len(events) == 1 and events[0][1] == 'RuntimeError'
    assert json.loads(failure[2])['request_id'] == events[0][0]
    assert client_action((502, {'Content-Type': 'text/html'}, '<html>gateway error</html>')) == 'inspect_outcome'
    bad = json.loads(failure[2]); bad['status'] = 409
    assert client_action((500, failure[1], json.dumps(bad))) == 'inspect_response'
    assert handle(b'{"document":"guide"}', lambda _: {'job': 7}, events)[0] == 202
    print('PASS: typed problems, status consistency, stable client actions, safe fallback, redaction')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: typed problems, status consistency, stable client actions, safe fallback, redaction`. The tests check the server against ten frozen older-client expectations, including status, identity, baseline title, media type, and retry delay. They cover title localization, unknown extensions and future-type fallback, validation pointers, duplicate JSON names, body limits, unexpected exceptions, and a gateway HTML fallback. They verify that a private exception message is absent from the public error and that its correlation ID matches the restricted log receipt. A mismatched body status produces inspect_response rather than a domain action.

The experiment does not verify framework middleware, actual status lines/headers, authentication challenges, proxy-generated errors, distributed trace propagation, or logging security in a deployment. Its client recognizes this catalog and supports a small documented response profile; it is not a universal RFC 9457 implementation. Test those adapters with actual HTTP responses before claiming a consistent production contract.

## 4.7.7.7 Try changing the words without changing the decision

**Exercise:** Translate “Request key conflict” into another language while preserving the type. Should the client generate a new key?

**Solution:** No. Translation changes human presentation, not the retained operation identity. The client still selects inspect_identity and asks whether the attempted body belongs to the original purchase. Automatically generating a new key would turn a conflict into another operation.

**Implementation variation:** The job commits, then response serialization raises an unexpected exception. Design an integration check that tests both the error contract and the business outcome.

**Worked solution:** Inject failure after the real acceptance transaction commits. Assert that the HTTP adapter returns its safe 500 problem and logs the same correlation ID without exposing private diagnostics. Then retry with the original authorized key and original normalized input. Expect the original job receipt, one job, and one credit deduction; a new key is not a valid substitute for this recovery check. Also fail before commit and verify no job or deduction survives. These require integrating the earlier ledger core with the actual HTTP adapter; the serializer fixture alone cannot establish them.

A useful error tells the caller which premise failed without revealing what it should not know. Keeping that distinction stable lets clients recover deliberately while the server preserves the same business rules on every attempt.

## Sources

- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457.html), July 2023 — problem identity, members, extension handling, status consistency, and security considerations.
- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html), June 2022 — protocol status meanings, authentication challenges, preconditions, and Retry-After semantics.
- [RFC 6585: Additional HTTP Status Codes](https://www.rfc-editor.org/rfc/rfc6585.html), April 2012 — 428, 429, and relevant response/cache requirements.
- [Python 3.13: json](https://docs.python.org/3.13/library/json.html) — parsing/serialization and object-pairs hooks used by the executable boundary.

Verified on: 2026-12-13

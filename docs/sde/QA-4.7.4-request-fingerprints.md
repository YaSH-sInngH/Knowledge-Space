<a id="topic-4-7-4"></a>
# 4.7.4 Request fingerprints

Acme retries the same Guide processing request through a different client. One client sends `mode:"extract"`; the other omits mode because extract is the documented default. A raw-body hash differs. Later, another request keeps the document name but selects revision 2 instead of revision 1. A hash of the document name alone stays identical. The first comparison rejects an equivalent retry; the second silently accepts a changed operation.

This hypothetical continuation develops [4.7.4](README.md#topic-4-7-4). Use [4.7.3](QA-4.7.3-idempotency-key-scope-and-expiry.md#topic-4-7-3) for the retained operation identity. A fingerprint is a deterministic representation or digest of the inputs that define a request's meaning under a particular contract. It answers whether a retained key is being reused for the same operation inputs; it does not replace the key or prove permission to execute them.

## 4.7.4.1 Define equality before choosing a hash

Our processing endpoint requires a document identifier and a positive integer revision. It accepts mode extract or summarize, defaulting to extract, and a boolean notify flag, defaulting to false. The selected revision names immutable document content in this scenario; naming mutable “latest” would leave a retry's input content ambiguous. The server also selects a processing-policy version that fixes the interpretation of this operation.

These choices let us reason about equality:

| Pair of inputs | Same meaning here? | Why |
|---|---|---|
| Omitted mode / explicit extract | Yes | Documented default fills the omission |
| Different JSON key order or whitespace | Yes | Neither changes validated fields |
| Revision 1 / revision 2 | No | Different source content |
| notify false / notify true | No | Different external notification intent |
| Revision 1 / revision 1.0 | Not an accepted pair | The contract requires a JSON integer |
| Omitted notify / notify null | Not an accepted pair | Null is not this boolean default |

This policy is intentionally narrow. Money should not be normalized by incidental binary floating-point rounding. A list whose order matters must not be sorted merely to make hashing convenient. A case-sensitive identifier must not be lowercased unless the identifier contract says those spellings are equivalent. A fingerprint makes a chosen interpretation repeatable; it cannot repair the wrong interpretation.

## 4.7.4.2 Parse one unambiguous request

Python's default JSON decoder accepts repeated object names by retaining the last value, and accepts certain nonstandard numeric constants. Those defaults are too permissive for this small request contract. A gateway, validator, logger, and handler disagreeing over the first or last duplicate field could fingerprint one meaning and execute another.

The example uses an `object_pairs_hook`, a callable given each JSON object's ordered name/value pairs before they become a dictionary. Build the dictionary while rejecting a repeated name:

```python
result = {}
for key, value in pairs:
    if key in result:
        raise ValueError('duplicate JSON field')
    result[key] = value
```

This partial fragment is `unique_object`. For `revision:1` followed by `revision:2`, the second key is already present, so parsing stops before either revision can become the accepted operation. `parse_constant` rejects NaN and Infinity-like extensions. A body limit bounds the supplied byte input; the HTTP server still needs ingress limits and timeouts before it buffers that body.

After parsing, reject unknown fields and validate exact types. Checking `type(revision) is int` rejects both true and 1.0. Filling a missing field with a default differs from replacing null: `data.get('notify', False)` yields False for an absent key but None for explicit null, and the boolean check rejects the latter. These are observable API decisions, not merely serialization settings.

## 4.7.4.3 Construct the accepted meaning from trusted pieces

Now create a new dictionary rather than hashing the original caller object. It includes tenant from authenticated context, operation from the route, fingerprint format version, processing policy, document revision, mode, and notify. Unknown caller fields have already been rejected, so an ignored cost or tenant field cannot appear to control behavior.

```text
raw bytes -> strict parse -> validated fields + defaults
                                       |
trusted tenant + route + policy -------+
                                       v
                         canonical accepted representation
                                       |
                                       v
                                fingerprint digest
```

The full function returns canonical bytes as well as a digest. The dictionary's fixed ASCII field names, string values, bounded integers, and booleans are serialized with sorted keys and compact separators. For our input, mode becomes extract, notify becomes false, and revision remains integer 1 regardless of key order or a Unicode escape spelling of an ASCII character.

This is deterministic serialization for our deliberately restricted model. It is **not an implementation of RFC 8785's JSON Canonicalization Scheme**, which specifies additional interoperability details including number serialization and property ordering. If different languages must independently produce identical bytes for a broader model, choose and test a real shared canonicalization contract rather than assuming Python's sort_keys option is enough.

## 4.7.4.4 Hash only after the meaning is complete

The final two lines are:

```python
digest = hashlib.sha256(b'acme-request-v1\0' + canonical).hexdigest()
return canonical, digest
```

This partial fragment feeds a fixed context prefix followed by canonical bytes into SHA-256, a hash producing a 256-bit digest. `hexdigest` gives its hexadecimal text form. The prefix separates this use from unrelated hashes; the embedded zero byte is a separator. It is public context, not a signing secret.

The digest is convenient for indexing or diagnostics, but it is not encryption, authentication, or a mathematical guarantee that distinct inputs cannot collide. Because the example retains canonical bytes too, a ledger can compare those bytes directly when deciding equality, using a digest only as an optimization. Protect retained inputs as business data; hashing predictable document IDs alone does not make them confidential.

Integrating this with 4.7.3 means replacing its simple document-only `meaning` with this accepted representation, then retaining and comparing it **inside the same atomic acceptance protocol**. Keep the request key out of the operation fingerprint: different keys may intentionally buy identical work. Keep trace IDs and delivery timestamps out too, because they can change between attempts without changing the purchase. This does not relax webhook raw-byte verification from [4.6.1](QA-4.6.1-webhooks-retries-signatures-and-duplicate-handling.md#topic-4-6-1); authentication and business equivalence serve different purposes.

A rollout can change normalization itself. If a default or policy changes, an old retry must not silently inherit a new meaning. Retain the accepted normalization/policy version and either interpret the retry under its supported original contract or return a declared incompatibility/conflict. Never migrate stored fingerprints by guessing what an old raw request meant under today's defaults.

## 4.7.4.5 Run equivalent and conflicting inputs

Save `fingerprints.py` and run `python fingerprints.py`. Executed with CPython 3.13.11, using only the standard library. There is no database, provider call, or model inference. The function assumes bytes from an adapter and trusted tenant/policy context; authentication and resource-revision authorization occur outside it.

```python file=fingerprints.py
import hashlib
import json
import re


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON field')
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError('nonstandard JSON number')


def fingerprint(raw, tenant, policy='processor-v1'):
    # tenant and policy are trusted server context, never copied from the body.
    if len(raw) > 8192:
        raise ValueError('body too large')
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object,
                          parse_constant=reject_constant)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise ValueError('invalid JSON') from exc
    if type(data) is not dict or not {'document', 'revision'} <= data.keys():
        raise ValueError('document and revision required')
    if data.keys() - {'document', 'revision', 'mode', 'notify'}:
        raise ValueError('unknown field')
    document, revision = data['document'], data['revision']
    mode, notify = data.get('mode', 'extract'), data.get('notify', False)
    if type(document) is not str or re.fullmatch(r'[A-Za-z0-9_-]{1,64}', document) is None:
        raise ValueError('invalid document identifier')
    if type(revision) is not int or not 1 <= revision <= 1_000_000:
        raise ValueError('invalid revision')
    if type(mode) is not str or mode not in {'extract', 'summarize'} or type(notify) is not bool:
        raise ValueError('invalid mode or notify')
    normalized = {'fingerprint_version': 1, 'tenant': tenant, 'operation': 'create_job',
                  'policy': policy, 'document': document, 'revision': revision,
                  'mode': mode, 'notify': notify}
    canonical = json.dumps(normalized, sort_keys=True, separators=(',', ':'),
                           ensure_ascii=True, allow_nan=False).encode('ascii')
    digest = hashlib.sha256(b'acme-request-v1\0' + canonical).hexdigest()
    return canonical, digest


def main():
    original = b'{"document":"guide","revision":1}'
    expanded = b'{ "notify":false, "revision":1, "mode":"extract", "document":"gu\\u0069de" }'
    first = fingerprint(original, 'acme')
    assert first == fingerprint(expanded, 'acme')
    for raw in (b'{"document":"guide","revision":2}',
                b'{"document":"guide","revision":1,"notify":true}',
                b'{"document":"guide","revision":1,"mode":"summarize"}'):
        assert fingerprint(raw, 'acme')[1] != first[1]
    assert fingerprint(original, 'beta')[1] != first[1]
    assert fingerprint(original, 'acme', policy='processor-v2')[1] != first[1]
    bad = [b'[]', b'{}', b'\xff', b'x' * 8193,
           b'{"document":"guide","revision":1,"revision":2}',
           b'{"document":"guide","revision":true}',
           b'{"document":"guide","revision":1.0}',
           b'{"document":"guide","revision":1,"notify":null}',
           b'{"document":"guide","revision":1,"tenant":"beta"}',
           b'{"document":"guide","revision":NaN}']
    for raw in bad:
        try:
            fingerprint(raw, 'acme')
        except ValueError:
            pass
        else:
            raise AssertionError('invalid input accepted')
    normalized = json.loads(first[0])
    assert normalized['mode'] == 'extract' and normalized['notify'] is False
    print('PASS: semantic defaults, byte variants, revision/context changes, strict input')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: semantic defaults, byte variants, revision/context changes, strict input`. The checks establish equal representations for defaulted/explicit fields, whitespace, key order, and alternate escaping. Revision, notification, mode, tenant, and processing-policy changes produce different digests in these examples. Invalid types, duplicates, unknown fields, invalid UTF-8, oversized input, and nonstandard numbers are rejected.

These examples do not prove collision resistance empirically, cross-language canonicalization, stable provider model behavior, authorization, or atomic deduplication. The normalized policy ID names a promised interpretation; the deployment must actually preserve that interpretation and its document revision. A digest cannot freeze an upstream model or mutable storage by itself.

## 4.7.4.6 Try finding the omitted decision

**Exercise:** The fingerprint excludes notify because “it does not change the model's answer.” The first request says false and its retry says true. Is replaying the first result correct?

**Solution:** Not under this contract. Notify changes the promised side effect even if the generated document is identical. Include it in the accepted meaning or define a separate notification operation with its own identity. Equality must cover consequential behavior, not only the largest computation.

**Implementation variation:** Change the default mode from extract to summarize while an old key is still replayable.

**Worked solution:** Test an old omitted-mode request before and after the rollout. Its retained meaning says extract. Interpreting the retry using summarize should not execute a second job or pretend it matches. Route the old contract through its retained normalization version and preserve extract, or reject the retry with a documented incompatibility/conflict. For a new contract and genuinely new purchase, use the chosen new default and a new request identity. Add a test for explicit extract as well: it can remain compatible when an omitted value cannot be reinterpreted safely.

Request equality is a domain decision before it is a cryptographic operation. A useful fingerprint remembers every consequential choice and ignores only differences the API has deliberately declared irrelevant.

## Sources

- [Python 3.13: json](https://docs.python.org/3.13/library/json.html) — duplicate-name behavior, parser hooks, numeric extensions, serialization options, and untrusted-input limits.
- [Python 3.13: hashlib](https://docs.python.org/3.13/library/hashlib.html) — SHA-256 construction and digest APIs used in the executed example.
- [RFC 8785: JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785.html), June 2020 — distinguishes interoperable JCS rules from this restricted Python serialization policy.
- [AWS Builders' Library: Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — client intent and changed parameters under retained request identities; the local normalization rules are this lesson's design.

Verified on: 2026-12-13

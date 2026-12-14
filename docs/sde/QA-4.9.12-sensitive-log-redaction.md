<a id="topic-4-9-12"></a>
# 4.9.12 Sensitive-log redaction

A production error is easy to diagnose because Acme logged the complete request, session cookie, prompt, and provider exception. That convenience also copied reusable credentials and a customer's private document into another system with its own readers, exports, and retention. Fixing the endpoint does not remove those copies.

This hypothetical diagnostic incident develops [4.9.12](README.md#topic-4-9-12). Redaction removes or transforms sensitive information before it reaches a log sink. The strongest starting point is often not collecting that data at all. Use [4.7.7](QA-4.7.7-consistent-error-contracts.md#topic-4-7-7) for safe public errors and correlation identifiers.

## 4.9.12.1 Choose the diagnostic question before choosing fields

For a rejected Guide job, an operator needs the event kind, an internal correlation reference, outcome/status, stable reason code, and an appropriate latency measurement. The operator does not routinely need the bearer credential, complete URL query, raw request body, prompt, model output, or connection string.

A log is a separate data product. Its access controls, storage region, exports, backups, alert integrations, and retention may differ from the protected application database. Identifiers and pseudonyms can still be sensitive or linkable. If more detailed audit evidence is required, design a separately controlled store and access path rather than dumping every request into general diagnostic logs.

## 4.9.12.2 Build a safe record instead of filtering an arbitrary object

A blacklist for password misses Authorization, cookies, refresh tokens, provider-specific fields, nested content, query strings, and exception messages. Case changes, encodings, and newly added fields make the list harder to keep complete. The fixture constructs a new fixed record from five explicitly permitted primitive fields instead.

```python
return {'event':event,'request_id':request,'status':status,'code':code,'duration_ms':duration}
```

This partial construction never walks or formats the unknown body, header, URL, or exception objects. Unknown fields are omitted wholesale. request_id must match the server's bounded generated-ID profile, status and duration must be exact integers rather than booleans, and code must come from a fixed catalog. Thus a private message cannot become a reason code just because a caller places it in code.

For our example, the input includes a synthetic Authorization token, Cookie, nested prompt/password, URL token, and private exception. The emitted record contains none of them. This is a narrow event-schema serializer, not a universal recursive redactor. If another event needs more fields, review each field's meaning and permitted values deliberately.

## 4.9.12.3 Preserve structure against log injection

An attacker-controlled newline can make a text log look like several independent events or forge an apparent success. Structured JSON keeps its own record syntax, while bounded typed fields constrain what can be placed inside it. The fixture rejects a forged request ID or reason rather than preserving arbitrary free text in those fields.

JSON serialization escapes control characters, but escaping alone does not make sensitive text appropriate to collect. A safely encoded password is still a leaked password. Likewise, hashing a low-entropy email or document title does not make it anonymous: a guessable input can be tested against the hash. Keyed pseudonymization, when justified, needs a separate protected key, purpose-specific scope, and retention policy; it is not encryption or a blanket privacy guarantee.

Do not call str or repr on arbitrary request objects and then expect a logger filter to discover every secret. Exception tracebacks, request middleware, SDK debug output, tracing span attributes, crash reporters, and proxy access logs may bypass the application's chosen serializer. Their collection settings are part of the same boundary.

## 4.9.12.4 Test the actual emitted sink and the paths around it

The script attaches a private StringIO-backed logging handler and disables propagation for its test logger. It calls logger.info with the serialized safe record, then examines the actual captured line. The test asserts the exact output-key set and absence of every synthetic secret, including nested input. Checking only the helper's dictionary would miss a formatter that appends raw context.

A production test should capture the configured handler chain, error middleware, trace exporter, and relevant access logs. Test successful requests, validation errors, provider failures, retry/replay paths, and debug modes. Define what happens when logging storage fails: diagnostic failure must not silently change a business commit into a duplicate purchase, while mandatory audit requirements may need retained obligations and an explicit availability policy. Never report a log-schema error by dumping the original rejected fields.

**Exercise:** A nested prompt contains a token but its top-level field is named message. Does replacing only password keys protect it? **Solution:** No. Prefer an event schema that never accepts that raw message field. **Variation:** Support requests require detailed traces. **Worked solution:** Gate collection and access, minimize retained data, use controlled correlation, prevent credential capture before export, and set expiry/deletion policies. Verify the real trace sink with synthetic secrets rather than assuming ordinary logger filters cover it.

## 4.9.12.5 Capture and inspect the emitted event

Save `safe_logs.py` and run `python safe_logs.py`. This example was executed with CPython 3.13.11. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=safe_logs.py
import io
import json
import logging
import re


CODES={'forbidden','not_found','invalid_request','provider_error'}


def safe_record(event, fields):
    if event!='job_rejected' or type(fields) is not dict:
        raise ValueError('unsupported log schema')
    request=fields.get('request_id'); status=fields.get('status')
    code=fields.get('code'); duration=fields.get('duration_ms')
    if (type(request) is not str or re.fullmatch('[0-9a-f]{32}',request) is None
            or type(status) is not int or status not in {400,403,404,409,500,502,503}
            or type(code) is not str or code not in CODES
            or type(duration) is not int or not 0<=duration<=60000):
        raise ValueError('invalid log fields')
    return {'event':event,'request_id':request,'status':status,'code':code,'duration_ms':duration}


def main():
    stream=io.StringIO(); logger=logging.getLogger('lesson.safe_log')
    logger.handlers.clear(); logger.propagate=False; logger.setLevel(logging.INFO)
    handler=logging.StreamHandler(stream); handler.setFormatter(logging.Formatter('%(message)s'))
    logger.addHandler(handler)
    fields={'request_id':'a'*32,'status':403,'code':'forbidden','duration_ms':12,
            'Authorization':'Bearer fixture-private-token','Cookie':'session=fixture-cookie',
            'body':{'prompt':'private document','password':'fixture-password'},
            'url':'/callback?token=fixture-query','exception':'fixture-private-dsn'}
    try:
        logger.info(json.dumps(safe_record('job_rejected',fields),separators=(',',':')))
        lines=stream.getvalue().splitlines()
        assert len(lines)==1
        decoded=json.loads(lines[0])
        assert set(decoded)=={'event','request_id','status','code','duration_ms'}
        for secret in ('fixture-private-token','fixture-cookie','private document','fixture-password','fixture-query','fixture-private-dsn'):
            assert secret not in stream.getvalue()
        for key,value in [('request_id','x\nforged success'),('code','forbidden\nforged'),('status',True)]:
            changed=dict(fields);changed[key]=value
            try:
                safe_record('job_rejected',changed)
            except ValueError:
                pass
            else:
                raise AssertionError('unsafe metadata accepted')
    finally:
        logger.removeHandler(handler); handler.close()
    print('PASS: output allowlist, nested/raw-secret omission, schema checks, one captured log record')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: output allowlist, nested/raw-secret omission, schema checks, one captured log record`. Only the standard library is needed. The test checks one real local Python logging path, not reverse proxies, production middleware, SDK debug modes, trace exporters, access control, or deletion from backups.

Useful diagnostics answer a defined operational question without copying the credential or private content that caused it. Redaction is strongest when the unsafe field never becomes part of the emitted event.

## Sources

- [OWASP: Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) — excluded sensitive data, structured event content, log injection, access, and retention.
- [Python 3.13: logging](https://docs.python.org/3.13/library/logging.html) — handler, formatter, and propagation behavior exercised by the capture.
- [Python 3.13: json](https://docs.python.org/3.13/library/json.html) — structured serialization; encoding is explicitly distinguished from redaction.

Verified on: 2026-12-13

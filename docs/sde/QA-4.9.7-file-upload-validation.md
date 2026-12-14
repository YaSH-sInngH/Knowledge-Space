<a id="topic-4-9-7"></a>
# 4.9.7 File-upload validation

Acme accepts Guide as an uploaded document. The browser says it is plain text, its filename contains a directory path, and its body is much larger than the request's advertised size. If each hint is trusted independently, the importer can write outside its intended directory, exhaust storage, or feed the wrong parser.

This hypothetical upload develops [4.9.7](README.md#topic-4-9-7). The requirement here is deliberately narrow: bounded nonempty UTF-8 text for a private document store. Broader PDF, image, archive, and office-document support needs different parser and containment work; adding an extension to this example is not sufficient.

## 4.9.7.1 Decide what content the product actually accepts

A filename extension and client Content-Type are assertions supplied by the uploader. They are useful policy inputs but do not prove file contents. Our service permits a txt filename, then applies one fixed UTF-8 plain-text interpretation regardless of claimed MIME type. It refuses invalid encoding, empty text, and disallowed control characters. It does not claim to identify every format hidden in valid text or establish that uploaded text is benign.

For formats with structure, use maintained parsers and resource limits appropriate to that format. A magic-byte check is one signal, not a complete parser or malware verdict. Polyglot files can satisfy more than one interpreter. Avoid a second component treating accepted bytes as executable HTML, a shell script, or a different document format. Model input can also contain hostile instructions even when file validation succeeds.

## 4.9.7.2 Bound bytes while receiving them

An advertised Content-Length can be absent or misleading. Count actual bytes as chunks arrive and reject before writing a chunk that would exceed the chosen limit:

```python
count += len(chunk)
if count > LIMIT:
    raise ValueError('too large')
output.write(chunk)
```

This partial fragment begins with count zero and an illustrative 8192-byte limit. A first 5000-byte chunk is retained; a second 4000-byte chunk makes the total 9000 and is refused. The outer cleanup removes a partial staged file only if this invocation actually created it. If exclusive opening fails because the generated name collides with an existing object, cleanup leaves that object untouched. If cleanup itself fails, the original error is preserved with a fixed diagnostic note rather than replaced by a filesystem exception. The runnable test checks both the exact limit and one byte over it.

The adapter must also bound each supplied chunk, request duration, concurrent uploads, and total tenant quota. Our function cannot prevent a framework from buffering the full body before calling it. Decompression and archive extraction need separate expanded-byte, file-count, depth, and path limits; a small compressed body can expand enormously. This text-only policy performs no archive extraction.

## 4.9.7.3 Choose storage identity and publication deliberately

Reject path separators/control characters in the submitted name, but do not use even an accepted name as the storage path. Generate a fresh opaque server filename and create it exclusively, using xb so an existing path is not overwritten. Store only in a controlled private staging directory whose ownership and permissions the deployment establishes. The synthetic test uses a private temporary directory, not a public web root.

A trusted directory is essential: generated names alone do not make an attacker-writable parent safe. The example assumes no untrusted process can replace or redirect its staging directory. After all checks, return the accepted path. Until then, no serving route or worker should treat that file as admitted work. The function's try/cleanup boundary removes failed partial content; a production retention process must also find abandoned staging files after process loss.

An application storing database metadata and object-store bytes has another handoff boundary. Retain explicit staged/accepted states and reconcile failures rather than claiming a database rollback deletes a remote object. Authorize document creation before upload, enforce quotas during it, and authorize every later download by tenant/object identity.

## 4.9.7.4 Keep download interpretation separate from admission

Serve accepted text with a fixed intended Content-Type, an appropriate Content-Disposition policy such as attachment, and X-Content-Type-Options: nosniff. Do not reflect arbitrary MIME types or unsafe filenames into response headers. Private object URLs and signed links are credentials/capabilities with their own scope and expiry; do not assume an opaque storage name authorizes downloading it.

For richer formats, isolate parsing and scanning under low privileges with no unnecessary network access. Antivirus and content disarm/reconstruction can reduce specific risks but do not certify safety against every parser or model behavior. Record a policy/parser version so later reprocessing has a known interpretation.

**Exercise:** A file says image/png but contains ordinary Guide text. Which parser should this endpoint choose? **Solution:** Its fixed text policy; client metadata cannot select an image decoder. The fixture deliberately demonstrates this. **Variation:** Enable zip uploads. **Worked solution:** Design a separate archive policy, sandbox extraction, reject path traversal and links as required, bound expanded content and resource use, then validate each intended member. Do not reuse this function's accepted status as proof that extracted children are safe.

## 4.9.7.5 Exercise bounded staging and cleanup

Save `uploads.py` and run `python uploads.py`. This example was executed with CPython 3.13.11. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=uploads.py
from pathlib import Path
import secrets
import tempfile
from unittest.mock import patch


LIMIT = 8192


def receive(name, claimed_type, chunks, private_directory):
    if (type(name) is not str or not 1 <= len(name) <= 100
            or '/' in name or '\\' in name or any(ord(c)<32 or ord(c)==127 for c in name)
            or not name.lower().endswith('.txt')):
        raise ValueError('unsupported name')
    # claimed_type is untrusted metadata; it cannot select a different parser.
    target = Path(private_directory) / (secrets.token_hex(16) + '.txt')
    created = False
    try:
        with target.open('xb') as output:
            created = True
            count = 0
            for chunk in chunks:
                if type(chunk) is not bytes:
                    raise ValueError('expected byte chunks')
                count += len(chunk)
                if count > LIMIT:
                    raise ValueError('too large')
                output.write(chunk)
        content = target.read_bytes().decode('utf-8')
        if not content or any(ord(c)<32 and c not in '\t\r\n' for c in content):
            raise ValueError('invalid plain text')
        return target
    except BaseException as original:
        if created:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                original.add_note('Staging cleanup failed; reconcile private storage.')
        raise


def main():
    with tempfile.TemporaryDirectory() as directory:
        accepted = receive('Guide.txt','image/png',[b'Guide\n',b'chapter'],directory)
        assert accepted.name != 'Guide.txt' and accepted.read_text() == 'Guide\nchapter'
        with patch('secrets.token_hex',return_value=accepted.stem):
            try:
                receive('Guide.txt','text/plain',[b'replacement'],directory)
            except FileExistsError:
                pass
            else:
                raise AssertionError('existing object overwritten')
        assert accepted.read_text() == 'Guide\nchapter'
        accepted.unlink()
        exact = receive('Guide.txt','text/plain',[b'x'*LIMIT],directory); exact.unlink()
        for name,chunks in [('Guide.txt',[b'x'*(LIMIT+1)]),('Guide.txt',[b'\xff']),
                            ('Guide.txt',[b'bad\x00text']),('../../Guide.txt',[b'ok']),
                            ('Guide.pdf',[b'ok'])]:
            try:
                receive(name,'text/plain',chunks,directory)
            except (ValueError,UnicodeDecodeError):
                pass
            else:
                raise AssertionError('invalid upload accepted')
            assert list(Path(directory).iterdir()) == []
    print('PASS: streaming byte limit, UTF-8/control validation, generated storage name, cleanup')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: streaming byte limit, UTF-8/control validation, generated storage name, cleanup`. Only the standard library is needed. It verifies local text admission, partial-file cleanup, and preservation of an existing object on an injected name collision, not real multipart streaming, directory hardening, malware detection, parser sandboxing, remote storage, quotas, or browser download enforcement.

An upload is admitted under one explicit interpretation and resource budget. Preserve that interpretation through storage, parsing, serving, and later model use instead of treating a plausible filename as a security verdict.

## Sources

- [OWASP: File Upload](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) — extension/content checks, private storage, resource limits, scanning, and authorization.
- [Python 3.13: pathlib](https://docs.python.org/3.13/library/pathlib.html) — exclusive opening, bounded-file inspection, and cleanup operations.
- [MDN: X-Content-Type-Options](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-Content-Type-Options) — nosniff response semantics; not browser-tested here.

Verified on: 2026-12-13

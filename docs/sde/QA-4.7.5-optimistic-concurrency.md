<a id="topic-4-7-5"></a>
# 4.7.5 Optimistic concurrency

Alice and Bob open Acme's Guide document. Alice changes its title to Release Guide and saves. Bob, still looking at the old form, changes it to Deployment Guide. A server that accepts both replacements can erase Alice's change without either user seeing an error. The request is valid, authorized, and new; duplicate-request detection does not address the stale premise.

This hypothetical editor develops [4.7.5](README.md#topic-4-7-5) at the API boundary. [3.4.5 optimistic locking](QA-3.4.5-optimistic-locking.md#topic-3-4-5) already derives the database comparison and version increment. Here we connect that generation token to HTTP representation validators, explain a caller's recovery choices, and execute a small conditional-edit model. Use [4.7.2](QA-4.7.2-state-transitions.md#topic-4-7-2) for conditional lifecycle changes.

## 4.7.5.1 Carry the saved premise back to the server

Optimistic concurrency allows readers to work without holding a database lock throughout their editing time, then checks at write time that the state on which their decision depended is still current. The word optimistic describes that delayed conflict check, not an assumption that writes cannot collide.

The server returns a strong entity tag, or ETag: an opaque identifier for a particular selected representation. Our small JSON representation contains document ID, title, and integer version. Version zero produces a quoted tag such as `"doc-7-v0"`. The client retains the tag from its read and sends it in If-Match when saving. It should treat the tag as opaque rather than invent the next version.

```text
Alice GET -> Guide, ETag "doc-7-v0"
Bob   GET -> Guide, ETag "doc-7-v0"
Alice edit with v0 -> accepted, now v1
Bob   edit with v0 -> precondition fails; Alice stays
```

A strong validator must distinguish different representation data under its contract. Here every successful title write increments version and the renderer is deterministic. If another writer changes title without incrementing version, or the server changes representation formatting without revising its tag scheme, that guarantee breaks. An API offering multiple negotiated encodings or formats must account for representation variants; this fixture has one JSON form and no content negotiation.

## 4.7.5.2 Compare strongly, including when the header has more than one tag

If-Match supports a list of entity tags or the special value `*`. A list means at least one tag must strongly match the current representation. A weak tag starts with `W/` and does not satisfy this strong comparison, even if the remaining text matches. The wildcard requires an existing selected representation; it does not assert that Alice's remembered version is still current.

Begin with the tempting parser `header.split(',')`. For `"other,tag", W/"doc-7-v0", "doc-7-v0"`, it would split the first opaque tag in two. A comma inside quotes is tag content; a comma after the closing quote separates list members. We need to read one complete tag before deciding where the next member starts.

The following construction fragment describes exactly one tag:

```python
TAG = re.compile(r'(?:W/)?"[\x21\x23-\x7e\x80-\xff]*"')
```

`re.compile` prepares a regular expression for reuse. The `r` prefix keeps the backslashes in the Python string for the regular-expression parser. `(?:W/)?` means an optional W/ prefix without creating a captured group. The two literal double quotes enclose the opaque content. Inside the square brackets, hexadecimal character codes describe the allowed content: `\x21` is an exclamation mark, `\x23-\x7e` covers the printable range after the double quote through tilde, and `\x80-\xff` covers the additional byte-valued characters allowed by this HTTP grammar. The star allows zero or more such characters, so an empty quoted tag is valid. Spaces and double quotes are excluded from the content class; a comma is included. Backslash is ordinary opaque content here, not a JSON-style quote escape. The RFC grammar determines these choices, rather than a restriction to the server's current doc/version spelling.

Now give the scanner a `position`, the index of the next unread character, and a `tags` set remembering whole tag spellings. At each iteration, skip horizontal whitespace and empty list members, then try the expression **at that position**:

```python
match = TAG.match(header, position)
if match is None:
    raise ValueError('malformed entity tag')
tags.add(match.group())
position = match.end()
```

This partial fragment comes from `parse_match`. `match` returns None when no complete tag begins there; it does not search ahead past invalid text. `group()` retrieves the whole matched spelling, including W/ when present. `end()` gives the index immediately after its closing quote. Advancing to that index is what makes the next iteration progress instead of reading the same tag forever.

After a tag, skip spaces or tabs. If any characters remain, require and consume a comma before scanning again. This is why `"a""b"` is rejected: a tag exists at the start, but the next non-whitespace character is a quote rather than the required separator. At the next iteration, commas representing empty list members can be skipped. The parser rejects a wholly empty list because it never records a tag. It handles the lone wildcard before this loop, and a mixed `*,"a"` fails tag parsing.

Trace the earlier header using zero-based positions; end indices are exclusive:

| Next tag starts | Matched spelling | `match.end()` | Next unread action |
|---|---|---|---|
| 0 | `"other,tag"` | 11 | Consume separator at 11 and space at 12 |
| 13 | `W/"doc-7-v0"` | 25 | Consume separator at 25 and space at 26 |
| 27 | `"doc-7-v0"` | 37 | End of header |

The comma at position 6 stayed inside the first match. The resulting set contains all three spellings. At comparison time the strong current tag `"doc-7-v0"` matches the last member; the weak middle member alone would not match. Parsing membership and deciding strong equality are separate steps. Header extraction and combining repeated HTTP field lines belong to the preceding HTTP adapter.

For a current tag `"doc-7-v0"`, these examples mean:

| If-Match value | Outcome for an existing version-zero document |
|---|---|
| `"doc-7-v0"` | Match |
| `"other", "doc-7-v0"` | Match through the second tag |
| `W/"doc-7-v0"` | No strong match |
| `*` | Existence matches, regardless of remembered generation |
| Missing | This endpoint requires a precondition: 428 |

HTTP 428 Precondition Required tells a caller that this endpoint requires a conditional request. HTTP 412 Precondition Failed means the supplied condition was not met. These differ from a domain conflict such as insufficient processing credits. The script returns HTTP-style tuples, not actual network responses; an HTTP adapter must set the real status and headers. In particular, 428 responses must not be stored by caches. An endpoint may impose an additional policy requiring a specific generation rather than accepting wildcard existence; the fixture explicitly supports wildcard semantics and does not claim wildcard prevents stale overwrites.

## 4.7.5.3 Put the comparison and change inside the protected decision

Inside a SQLite write transaction, select the tenant-scoped row. A missing authorized target returns 404 rather than creating a document accidentally. The trusted tenant and permission checks precede this core. A tag is not a bearer authorization credential, and matching the other tenant's document number must not select its row.

The partial branch below compares the parsed list against the current tag:

```python
current, _ = representation(doc, *row)
if wanted is not None and current not in wanted:
    return 412, None, 'precondition_failed'
```

`row` contains `(title, version)`. The renderer returns tag and body; `_` indicates that this branch does not need the body. A parsed wildcard is represented internally as None, while a missing header is handled separately before this comparison. A weak tag remains prefixed with `W/`, so it is never equal to the renderer's strong tag.

Now retain the version premise in the modifying statement too:

```python
changed = db.execute('UPDATE documents SET title=?,version=version+1 '
                     'WHERE tenant=? AND id=? AND version=?',
                     (title, tenant, doc, row[1])).rowcount
```

`row[1]` is the version read inside this transaction. After Alice changes version zero, the stored version becomes one. Bob's old If-Match fails before this update. The update predicate also records which generation this operation may change; a separate unprotected read followed by a blind replacement would not provide the same guarantee.

The local BEGIN IMMEDIATE transaction serializes writers. A production PostgreSQL implementation should use a conditional update or suitable locked read/write protocol with its isolation behavior understood, including possible serialization failures. Do not copy a SELECT out of this transaction and assume an in-memory comparison still protects the later write.

## 4.7.5.4 Reject stale intent without silently redefining it

Bob should see the new title and choose whether to merge, replace, or abandon his edit. Automatically fetching version one and resending his full replacement converts “save if my view is current” into “overwrite Alice's change.” That is a new decision requiring the relevant user or merge policy.

If Alice's success response is lost, resending her old If-Match can produce 412 because the version already advanced. This strict fixture does not infer that equal-looking content proves the same operation succeeded. A retained operation identity can distinguish that retry from a new edit; an actual HTTP design must specify how verified replay interacts with current authorization and preconditions. If a successful operation's stored result is replayed, it is a historical receipt, not necessarily today's representation.

Version counters also protect against returning to the same title: Guide at version zero becomes Alice at one and Guide at two. Bob's zero remains stale despite equal title text. Preserve generations across all covered writers and avoid reusing an old resource incarnation's token after deletion/recreation. One row's token also does not protect an invariant spanning several independent rows.

## 4.7.5.5 Execute stale edits and HTTP matching rules

Save `conditional_edits.py` and run `python conditional_edits.py`. This self-contained standard-library model was executed with CPython 3.13.11 and SQLite 3.45.1. It implements the If-Match portion used by its edit operation, not a complete HTTP server, general conditional-request engine, or authentication layer. Title validation is deliberately small; production adapters need their own full input and HTTP limits.

```python file=conditional_edits.py
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import tempfile


TAG = re.compile(r'(?:W/)?"[\x21\x23-\x7e\x80-\xff]*"')


def parse_match(header):
    if len(header) > 4096:
        raise ValueError('header too large')
    if header.strip(' \t') == '*':
        return None  # wildcard: existence, not a remembered version
    tags, position = set(), 0
    while position < len(header):
        while position < len(header) and header[position] in ' \t,':
            position += 1
        if position == len(header):
            break
        match = TAG.match(header, position)
        if match is None:
            raise ValueError('malformed entity tag')
        tags.add(match.group())
        position = match.end()
        while position < len(header) and header[position] in ' \t':
            position += 1
        if position < len(header):
            if header[position] != ',':
                raise ValueError('missing list separator')
            position += 1
    if not tags:
        raise ValueError('empty entity-tag list')
    return tags


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
            CREATE TABLE documents(tenant TEXT NOT NULL,id INTEGER NOT NULL,
              title TEXT NOT NULL,version INTEGER NOT NULL CHECK(version>=0),
              PRIMARY KEY(tenant,id));
            INSERT INTO documents VALUES ('acme',7,'Guide',0),('beta',7,'Private',0);
        ''')


def representation(doc, title, version):
    tag = f'"doc-{doc}-v{version}"'
    body = json.dumps({'id': doc, 'title': title, 'version': version},
                      sort_keys=True, separators=(',', ':'))
    return tag, body


def read(path, tenant, doc):
    with closing(sqlite3.connect(path)) as db:
        row = db.execute('SELECT title,version FROM documents WHERE tenant=? AND id=?',
                         (tenant, doc)).fetchone()
    return None if row is None else representation(doc, *row)


def edit(path, tenant, doc, if_match, title, fail=False):
    # Authentication, authorization, and HTTP field extraction precede this core.
    if type(title) is not str or not 1 <= len(title) <= 80:
        return 400, None, 'invalid_title'
    try:
        wanted = parse_match(if_match) if if_match is not None else None
    except ValueError:
        return 400, None, 'invalid_if_match'
    with closing(sqlite3.connect(path, timeout=5)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT title,version FROM documents WHERE tenant=? AND id=?',
                             (tenant, doc)).fetchone()
            if row is None:
                return 404, None, 'not_found'
            if if_match is None:
                return 428, None, 'precondition_required'
            current, _ = representation(doc, *row)
            if wanted is not None and current not in wanted:
                return 412, None, 'precondition_failed'
            changed = db.execute('UPDATE documents SET title=?,version=version+1 '
                                 'WHERE tenant=? AND id=? AND version=?',
                                 (title, tenant, doc, row[1])).rowcount
            if changed != 1:
                return 412, None, 'precondition_failed'
            if fail:
                raise RuntimeError('injected before commit')
            tag, body = representation(doc, title, row[1] + 1)
        return 200, tag, body


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'edits.db'
        setup(path)
        old, _ = read(path, 'acme', 7)
        assert edit(path, 'acme', 7, None, 'Alice')[0] == 428
        assert edit(path, 'acme', 7, 'bad', 'Alice')[0] == 400
        assert edit(path, 'acme', 7, 'W/' + old, 'Alice')[0] == 412
        mixed = '"other,tag", W/"doc-7-v0", "doc-7-v0"'
        assert parse_match(mixed) == {'"other,tag"', 'W/"doc-7-v0"', old}
        assert parse_match(', \t' + mixed + ',,') == parse_match(mixed)
        assert parse_match('""') == {'""'}
        assert edit(path, 'acme', 7, '"other,tag", W/' + old, 'Alice')[0] == 412
        first = edit(path, 'acme', 7, mixed, 'Alice')
        assert first[0] == 200
        assert edit(path, 'acme', 7, old, 'Bob')[0] == 412
        restored = edit(path, 'acme', 7, first[1], 'Guide')
        assert restored[0] == 200 and restored[1] != old
        assert edit(path, 'acme', 7, old, 'Bob')[0] == 412
        try:
            edit(path, 'acme', 7, restored[1], 'Lost', fail=True)
        except RuntimeError:
            pass
        assert read(path, 'acme', 7) == restored[1:]
        with ThreadPoolExecutor(max_workers=2) as pool:
            pair = list(pool.map(lambda title: edit(path, 'acme', 7, restored[1], title),
                                 ('Alice', 'Bob')))
        assert sorted(item[0] for item in pair) == [200, 412]
        assert edit(path, 'acme', 7, '*', 'Wildcard')[0] == 200
        assert edit(path, 'acme', 8, '*', 'Missing')[0] == 404
        assert json.loads(read(path, 'beta', 7)[1])['title'] == 'Private'
        for bad in ('"a""b"', '*,"a"', '', ', ,'):
            try:
                parse_match(bad)
            except ValueError:
                pass
            else:
                raise AssertionError('malformed list accepted')
    print('PASS: stale edits, strong/list/wildcard matching, generations, rollback, race')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: stale edits, strong/list/wildcard matching, generations, rollback, race`. The tests establish stale rejection, comma-inside-tag and empty-member parsing, an empty quoted tag, list matching, weak-tag refusal, wildcard existence behavior, missing/malformed preconditions, restoration without token reuse, tenant separation, and rollback. Two connections using the same saved version produce one 200 and one 412. HTTP 200 is the model's successful edit response; it contains the representation after that committed write.

The experiment does not establish browser CORS exposure of ETag, proxy/header behavior, HTTP caching, production database isolation, or contention performance. A real browser client also needs access to the validator header under the deployment's CORS policy, as covered in [4.1.3](QA-4.1.3-headers-and-cors.md#topic-4-1-3).

## 4.7.5.6 Try replacing a remembered version with existence

**Exercise:** Bob changes his failed If-Match value to `*` and resends. Does that repair the conflict?

**Solution:** It removes the remembered-generation condition. Because the document exists, this fixture accepts the edit and can overwrite Alice. That may be an authorized deliberate replacement, but it is not a merge or recovery of Bob's original premise. A product that promises stale-edit protection should require a concrete validator under its endpoint policy.

**Implementation variation:** A repair script changes title without advancing version. Design the smallest regression experiment.

**Worked solution:** Read version zero, run the bypassing title write, then attempt an edit using the retained zero tag. It still matches and can overwrite the repair. Change the script to update title and increment version atomically; repeat from a fresh fixture and expect the old tag to fail. Audit background and bulk writers, or centralize updates in a database mechanism that enforces the generation policy. A version column's existence cannot force unrelated SQL to participate.

An optimistic edit carries its assumptions to the place that can check them atomically. A rejected save preserves the chance to make a better decision; silently renewing its premise discards that protection.

## Sources

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html), June 2022 — entity tags, strong comparison, If-Match lists/wildcard, conditional evaluation, and 412 semantics.
- [RFC 6585: Additional HTTP Status Codes](https://www.rfc-editor.org/rfc/rfc6585.html), April 2012 — 428 Precondition Required and its cache prohibition.
- [SQLite: Transaction](https://www.sqlite.org/lang_transaction.html) and [Python 3.13: sqlite3](https://docs.python.org/3.13/library/sqlite3.html) — local write serialization, bound updates, and transactional execution.
- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html) — production isolation qualifications; no new PostgreSQL experiment was executed for this page.

Verified on: 2026-12-13

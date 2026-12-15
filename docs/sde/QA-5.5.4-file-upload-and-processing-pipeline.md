<a id="topic-5-5-4"></a>
# 5.5.4 Tier 1 (first): file upload + processing pipeline

Acme uploads a revised manual. A progress bar reaches 100%, but Guide still answers from old instructions. The browser has finished transferring bytes; the application has not necessarily accepted a revision, extracted text, or published usable search data. Our pipeline must make those milestones distinct and recover each without exposing partial or superseded output.

## 5.5.4.1 Give bytes, acceptance, and readiness different names

An upload attempt names one transfer into staging storage. An accepted revision names immutable bytes the application has committed to process. Readiness means the required derived artifacts are complete and the authoritative eligibility decision permits using them. A successful object-store upload alone establishes neither acceptance nor readiness.

Let an authenticated editor request an upload attempt bound to tenant, document, intended revision, limits, and expiry. A direct-upload credential grants only the specified storage capability. Presigned URLs may be reusable until their expiration under provider rules; they are not automatically single-use acceptance tokens. Immutable keys, write preconditions or pinned object versions, and trusted completion validation prevent later overwrites from changing an accepted revision's bytes.

```text
upload attempt -> quarantine bytes -> validate
                                      |
                    revision + job + outbox + receipt
                                      |
                         extract -> index -> publish
```

Use [5.3.13](QA-5.3.13-blob-storage.md#topic-5-3-13) for the staging publication/cleanup race. A cleaner must claim abandoned staging state atomically against publication; checking “unreferenced” and then deleting leaves a race with acceptance. An accepted revision's retained storage reference must remain recoverable across worker retries.

## 5.5.4.2 Let hostile files and large bursts shape the stages

Treat filenames, media types, and document contents as untrusted. Apply limits to transferred bytes and expanded content, isolate parsers, constrain execution time and memory, and avoid serving uploaded active content as trusted application code. A digest checks identity or transfer integrity against an expected value; it does not prove a file is safe.

Assume a hypothetical 400-document onboarding burst averaging 20 megabytes each: about eight gigabytes of input before replicas, extracted text, images, or embeddings. If extraction averages 30 seconds and ten workers can each run one job, ideal processing capacity is about one-third of a document per second; draining 400 jobs needs at least 20 minutes under those assumptions. Heavy-tailed files, retries, and provider quotas can make it longer.

This changes the product promise. Return an accepted job receipt and current status rather than keeping one HTTP request open for the entire import. Separate large OCR jobs from short text jobs so a few expensive documents do not monopolize all workers. Bound per-tenant queued bytes as well as job count; ten large files and ten tiny files are different resource demands.

Multipart object uploads improve retry granularity, but incomplete parts need lifecycle cleanup. Provider-specific part limits and completion behavior must be checked for the chosen storage class; no fixed universal part count is assumed here.

## 5.5.4.3 Publish a manifest, not half an index

Derived artifacts should carry tenant, document, revision, extraction/configuration version, and stable chunk identities. A **manifest** identifies the complete artifact set for one processing generation. Build privately, then publish the manifest or generation pointer only after required checks succeed. Search refresh and embedding completion can lag independently, so do not infer readiness from one stage reporting success.

A worker can finish revision 1 after revision 2 is accepted. Publishing revision 1 as current would regress the service even if its extraction is correct. The readiness update therefore depends on current source identity and deletion state at the publication authority.

The partial predicate in our fixture is:

```sql
AND EXISTS(SELECT 1 FROM documents
WHERE tenant='Acme' AND id=7 AND current=? AND deleted=0)
```

The revision is bound into the parameter. `EXISTS` asks whether the required authoritative row is present. This check and the ready transition occur in one SQL statement; a separate precheck could become stale before publication. If derived vectors live in another store, SQL cannot magically transact their publication too. Retain a staged generation and a query-time eligibility gate with an explicit cross-store recovery protocol.

## 5.5.4.4 Build and repeat a small processing stage

The local example treats UTF-8 lines as passages. It deliberately does not parse PDF, perform OCR, scan malware, or call an embedding model. `accept` records the expected digest. `extract` verifies the supplied bytes, inserts stable `(tenant, document, revision, position)` chunk identities, and marks the local stage indexed in one transaction.

Repeated extraction uses the same immutable input and position identities, so a repeat does not add duplicate chunks. This is safe only because the transformation and configuration are fixed in this fixture. A parser or chunker upgrade must use a new generation or clear/rebuild under a defined protocol; blindly ignoring conflicting old positions can preserve the wrong text.

Runnable file: [revision_pipeline.py](code/5.5.4/revision_pipeline.py). From `docs/sde`, run `python code/5.5.4/revision_pipeline.py`. The complete file is reproduced below.

```python file=revision_pipeline.py
"""Text-only local storage and publication fixture, not a PDF extractor."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory


def setup(path):
    with closing(sqlite3.connect(path)) as db:
        db.executescript('''
        CREATE TABLE documents(tenant TEXT NOT NULL,id INTEGER,current INTEGER,deleted INTEGER DEFAULT 0,
                               PRIMARY KEY(tenant,id));
        INSERT INTO documents VALUES ('Acme',7,1,0);
        CREATE TABLE jobs(tenant TEXT NOT NULL,document INTEGER NOT NULL,revision INTEGER NOT NULL,digest TEXT,state TEXT,
                          PRIMARY KEY(tenant,document,revision));
        CREATE TABLE chunks(tenant TEXT NOT NULL,document INTEGER NOT NULL,revision INTEGER NOT NULL,position INTEGER,text TEXT,
                            PRIMARY KEY(tenant,document,revision,position));
        ''')


def accept(path, revision, data):
    digest = hashlib.sha256(data).hexdigest()
    with closing(sqlite3.connect(path)) as db:
        with db:
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?)', ('Acme', 7, revision, digest, 'queued'))
            db.execute('UPDATE documents SET current=? WHERE tenant=? AND id=?', (revision, 'Acme', 7))
    return digest


def extract(path, revision, data):
    with closing(sqlite3.connect(path)) as db:
        with db:
            expected = db.execute('SELECT digest FROM jobs WHERE tenant=? AND document=? AND revision=?',
                                  ('Acme', 7, revision)).fetchone()[0]
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError('wrong immutable bytes')
            for position, text in enumerate(data.decode('utf-8').splitlines()):
                db.execute('INSERT INTO chunks VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING',
                           ('Acme', 7, revision, position, text))
            db.execute("UPDATE jobs SET state='indexed' WHERE tenant=? AND document=? AND revision=? AND state!='ready'",
                       ('Acme', 7, revision))


def publish(path, revision):
    with closing(sqlite3.connect(path)) as db:
        with db:
            changed = db.execute("UPDATE jobs SET state='ready' WHERE tenant='Acme' AND document=7 "
                "AND revision=? AND state='indexed' AND EXISTS(SELECT 1 FROM documents "
                "WHERE tenant='Acme' AND id=7 AND current=? AND deleted=0)", (revision, revision)).rowcount
    return changed == 1


def main():
    with TemporaryDirectory() as directory:
        path = Path(directory)/'pipeline.db'; setup(path)
        accept(path, 1, b'old instructions')
        extract(path, 1, b'old instructions')
        accept(path, 2, b'new instructions\nsecond passage')
        assert not publish(path, 1)
        extract(path, 2, b'new instructions\nsecond passage')
        extract(path, 2, b'new instructions\nsecond passage')
        assert publish(path, 2)
        extract(path, 2, b'new instructions\nsecond passage')
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('SELECT count(*) FROM chunks WHERE revision=2').fetchone() == (2,)
            assert db.execute('SELECT state FROM jobs WHERE revision=2').fetchone() == ('ready',)
            with db:
                db.execute("UPDATE documents SET deleted=1 WHERE tenant='Acme' AND id=7")
        accept(path, 3, b'late bytes')
        extract(path, 3, b'late bytes')
        assert not publish(path, 3)
    print('immutable extraction, repeat stage, supersession, and delete/publication guard passed')


if __name__ == '__main__':
    main()
```


The executed trace indexes revision 1, accepts revision 2, and refuses late publication of 1. Repeating revision-2 extraction leaves two chunks, then publication succeeds. Repeating the stage after publication also preserves ready state instead of regressing it to indexed. Marking the document deleted prevents a later indexed revision from becoming ready. Accepting that later attempt in the fixture does not restore eligibility; a real API would normally reject new work on a deleted document unless an explicit restore operation authorizes it.

Execution used CPython 3.13.11 and SQLite 3.45.1. The stored chunks and publication predicates are real local SQL; cloud storage, independent index refresh, parser isolation, and worker crash recovery are design obligations rather than tested deployments. The demonstration omits request-ledger/outbox code already developed in 5.4 so the stage/publication boundary remains visible.

## 5.5.4.5 Recover a failed stage without concealing its state

Retain stage attempts, input generation, output reference, error class, and next retry or review action. Retry temporary dependencies under a budget; quarantine deterministic parser failures or policy violations. A failed extraction must not mark the revision ready, and a dead-letter queue must not be the only place an accepted job's state is discoverable.

Reprocessing should distinguish replacing a failed attempt from upgrading derived data. Keep old artifacts available only while their source remains eligible and the product's version policy allows them. Deletion must remove logical eligibility immediately under the declared contract, then track physical cleanup of raw files, extracted text, vectors, caches, and retained backups separately.

Progress reporting should describe observed milestones and backlog, not fabricate a precise completion percentage from file bytes alone. Extraction can spend most of its time after the upload reaches 100%. Monitor oldest accepted-but-not-ready age and per-stage failure/latency distributions, with tenant scope so a large customer's backlog does not disappear in averages.

## 5.5.4.6 Try publishing out of order

Revision 1 has finished extraction while revision 2 is current. A colleague suggests setting ready solely from the job ID because “the worker succeeded.” What goes wrong?

Correct work for an obsolete revision can become the current answer source. Keep source generation and authoritative eligibility in the publication decision, then recheck eligibility before content enters model context.

For another exercise, add a chunker version that changes paragraph boundaries while reusing the existing position keys. `ON CONFLICT DO NOTHING` can leave old text in new positions. Give the derived generation a distinct identity or use a verified replacement protocol; deduplication is correct only when its key names the same immutable meaning.

Uploading moves bytes; publishing makes a version usable. A dependable pipeline preserves the evidence connecting those moments and refuses to confuse a successful old computation with the source the user is allowed to use now.

## Sources

- [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) — Primary security guidance for validation, isolation, storage, and resource limits.
- [S3 presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html) — Capability scope, reuse, overwrite, and expiry behavior.
- [S3 multipart upload](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html) — Part/completion lifecycle and incomplete-upload cleanup.

Verified on: 2026-12-15

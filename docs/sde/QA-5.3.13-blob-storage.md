<a id="topic-5-3-13"></a>
# 5.3.13 Blob storage

An Acme revision contains a large PDF, but Guide's SQL record mostly needs its tenant, revision number, processing state, and a reference to the bytes. Putting every PDF into the transaction that updates those small facts can make the database carry a workload it was not chosen for. Moving the bytes elsewhere helps—until an upload succeeds and the SQL commit fails, leaving an object nobody owns.

## 5.3.13.1 Store bytes under an explicit identity

A **blob**, short for binary large object, is an uninterpreted sequence of bytes from the storage system's perspective. An object store keeps those bytes under an object key with metadata. A bucket is a container for objects under the provider's namespace and policy rules. A key such as `Acme/7/r2/u1` can look like a filesystem path, but slashes do not automatically create directory locking or POSIX rename semantics.

Guide's SQL row should identify the immutable accepted revision and its exact object reference. An upload attempt gets a unique key, so a retry or another editor cannot overwrite the bytes an earlier accepted revision references. A provider's conditional write can enforce a precondition such as “create only if this key is absent.” S3 documents `If-None-Match` and `If-Match` for supported operations; choose the exact operation and test its failure responses rather than emulating atomicity with a separate existence check.

```text
client -> stage immutable bytes in object store
       -> request publication in SQL
SQL    -> accepted revision + job + outbox + receipt
worker -> load referenced bytes after eligibility checks
```

The SQL transaction makes its own records atomic. It does not include the object-store write. Strong read-after-write behavior for one object does not make a transaction spanning SQL and object storage atomic. S3's documented consistency should be read at its stated scope, not borrowed as a guarantee about this whole workflow.

## 5.3.13.2 Make the incomplete states recoverable

First stage the object under a server-assigned attempt identity. The application must bind that attempt to the authenticated tenant and intended revision. If clients upload directly using a presigned URL, that URL is a temporary credential for a specific operation. It may be reusable before expiry; do not assume it is a one-use receipt. Limit permissions, key, lifetime, size where the chosen mechanism supports it, and keep credentials out of logs.

After upload, validate the expected size and integrity metadata, and perform the content-validation steps in [4.9.7](QA-4.9.7-file-upload-validation.md#topic-4-9-7). A checksum checks whether bytes match an expected digest; it does not prove the file is harmless or authorized. Do not assume every object entity tag is the MD5 digest of its complete content, particularly across multipart or encryption configurations.

Then publish the reference with the revision, ingestion job, outbox intent, and request receipt in SQL. If a response is lost, the retained receipt answers whether this logical publication succeeded. The existence of a staged object alone does not answer that question.

Cleanup now needs coordination. Suppose a sweeper decides an object is abandoned, then publication commits just before the sweeper deletes it. A mere “is this referenced?” query followed by deletion is unsafe. Have publication and cleanup claim mutually exclusive states under the same authoritative transaction or conditional update. Once cleanup owns `deleting`, publication cannot succeed for that staging identity.

## 5.3.13.3 Trace the claim before deleting the bytes

The model's central publication test is:

```python
if row['state'] != 'staged':
    return False
row['state'] = 'published'
```

Cleanup similarly changes `staged` to `deleting`. Both may begin from `staged`, but only one may win. In production, those read-and-change operations must be atomic at the authority; two ordinary unsynchronized reads would recreate the race.

Save this Python 3.13 model as `blob_publish.py` and run it directly. The dictionary operations represent serialized state transitions, not actual SQL or cloud requests.

Runnable file: [blob_publish.py](code/5.3.13/blob_publish.py). Run from `docs/sde` with `python code/5.3.13/blob_publish.py`. The complete file is reproduced below.

```python file=blob_publish.py
# One-thread state machine: each transition models one atomic SQL decision.
import hashlib

blobs = {}
rows = {}

def stage(upload, data):
    if upload in blobs:
        raise ValueError('immutable key already exists')
    blobs[upload] = data
    rows[upload] = {'state': 'staged', 'sha256': hashlib.sha256(data).hexdigest()}

def publish(upload, expected_digest):
    row = rows[upload]
    if row['state'] != 'staged':
        return False
    if hashlib.sha256(blobs[upload]).hexdigest() != expected_digest:
        raise ValueError('integrity mismatch')
    row['state'] = 'published'
    return True

def claim_cleanup(upload):
    if rows[upload]['state'] != 'staged':
        return False
    rows[upload]['state'] = 'deleting'
    return True

stage('Acme/7/r2/u1', b'revision two')
digest = rows['Acme/7/r2/u1']['sha256']
assert publish('Acme/7/r2/u1', digest)
assert not claim_cleanup('Acme/7/r2/u1')
stage('Acme/7/r3/u2', b'abandoned')
assert claim_cleanup('Acme/7/r3/u2')
assert not publish('Acme/7/r3/u2', rows['Acme/7/r3/u2']['sha256'])
blobs.pop('Acme/7/r3/u2', None)
blobs.pop('Acme/7/r3/u2', None)  # repeat deletion is harmless here
assert blobs['Acme/7/r2/u1'] == b'revision two'
stage('Acme/7/r4/u3', b'unexpected content')
try:
    publish('Acme/7/r4/u3', '0' * 64)
except ValueError:
    pass
else:
    raise AssertionError('mismatched content was published')
assert rows['Acme/7/r4/u3']['state'] == 'staged'
print('publication and cleanup claims exclude each other in the model')
```


For upload `u1`, publication wins and cleanup is refused. For `u2`, cleanup wins and publication is refused. Repeating the physical deletion is harmless in this model, allowing recovery after a cleanup worker dies between deleting bytes and recording completion. A mismatched expected digest also raises an error and leaves the attempt staged. The assertions were executed with Python 3.13.11. They establish this state machine's decisions; they do not verify concurrent database claims, provider conditional requests, or cloud durability.

The digest in each row records the expected byte identity. Real verification must use a trustworthy expected value and provider-supported integrity checks; accepting an attacker-supplied digest merely proves consistency with the attacker's own bytes. An immutable object identity also needs enforced write permissions or version pinning, not just a naming convention.

## 5.3.13.4 Large uploads add another lifecycle

Multipart upload splits one object into independently uploaded parts that are assembled through a completion operation. It allows retrying a failed part without repeating every successful part. Incomplete uploads consume retained storage and require an abort or lifecycle policy; completing the object and publishing a Guide revision remain separate operations.

Object versioning can preserve older versions, but a delete marker or current-key removal may leave previous bytes retained. Retention, legal holds, encryption-key access, and backup policies affect when physical erasure is possible. Guide must distinguish immediate logical exclusion from model context from the separately verified physical-deletion lifecycle.

Cost likewise includes more than retained bytes: requests, retrieval, transfer, incomplete uploads, and chosen storage class can matter. No current price or provider latency is assumed in this lesson.

## 5.3.13.5 Try recovering the ambiguous outcome

The client uploaded `u1`, sent publish, and lost its connection. Should it generate a fresh upload immediately?

First query or retry the retained logical publication identity under current authorization. A fresh upload can create extra bytes without resolving whether the original revision was accepted. The request receipt distinguishes a lost reply from a failed operation.

For another exercise, remove the `deleting` state and let cleanup recheck SQL just before deletion. Is that enough? No. Publication can still commit after the check and before deletion. The correction is an atomic exclusion decision shared with publication, not a smaller timing window.

Separating bytes from transactional facts is useful only when the reference has a recoverable lifecycle. The hard part is preserving the relationship between “these bytes exist” and “this revision was accepted” through every crash and cleanup decision.

## Sources

- [Amazon S3 overview and consistency](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Welcome.html) — Object/bucket model and the documented scope of S3 consistency.
- [S3 presigned URLs](https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html) — Time-limited upload/download authority, reuse, and overwrite implications.
- [S3 conditional writes](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes.html) — Provider-enforced write preconditions and supported operations.
- [S3 multipart upload](https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html) — Part/completion lifecycle, retries, checksums, and incomplete-upload cleanup.

Verified on: 2026-12-15

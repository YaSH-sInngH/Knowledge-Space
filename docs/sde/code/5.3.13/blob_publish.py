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

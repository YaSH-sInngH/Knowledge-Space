current = {('Acme', 7): 1}
cache = {}
immutable = {('Acme', 7, 1): 'old text', ('Acme', 7, 2): 'new text'}

def read_content(tenant, document):
    # Model an authoritative current-revision read, not cached permission.
    revision = current[tenant, document]
    key = (tenant, document, revision)
    if key not in cache:
        cache[key] = immutable[key]
    return cache[key]

captured_revision = current['Acme', 7]  # slow reader begins
current['Acme', 7] = 2                # writer commits
cache.pop(('Acme', 7, 1), None)       # invalidation
cache['Acme', 7, captured_revision] = immutable['Acme', 7, captured_revision]
assert ('Acme', 7, 1) in cache        # late fill happened
assert read_content('Acme', 7) == 'new text'
assert ('Beta', 7, 2) not in cache
print('late old fill cannot satisfy current revision lookup')

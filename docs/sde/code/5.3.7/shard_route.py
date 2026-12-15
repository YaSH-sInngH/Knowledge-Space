# Directory version changes only after the destination copy is ready.
directory = {'Acme': ('s1', 1), 'Beta': ('s2', 1)}
stores = {'s1': {('Acme', 7): 2}, 's2': {('Beta', 7): 1}}

def read(tenant, document, expected_epoch):
    node, epoch = directory[tenant]
    if expected_epoch != epoch:
        raise RuntimeError('stale routing epoch')
    return stores[node][tenant, document]

assert read('Acme', 7, 1) == 2
# Offline, single-threaded migration: no writes occur during this copy.
stores['s2']['Acme', 7] = stores['s1']['Acme', 7]
directory['Acme'] = ('s2', 2)
try:
    read('Acme', 7, 1)
except RuntimeError:
    pass
else:
    raise AssertionError('stale routing was accepted')
assert read('Acme', 7, 2) == 2
assert read('Beta', 7, 1) == 1
print('tenant-qualified routing and stale epoch rejection passed')

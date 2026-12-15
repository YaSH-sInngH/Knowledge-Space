import re
from collections import defaultdict

def terms(text):
    return set(re.findall(r'[a-z0-9]+', text.lower()))

def intersect(left, right):
    i = j = 0
    result = []
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            result.append(left[i])
            i += 1
            j += 1
        elif left[i] < right[j]:
            i += 1
        else:
            j += 1
    return result

# Internal integer IDs map to full, immutable document identities.
docs = {1: (('Acme', 7, 1), 'cache eviction'),
        2: (('Acme', 7, 2), 'cache invalidation'),
        3: (('Beta', 7, 1), 'cache eviction')}
postings = defaultdict(list)
for internal_id, (_, text) in sorted(docs.items()):
    for term in terms(text):
        postings[term].append(internal_id)
assert postings['cache'] == [1, 2, 3]
assert postings['eviction'] == [1, 3]
assert intersect([1, 2, 3], [1, 3]) == [1, 3]
assert intersect([1, 3], [2, 3]) == [3]
assert intersect([], [1]) == []
# Eligibility is a model of an authoritative final gate, not index metadata.
eligible = {('Acme', 7, 2), ('Beta', 7, 1)}
candidates = intersect(postings['cache'], postings['eviction'])
allowed = [docs[n][0] for n in candidates
           if docs[n][0][0] == 'Acme' and docs[n][0] in eligible]
assert candidates == [1, 3] and allowed == []
assert not postings.get('unknown', [])
print('postings, pointer intersection, tenant and revision filtering passed')

# Synthetic credentials: this is a policy model, not a token verifier.
credentials = {'alice-token': ('alice', frozenset({'documents:read'}))}
credentials['limited-token'] = ('alice', frozenset())
memberships = {('alice', 'Acme')}
objects = {('Acme', 7): 'Acme revision 2', ('Beta', 7): 'Beta revision 1'}

def gateway(token, tenant, document):
    identity = credentials.get(token)
    if identity is None:
        return 401, None
    user, scopes = identity
    if 'documents:read' not in scopes:
        return 403, None
    return backend(user, tenant, document)

def backend(user, tenant, document):
    if (user, tenant) not in memberships:
        return 403, None
    body = objects.get((tenant, document))
    return (404, None) if body is None else (200, body)

assert gateway('unknown', 'Acme', 7) == (401, None)
assert gateway('limited-token', 'Acme', 7) == (403, None)
assert gateway('alice-token', 'Acme', 7) == (200, 'Acme revision 2')
assert gateway('alice-token', 'Beta', 7) == (403, None)
memberships.remove(('alice', 'Acme'))
assert gateway('alice-token', 'Acme', 7) == (403, None)
print('identity, scope, cross-tenant denial, membership revocation passed')

<a id="topic-4-3-4"></a>
# 4.3.4 Role-based access control (RBAC)

Bob can edit Guide. A new approval endpoint copies the edit endpoint's “logged in” check, and Bob can now approve his own changes. Authentication worked: the service correctly identified Bob. The failure was the next decision, which never asked what that identified person was permitted to do.

This page covers [4.3.4](README.md#topic-4-3-4). It builds on the verified identity and delegated scopes in [4.3.1](QA-4.3.1-sessions-vs-jwt.md#topic-4-3-1) and [4.3.3](QA-4.3.3-oauth2.md#topic-4-3-3). Our hypothetical Acme service needs explainable permission assignments, a safe default for new operations, and checks that still apply when callers bypass the user interface.

## 4.3.4.1 Replace scattered user names with job responsibilities

The first attempt places `if user == 'bob'` in the edit route. That gets one person unstuck but embeds staffing decisions in application code. When Carol joins the editing team, several endpoints need coordinated edits; when Bob leaves, forgetting one check preserves his access.

Role-based access control, RBAC, separates three relationships. A user receives a role, a role receives permissions, and an operation requires a permission. A permission names an allowed action on a resource category, such as editing documents. The role groups those permissions around a responsibility, such as editor. Changing a membership can then affect every operation that consults the same policy.

Acme chooses four deliberately narrow roles:

| Role | Permissions in this example |
|---|---|
| viewer | Read documents |
| editor | Read and edit documents |
| approver | Read and approve documents |
| membership-admin | Manage memberships |

The administrator role has no implicit document access. Making every administrative role a universal bypass is a policy choice with serious consequences, not a property of RBAC. Similarly, a role hierarchy must be defined deliberately: if senior editor inherits editor permissions, the implementation must account for that relationship. Our small policy uses explicit sets without inheritance.

`PERMISSIONS` in the reference is the role-to-action mapping. Server-side `members` holds role assignments under `(tenant, subject)`. Acme's Bob can be an editor while Beta's Bob is absent or a viewer. A user-supplied JSON field named `role` never populates this authoritative mapping.

## 4.3.4.2 Make the decision narrower as it develops

For a request to edit Guide, the server starts with a verified principal, meaning the authenticated identity and its verified delegated scope. It obtains Guide's tenant and owner from trusted storage. It then asks the policy about that exact action and resource.

```text
verified identity + requested action + stored resource
                        |
          active account and delegated scope
                        |
           tenant membership -> role permissions
                        |
                 resource restrictions
                        |
                   allow or deny
```

The arrows narrow permission. A broad token scope cannot manufacture a missing membership. An editor role cannot expand an access token deliberately limited to reading. This is an intersection: the operation must be allowed by both the current role policy and the delegated credential. OAuth scopes and organizational roles answer related but different questions.

The first decision fragment is:

```python
scope = REQUIRED_SCOPE.get(action)
if scope is None or scope not in principal.scopes:
    return False
```

`get` returns no required scope for an unknown action. Rejecting that case means adding a `delete` route does not accidentally authorize it before the policy is updated. That is default deny: permission must be established positively. An exception while reading policy state must not be interpreted as permission either.

Next, the model looks up `(document.tenant, principal.subject)`, collects that membership's roles, and unions their permitted actions. A union combines permissions contributed by multiple roles. A missing membership contributes an empty set; an unrecognized role also contributes nothing. The action must be present before resource-specific checks run.

The reference builds that union with `set().union(*(PERMISSIONS.get(role, frozenset()) for role in roles))`. The generator produces one permission set per assigned role; `*` passes those sets as separate arguments to `union`. `frozenset` is an immutable set, used for definitions that should not change during a decision. With editor and approver, the inputs are `{read, edit}` and `{read, approve}`, producing `{read, edit, approve}`. With no roles, the starting empty set stays empty.

For Bob with editor and a read/write credential, `edit` survives both gates. Replace the credential with read-only scope: the first gate denies it even though Bob still has the editor role. Restore the scope but change the resource tenant to Beta: there is no matching membership, so the role gate denies it. Keeping these cases separate makes a permission denial explainable.

## 4.3.4.3 Discover the limit of a role name

An approver should not approve their own document. A role assignment alone cannot express that relationship. Acme adds this final condition after establishing the approve permission:

```python
if action == 'approve' and principal.subject == document.owner:
    return False
```

This is a resource-relationship condition layered on RBAC. It implements a small separation-of-duties rule: creating the item and approving it require different actors. The stored owner must be trustworthy, and real approval workflows may also need immutable requester identity, approval state, and transaction constraints. Renaming a user or letting a caller overwrite `owner` would undermine the rule.

Attribute-based access control evaluates properties such as department, classification, and time; relationship-based access control evaluates relationships such as ownership or group membership. They can complement roles when “who has this job?” is insufficient. Creating a new role for every document-owner combination usually multiplies administration rather than clarifying the underlying relationship.

Role assignment is itself a privileged operation. Before exposing it, define who may grant which roles, whether elevated grants require another approver, and whether a person can grant authority to themselves. The reference models permission to manage memberships but does not implement a membership mutation API or its escalation constraints.

## 4.3.4.4 Put enforcement where the effect happens

Hiding an Edit button improves the interface; it does not protect an HTTP endpoint. Checking only the route can also miss a command-line entry point, a background worker, or an internal service call. In the reference, `edit_title` calls the policy before changing the title. A dependency can supply the verified principal, as in 4.2.1, while the service boundary enforces the action.

For a missing or invalid identity, the adapter returns HTTP 401, an authentication failure. For an authenticated but unauthorized action, HTTP 403 communicates refusal. Some object lookups instead return HTTP 404 to avoid confirming the object's existence. Keep that external policy consistent while recording an appropriately redacted internal denial reason. Never log bearer credentials to explain a denial.

Current membership lookup also matters. Bob's access token can still name Bob after his editor role is removed; consulting current role state rejects the next edit in this model. Embedding roles in long-lived tokens or caching them introduces a freshness window. A cache duration is therefore part of the revocation behavior, not merely a performance setting.

Our in-memory example has no simultaneous membership changes. In a database implementation, checking permission and later writing can race with revocation or workflow changes. Define the required ordering: for a sensitive approval, authorize and update in an appropriate transaction, with locking or version conditions when necessary. A check at job enqueue time likewise does not automatically authorize execution days later. Decide whether execution requires current authority or a durable, explicitly bounded delegation.

## 4.3.4.5 Run the decision matrix

Save as `rbac.py`; run `python rbac.py`. Tested with CPython 3.13.11, standard library only. The principal objects are trusted fixtures standing in for earlier authentication, not request-body inputs. The membership map stands in for current authoritative storage. Document metadata is also trusted fixture data; the next lesson develops safe retrieval.

```python file=rbac.py
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset[str]


@dataclass(frozen=True)
class Document:
    tenant: str
    number: int
    owner: str


PERMISSIONS = {
    'viewer': frozenset({'read'}),
    'editor': frozenset({'read', 'edit'}),
    'approver': frozenset({'read', 'approve'}),
    'membership-admin': frozenset({'manage-members'}),
}
REQUIRED_SCOPE = {
    'read': 'documents:read', 'edit': 'documents:write',
    'approve': 'documents:approve', 'manage-members': 'members:write',
}


class Policy:
    def __init__(self):
        # Trusted server-side state, never populated from request JSON.
        self.members = {}
        self.disabled = set()

    def allows(self, principal, action, document):
        if principal.subject in self.disabled:
            return False
        scope = REQUIRED_SCOPE.get(action)
        if scope is None or scope not in principal.scopes:
            return False
        roles = self.members.get((document.tenant, principal.subject), frozenset())
        permissions = set().union(*(PERMISSIONS.get(role, frozenset()) for role in roles))
        if action not in permissions:
            return False
        if action == 'approve' and principal.subject == document.owner:
            return False
        return True


def edit_title(policy, principal, document, titles, new_title):
    if not policy.allows(principal, 'edit', document):
        raise PermissionError('not authorized')
    titles[(document.tenant, document.number)] = new_title


def main():
    policy = Policy()
    doc = Document('acme', 7, 'alice')
    all_scopes = frozenset(REQUIRED_SCOPE.values())
    principal = Principal('bob', all_scopes)
    expected = {
        'viewer': {'read'}, 'editor': {'read', 'edit'},
        'approver': {'read', 'approve'}, 'membership-admin': {'manage-members'},
    }
    for role, actions in expected.items():
        policy.members[('acme', 'bob')] = frozenset({role})
        for action in REQUIRED_SCOPE:
            assert policy.allows(principal, action, doc) == (action in actions)
    policy.members[('acme', 'bob')] = frozenset({'editor'})
    assert not policy.allows(principal, 'delete', doc)
    assert not policy.allows(principal, 'edit', Document('beta', 7, 'bob'))
    assert not policy.allows(Principal('bob', frozenset({'documents:read'})), 'edit', doc)
    titles = {('acme', 7): 'Guide'}
    edit_title(policy, principal, doc, titles, 'Guide v2')
    policy.members[('acme', 'bob')] = frozenset({'viewer'})
    try:
        edit_title(policy, principal, doc, titles, 'forbidden')
    except PermissionError:
        pass
    else:
        raise AssertionError('revoked role accepted')
    assert titles[('acme', 7)] == 'Guide v2'
    policy.members[('acme', 'alice')] = frozenset({'approver'})
    assert not policy.allows(Principal('alice', all_scopes), 'approve', doc)
    policy.members[('acme', 'bob')] = frozenset({'unknown-role'})
    assert not policy.allows(principal, 'read', doc)
    policy.members[('acme', 'bob')] = frozenset({'viewer'})
    policy.disabled.add('bob')
    assert not policy.allows(principal, 'read', doc)
    print('role/action matrix, tenant, scope, revocation and self-approval checks passed')


if __name__ == '__main__':
    main()
```

The executed result was `role/action matrix, tenant, scope, revocation and self-approval checks passed`. The nested test loop checks every role against every defined action, including expected denials. Then it checks unknown actions and roles, a different tenant, insufficient scope, account disabling, self-approval, and role removal between two edits. After the denied second edit, the original successful title remains unchanged.

The matrix tests the chosen policy, not whether the organization chose the right responsibilities. It also does not establish atomic permission/write ordering across database transactions, framework-wide route coverage, or audit delivery. Those require integration tests at the actual effect boundaries.

## 4.3.4.6 Try changing authority without broadening it

**Exercise:** Bob holds both editor and approver roles and owns Guide. Does combining roles permit him to approve Guide? What happens for another author's document?

**Explanation:** The permission union contains approve, but the later ownership restriction still denies self-approval. Another author's document can pass if it belongs to Bob's authorized tenant, Bob has the required delegated scope, and his account remains enabled. The relationship condition narrows the union; it is not bypassed by accumulating roles.

**Implementation variation:** Add an `archive` operation allowed only to an editor on an already approved document. Start by showing that every existing role is denied the unknown action. Then extend the permission map, required scope, stored document state, and tests. Test a caller trying to supply `approved=True` in request JSON: approval must come from trusted workflow state. Explain where the final state transition is made atomic.

A role is a useful administrative handle for a set of permissions. The security boundary is the complete decision about this actor, this action, and this stored resource at the point where the effect becomes possible.

## Sources

- [NIST Role Based Access Control project](https://csrc.nist.gov/projects/role-based-access-control) — archived conceptual reference for role assignments, permissions, hierarchies, and constraints; used for enduring concepts, not current deployment recommendations.
- [OWASP Authorization Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html) — least privilege, default deny, per-request checks, attribute and relationship conditions, and authorization tests.
- [RFC 9700, section 2.3: Access Token Privilege Restriction](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.3) — January 2025; limiting token recipients and delegated privilege alongside resource-server checks.

Verified on: 2026-12-13

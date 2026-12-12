<a id="topic-4-1-4"></a>
# 4.1.4 API versioning, pagination, and errors

The editor's document list works until three changes meet. A mobile client still expects `title`, the new web client expects `display_title`, and an import inserts documents while someone browses page two. A generic “something went wrong” response makes the resulting missing-field and invalid-cursor reports look alike.

This hypothetical service needs continuity across software versions, list traversal, and failure handling. That is the scope of [4.1.4](README.md#topic-4-1-4). Build on [4.1.1](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1), [4.1.3](QA-4.1.3-headers-and-cors.md#topic-4-1-3), and [3.3.6 keyset pagination](QA-3.3.6-keyset-vs-offset-pagination.md#topic-3-3-6). The database lesson explains access paths; here we give the caller an explicit traversal contract.

## 4.1.4.1 Change the contract without silently changing the client

A version names a supported interpretation of an API, not a database migration number. Renaming a response field can break a client that still reads the old name even if the stored database column never changes. Requiring a formerly optional input can break existing requests. Changing a time unit or a default sort can preserve JSON types while changing meaning.

Adding an optional response field is often easier to evolve, provided clients tolerate unknown fields. Even additions deserve investigation: exhaustive enum switches, strict deserializers, generated software development kits (SDKs), the client libraries distributed for calling the service, and payload-size limits can make apparently additive changes disruptive. Google AIP-180 usefully distinguishes source, wire, and semantic compatibility. That is first-party design guidance, not a universal law guaranteeing that every additive JSON change is safe.

Our old client uses `/v1/documents` and receives `title`. The new client uses `/v2/documents` and receives `display_title`. Both adapters read one internal title; changing an external name need not fork the business model. The executable model takes `version` as the adapter's already selected route version.

Path versions are easy to identify in routing and logs. Media-type or header-based version negotiation can keep paths stable, but requires clear selection rules, client support, and correct cache variants such as the relevant Vary dimensions. Whichever scheme you choose, announce incompatible changes, measure remaining old-client use, provide migration instructions, and retain support for a declared interval. A new version without a retirement process merely creates another contract to maintain.

Keep business identities stable across this change. Renaming `title` does not authorize creating a new Guide document. A retry key or page token must also be interpreted under the correct contract rather than accidentally crossing versions.

## 4.1.4.2 Remember the boundary instead of a moving offset

Guide's list is ordered by creation sequence descending, then ID descending to break ties. The first six keys are `(3,6)`, `(3,5)`, `(2,4)`, `(2,3)`, `(1,2)`, `(1,1)`. Sequence is a synthetic creation-order value, not a wall-clock timestamp. IDs are unique and both ordering components are non-NULL.

The first page of two returns IDs 6 and 5. An offset of two would skip the first two entries of a later list. Insert ID 7 with key `(4,7)` and offset two now starts with ID 5 again. The page boundary moved because the list changed ahead of it.

A cursor instead remembers the final displayed key `(3,5)`. The next page asks for keys strictly smaller than that complete pair. It starts with `(2,4)` and `(2,3)` even after the insertion. Strict comparison avoids repeating the boundary, while carrying both components avoids skipping tied entries.

```text
page 1: (3,6), (3,5) <- saved boundary
insert: (4,7)         <- ahead of boundary
page 2: (2,4), (2,3)  <- keys below (3,5)
```

Fetch page size plus one eligible rows. For a size of two, candidates 6, 5, 4 prove another page exists, but only 6 and 5 are displayed. Encode the boundary of 5, not the extra row 4; using 4 would skip it on the next request. Deleting boundary row 5 afterward does not erase the saved values needed for the comparison.

This is not a stable snapshot of the entire collection. Changes to filters or ordering keys can move rows across the boundary. Older-key insertions can appear later; newly inserted rows ahead of the boundary will not be visited by continuing that traversal. If the requirement is an exact historical export, design a retained snapshot or another explicitly defined read boundary. A high-water maximum alone does not freeze edits or deletions.

## 4.1.4.3 Bind the cursor to the question it answers

A boundary without context can be replayed against another tenant, filter, or API version. Our cursor therefore contains a codec version, query context, ordering boundary, and expiry. Query context includes authorized tenant, state filter, API version, and sort identity. A codec version says how to interpret the token; it is distinct from the API's representation version.

The client treats the token as opaque: it sends it back rather than depending on the server's current encoding. Opaque does not mean secret. Base64 makes bytes convenient to carry in a URL, but does not encrypt them. Avoid confidential data in a cursor or use a design that protects it appropriately.

We use a keyed message authentication code, HMAC, to detect modification of the encoded payload. The server holds the secret; the client cannot produce a valid changed token merely by changing the visible tenant or boundary. The comparison uses `hmac.compare_digest` rather than ordinary equality to reduce timing leakage in comparing tags. A signature still grants no resource authorization. Every request must obtain its authorized tenant independently before checking cursor context.

The critical partial check is:

```python
if not hmac.compare_digest(
    unb64(tag), hmac.digest(secret, payload, 'sha256')
):
    raise ValueError()
```

`payload` is the exact encoded JSON byte sequence, and `tag` is its separately encoded authentication value. Validate the tag before trusting decoded cursor fields. Then check the allowed shape, codec version, context equality, expiry, and two-integer boundary. The length limit bounds token input, not the cost of an unbounded collection query. Rate limits and efficient indexed access remain separate concerns.

The reference allows changing page size within 1–50 because it does not change the order or eligibility question. It rejects a changed state, tenant, or representation version. Other contracts may bind page size too; document the chosen rule rather than allowing context to drift accidentally. Expiring a token also needs a recovery path: restart listing or request a fresh export rather than treating expiry as evidence that the collection is empty.

## 4.1.4.4 Make invalid input distinguishable from an empty answer

A valid list with no matching jobs returns 200 with an empty items array and no next cursor. A modified, expired, or context-mismatched token returns our chosen 400 error. Returning an empty array for both would make a corrupted request look like the end of a successful traversal.

RFC 9457 defines a reusable problem-details representation with media type `application/problem+json`. Its type identifies the problem kind, title gives a human-readable summary, status can repeat the HTTP status, detail describes this occurrence, and instance can identify the occurrence. These members have distinct roles and are not all mandatory. Clients should branch on a stable type or documented extension code, not parse English detail text.

Our application chooses relative problem-type identifiers such as `/problems/invalid_cursor` and adds a stable `code`. Publish definitions for those identifiers when implementing a real service. Relative references are permitted, but their resolution depends on the response context; absolute documentation identifiers can be clearer for a public API. The function returns the status separately and repeats it consistently in the problem body. Do not send an HTTP 200 envelope containing a hidden problem status of 400.

Keep errors useful without leaking credentials, SQL statements, cursor secrets, or another tenant's existence. This model intentionally groups invalid token causes into one client-facing detail while allowing internal diagnostics to record a safe cause. A real adapter can add a correlation identifier to connect a client report with a restricted operational log. If browsers need it, expose the chosen response field through the CORS policy from 4.1.3.

## 4.1.4.5 Build and execute the traversal model

`encode_cursor` serializes the four cursor members, authenticates those bytes, and joins two URL-safe base64 components with a dot. `unb64` restores padding and rejects invalid alphabet characters. `decode_cursor` verifies that structure and returns a tuple so the list code can compare complete keys directly.

The list first narrows by tenant and state, then orders by the complete key. The consequential selection fragment is:

```python
eligible = [r for r in ordered
            if after is None or (r['seq'],r['id']) < after]
candidates = eligible[:limit+1]
shown = candidates[:limit]
```

With `after=(3,5)`, keys `(4,7)` and `(3,6)` fail the comparison, and `(2,4)` passes. `shown[-1]` supplies a next boundary only when the extra candidate proves another page exists. A version adapter finally chooses title or display_title; it changes representation, not which documents qualified.

Save `pagination.py` and run `python pagination.py`. The self-contained model uses the standard library and was executed with CPython 3.13.11. It sorts an in-memory collection, so it demonstrates API correctness rather than scalable database access; use the composite indexed query from 3.3.6 in a backend. `now=1000` is an explicit synthetic default clock for reproducible tests, and tokens expire at 1300 in that first traversal. A real adapter must supply its current server time and a shared, securely managed signing key with a rotation/retention policy. Do not use a fixed experiment clock as a production expiry check.

```python file=pagination.py
import base64
import hashlib
import hmac
import json
import secrets


class APIError(Exception):
    def __init__(self,code,detail):
        self.code,self.detail = code,detail


def b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b'=').decode('ascii')


def unb64(value):
    return base64.b64decode(value+'='*((-len(value))%4),altchars=b'-_',validate=True)


def encode_cursor(secret,context,after,now):
    payload = json.dumps({'v':1,'context':context,'after':after,'exp':now+300},sort_keys=True,separators=(',',':')).encode()
    return b64(payload)+'.'+b64(hmac.digest(secret,payload,'sha256'))


def decode_cursor(secret,token,context,now):
    try:
        if not isinstance(token,str) or len(token)>4096:
            raise ValueError()
        raw,tag = token.split('.')
        payload = unb64(raw)
        if not hmac.compare_digest(unb64(tag),hmac.digest(secret,payload,'sha256')):
            raise ValueError()
        value = json.loads(payload)
        if set(value) != {'v','context','after','exp'} or value['v']!=1 or value['context']!=context:
            raise ValueError()
        if type(value['exp']) is not int or value['exp']<=now:
            raise ValueError()
        after = value['after']
        if not isinstance(after,list) or len(after)!=2 or any(type(i) is not int for i in after):
            raise ValueError()
        return tuple(after)
    except (ValueError,TypeError,UnicodeError,KeyError):
        raise APIError('invalid_cursor','The page cursor is invalid, expired, or belongs to another query.') from None


def list_page(rows,secret,tenant,state,version,limit=2,cursor=None,now=1000):
    # tenant is an authorized server context; a cursor never grants access.
    try:
        if version not in (1,2) or state not in ('queued','done') or type(limit) is not int or not 1<=limit<=50:
            raise APIError('invalid_query','Unsupported version, state, or page size.')
        context = {'tenant':tenant,'state':state,'api':version,'sort':'seq_desc_id_desc'}
        after = decode_cursor(secret,cursor,context,now) if cursor is not None else None
        ordered = sorted((r for r in rows if r['tenant']==tenant and r['state']==state),key=lambda r:(r['seq'],r['id']),reverse=True)
        eligible = [r for r in ordered if after is None or (r['seq'],r['id'])<after]
        candidates = eligible[:limit+1]
        shown = candidates[:limit]
        next_cursor = None
        if len(candidates)>limit:
            last = shown[-1]
            next_cursor = encode_cursor(secret,context,[last['seq'],last['id']],now)
        field = 'title' if version==1 else 'display_title'
        return 200,{'Content-Type':'application/json'},{'items':[{'id':r['id'],field:r['title']} for r in shown],'next_cursor':next_cursor}
    except APIError as error:
        return 400,{'Content-Type':'application/problem+json'},{'type':'/problems/'+error.code,'title':'Invalid list request','status':400,'detail':error.detail,'code':error.code}


if __name__ == '__main__':
    secret = secrets.token_bytes(32)
    rows = [{'tenant':'acme','state':'queued','seq':(i+1)//2,'id':i,'title':'Guide '+str(i)} for i in range(1,7)]
    rows.append({'tenant':'beta','state':'queued','seq':20,'id':99,'title':'Private'})
    first = list_page(rows,secret,'acme','queued',1)
    assert [r['id'] for r in first[2]['items']] == [6,5]
    cursor = first[2]['next_cursor']
    rows.append({'tenant':'acme','state':'queued','seq':4,'id':7,'title':'Newest'})
    second = list_page(rows,secret,'acme','queued',1,cursor=cursor)
    assert [r['id'] for r in second[2]['items']] == [4,3]
    rows[:] = [r for r in rows if r['id']!=5]
    assert list_page(rows,secret,'acme','queued',1,cursor=cursor)[2] == second[2]
    cases = [dict(tenant='beta'),dict(state='done'),dict(version=2),dict(now=1300)]
    for change in cases:
        arguments = dict(tenant='acme',state='queued',version=1,now=1000,cursor=cursor)
        arguments.update(change)
        assert list_page(rows,secret,**arguments)[0] == 400
    altered = ('A' if cursor[0]!='A' else 'B')+cursor[1:]
    assert list_page(rows,secret,'acme','queued',1,cursor=altered)[0] == 400
    assert list_page(rows,secret,'acme','queued',1,limit=0)[0] == 400
    assert 'display_title' in list_page(rows,secret,'acme','queued',2)[2]['items'][0]
    assert 'title' in first[2]['items'][0]
    empty = list_page(rows,secret,'acme','done',1)
    assert empty[0] == 200 and empty[2] == {'items':[],'next_cursor':None}
    print('ties; insert; deleted boundary; tampering; tenant/filter/version/expiry binding; v1/v2; problem errors verified')
```

The executed checks preserve the tied-ID boundary after a new insertion and after boundary deletion. They reject a modified token and cross-tenant, cross-filter, cross-version, and expired reuse. They also verify the two representation field names and a successful empty collection. The tests use separate returned metadata and body values; no HTTP server, shared-cache deployment, or database query plan was exercised here.

## 4.1.4.6 Try a compatible-looking change

A new release changes the default sort from newest first to title order but leaves the route and fields unchanged. Can old cursors still work? **Explanation:** their boundaries describe a different ordering relation. Treat sort semantics as part of the contract, preserve the old behavior or select a new version, and reject tokens whose context does not match. Merely continuing to decode the same JSON shape would not make traversal correct.

For an independent variation, allow a client to change page size from two to three while continuing the original cursor. **Solution:** after the first page's `(3,5)` boundary, the next three eligible IDs are 4, 3, and 2. Request four candidates to detect whether ID 1 remains, return the first three, and encode `(1,2)` from the last displayed row. Preserve tenant, filter, version, and sort context. Test that no row is skipped because the extra fourth candidate was mistakenly used as the boundary.

An API evolves through the assumptions clients retain. Version the meaning they rely on, bind traversal to that meaning, and make an invalid question visibly different from a valid empty answer.

## Sources

- [Google AIP-180: Backwards compatibility](https://google.aip.dev/180) — first-party guidance distinguishing source, wire, and semantic compatibility; used as design guidance, not an HTTP requirement.
- [Google AIP-158: Pagination](https://google.aip.dev/158) — first-party guidance on page tokens, opacity, context continuity, and expiry; this example explicitly states its page-size policy.
- [RFC 9457: Problem Details for HTTP APIs](https://www.rfc-editor.org/rfc/rfc9457.html) — July 2023; problem media type, member semantics, extension members, and information-disclosure considerations.
- [Python 3.13: hmac](https://docs.python.org/3.13/library/hmac.html) — keyed authentication and compare_digest used by the cursor model.

Verified on: 2026-12-12

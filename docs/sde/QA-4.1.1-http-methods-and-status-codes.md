<a id="topic-4-1-1"></a>
# 4.1.1 HTTP methods and status codes

A document service exposes `/process?document=guide`. Opening that address creates a billable processing job. A link-preview tool visits it before the user clicks, and a job starts without the user's decision. The route works exactly as programmed; its meaning is the problem.

Our hypothetical service needs to distinguish reading a document, replacing its title, and submitting work. HTTP—the Hypertext Transfer Protocol—gives clients, servers, caches, and intermediaries a shared vocabulary for those intentions. This page covers [4.1.1](README.md#topic-4-1-1). The streaming patterns in [2.3.7](QA-2.3.7-sse-websocket-polling-and-http.md#topic-2-3-7) are related applications of that request/response vocabulary.

## 4.1.1.1 Separate the resource from the representation

A resource is the thing an address identifies: the Guide document or processing job 17. A representation is a transferable description of that thing, such as a JSON object containing its title. JSON, JavaScript Object Notation, encodes values including objects, arrays, strings, and numbers. It does not itself prescribe routes or business operations.

An HTTP request identifies a method and target, carries metadata fields called headers, and can carry content called its body. The response supplies a status code, response headers, and sometimes a body. A status code is a three-digit description of the result at this protocol boundary; it is not a Python exception type or proof about an external payment.

```text
client -> method + target + headers + body -> service
client <- status + headers + body          <- service
```

For `GET /documents/guide`, the client asks for a current representation. For `PUT /documents/guide`, it supplies a desired replacement state. An application programming interface, or API, is the contract through which a program uses this service's operations. The method and target cooperate: a URL alone does not tell us whether a request is a read or a mutation. A resource can have several representations, and different HTTP versions can carry the same method semantics.

A REST-style resource design is one way to organize these operations; the architectural comparison belongs to [4.1.5](README.md#topic-4-1-5). We can choose meaningful HTTP methods before claiming an API satisfies every REST constraint.

## 4.1.1.2 Stop a read from secretly submitting work

GET is defined as safe: the client requests a read rather than a change to application state. That does not forbid access logs, metering, or cache maintenance as incidental effects. It does forbid designing this GET as the user's instruction to buy a processing job. Crawlers and clients can treat safe methods as reads; a hidden purchase violates that expectation.

Move submission to `POST /jobs`, with the document identity in the request body. POST asks the target to process the supplied representation according to that resource's semantics. Creation is a common use, but POST is not limited to creating database rows. Repeating this submission can create two jobs unless the application supplies duplicate prevention.

PUT has a different premise: the client knows the target identity and asks to create or replace its state. In our small contract, a document representation has exactly one writable field, `title`. Sending `{"title":"Guide"}` twice to the same target leaves the same document state. Omitting a required field is an invalid replacement, not an instruction to keep an unspecified old field. Server-managed metadata can exist outside that writable representation, but the contract must explain it.

PATCH expresses modifications rather than a whole replacement. Its content format determines what those modifications mean. A patch assigning a title can be idempotent; a patch saying “increment attempts” need not be. JSON Merge Patch is one standardized format, where an object member with null means removal, not an ordinary stored null. Do not implement an undocumented `dict.update` and assume it provides every PATCH format's semantics. Our executable model deliberately rejects PATCH until a format is implemented.

| Method | Intention for this service | Important distinction |
|---|---|---|
| GET | Retrieve a document or job | A read must not secretly buy work |
| HEAD | Retrieve GET response metadata | No response content is transferred |
| POST | Submit a new job | A retry needs an application policy |
| PUT | Replace a known document's writable state | Repetition targets the same state |
| PATCH | Apply an agreed modification format | Not inherently idempotent |
| DELETE | Remove a document's current association | Repeating can return a different status |
| OPTIONS | Describe supported communication options | Does not authenticate the caller |

DELETE's meaning concerns removing the association with the target resource; it does not promise erasure from backups or cancellation of every already-created job. Our fixture leaves job records intact after document deletion. That is an explicit simplification, not a complete retention policy.

## 4.1.1.3 Say whether work is complete, accepted, or rejected

The first successful PUT creates Guide, so the fixture returns 201 Created and a Location identifying it. A later replacement returns 200 OK with the resulting representation. A successful DELETE returns 204 No Content: the response has no content, including no JSON `null` body.

A queued job is different. We return 202 Accepted because submission was accepted while processing is incomplete. A body names the queued state and Location points to a status resource. Those are our API's monitoring conventions; 202 itself does not guarantee eventual success or require that exact schema. The client can GET the job and observe its later application state. A 200 response from that status resource can legitimately describe a job whose processing failed: retrieving the status and completing the underlying work are different operations.

What should happen when a request cannot proceed? Choose a code that identifies the failed boundary, then supply safe diagnostic detail:

| Code | Meaning needed by this service |
|---|---|
| 400 Bad Request | The request is malformed or invalid at the request boundary |
| 401 Unauthorized | Authentication credentials are missing or unacceptable; a challenge is required |
| 403 Forbidden | The server refuses the request; authenticated identity alone may not authorize it |
| 404 Not Found | No current representation is found, or existence is intentionally concealed |
| 405 Method Not Allowed | The known target does not support this method; send Allow |
| 409 Conflict | The action conflicts with current resource state |
| 412 Precondition Failed | A supplied condition such as an expected version did not hold |
| 415 Unsupported Media Type | The request content format is unsupported |
| 422 Unprocessable Content | The understood, syntactically valid content cannot be processed as instructed |
| 429 Too Many Requests | The caller has exceeded an applicable request-rate policy |
| 500 Internal Server Error | An unexpected server failure prevented completion |
| 502 Bad Gateway | An intermediary received an invalid response from an upstream server |
| 503 Service Unavailable | The server is temporarily unable to handle the request |
| 504 Gateway Timeout | An intermediary did not receive a timely upstream response |

For 401, the WWW-Authenticate response field supplies the authentication challenge: information about a scheme the client can use to authenticate. A bare 401 without that required field is not a complete implementation of its protocol meaning.

These are meanings, not a requirement that every framework choose the same validation code. Our title validation uses 422; another documented API can use 400 for its invalid input policy. HTTP 429 can include Retry-After, a field indicating a suggested wait; 503 can also include it. Neither field makes unsafe retries harmless. Distinguish 429's rate policy from 503's temporary service inability, and a gateway timeout from proof that upstream work never committed.

The first digit groups responses: 1xx is informational, 2xx successful, 3xx redirection, 4xx client-error responses, and 5xx server-error responses. Redirection also needs method care: 307 and 308 preserve the method, while 303 directs a follow-up retrieval and 301/302 permit historical POST-to-GET behavior. Do not move a write endpoint by assuming every redirecting client will resend its original method and body.

## 4.1.1.4 Construct an application decision before a web server

We first implement the resource decisions independently of socket handling or a framework. `API.documents` maps a resource name to its one-field representation. `API.jobs` remembers accepted submissions. These dictionaries last only for this Python process; they provide neither persistence nor concurrent-writer coordination.

The replacement branch needs to remember whether the name already existed before assignment:

```python
created = name not in self.documents
self.documents[name] = {'title': value['title']}
```

For absent `guide`, `created` is True and assignment creates it; the response is 201. The next identical call finds it present, assigns the same state, and returns 200. Equal resulting state does not require equal status codes. The deletion branch likewise leaves Guide absent after both requests, even though the second returns 404. [4.1.2](README.md#topic-4-1-2) develops that distinction into a retry contract.

The response helper encodes the representation as UTF-8 bytes and measures the encoded length. HEAD returns the metadata that our GET would produce, including that length, but suppresses the body. Content-Length for HEAD can describe the GET representation; zero actual HEAD-body bytes do not require it to be zero. A 204 response omits Content-Length here because that field is prohibited on 204 responses.

Save `methods.py` and run `python methods.py`. The self-contained example uses only Python's standard library and was executed with CPython 3.13.11. It takes already-parsed Python values and returns `(status, headers, body_bytes)`. It is an executable application model, not an HTTP parser or listening server. Parsing request bodies, path decoding, authentication, authorization, request limits, concurrency, and durable queues belong to a real HTTP adapter and service implementation; they are not supplied by this function.

```python file=methods.py
import json


def response(status, value=None, headers=None, head=False):
    body = b'' if value is None else json.dumps(value,sort_keys=True).encode('utf-8')
    fields = dict(headers or {})
    if status != 204:
        fields['Content-Length'] = str(len(body))
        if value is not None:
            fields['Content-Type'] = 'application/json'
    return status,fields,b'' if head else body


class API:
    def __init__(self):
        self.documents = {}
        self.jobs = {}

    def handle(self,method,path,value=None):
        if path == '/jobs':
            if method != 'POST':
                return response(405,{'error':'method_not_allowed'},{'Allow':'POST'},head=method=='HEAD')
            if not isinstance(value,dict) or set(value) != {'document'}:
                return response(400,{'error':'document_required'})
            if not isinstance(value['document'],str) or value['document'] not in self.documents:
                return response(404,{'error':'document_missing'})
            job = str(len(self.jobs)+1)
            self.jobs[job] = {'document':value['document'],'state':'queued'}
            return response(202,{'job':job,'state':'queued'}, {'Location':'/jobs/'+job})
        if path.startswith('/jobs/') and method in ('GET','HEAD'):
            job = self.jobs.get(path[len('/jobs/'):])
            return response(200 if job else 404,job or {'error':'job_missing'},head=method=='HEAD')
        if not path.startswith('/documents/') or not path[len('/documents/'):]:
            return response(404,{'error':'route_missing'},head=method=='HEAD')
        name = path[len('/documents/'):]
        allow = {'Allow':'GET, HEAD, PUT, DELETE, OPTIONS'}
        if method == 'OPTIONS':
            return response(204,headers=allow)
        if method not in ('GET','HEAD','PUT','DELETE'):
            return response(405,{'error':'method_not_allowed'},allow)
        if method == 'PUT':
            if not isinstance(value,dict) or set(value) != {'title'} or not isinstance(value['title'],str) or not value['title'].strip():
                return response(422,{'error':'nonempty_title_required'})
            created = name not in self.documents
            self.documents[name] = {'title':value['title']}
            return response(201 if created else 200,self.documents[name],{'Location':path} if created else {})
        if name not in self.documents:
            return response(404,{'error':'document_missing'},head=method=='HEAD')
        if method == 'DELETE':
            del self.documents[name]
            return response(204)
        return response(200,self.documents[name],head=method=='HEAD')


if __name__ == '__main__':
    api = API()
    assert api.handle('HEAD','/jobs')[0] == 405 and api.handle('HEAD','/jobs')[2] == b''
    assert api.handle('GET','/documents/guide')[0] == 404
    assert api.handle('PUT','/documents/guide',{'title':''})[0] == 422
    assert api.handle('PUT','/documents/guide',{'title':'Guide'})[0] == 201
    assert api.handle('PUT','/documents/guide',{'title':'Guide'})[0] == 200
    get = api.handle('GET','/documents/guide')
    head = api.handle('HEAD','/documents/guide')
    assert get[:2] == head[:2] and head[2] == b'' and len(get[2]) == int(head[1]['Content-Length'])
    assert api.handle('PATCH','/documents/guide',{})[0] == 405
    assert 'PUT' in api.handle('OPTIONS','/documents/guide')[1]['Allow']
    first = api.handle('POST','/jobs',{'document':'guide'})
    second = api.handle('POST','/jobs',{'document':'guide'})
    assert first[0] == second[0] == 202 and len(api.jobs) == 2
    assert api.handle('GET',first[1]['Location'])[0] == 200
    assert api.handle('DELETE','/documents/guide')[0] == 204
    assert api.handle('DELETE','/documents/guide')[0] == 404
    print('methods: replacement, HEAD metadata, 405/Allow, two POST jobs, repeated DELETE verified')
```

The executed checks create then replace Guide, compare GET and HEAD metadata, reject PATCH with 405 and Allow, create two distinct queued jobs from repeated POST, read one job, and observe 204 then 404 on repeated DELETE. A focused check also verifies that a HEAD rejected with 405 has no response body; HEAD suppression applies to error responses as well as successful retrievals. No processing worker runs, so the jobs remain queued. This establishes the model's decisions, not browser, proxy, or framework behavior.

## 4.1.1.5 Try the boundary that status codes cannot settle

A job status request returns 200 with `{"state":"failed"}`. A client retries POST because it interprets every failed job as a failed HTTP exchange. What goes wrong, and what should it do instead?

**Explanation:** the status retrieval succeeded. The job's failure is application state and may have its own retry operation, cost, or authorization policy. Repeating submission creates another job in our current model. The client must follow the documented job workflow rather than infer a new submission instruction from the word failed.

For a second exercise, add a `language` field to the writable document representation. What should an old PUT containing only title mean? **Solution reasoning:** decide whether the older representation contract supplies a default, whether it addresses a different version, or whether omission is rejected. Silently retaining an old language turns a purported full replacement into an undocumented partial update. Test creation, replacement, repeated replacement, and invalid omission against the chosen contract before exposing it to clients.

A method tells other participants what kind of action the client intended. A status tells them what the server can truthfully report at that boundary; neither can compensate for a hidden business operation.

## Sources

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html) — June 2022; resources and representations, safe and idempotent methods, HEAD/204 content rules, status codes, and redirects.
- [RFC 5789: PATCH Method for HTTP](https://www.rfc-editor.org/rfc/rfc5789.html) — March 2010; modification semantics and PATCH's lack of an inherent idempotence guarantee.
- [RFC 7396: JSON Merge Patch](https://www.rfc-editor.org/rfc/rfc7396.html) — October 2014; the specific patch format and null-as-removal behavior.
- [RFC 6585: Additional HTTP Status Codes](https://www.rfc-editor.org/rfc/rfc6585.html) — April 2012; 429 Too Many Requests and its optional Retry-After field.

Verified on: 2026-12-12

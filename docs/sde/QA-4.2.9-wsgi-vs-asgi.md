<a id="topic-4-2-9"></a>
# 4.2.9 WSGI vs ASGI

The deployment starts successfully, but the first request to the FastAPI application fails with a callable-argument error. A server expecting a synchronous two-argument application was given an asynchronous three-argument application. Changing the URL or HTTP version cannot repair a disagreement inside the Python server boundary.

Our hypothetical document service needs to identify that boundary before choosing workers. This page covers [4.2.9](README.md#topic-4-2-9). Use [4.1.7](QA-4.1.7-http-1-1-vs-http-2.md#topic-4-1-7) to distinguish network framing and [4.2.3](QA-4.2.3-fastapi-lifespan-and-middleware.md#topic-4-2-3) for application events and resource ownership.

## 4.2.9.1 Locate the interface inside the server

The Web Server Gateway Interface, WSGI, and Asynchronous Server Gateway Interface, ASGI, describe how a Python server calls an application. They do not replace HTTP or determine whether the browser used HTTP/1.1 or HTTP/2. A protocol server accepts connections, parses network messages, and translates them into the selected application interface.

```text
client HTTP bytes -> protocol server -> WSGI or ASGI
                                           |
                                      framework
                                           |
                                    business operation
```

Gunicorn, Uvicorn, Django, and FastAPI occupy different parts of this picture. A server or worker supplies an interface host; a framework supplies an application callable. Django can expose WSGI or ASGI applications under its documented behavior. FastAPI exposes ASGI. A compatible worker/adapter is required; the fact that all objects are Python callables does not make their calling contracts identical.

The same HTTP request can reach a WSGI application through a suitable server or an ASGI application through another suitable server. Conversely, an ASGI HTTP/2 server creates distinct request scopes for multiple requests on one multiplexed connection. Do not equate “one ASGI scope” with “one TCP connection” for every protocol.

## 4.2.9.2 Build the synchronous request/response contract

A WSGI application has the familiar shape:

```python
def application(environ, start_response):
    start_response('200 OK', [('Content-Type', 'text/plain')])
    return [b'GUIDE']
```

This construction fragment shows the interface, not the complete example below. environ is a mapping of request/server information, including an input stream under wsgi.input. start_response supplies a status string and response header pairs. The returned iterable yields body bytes. An ordinary Python string is not the required byte body, and a dictionary is not automatically a JSON response.

An iterable can stream several chunks; WSGI is not restricted to building the whole response in memory before returning it. The server iterates the result and must call its close method when present, including relevant early-termination paths. A generator's finally block can therefore release a resource when iteration finishes or is explicitly closed. Its first yield does not establish a network packet or browser rendering boundary.

The fixture reads the declared, bounded input length, uppercases ping, starts a 200 response with length four, and yields PI then NG. It rejects an oversized declared body and a short body under this narrow input contract. The server remains responsible for HTTP framing and complete request normalization; this is not a general HTTP parser.

WSGI's synchronous application interface does not mean a server can handle only one request globally. A host can provide multiple workers, threads, or supported alternative execution models. It does mean this callable/iterable contract lacks ASGI's bidirectional awaitable event interface. Native WebSocket events and application lifespan are not defined by WSGI itself. A worker blocked on slow synchronous input/output consumes capacity according to that server's execution model.

## 4.2.9.3 Build an event-driven application call

ASGI 3 uses an asynchronous callable receiving scope, receive, and send. scope describes the current protocol interaction; receive awaits an incoming event; send awaits delivery of an outgoing application event to the server. HTTP and WebSocket have distinct sub-protocol event types, and lifespan has its own startup/shutdown messages.

For HTTP, `http.request` events can deliver several body fragments. more_body=True says more request-body data follows. The application must keep receiving until the last fragment rather than parse the first fragment as a complete JSON document. Our test splits ping into pi and ng and only then performs the operation.

The response begins with `http.response.start`, whose status is an integer and whose header pairs are bytes. One or more `http.response.body` events carry bytes; more_body=False ends the response body under the normal contract. The fixture emits two response chunks to make that state visible:

```text
receive: request pi, more=True
receive: request ng, more=False
send:    response start, status=200
send:    body PI, more=True
send:    body NG, more=False
```

await send is a protocol/application scheduling boundary. It does not acknowledge that the remote user consumed the bytes, and server/proxy buffering still affects delivery. An application also needs its own bounds: our accumulator refuses more than 4,096 body bytes. Server admission, transport buffers, and real upload policies remain separate concerns.

The scope's ASGI version, HTTP sub-specification version, and http_version name different contracts. In the fixture they are 3.0, 2.5, and 1.1 respectively. That combination is not a contradiction: it means a version-3 application call with a supported HTTP event contract carrying an HTTP/1.1 request.

## 4.2.9.4 Handle ending without inventing a completed operation

The application can receive `http.disconnect` while waiting for request data. Our test sends pi and then disconnect rather than a final ng. The application returns without emitting a successful response and still runs cleanup. It must not treat the partial body as a completed command.

An attempted send after closure can also raise a server-specific subclass of OSError under the applicable ASGI contract. Notification and send failure need not occur in one convenient universal order across real servers. Arrange cleanup in finally, propagate or intentionally handle the failure, and keep business commit/retry semantics separate from transport delivery.

Our send-failure check deliberately injects OSError through the send callable. It verifies cleanup under that failure, not actual socket cancellation or a provider stopping generation. For a long-running operation, disconnect observation also requires the framework/application to monitor the relevant receive/send path. Merely choosing ASGI does not interrupt arbitrary blocking code.

WSGI-to-ASGI adapters can host synchronous applications through a compatible bridge, typically involving thread execution for the synchronous portion. They do not automatically turn blocking database calls into nonblocking I/O or add a WebSocket protocol to a WSGI application. Likewise, running an async Django view under a WSGI adaptation does not provide the same long-lived execution model as an appropriately configured ASGI deployment.

## 4.2.9.5 Execute the two contracts directly

Save `gateway_lab.py` and run `python gateway_lab.py`. It uses only the standard library and was executed with CPython 3.13.11. wsgiref.validate checks the WSGI exchange; setup_testing_defaults supplies a test environment that the script completes with its body metadata. This reference utility is not the production server for the service.

The ASGI half uses asyncio.Queue as a deterministic receive source and a capturing send callable. It implements only HTTP, not WebSocket or lifespan. Its trace list is a test extension in scope, not a required ASGI field. Every queued message has a stated role, so the disconnect test does not depend on a sleep or race.

```python file=gateway_lab.py
import asyncio
import io
from wsgiref.util import setup_testing_defaults
from wsgiref.validate import validator

wsgi_closed = []


def wsgi_app(environ,start_response):
    length = int(environ.get('CONTENT_LENGTH') or 0)
    if not 0<=length<=4096:
        start_response('413 Content Too Large',[('Content-Type','text/plain'),('Content-Length','0')])
        return []
    body = environ['wsgi.input'].read(length).upper()
    if len(body)!=length:
        start_response('400 Bad Request',[('Content-Type','text/plain'),('Content-Length','0')])
        return []
    start_response('200 OK',[('Content-Type','text/plain'),('Content-Length',str(len(body)))])
    def chunks():
        try:
            yield body[:2]
            yield body[2:]
        finally:
            wsgi_closed.append(True)
    return chunks()


async def asgi_app(scope,receive,send):
    if scope['type']!='http':
        raise NotImplementedError('fixture implements HTTP only')
    events = scope['fixture_events']
    body = bytearray()
    try:
        while True:
            message = await receive()
            if message['type']=='http.disconnect':
                events.append('disconnect')
                return
            assert message['type']=='http.request'
            part = message.get('body',b'')
            if len(body)+len(part)>4096:
                await send({'type':'http.response.start','status':413,'headers':[]})
                await send({'type':'http.response.body','body':b''})
                return
            body.extend(part)
            if not message.get('more_body',False):
                break
        output = bytes(body).upper()
        await send({'type':'http.response.start','status':200,'headers':[(b'content-type',b'text/plain'),(b'content-length',str(len(output)).encode())]})
        await send({'type':'http.response.body','body':output[:2],'more_body':True})
        await send({'type':'http.response.body','body':output[2:],'more_body':False})
    finally:
        events.append('cleanup')


def wsgi_call():
    environ = {}
    setup_testing_defaults(environ)
    environ.update(REQUEST_METHOD='POST',PATH_INFO='/documents',QUERY_STRING='',CONTENT_LENGTH='4')
    environ['wsgi.input'] = io.BytesIO(b'ping')
    started = []
    def start(status,headers,exc_info=None):
        started.append((status,headers))
    result = validator(wsgi_app)(environ,start)
    try:
        chunks = list(result)
    finally:
        result.close()
    assert started[0][0]=='200 OK' and chunks==[b'PI',b'NG']
    assert wsgi_closed==[True]
    environ['wsgi.input'] = io.BytesIO(b'ping')
    partial = validator(wsgi_app)(environ,start)
    assert next(partial)==b'PI'
    partial.close()
    assert wsgi_closed==[True,True]
    for data,length,status in [(b'pi','4','400 Bad Request'),(b'','4097','413 Content Too Large')]:
        environ['wsgi.input'] = io.BytesIO(data)
        environ['CONTENT_LENGTH'] = length
        rejected = validator(wsgi_app)(environ,start)
        try:
            assert list(rejected)==[] and started[-1][0]==status
        finally:
            rejected.close()
    print('WSGI validated response/byte iterable/close; short and oversized bodies rejected')


async def asgi_call(messages,fail_send=False):
    inbox = asyncio.Queue()
    for message in messages:
        inbox.put_nowait(message)
    trace,sent = [],[]
    scope = {'type':'http','asgi':{'version':'3.0','spec_version':'2.5'},'http_version':'1.1',
        'method':'POST','scheme':'http','path':'/documents','raw_path':b'/documents',
        'query_string':b'','root_path':'','headers':[], 'fixture_events':trace}
    async def send(message):
        if fail_send and message['type']=='http.response.body':
            raise OSError('simulated closed connection')
        sent.append(message)
    try:
        await asgi_app(scope,inbox.get,send)
    except OSError:
        assert fail_send and trace==['cleanup']
        return 'send-failed'
    assert trace[-1]=='cleanup'
    return sent,trace


if __name__ == '__main__':
    wsgi_call()
    pieces = [{'type':'http.request','body':b'pi','more_body':True},
              {'type':'http.request','body':b'ng','more_body':False}]
    sent,trace = asyncio.run(asgi_call(pieces))
    assert sent[0]['status']==200
    assert b''.join(e.get('body',b'') for e in sent[1:])==b'PING'
    assert sent[-1]['more_body'] is False
    sent,trace = asyncio.run(asgi_call([pieces[0],{'type':'http.disconnect'}]))
    assert sent==[] and trace==['disconnect','cleanup']
    assert asyncio.run(asgi_call(pieces,fail_send=True))=='send-failed'
    sent,trace = asyncio.run(asgi_call([{'type':'http.request','body':b'x'*4097}]))
    assert sent[0]['status']==413 and trace==['cleanup']
    print('ASGI request chunks; response events; disconnect; simulated send failure cleanup verified')
```

The executed WSGI test validated response start, two byte chunks, and generator cleanup both after normal iteration and after explicit early close. The ASGI tests reconstructed PING from two incoming fragments, emitted response start/body events in order, cleaned up after an incomplete request's disconnect, and cleaned up after a simulated send failure. Both interfaces also rejected the oversized-body case, and the WSGI validator checked the short-body error response. The ASGI bound is checked before extending the accumulator. No network server, concurrent-load comparison, or actual disconnect timing was measured.

## 4.2.9.6 Try changing the wrong protocol

The default Gunicorn synchronous worker calls a FastAPI object with environ and start_response. Would enabling HTTP/2 at the frontend fix the application? **Explanation:** no. The Python callable still has the wrong interface. Select an ASGI-capable worker/host or a deliberately compatible adapter; HTTP framing on a different hop cannot supply missing receive/send arguments.

For a second exercise, place a blocking database call inside an async ASGI callable. Does the async declaration let another request progress during that call? **Solution reasoning:** only when execution actually yields appropriately. Use a supported async client or a bounded, correctly owned sync adapter where appropriate. Test waiting/concurrency under the actual stack; do not infer it from a function signature or from one successful event trace.

An application interface states how control and data move between Python components. Match that contract first, then reason separately about the wire protocol, execution resources, and business outcome.

## Sources

- [PEP 3333: Python Web Server Gateway Interface](https://peps.python.org/pep-3333/) — WSGI callable, environ, response start, byte iterables, and close obligations.
- [ASGI 3.0: Main specification](https://asgi.readthedocs.io/en/latest/specs/main.html) — asynchronous application contract, scopes, protocol events, and interoperability boundaries.
- [ASGI HTTP/WebSocket sub-specification 2.5](https://asgi.readthedocs.io/en/latest/specs/www.html) — per-request HTTP scopes, fragmented bodies, response events, disconnects, and closed-send behavior.
- [Python 3.13: wsgiref](https://docs.python.org/3.13/library/wsgiref.html) — validator and test-environment utilities used by the executed example.

Verified on: 2026-12-13

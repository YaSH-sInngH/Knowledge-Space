<a id="topic-5-3-2"></a>
# 5.3.2 Reverse proxy

Guide's clients know one address, but the application behind it keeps moving. A deployment replaces a process; a second process is added; the internal document route changes. Asking every client to discover those changes would turn an internal deployment into a public migration. We need a stable entry point that receives a request and makes a separate request to the selected application.

[5.3.1](QA-5.3.1-l4-vs-l7-load-balancers-and-balancing-algorithms.md#topic-5-3-1) explained how to choose a backend. Here we examine what it means to stand between that backend and its caller.

## 5.3.2.1 One public address, two conversations

A **reverse proxy** accepts requests on behalf of servers. A forward proxy acts on behalf of clients, such as a company proxy through which employees reach external sites. The distinction concerns whose access is mediated. A reverse proxy can also balance load, but forwarding and selecting among servers are separate responsibilities.

Call the application the **upstream**, because the proxy obtains its response there. The client-facing connection is the downstream connection. These names describe the proxy's perspective, not physical geography.

```text
client -> public proxy -> private Guide application
       <-              <-
```

For Guide, `/api/documents/7` at the public edge becomes `/documents/7` upstream. This is an explicit route translation, not a string replacement to apply to every possible URL. An accidental removal of `/api/` from the middle of a path could select the wrong resource. Mature proxy configuration has precise URI replacement rules; trailing slashes and encoded paths deserve configuration tests.

The two conversations also have different transport properties. If the edge terminates Transport Layer Security, which encrypts and authenticates a connection, it sees decrypted requests. The edge-to-application hop needs its own encryption decision. Encryption on the first hop does not imply encryption on the second.

## 5.3.2.2 Forwarding information creates a trust boundary

Our application would otherwise see the proxy's network address as its peer. A forwarding header can carry the original address. But a caller can send that header too. If Guide treats any supplied address as authoritative, an attacker can choose the apparent source of audit records or address-based limits.

In this single-proxy experiment, the edge discards the supplied value and writes its observed peer address. The application would trust such metadata only when the connection comes from an authorized proxy. In a real multi-proxy chain, specify which peers are trusted and how they extend or replace the chain. Merely choosing a standard header does not authenticate its contents.

This lab uses `X-Forwarded-For` for a readable observation. The standardized `Forwarded` field addresses the same information-loss problem with a defined syntax. Neither is a credential, and neither should replace the tenant authorization taught in [4.9.1](QA-4.9.1-object-level-and-tenant-authorization.md#topic-4-9-1).

## 5.3.2.3 Build a deliberately narrow forwarding experiment

We want to observe three things: a successful route translation, rejection of an unknown route, and replacement of a forged forwarding value. Python 3.13's standard library is enough for a loopback experiment. It is not a production reverse-proxy implementation.

First fix the destination in server-owned configuration. Accepting an arbitrary destination from the caller would let the caller make the proxy contact unintended hosts. The core forwarding fragment is:

```python
upstream = HTTPConnection('127.0.0.1', origin_port, timeout=2)
upstream.request('GET', '/documents/7', headers={
    'X-Forwarded-For': self.client_address[0]})
```

`origin_port` remembers the port assigned to our local origin. `self.client_address[0]` is the observed address, so a client-supplied `203.0.113.9` never enters the outgoing header. `HTTPConnection` creates the separate upstream conversation; `request` sends its method, path, and selected headers.

Next obtain the response and bound how much we retain:

```python
response = upstream.getresponse()
body = response.read(4097)
if len(body) > 4096:
    raise ValueError('response too large')
```

The extra byte distinguishes an allowed 4096-byte body from an oversized body. This is full buffering: no response body reaches the client until the read finishes. It makes this tiny fixture easy to reason about but would delay incremental model output. A production streaming route needs bounded buffers, downstream cancellation, and timeouts appropriate to pauses between chunks as well as an overall deadline. A socket timeout is not automatically an end-to-end deadline.

Here is the complete reference. Save it as `proxy_trace.py` and run `python proxy_trace.py`; it binds only loopback interfaces and uses temporary ports. `serving` is a context manager: entering starts a background server thread, and leaving stops the server even after a failed assertion. The nested contexts keep both servers alive during the request.

Runnable file: [proxy_trace.py](code/5.3.2/proxy_trace.py). Run from `docs/sde` with `python code/5.3.2/proxy_trace.py`. The complete file is reproduced below.

```python file=proxy_trace.py
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import socket

class Quiet(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, body):
        self.send_response(status)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

@contextmanager
def serving(handler):
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

class Origin(Quiet):
    def do_GET(self):
        if self.path != '/documents/7':
            self.reply(404, b'not found')
            return
        peer = self.headers.get('X-Forwarded-For', '')
        self.reply(200, f'Acme document 7; peer={peer}'.encode())

def proxy_handler(origin_port):
    class Proxy(Quiet):
        def do_GET(self):
            if self.path != '/api/documents/7':
                self.reply(404, b'no route')
                return
            upstream = HTTPConnection('127.0.0.1', origin_port, timeout=2)
            try:
                upstream.request('GET', '/documents/7', headers={
                    'X-Forwarded-For': self.client_address[0]})
                response = upstream.getresponse()
                body = response.read(4097)
                if len(body) > 4096:
                    raise ValueError('response too large')
                status = response.status
            except (OSError, HTTPException, ValueError):
                status, body = 502, b'upstream failure'
            finally:
                upstream.close()
            self.reply(status, body)
    return Proxy

with serving(Origin) as origin:
    with serving(proxy_handler(origin)) as edge:
        client = HTTPConnection('127.0.0.1', edge, timeout=3)
        client.request('GET', '/api/documents/7', headers={
            'X-Forwarded-For': '203.0.113.9'})
        response = client.getresponse()
        assert response.status == 200
        assert response.read() == b'Acme document 7; peer=127.0.0.1'
        client.close()
        client = HTTPConnection('127.0.0.1', edge, timeout=3)
        client.request('GET', '/missing')
        response = client.getresponse()
        assert response.status == 404 and response.read() == b'no route'
        client.close()
# A bound but non-listening socket gives a refused upstream connection.
with socket.socket() as unavailable:
    unavailable.bind(('127.0.0.1', 0))
    with serving(proxy_handler(unavailable.getsockname()[1])) as edge:
        client = HTTPConnection('127.0.0.1', edge, timeout=3)
        client.request('GET', '/api/documents/7')
        response = client.getresponse()
        assert response.status == 502 and response.read() == b'upstream failure'
        client.close()
print('forwarding, route rejection, header replacement, upstream failure passed')
```


The origin receives `/documents/7`, observes `127.0.0.1`, and returns the Acme body. The proxy preserves the origin's status for that finite response. `/missing` never reaches the origin. These assertions, including the refused-upstream 502 case, were executed with Python 3.13.11. The fixture supports only its fixed GET route; it does not implement general header forwarding, authentication, TLS, HTTP/2, arbitrary bodies, or production request parsing.

An upstream transport failure becomes HTTP 502, meaning the gateway could not obtain a usable upstream response. HTTP 504 specifically describes an upstream timeout; this deliberately small fixture groups transport failures under 502. A production edge should classify those failures deliberately. It should not turn an application's ordinary 404, meaning resource not found, into a transport failure.

## 5.3.2.4 When forwarding changes failure behavior

Suppose Guide accepts an upload but the connection fails before its reply arrives. Retrying at the proxy can repeat an accepted operation. The proxy cannot infer nonexecution from a missing response. Retry policy therefore depends on operation semantics and the application's retained request identity, not just on a transport error.

Buffering introduces a different cost. Reading a whole upload before contacting the application can protect it from a slow sender, but consumes edge storage and delays application processing. Disabling buffering reduces that delay while making the upstream live with the sender's pace. There is no universal setting for both small JSON requests and streamed model answers.

Try changing the fixture to copy the incoming forwarding header. Predict the assertion that fails before running it. The origin would see `203.0.113.9`, so the peer assertion fails: copying a value preserved bytes while destroying the intended trust property. For a second exercise, explain why the same experiment cannot establish that retries are safe for uploads. It sends only GET requests and has no durable acceptance or request-identity mechanism; that guarantee belongs to a different layer.

A reverse proxy gives the service a stable face while its internals move. Its harder responsibility is preserving the meaning of identity, failure, and timing across two separate conversations.

## Sources

- [NGINX HTTP proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html) — URI forwarding, buffering, timeout and retry configuration; no NGINX deployment is claimed.
- [Forwarded HTTP Extension, RFC 7239](https://www.rfc-editor.org/rfc/rfc7239.html) — Forwarded information and its security considerations; June 2014.
- [Python 3.13 http.client](https://docs.python.org/3.13/library/http.client.html) — HTTPConnection request and response APIs used by the executed fixture.

- [HTTP Semantics, RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html#name-502-bad-gateway) — gateway failure and timeout status meanings; June 2022.

Verified on: 2026-12-15

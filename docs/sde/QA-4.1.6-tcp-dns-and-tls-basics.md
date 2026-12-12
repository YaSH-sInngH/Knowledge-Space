<a id="topic-4-1-6"></a>
# 4.1.6 TCP, DNS, and TLS basics

A worker cannot fetch Guide. One log says “name not known,” another says “connection refused,” and a third says “certificate verify failed.” Treating all three as HTTP 503 errors sends the investigation to an application handler that may never have received a request.

Our hypothetical service now needs a path from a human-readable name to authenticated application bytes. This page covers [4.1.6](README.md#topic-4-1-6). HTTP meaning comes from [4.1.1](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1), and uncertain outcomes from [4.1.2](QA-4.1.2-http-idempotency.md#topic-4-1-2) remain relevant below the HTTP boundary too.

## 4.1.6.1 Find an address without confusing it with identity

The Domain Name System, DNS, is a distributed naming system. For a typical service name, an application asks its configured resolver for address information. A recursive resolver can follow the DNS hierarchy to obtain answers from authoritative servers and cache answers according to their rules. The application's operating-system resolution path may first consult local files or other configured naming mechanisms; not every `getaddrinfo` call proves an external DNS query occurred.

Internet Protocol (IP) supplies network addressing; IPv4 and IPv6 are its two deployed address versions. An A record supplies an IPv4 address; an AAAA record supplies an IPv6 address. A CNAME aliases a name to another name rather than directly supplying an address. A name can resolve to several addresses, and clients can try candidates according to their implementation's address-selection policy. “The DNS result” is not always one immutable IP address.

A time to live, TTL, bounds an answer's reuse under DNS caching rules. Changing an authoritative record does not reach into every existing cache or close already-open connections. A connection pool may continue talking to an old endpoint even after a fresh resolution would return a new address. Plan address changes, endpoint overlap, and client connection lifetimes together.

Naming failures differ too. An answer that a name does not exist, a resolver timeout, and a resolver/server failure do not tell the same story. Replacing them with an empty address list conceals the cause. Capture the attempted name, resolution phase, and safe error detail without logging credentials embedded elsewhere in a request.

Resolving an address is not proof that the remote service is the one intended. Routing and name resolution determine where bytes go; the authenticated service identity needs another mechanism. We will deliberately connect to loopback by IP while verifying the name localhost to expose that distinction.

## 4.1.6.2 Ask TCP for an ordered stream, not messages

The Transmission Control Protocol, TCP, supplies an ordered byte stream between endpoints. A socket is the application's interface to such communication; an IP address plus port identifies an endpoint in this context. A listening server accepts connections, while a client initiates a connection toward a listening endpoint.

The usual opening handshake exchanges SYN, SYN-ACK, and ACK segments. SYN synchronizes sequence-number state; ACK acknowledges received sequence space. Sequence numbers and retransmission let TCP reconstruct the ordered stream despite supported loss/reordering conditions. Receiver flow control limits outstanding data according to receiving capacity, while congestion control adjusts sending in response to network conditions. Neither is an application queue limit or a model-provider capacity policy.

The stream has no inherent JSON or HTTP-message boundaries. Sending headers and body in two `sendall` calls does not require two matching reads at the peer. A read may return fewer bytes than requested, and a larger read may combine bytes from several writes. TLS adds its own record processing without making application writes into guaranteed receive boundaries.

Suppose HTTP says the body contains five bytes, GUIDE. The receiver asks for at most two at a time:

```text
expected length: 5
read GU  -> accumulated 2 -> need 3
read ID  -> accumulated 4 -> need 1
read E   -> accumulated 5 -> complete
EOF at 2 -> incomplete body, not a valid five-byte result
```

These chunks are deliberately bounded by the receiver in the experiment; they are not claimed TCP packet boundaries. The mechanism needs `remaining = expected - accumulated` and a loop that makes progress or rejects end-of-stream. A zero-length `recv` result means the stream has ended at that point. Treating it as “try again forever” would hang a truncated response.

`sendall` attempts to send all the supplied bytes or raises an error. Its success does not mean the remote application committed a purchase. A TCP acknowledgment concerns transport receipt, not a database transaction, a validated HTTP request, or a completed processing job. This is why retry uncertainty survives even on a reliable transport.

## 4.1.6.3 Authenticate the endpoint before trusting its content

Transport Layer Security, TLS, establishes an authenticated, confidential channel with integrity protection according to the negotiated protocol and trust configuration. HTTPS carries HTTP over a TLS-protected connection. In a typical HTTPS connection, the server presents a certificate and proves possession of its corresponding private key; the client validates the certificate chain against trusted issuers and verifies the expected service identity. A public certificate alone is not a secret password proving possession of that key.

Trust and identity are separate checks. A certificate issued by a trusted authority for another hostname should not authenticate the requested service. A certificate for the right hostname from an untrusted issuer should not pass the normal public trust policy. Certificate validity periods and appropriate identity entries also matter. The expected identity comes from the client's intended service, not from a hostname the peer volunteers after connection.

Our experiment creates a short-lived self-signed certificate containing a subject alternative name for localhost. We explicitly trust that certificate only in a fixture-specific client context. This avoids disabling verification while keeping the experiment independent of public certificate issuance. The default client context, which has no reason to trust our new fixture certificate, must reject it. The explicitly trusting client must still reject `wrong.invalid` because that name is absent from the certificate.

Server Name Indication, SNI, lets a TLS client indicate the desired server name during the handshake, helping a shared endpoint select configuration and a certificate. This is not itself hostname verification. Application-Layer Protocol Negotiation, ALPN, negotiates which application protocol to carry, such as h2 or http/1.1. An HTTP Host field or HTTP/2 authority arrives at the application layer and has its own routing role; choosing an IP does not replace all those names with the IP string.

TLS 1.3 establishes traffic secrets and protects application records, but it does not authorize the user to read Guide. Mutual TLS, where clients also authenticate with certificates, adds another identity mechanism, still requiring application authorization. TLS also does not remove secrets from endpoint logs or protect plaintext after a reverse proxy terminates TLS unless the next hop has its own protection.

A TLS 1.3 early-data facility can send application data before the full handshake completes under applicable resumption rules, but early data has replay risks. Do not treat transport resumption as permission to replay an unsafe purchase. Application operation identity and replay-aware endpoint policy remain necessary. This experiment does not enable early data or measure resumption.

## 4.1.6.4 Construct the read and the trust context

First make stream completion explicit. This partial fragment accumulates bytes until the declared body length is reached:

```python
while len(result) < size:
    part = connection.recv(min(2, size-len(result)))
    if not part:
        raise EOFError('connection ended before body was complete')
    result.extend(part)
```

`result` is a mutable bytearray. `extend` adds the new bytes; each successful iteration reduces the remaining count. The two-byte cap makes the small trace observable without relying on packet timing. A real HTTP client must implement the full message-framing rules, including responses whose length is determined differently; this helper covers only our fixed Content-Length case.

Next configure the client's trust rather than suppressing checks:

```python
context = ssl.create_default_context(cafile=str(cert))
with context.wrap_socket(raw, server_hostname='localhost') as secure:
    ...
```

This construction fragment wraps an already-connected TCP socket. The context trusts the fixture's certificate file and retains certificate and hostname verification. `server_hostname` supplies the intended service identity and enables appropriate name signaling. In our setup, the TCP destination remains `127.0.0.1`; changing the verification name to `wrong.invalid` must fail even though the destination address is unchanged.

The complete program offers h2 and http/1.1 from the client while the server supports only http/1.1. The negotiated result must therefore be http/1.1, after which both sides actually exchange an HTTP/1.1 request and response. ALPN naming a protocol would not make arbitrary subsequent bytes valid for it.

## 4.1.6.5 Execute a trusted and two rejected connections

Save `network_lab.py` and run `python network_lab.py`. The program uses Python's standard library plus the `openssl` command on PATH. It was executed on Linux with CPython 3.13.11 and OpenSSL 3.0.13, and explicitly constrains both peers to TLS 1.3. It generates a temporary key/certificate, starts a loopback listener on an allocated port, and removes the files afterward. This local certificate is not a production certificate-management example.

The server accepts exactly three connections: one successful request and two expected handshake failures. Socket timeouts bound individual fixture operations; they are not a shared end-to-end request deadline. The final socketpair check exercises incomplete-body handling without depending on a real TCP packet-loss event.

```python file=network_lab.py
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile


def recv_exact(connection,size):
    result = bytearray()
    while len(result)<size:
        part = connection.recv(min(2,size-len(result)))
        if not part:
            raise EOFError('connection ended before body was complete')
        result.extend(part)
    return bytes(result)


def read_headers(connection):
    result = bytearray()
    while not result.endswith(b'\r\n\r\n'):
        if len(result)>=4096:
            raise ValueError('fixture header limit exceeded')
        part = connection.recv(1)
        if not part:
            raise EOFError('connection ended inside headers')
        result.extend(part)
    return bytes(result)


def client_context(cafile=None):
    context = ssl.create_default_context(cafile=cafile)
    context.minimum_version = context.maximum_version = ssl.TLSVersion.TLSv1_3
    context.set_alpn_protocols(['h2','http/1.1'])
    return context


def serve(listener,context):
    failures = 0
    for _ in range(3):
        connection,_ = listener.accept()
        connection.settimeout(3)
        try:
            with context.wrap_socket(connection,server_side=True) as secure:
                request = read_headers(secure)
                assert request.startswith(b'GET /documents/guide HTTP/1.1\r\n')
                secure.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 5\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n')
                secure.sendall(b'GUIDE')
        except ssl.SSLError:
            failures += 1  # The two intended client verification failures.
        finally:
            connection.close()
    return failures


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        cert,key = Path(directory)/'cert.pem',Path(directory)/'key.pem'
        result = subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes',
            '-keyout',str(key),'-out',str(cert),'-days','1','-subj','/CN=localhost',
            '-addext','subjectAltName=DNS:localhost','-addext','basicConstraints=critical,CA:TRUE'],
            capture_output=True,text=True,timeout=15)
        if result.returncode:
            raise RuntimeError(result.stderr)
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.minimum_version = server.maximum_version = ssl.TLSVersion.TLSv1_3
        server.load_cert_chain(cert,key)
        server.set_alpn_protocols(['http/1.1'])
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
            listener.bind(('127.0.0.1',0)); listener.listen(); listener.settimeout(5)
            port = listener.getsockname()[1]
            resolved = sorted({r[4][0] for r in socket.getaddrinfo('localhost',port,type=socket.SOCK_STREAM)})
            print('localhost system-resolution candidates:',resolved)
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(serve,listener,server)
                trusted = client_context(str(cert))
                with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
                    with trusted.wrap_socket(raw,server_hostname='localhost') as secure:
                        secure.sendall(b'GET /documents/guide HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n')
                        headers = read_headers(secure)
                        assert headers.startswith(b'HTTP/1.1 200 OK\r\n')
                        length = next(int(line.split(b':',1)[1]) for line in headers.split(b'\r\n') if line.lower().startswith(b'content-length:'))
                        assert recv_exact(secure,length) == b'GUIDE'
                        assert secure.version() == 'TLSv1.3'
                        assert secure.selected_alpn_protocol() == 'http/1.1'
                        print('trusted localhost: TLSv1.3, ALPN http/1.1, complete body GUIDE')
                for context,hostname in [(client_context(),'localhost'),(trusted,'wrong.invalid')]:
                    try:
                        with socket.create_connection(('127.0.0.1',port),timeout=3) as raw:
                            with context.wrap_socket(raw,server_hostname=hostname):
                                raise AssertionError('invalid identity accepted')
                    except ssl.SSLCertVerificationError:
                        print('verification rejected:',hostname)
                assert future.result(timeout=5) == 2
        print(ssl.OPENSSL_VERSION)

    # Exercise an incomplete framed body independently of TLS verification.
    left,right = socket.socketpair()
    with left,right:
        left.sendall(b'AB'); left.shutdown(socket.SHUT_WR)
        try:
            recv_exact(right,5)
        except EOFError:
            print('incomplete body rejected at EOF')
        else:
            raise AssertionError('truncated body accepted')
```

The executed system-name lookup returned loopback address 127.0.0.1 in this environment. That is a local resolution observation, not evidence of an authoritative DNS exchange. The trusted localhost connection negotiated TLSv1.3 and http/1.1, returned status 200, and reconstructed GUIDE from bounded reads. The default-trust localhost attempt and the trusted-but-wrong-name attempt were both rejected with certificate-verification errors. The independent truncated-body check raised EOFError as intended.

## 4.1.6.6 Diagnose the phase before retrying the operation

| Observed failure | Boundary to investigate first | What it does not establish |
|---|---|---|
| Name resolution fails | Resolver configuration, name, cached answers | HTTP handler health |
| Connection refused | Destination address/port and listener | Authentication failure |
| Connection attempt times out | Reachability, filtering, routing, connection budget | A specific server-side cause |
| Certificate validation fails | Trust, service name, validity, certificate chain | Need to disable verification |
| HTTP error response | Application/intermediary response and route | Whether every downstream effect was undone |
| Body ends early | Framing, connection lifetime, upstream failure | A complete application result |

For an exercise, replace the verified service name with the destination IP without adding an IP subject alternative name to the certificate. Should trusting the fixture certificate be enough? **Explanation:** no. An IP identity requires appropriate matching certificate identity; trust alone does not turn a DNS-name certificate into an IP certificate. Keep the intended service name when connecting through a selected address, or issue a certificate that matches the actual identity contract.

For a larger variation, rotate the service address while a worker keeps one connection open. **Solution reasoning:** distinguish a fresh resolution, a fresh TCP connection, and reuse of the old connection. Changing DNS affects future resolution under caching rules, not the already-established stream. An honest experiment records which phase occurred and uses a planned overlap/drain policy rather than asserting that lowering TTL forcibly moves all existing traffic. This variation is not part of the measured local run.

A request travels through naming, transport, authenticated channel establishment, and application interpretation. Diagnose the boundary that failed; a lower layer's successful handshake is never proof that the next layer completed its work.

## Sources

- [RFC 9293: Transmission Control Protocol](https://www.rfc-editor.org/rfc/rfc9293.html) — August 2022; ordered streams, connection establishment, sequencing, acknowledgments, and transport control.
- [RFC 1034: Domain Names—Concepts and Facilities](https://www.rfc-editor.org/rfc/rfc1034.html) — November 1987; DNS hierarchy, aliases, resolution, and caching foundations.
- [RFC 3596: DNS Extensions to Support IP Version 6](https://www.rfc-editor.org/rfc/rfc3596.html) — October 2003; AAAA records and IPv6 address answers.
- [RFC 8446: TLS 1.3](https://www.rfc-editor.org/rfc/rfc8446.html) — August 2018; handshake/channel properties and early-data replay qualifications.
- [RFC 9525: Service Identity in TLS](https://www.rfc-editor.org/rfc/rfc9525.html) — November 2023; intended service identity and certificate-name verification.
- [Python 3.13: socket](https://docs.python.org/3.13/library/socket.html) and [Python 3.13: ssl](https://docs.python.org/3.13/library/ssl.html) — the exact resolution, socket, verification-context, and ALPN APIs used by the experiment.
- [OpenSSL 3.0: openssl-req](https://docs.openssl.org/3.0/man1/openssl-req/) — certificate generation and subject-alternative-name extensions used in the disposable fixture.

Verified on: 2026-12-12

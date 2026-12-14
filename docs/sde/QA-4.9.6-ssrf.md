<a id="topic-4-9-6"></a>
# 4.9.6 SSRF

Acme lets Alice import Guide from a URL. The server can reach internal services that Alice's browser cannot. If it fetches an arbitrary supplied address, a document-import feature can become a way to probe or invoke that private network using the server's connectivity and credentials.

This hypothetical importer develops [4.9.6](README.md#topic-4-9-6). Server-side request forgery, SSRF, occurs when attacker-influenced destinations cause unintended server requests. The same risk applies to a model's proposed URL: generated arguments are still untrusted selectors. [4.3.6](QA-4.3.6-owasp-top-issues.md#topic-4-3-6) introduced the broader trust-boundary problem.

## 4.9.6.1 Prefer a bounded import capability over a general fetch proxy

Our feature needs downloads from one configured host, downloads.example, over HTTPS port 443. It does not need arbitrary schemes, credentials in URLs, internal IP literals, or alternate ports. Express that narrow product requirement directly. If users need a broad public-web importer, the stronger isolated-fetch architecture and network controls must match that broader exposure; a host allowlist example cannot certify it.

Parse the URL with a known parser, then compare the parsed hostname exactly. A substring test can accept downloads.example.evil. Userinfo can make a URL visually misleading. The fixture rejects credentials, fragments, control characters, non-ASCII URL text, non-HTTPS schemes, and other ports. This is an intentionally narrow accepted spelling policy, not a universal URL canonicalizer. The parser is not itself a security validator.

## 4.9.6.2 Validate where the allowed name actually resolves

A permitted name can resolve to a loopback, link-local, private, or other non-public destination. Loopback reaches the calling host; link-local addresses can expose environment-specific services, including metadata endpoints on some deployments. Resolve the permitted name through the trusted network path and classify all returned addresses. The code rejects empty resolution and mixed public/private answer sets, rather than checking only the first convenient answer.

```python
addresses = [ipaddress.ip_address(value) for value in resolve(parts.hostname)]
if not addresses or any(not address.is_global for address in addresses):
    raise ValueError('non-public or absent resolution')
```

This partial fragment uses Python 3.13 address classification. Its exact special-address handling is version-sensitive; verify the deployed runtime. For a synthetic answer containing one public address and 10.0.0.1, any finds the non-global member and rejects the plan. A public classification does not establish that a destination is a safe business service; the exact host restriction remains independently necessary.

## 4.9.6.3 Connect to the address that was checked

DNS rebinding changes an answer between validation and connection. Checking a name once and then handing its URL to a client that resolves it again reopens the boundary. The reference returns a Plan containing the original allowed host and the selected numeric address. A real adapter must dial that checked address while preserving the original hostname for TLS certificate verification and server-name indication, SNI, the TLS mechanism naming the intended server. Disabling certificate checks to make IP pinning work is not a secure solution.

The first script verifies planning only. The adapter below then connects that plan to a numeric socket destination and a verified TLS context. Its controlled tests inspect the actual socket/TLS calls made by the adapter while replacing their network effects. Deployment testing must still verify real routing, certificate validation, IPv4/IPv6 behavior, and connection reuse. Environment proxies or a service mesh may route a request differently from what a Python URL parser suggests.

Disable automatic redirects or revalidate and pin each permitted hop under a bounded redirect count. An allowed host redirecting to an internal address is not permission to fetch it. Do not forward the application's session cookie, Authorization header, cloud credentials, or unrelated proxy credentials to imported destinations.

## 4.9.6.4 Bound the response as well as the address

Restrict egress at the network boundary so the fetch worker cannot contact sensitive internal networks even after an application mistake. Use a low-privilege isolated worker, limited response bytes and decompression, connect/read/overall deadlines, restricted methods, and a declared content policy. A safe destination can still serve an endless or oversized response. Retrieved content also remains untrusted for downstream HTML rendering and model tools.

**Exercise:** Validation resolves the host to a public address; the client resolves again and receives loopback. Which protection failed? **Solution:** The validated decision was not bound to the actual connection. Pin the checked address or use an enforcement layer that makes an equivalent verified routing decision.

**Variation:** The allowed host returns a redirect to another host. **Worked solution:** Stop or validate the next URL from scratch, including scheme, exact destination policy, DNS answers, pinned connection, credentials, hop limit, and total budget. Test redirects to private addresses and same-host DNS changes with a controlled network test environment, not real private services.

## 4.9.6.5 Check the destination plan without fetching

Save `fetch_policy.py` and run `python fetch_policy.py`. This example was executed with CPython 3.13.11. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=fetch_policy.py
from dataclasses import dataclass
import ipaddress
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Plan:
    host: str
    address: str
    port: int
    target: str


def plan(url, resolve):
    if type(url) is not str or len(url)>2048 or not url.isascii() or any(ord(c)<=32 or ord(c)==127 for c in url):
        raise ValueError('invalid URL text')
    parts = urlsplit(url)
    if (parts.scheme != 'https' or parts.hostname != 'downloads.example'
            or parts.username is not None or parts.password is not None
            or parts.fragment or parts.port not in (None,443)):
        raise ValueError('destination not allowed')
    addresses = [ipaddress.ip_address(value) for value in resolve(parts.hostname)]
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError('non-public or absent resolution')
    target = parts.path or '/'
    if parts.query:
        target += '?' + parts.query
    return Plan(parts.hostname, str(addresses[0]), 443, target)


def main():
    public = lambda host: ['8.8.8.8']  # fixture only: no DNS queries or HTTP requests
    p = plan('https://downloads.example/guide.txt',public)
    assert (p.host,p.address,p.port,p.target) == ('downloads.example','8.8.8.8',443,'/guide.txt')
    blocked = ['http://downloads.example/x','https://downloads.example.evil/x',
               'https://user@downloads.example/x','https://127.0.0.1/x',
               'https://downloads.example:8443/x','https://downloads.example/x#fragment',
               'https://downloads.example/\r\nHeader: injected']
    for url in blocked:
        try:
            plan(url,public)
        except ValueError:
            pass
        else:
            raise AssertionError('URL policy bypass')
    for answers in ([], ['127.0.0.1'], ['169.254.169.254'], ['::1'], ['8.8.8.8','10.0.0.1']):
        try:
            plan('https://downloads.example/x',lambda host: answers)
        except ValueError:
            pass
        else:
            raise AssertionError('address policy bypass')
    # The connection adapter must dial p.address; resolving p.host again is unsafe.
    assert p.address != '127.0.0.1'
    print('PASS: scheme/host/port policy, private/mixed DNS refusal, explicit pinned-address plan')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: scheme/host/port policy, private/mixed DNS refusal, explicit pinned-address plan`. Only the standard library is needed. DNS answers are injected fixtures, including a public numeric address that is never contacted. Actual DNS rebinding resistance, TLS, redirect enforcement, proxies, response limits, and network egress remain unverified.

An import URL grants the server a destination capability. Keep its business scope, resolved address, actual connection, and resource budget bound together instead of validating one string and trusting the rest of the network path.

## 4.9.6.6 Bind the plan to an HTTPS connection

Save the following as `pinned_fetch.py` beside the earlier `fetch_policy.py`, then run `python pinned_fetch.py`. Both files use only the standard library. The public entry point is fetch: it calls plan before constructing a connection. The connection factory is a trusted test/deployment dependency, never a caller-selected class.

Start with one approved plan: host downloads.example, address 8.8.8.8, port 443. The adapter constructs a numeric IPv4 socket and connects to `(8.8.8.8,443)`. It does not resolve downloads.example again. An IPv6 plan chooses the IPv6 socket family and its corresponding address tuple. The original hostname remains on HTTPSConnection, so its HTTP Host handling names the intended service.

Next wrap that socket using a default trusted TLS context and `server_hostname=selected.host`. That name drives SNI and hostname verification. The constructor refuses a context with hostname checking disabled or certificate verification weaker than CERT_REQUIRED. Supplying a name without enabling those checks would not establish authenticated TLS. Proxy tunnels are rejected explicitly; the adapter does not read environment proxy settings.

The core connect step, developed before the full reference, is:

```python
raw.connect(destination)
self.sock = self._context.wrap_socket(raw,server_hostname=self.selected.host)
```

Here destination is built from the checked numeric address, while the TLS name comes from the allowed original host. The separate values solve different problems. On connection or wrapping failure, close the owned raw socket and propagate the failure. The enclosing fetch always closes its HTTP connection as well.

Redirects are handled by the outer bounded loop, not silently inside the client. Resolve Location relative to the current approved URL, close the current response connection, then call plan again before creating the next connection. An initial public answer followed by loopback on the next same-host hop is rejected. A redirect naming a private host is rejected before another connection is constructed. At most two redirects are followed.

This narrow adapter uses GET, forwards no application credentials, requests identity encoding, refuses non-identity response compression, and reads at most 8193 bytes to enforce an 8192-byte accepted-body limit. It requires status 200 for a final response. Its two-second socket timeout bounds individual blocking socket operations; it is not a hard overall deadline across DNS, connection, TLS, headers, redirects, and body delivery. A production fetch worker still needs that total budget, header/resource limits, trusted resolver behavior, network egress restrictions, and isolation. Do not turn these controlled tests into a claim of a complete general-purpose web importer.

```python file=pinned_fetch.py
import http.client
import ipaddress
import socket
import ssl
from urllib.parse import urljoin
from unittest.mock import patch
from fetch_policy import plan, Plan


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, selected, context=None):
        context = ssl.create_default_context() if context is None else context
        if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
            raise ValueError('verified TLS context required')
        super().__init__(selected.host,port=selected.port,timeout=2,context=context)
        self.selected = selected

    def connect(self):
        if self._tunnel_host is not None:
            raise ValueError('proxy tunnels are outside this adapter policy')
        address = ipaddress.ip_address(self.selected.address)
        family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
        raw = socket.socket(family,socket.SOCK_STREAM)
        try:
            raw.settimeout(self.timeout)
            destination = (str(address),self.selected.port)
            if address.version == 6:
                destination += (0,0)
            raw.connect(destination)  # numeric socket destination, no hostname DNS lookup
            self.sock = self._context.wrap_socket(raw,server_hostname=self.selected.host)
        except BaseException:
            raw.close()
            raise


def fetch(url, resolve, factory=PinnedHTTPS):
    for hop in range(3):  # at most two redirects
        selected = plan(url,resolve)
        connection = factory(selected)
        try:
            connection.request('GET',selected.target,headers={'Accept-Encoding':'identity'})
            response = connection.getresponse()
            if response.status in {301,302,303,307,308}:
                location = response.getheader('Location')
                if not location or hop == 2:
                    raise ValueError('redirect missing or limit reached')
                url = urljoin('https://' + selected.host + selected.target,location)
                continue  # finally closes this connection; next hop is planned again
            if response.status != 200 or response.getheader('Content-Encoding') not in (None,'identity'):
                raise ValueError('unsupported response')
            body = response.read(8193)
            if len(body)>8192:
                raise ValueError('response too large')
            return body
        finally:
            connection.close()
    raise ValueError('unreachable redirect state')


def main():
    calls=[]
    class Raw:
        def settimeout(self,value): calls.append(('timeout',value))
        def connect(self,address): calls.append(('dial',address))
        def close(self): calls.append(('closed',))
    class Context:
        check_hostname=True
        verify_mode=ssl.CERT_REQUIRED
        def wrap_socket(self,raw,server_hostname):
            calls.append(('tls_name',server_hostname)); return raw
    selected=Plan('downloads.example','8.8.8.8',443,'/guide')
    with patch('socket.socket',return_value=Raw()), patch('socket.getaddrinfo',side_effect=AssertionError('unexpected DNS')):
        connection=PinnedHTTPS(selected,Context());connection.connect();connection.close()
    assert ('dial',('8.8.8.8',443)) in calls and ('tls_name','downloads.example') in calls
    insecure=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);insecure.check_hostname=False
    try:
        PinnedHTTPS(selected,insecure)
    except ValueError:
        pass
    else:
        raise AssertionError('insecure context accepted')
    class Response:
        def __init__(self,status,location=None): self.status=status; self.location=location
        def getheader(self,name): return self.location if name=='Location' else None
        def read(self,limit): return b'Guide'
    plans=[];closed=[];queue=[Response(302,'/next'),Response(200)]
    class Fake:
        def __init__(self,selected): plans.append(selected)
        def request(self,*args,**kwargs): pass
        def getresponse(self): return queue.pop(0)
        def close(self): closed.append(True)
    answers=iter([['8.8.8.8'],['1.1.1.1']])
    assert fetch('https://downloads.example/guide',lambda host:next(answers),Fake)==b'Guide'
    assert [p.address for p in plans]==['8.8.8.8','1.1.1.1'] and len(closed)==2
    queue[:]=[Response(302,'https://127.0.0.1/private')]
    before=len(plans)
    try:
        fetch('https://downloads.example/guide',lambda host:['8.8.8.8'],Fake)
    except ValueError:
        pass
    else:
        raise AssertionError('private redirect followed')
    assert len(plans)==before+1
    queue[:]=[Response(302,'/next')]
    answers=iter([['8.8.8.8'],['127.0.0.1']])
    try:
        fetch('https://downloads.example/guide',lambda host:next(answers),Fake)
    except ValueError:
        pass
    else:
        raise AssertionError('redirect DNS rebinding accepted')
    print('PASS: pinned numeric dial, preserved TLS name, secure context, per-hop redirect validation')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: pinned numeric dial, preserved TLS name, secure context, per-hop redirect validation`. The dial test makes any call to getaddrinfo fail, proving that this adapter's connect path does not re-resolve the hostname in the tested schedule. A socket double captures the numeric address; a TLS-context double captures server_hostname. A real insecure SSLContext is refused. Redirect tests verify new planning on each hop, refusal of a private destination, and refusal of a newly private DNS answer. No external address is contacted and no real TLS handshake occurs. Real certificate rejection, proxy/service-mesh routing, deadline enforcement, and fleet egress controls remain deployment checks.

The security decision reaches the socket only when the checked address and authenticated host survive that final adapter boundary. Keep both values explicit so a later client refactor cannot quietly replace the plan with a fresh unrestricted resolution.

## Sources

- [OWASP: SSRF Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) — allowlists, address checks, DNS and redirect risks, and network controls.
- [Python 3.13: urllib.parse](https://docs.python.org/3.13/library/urllib.parse.html) — URL decomposition and parsing/security qualifications.
- [Python 3.13: http.client](https://docs.python.org/3.13/library/http.client.html), [ssl](https://docs.python.org/3.13/library/ssl.html), and [socket](https://docs.python.org/3.13/library/socket.html) — HTTPS connection hooks, certificate/hostname verification, numeric sockets, and operation timeouts used by the adapter.
- [Python 3.13: ipaddress](https://docs.python.org/3.13/library/ipaddress.html) — global/private address classification, including version-dependent corrections.

Verified on: 2026-12-13

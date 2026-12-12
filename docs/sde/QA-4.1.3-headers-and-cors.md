<a id="topic-4-1-3"></a>
# 4.1.3 Headers and CORS

A browser editor cannot read Guide, while a command-line client receives the document immediately. Both address the same API. An engineer disables authentication, but the browser still refuses to expose the result. The failed assumption is that every access decision belongs to the API's authentication layer.

Our hypothetical editor now runs at a different origin from its API. This page covers [4.1.3](README.md#topic-4-1-3): how metadata describes representations and conditions, how caches depend on that metadata, and why a browser makes an additional response-sharing decision. Prerequisites are [4.1.1](QA-4.1.1-http-methods-and-status-codes.md#topic-4-1-1) and [4.1.2](QA-4.1.2-http-idempotency.md#topic-4-1-2).

## 4.1.3.1 Tell the recipient how to interpret the bytes

A header field carries metadata about a request, response, representation, or connection behavior. Field names are case-insensitive: `Content-Type` and `content-type` name the same HTTP field. Their values follow field-specific rules; that does not make every token or credential case-insensitive. Some fields have list syntax, while others require special handling. Do not combine arbitrary repeated fields with commas, particularly Set-Cookie.

Suppose the editor sends a JSON title update. Content-Type describes the content it actually sent, such as `application/json`. Accept expresses which response media types it can accept. Sending Accept does not change the encoding of the outgoing body. Content-Encoding can describe a transformation such as gzip compression; the recipient decompresses before interpreting the resulting representation using its media type.

Authorization carries credentials under an authentication scheme. It is not a CORS permission field. Location identifies another resource, as with our accepted job receipt. Retry-After describes a suggested delay; a tracing field can identify an attempt for diagnostics. Keep secrets out of logs even when surrounding metadata is useful.

Headers can also carry assertions about versions. An entity tag, or ETag, is a server-supplied validator for a selected representation. It is an opaque value: clients should not infer that its string must be a database integer or content hash. A strong tag supports byte-level representation comparison; a weak tag, prefixed with `W/`, permits a weaker equivalence and cannot satisfy If-Match's strong comparison.

The editor reads Guide with ETag `"doc-7"`. Before saving, it sends `If-Match: "doc-7"`. If another editor has already changed the current representation, the precondition fails with 412 rather than accepting a stale replacement. The precondition must be checked atomically with the write, using a mechanism such as [3.4.5's version predicate](QA-3.4.5-optimistic-locking.md#topic-3-4-5). Reading a version in middleware and later issuing an unconditional UPDATE would reopen the race.

For retrieval, `If-None-Match: "doc-7"` asks whether a cached GET representation still matches. A matching validator can lead to 304 Not Modified, which has no response content; the client reuses its stored representation while updating applicable metadata. A 304 is not an empty JSON document and not a newly generated document body.

## 4.1.3.2 Make the cache's reuse decision explicit

The editor's private document must not accidentally become another tenant's shared cached response. Cache-Control supplies directives, but each directive answers a different question. `no-store` tells caches not to store this exchange's response as governed by caching rules. `no-cache` permits storage but requires successful validation before reuse. `private` prohibits shared-cache storage while allowing a private cache such as a browser's to store it subject to other rules. `max-age` specifies a freshness lifetime in seconds.

For a sensitive document, a deliberate `Cache-Control: no-store` policy can be appropriate. It is not a guarantee that a user cannot save content or that application logs are erased. For a public help document, public caching with a freshness budget may be desirable. The resource's confidentiality and acceptable staleness determine the policy, not a habit of copying the same header everywhere.

Vary adds request-header dimensions to a cache's selection of a reusable response. If a server's response-sharing permission depends on Origin, `Vary: Origin` tells a compliant cache to account for that input. It does not authorize a tenant, encrypt the response, or substitute for choosing a private/no-store policy for protected content. When middleware adds Vary, merge it with existing dimensions instead of overwriting them.

This produces a useful separation: ETag helps validate a representation, Cache-Control governs reuse, Vary helps select the correct variant, and authorization decides who may obtain the resource. No one field supplies the others' properties.

## 4.1.3.3 Identify the browser boundary

An origin is a scheme, host, and port tuple. Two URLs with different paths can share an origin; changing a port makes a different origin even on the same machine. An origin is not the same as a registrable domain or the browser's site concept used by cookie policies.

A page's script is ordinarily restricted from reading arbitrary responses from other origins. Cross-Origin Resource Sharing, or CORS, is the protocol through which an API can allow that response to be exposed to script. The browser sends Origin when required by the fetch rules, and checks the API's Access-Control response fields. A command-line client does not automatically enforce this browser sharing policy.

For our allowed editor, return its exact serialized origin in Access-Control-Allow-Origin. For a credentialed fetch, also return `Access-Control-Allow-Credentials: true`. The client must choose the appropriate credentials mode; permission on the response does not independently cause cookies to be sent. A wildcard allowed origin is not accepted for credentialed response sharing. Cookie SameSite rules and browser privacy restrictions still apply even with valid CORS fields.

Do not reflect arbitrary Origin values while allowing credentials. Compare against a configured set of trusted origins; matching a loose suffix can admit an attacker-controlled host. The special origin string `null`, used by some opaque-origin contexts, is not an invitation to trust every such context.

CORS is not authentication. A nonbrowser client can send or omit Origin without proving any identity. More subtly, preventing a script from reading a response does not necessarily prevent the request's action. Some cross-origin requests can be sent without a preflight. A server must separately enforce authentication, authorization, and protection against cross-site request forgery, or CSRF: an attacker causing a browser to send an unwanted authenticated action. The experiment deliberately uses an unauthenticated public counter to expose this distinction without implementing a real account.

## 4.1.3.4 Explain why one request becomes two

A POST containing `application/json` and Authorization is not a CORS-safelisted request. Safelisting is the standard's narrowly defined set of methods and fields that can avoid a preflight, subject to additional value restrictions. GET, HEAD, and POST are the safelisted methods; request fields and their values must also qualify. For Content-Type, the permitted media-type choices include text/plain, application/x-www-form-urlencoded, and multipart/form-data under the standard's additional value restrictions, rather than application/json. Before this POST, the browser can send an OPTIONS request asking whether its intended method and header names are allowed.

```text
browser -> OPTIONS: origin, requested method/header names
API     -> allowed origin, methods, headers
browser -> actual POST, if preflight permits it
API     -> actual result + response-sharing permission
browser -> expose allowed result to script
```

The preflight carries the intended method in Access-Control-Request-Method and the nonsafelisted header names in Access-Control-Request-Headers. It does not send the actual bearer token as the preflight's Authorization value. The server must allow the required OPTIONS policy evaluation rather than demand the actual request's credentials from that preflight. The subsequent action still needs its own authorization.

Access-Control-Allow-Headers names permitted request headers. Access-Control-Expose-Headers controls which nonsafelisted response headers script may read. These are opposite directions. An API can successfully return ETag on the wire while `response.headers.get('ETag')` yields null because it was not exposed to that script.

An allowed preflight is not enough: the actual response must also pass the CORS check, including error responses the frontend needs to inspect. Otherwise a useful API error can appear to JavaScript only as a fetch failure. Preflight caching can reduce repeated OPTIONS traffic; Access-Control-Max-Age controls a permitted caching interval subject to browser limits. It does not cache the actual job submission result.

## 4.1.3.5 Build the policy, then observe a real browser

The fixture starts two loopback HTTP servers on operating-system-selected ports. One serves a tiny editor page, the other its API. The allowed page uses host `127.0.0.1`; a second visit uses `localhost` on the editor's same port, creating a different origin. Both resolve to local service access in this test, but only one serialized origin is trusted.

The decisive policy condition is this partial fragment:

```python
if self.headers.get('Origin') == self.server.allowed:
    self.send_header('Access-Control-Allow-Origin', self.server.allowed)
    self.send_header('Access-Control-Allow-Credentials', 'true')
```

The full program also sets Vary and explicitly exposes X-Request-ID, our diagnostic response field. It leaves ETag unexposed so the allowed page can observe the difference. The preflight checks the origin, POST method, and requested header-name set. A subset check permits only Content-Type and Authorization; case normalization concerns those field names, not their values.

The served Hypertext Markup Language (HTML) document contains JavaScript. Its async function uses await to wait for each fetch result, and try/catch records a failed fetch without preventing the next test. The object named out accumulates observations; reading a response field through headers.get produces null when that field is not exposed. Python later parses the page's JSON report, turning that null into None.

The page performs three fetches in order: a credential-mode GET, a JSON POST that needs preflight, and a text/plain POST that meets this fixture's safelisted conditions. JavaScript catches fetch failures and records whether each response was exposed. The API separately counts writes so a blocked script result cannot be mistaken for a request that never happened.

Save `cors_lab.py` and run `python cors_lab.py`. The Python code uses only the standard library, tested with CPython 3.13.11 on Linux. It additionally requires installed Google Chrome or Chromium on PATH. The recorded run used Google Chrome 158.0.8127.88; the executable prints its version with each run. Each visit gets a disposable browser profile. The headless launch disables the browser sandbox for this trusted, loopback-only fixture; do not apply that launch configuration to browsing untrusted content. Python's http.server is laboratory infrastructure, not a production web server.

```python file=cors_lab.py
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading


class APIHandler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,status,body=b''):
        self.send_response(status)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Content-Type','application/json')
        self.send_header('Vary','Origin')
        self.send_header('ETag','"doc-1"')
        self.send_header('X-Request-ID','fixture-request')
        if self.headers.get('Origin') == self.server.allowed:
            self.send_header('Access-Control-Allow-Origin',self.server.allowed)
            self.send_header('Access-Control-Allow-Credentials','true')
            self.send_header('Access-Control-Expose-Headers','X-Request-ID')
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        requested = {v.strip().lower() for v in self.headers.get('Access-Control-Request-Headers','').split(',') if v.strip()}
        accepted = self.headers.get('Origin') == self.server.allowed and self.headers.get('Access-Control-Request-Method') == 'POST' and requested <= {'content-type','authorization'}
        self.server.events.append(('OPTIONS',accepted))
        self.send_response(204 if accepted else 403)
        self.send_header('Vary','Origin')
        if accepted:
            self.send_header('Access-Control-Allow-Origin',self.server.allowed)
            self.send_header('Access-Control-Allow-Credentials','true')
            self.send_header('Access-Control-Allow-Methods','POST')
            self.send_header('Access-Control-Allow-Headers','Content-Type, Authorization')
        self.end_headers()

    def do_GET(self):
        self.reply(200,b'{"title":"Guide"}')

    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length','0')))
        # Deliberately public mutation: demonstrates what CORS cannot protect.
        self.server.writes += 1
        self.reply(200,b'{"accepted":true}')


class UIHandler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        target = json.dumps(self.server.api)
        script = '''<!doctype html><body>pending<script>
        (async()=>{
          const base=TARGET;
          const out={};
          try {
            const r=await fetch(base,{credentials:'include'});
            out.read=r.status;
            out.requestId=r.headers.get('X-Request-ID');
            out.etag=r.headers.get('ETag');
          } catch(e) { out.read='blocked'; }
          try {
            const r=await fetch(base,{method:'POST',credentials:'include',
              headers:{'Content-Type':'application/json','Authorization':'Bearer fixture'},
              body:'{"document":"guide"}'});
            out.json=r.status;
          } catch(e) { out.json='blocked'; }
          try {
            const r=await fetch(base,{method:'POST',headers:{'Content-Type':'text/plain'},body:'guide'});
            out.simple=r.status;
          } catch(e) { out.simple='blocked'; }
          document.body.textContent='RESULT:'+JSON.stringify(out);
        })();
        </script>'''.replace('TARGET',target).encode()
        self.send_response(200)
        self.send_header('Content-Type','text/html')
        self.send_header('Content-Length',str(len(script)))
        self.end_headers()
        self.wfile.write(script)


def visit(chrome,url):
    with tempfile.TemporaryDirectory() as profile:
        result = subprocess.run([chrome,'--headless=new','--no-sandbox','--disable-gpu',
            '--no-proxy-server','--user-data-dir='+profile,'--dump-dom',
            '--virtual-time-budget=10000',url],capture_output=True,text=True,timeout=25)
        if result.returncode:
            raise RuntimeError(result.stderr[-1000:])
        match = re.search(r'RESULT:(.*?)</body>',result.stdout,re.S)
        if not match:
            raise AssertionError('browser did not finish: '+result.stdout[-500:])
        return json.loads(html.unescape(match[1]))


if __name__ == '__main__':
    chrome = shutil.which('google-chrome') or shutil.which('chromium')
    if not chrome:
        raise RuntimeError('install a compatible Chrome or Chromium executable')
    api = ThreadingHTTPServer(('127.0.0.1',0),APIHandler)
    ui = ThreadingHTTPServer(('127.0.0.1',0),UIHandler)
    api.allowed = 'http://127.0.0.1:'+str(ui.server_port)
    api.events,api.writes = [],0
    ui.api = 'http://127.0.0.1:'+str(api.server_port)+'/'
    threads = [threading.Thread(target=s.serve_forever,daemon=True) for s in (api,ui)]
    for thread in threads:
        thread.start()
    try:
        allowed = visit(chrome,api.allowed+'/')
        assert allowed == {'read':200,'requestId':'fixture-request','etag':None,'json':200,'simple':200}
        assert api.writes == 2
        blocked = visit(chrome,'http://localhost:'+str(ui.server_port)+'/')
        assert blocked == {'read':'blocked','json':'blocked','simple':'blocked'}
        assert api.writes == 3  # Denied simple POST reached the server.
        assert api.events == [('OPTIONS',True),('OPTIONS',False)]
        print(subprocess.check_output([chrome,'--version'],text=True).strip())
        print('allowed:',allowed,'denied:',blocked,'writes:',api.writes,'preflights:',api.events)
    finally:
        for server in (api,ui):
            server.shutdown(); server.server_close()
        for thread in threads:
            thread.join(timeout=2)
```

The executed browser run exposed all three allowed responses with status 200. The diagnostic request ID was readable while ETag was null in JavaScript. The denied origin could read none of the three responses. Its JSON POST was stopped after a denied preflight, but its text/plain POST still reached the API and incremented the write counter. Across both visits, writes totaled three, and the server recorded one accepted and one denied preflight.

This is real browser enforcement on local HTTP, not an HTTP client simulating CORS. It does not test production cookie delivery, TLS, an authentication system, content delivery network (CDN) behavior, or every browser. The exact printed browser version belongs with your run's evidence; the script asserts behavior rather than a version number.

## 4.1.3.6 Try a header that is present but unreadable

The editor needs ETag to send If-Match, but the network inspector shows the field while JavaScript sees null. Should you add it to Access-Control-Allow-Headers? **Explanation:** first expose ETag through Access-Control-Expose-Headers so script can read the response field. Then permit If-Match in Access-Control-Allow-Headers for the modifying request's preflight. They are separate directions, and the application's atomic version check still supplies conflict prevention.

For a second exercise, change the allowed-origin policy to `*` while leaving the GET's credentials mode as include. **Solution reasoning:** credentialed sharing must fail even when this fixture has no cookie to send, because the fetch's credentials mode and CORS permission rules matter. Restore exact-origin matching rather than concluding that disabling authentication would fix it. Keep the write counter assertion: browser refusal to expose a simple POST does not undo a write.

Headers let the participants state conditions, interpretation, and reuse rules. CORS adds a browser sharing rule; confusing it with the server's authority to accept actions leaves the most consequential boundary unprotected.

## Sources

- [RFC 9110: HTTP Semantics](https://www.rfc-editor.org/rfc/rfc9110.html) — June 2022; header fields, representation metadata, validators, conditional requests, and 304 behavior.
- [RFC 9111: HTTP Caching](https://www.rfc-editor.org/rfc/rfc9111.html) — June 2022; Cache-Control directives and Vary-based response selection.
- [WHATWG Fetch: CORS protocol](https://fetch.spec.whatwg.org/#http-cors-protocol) — living standard checked on the verification date; origins, credentials, preflights, safelisting, allowed versus exposed headers, and browser response-sharing checks.
- [Python 3.13: http.server](https://docs.python.org/3.13/library/http.server.html) — laboratory request-handler and server APIs and their production-use limitations.

Verified on: 2026-12-12

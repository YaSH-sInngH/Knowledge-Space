<a id="topic-4-9-4"></a>
# 4.9.4 XSS

An imported document gives its title as markup containing an image and an error handler. Acme renders the title in a preview. If the browser treats that title as program-bearing markup, content supplied by another party starts executing with Acme's origin privileges.

This hypothetical preview develops [4.9.4](README.md#topic-4-9-4). Cross-site scripting, XSS, occurs when untrusted content reaches a browser execution context without the required boundary. [4.3.6](QA-4.3.6-owasp-top-issues.md#topic-4-3-6) introduced injection risks. Here we distinguish text, attributes, URLs, scripts, and permitted rich content instead of reaching for one universal sanitizer.

## 4.9.4.1 Follow the title through the browser parser

A stored payload can execute when someone later opens a document list; a reflected payload can arrive through the current URL/request. DOM-based XSS involves client-side code moving untrusted data into an unsafe browser sink, such as innerHTML. The important relation is source to sink, not which label the issue receives.

A harmless-looking interpolation such as an unescaped title inside an attribute can let a quote terminate that attribute and add new markup. In a text node, a less-than sign can begin a tag. The browser needs an encoded representation that preserves the characters as data. Rejecting every less-than sign at ingestion is not a general solution: legitimate documents may discuss HTML, and the dangerous interpretation happens at output.

## 4.9.4.2 Construct a small safe rendering context

Our preview has one fixed anchor. Its destination is generated from a validated positive integer, while title appears as both visible text and a quoted title attribute. Python html.escape encodes ampersands and angle brackets; quote=True also encodes quote characters. This is appropriate to these specific HTML contexts.

```python
return f'<a href="/documents/{document}" title="{escape(title, quote=True)}">{escape(title)}</a>'
```

For the synthetic title beginning with a quote and an image tag, the quote remains attribute data and the angle brackets become entities. Parsing the emitted result finds only an anchor. Its visible text and decoded attribute still equal the original title, but there is no image element to run an error handler. The program tests that structural distinction rather than merely checking that a substring changed.

Encoding is not universal. HTML escaping a string before putting it into inline JavaScript, CSS, or a raw URL does not establish safety in those languages. Avoid dangerous contexts when possible. Use template autoescaping for supported HTML contexts, safe DOM methods such as textContent for plain text, and a proper JSON serialization/data-delivery boundary rather than building script source from strings.

## 4.9.4.3 Do not let a safe label hide an unsafe destination

An anchor label can be safely encoded while its href executes a javascript scheme or points at an unwanted host. Our example accepts a document identity rather than a caller-selected URL, then constructs the internal path. A product that supports external links must validate allowed schemes/destinations and then encode the URL as attribute data. Those are different steps.

Rich HTML is another changed requirement. If Acme permits formatting, escaping everything preserves safety but removes formatting behavior. Use a maintained HTML sanitizer with an explicit tag/attribute/protocol policy, keep it updated, and test its output in the actual rendering path. A homemade regular expression that removes script tags cannot account for browser parsing, event attributes, URLs, or malformed markup. Markdown renderers also need a raw-HTML and link policy; model-generated Markdown is untrusted content.

## 4.9.4.4 Add a browser policy without substituting it for encoding

Content Security Policy, CSP, lets a response constrain sources and categories of executable content. The fixture declares a restrictive starting policy with same-origin scripts and no object embedding. It is not a complete deployed policy: same-origin script endpoints must themselves be safe, and product features may require explicitly designed nonce/hash rules and additional sources. A nonce is a fresh unpredictable per-response value authorizing selected script elements, not a reusable password pasted into every page.

Emit CSP as the intended HTTP header and test enforcement and violation reporting in supported browsers. HttpOnly can limit direct cookie theft but cannot prevent an executing script from making authorized requests or reading page data. [4.9.3](QA-4.9.3-csrf.md#topic-4-9-3) explains why CSRF tokens are also not an XSS cure.

**Exercise:** The label is escaped but href is attacker-controlled. Is the anchor safe? **Solution:** Not necessarily; destination semantics remain unchecked. **Variation:** Render a model's explanation as HTML. **Worked solution:** Treat it like imported content. Prefer text rendering, or apply the same maintained rich-content policy and safe URL rules before the browser sink. Do not grant trust because the bytes came from a model API.

## 4.9.4.5 Inspect the generated preview structure

Save `rendering.py` and run `python rendering.py`. This example was executed with CPython 3.13.11. Dependencies and runtime boundaries are described below. All accounts, secrets, and payloads are synthetic.

```python file=rendering.py
from html import escape
from html.parser import HTMLParser


CSP = "default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"


def preview(title, document):
    if type(title) is not str or len(title) > 200:
        raise ValueError('invalid title')
    if type(document) is not int or document <= 0:
        raise ValueError('invalid document identity')
    return f'<a href="/documents/{document}" title="{escape(title, quote=True)}">{escape(title)}</a>'


class Inspect(HTMLParser):
    def __init__(self):
        super().__init__(); self.tags = []; self.text = []
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
    def handle_data(self, data):
        self.text.append(data)


def main():
    attack = '\"><img src=x onerror=alert(1)>'
    rendered = preview(attack,7)
    parsed = Inspect(); parsed.feed(rendered)
    assert parsed.tags == [('a', {'href':'/documents/7', 'title':attack})]
    assert ''.join(parsed.text) == attack
    assert '<img' not in rendered and '&lt;img' in rendered
    try:
        preview('Guide','javascript:alert(1)')
    except ValueError:
        pass
    else:
        raise AssertionError('untrusted URL substituted for identity')
    assert 'unsafe-inline' not in CSP and "object-src 'none'" in CSP
    print('PASS: text/quoted-attribute encoding, fixed link construction, CSP declaration')


if __name__ == '__main__':
    main()
```

Executed output: `PASS: text/quoted-attribute encoding, fixed link construction, CSP declaration`. Only the standard library is needed. HTMLParser checks generated structure; it is not a browser security engine. Browser execution, CSP enforcement, framework autoescaping, sanitizer behavior, and production response headers remain untested.

The browser should see the title as a title, never as instructions about how to build or run the page. Protect the exact output context where that distinction could otherwise disappear.

## Sources

- [OWASP: Cross Site Scripting Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html) — contextual encoding, safe sinks, dangerous contexts, and HTML sanitization.
- [Python 3.13: html](https://docs.python.org/3.13/library/html.html) — escape behavior for HTML data and quotes.
- [MDN: Content-Security-Policy](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy) — browser response-policy mechanisms and deployment semantics.

Verified on: 2026-12-13

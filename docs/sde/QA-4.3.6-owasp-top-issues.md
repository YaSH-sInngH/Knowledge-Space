<a id="topic-4-3-6"></a>
# 4.3.6 OWASP top issues

Acme adds “import a document and summarize it.” The feature searches titles, fetches external material, renders an import preview, and lets a model propose a follow-up action. Each piece passes its ordinary happy-path test. The dangerous question is what happens when the imported document's content starts being treated as a database command, browser markup, network destination, or instruction with the user's authority.

This page covers [4.3.6](README.md#topic-4-3-6). Use [4.3.4](QA-4.3.4-role-based-access-control-rbac.md#topic-4-3-4) and [4.3.5](QA-4.3.5-multi-tenant-authorization.md#topic-4-3-5) for access boundaries, and [4.2.2](QA-4.2.2-fastapi-pydantic-integration.md#topic-4-2-2) for input/output validation. Our import workflow is hypothetical. The OWASP Foundation publishes application-security guidance; its Top 10 is an awareness document, not an exhaustive verification standard or a security certificate.

## 4.3.6.1 Read the year before reading the category number

This lesson uses the verified **OWASP Top 10:2025** web-application list. Category numbers change between editions. Treat “A03” without a year as ambiguous, especially when reviewing older interview material or security reports. The examples in the right column are our scenario's possible failures, not reported OWASP incidents.

| 2025 category | How the import feature could fail |
|---|---|
| A01 Broken Access Control | Alice reads Beta's imported document by changing its ID. |
| A02 Security Misconfiguration | A debug deployment exposes internal errors or grants excessive cloud permissions. |
| A03 Software Supply Chain Failures | A compromised dependency or build step introduces malicious importer code. |
| A04 Cryptographic Failures | Unprotected transport or poor key handling discloses credentials and documents. |
| A05 Injection | A title becomes SQL syntax or active browser content. |
| A06 Insecure Design | The design permits unbounded paid imports with no abuse or approval boundary. |
| A07 Authentication Failures | Stolen or improperly managed credentials keep authorizing requests. |
| A08 Software or Data Integrity Failures | Untrusted serialized state or update data is accepted without the required integrity checks. |
| A09 Security Logging and Alerting Failures | Cross-tenant denials occur repeatedly without useful detection or response. |
| A10 Mishandling of Exceptional Conditions | A failed permission lookup accidentally grants access. |

The categories organize investigation; they do not make failures mutually exclusive. A dangerous importer can combine excessive network privilege, missing authorization, and unsafe error handling. Start from the feature's data movement and trust boundaries, then use the list to discover overlooked questions.

A trust boundary is where data crosses into a component or privilege context that should not automatically believe it. A file uploaded by Alice remains untrusted content even after the service authenticates Alice. Authentication says who sent it, not whether its text is safe to execute or what other resources it may reference.

```text
imported bytes -> parsed fields -> database values
                       |
                       +-> preview text -> browser
                       |
                       +-> retrieved text -> model proposal
                                              |
                                     server authorization
                                              |
                                         allowed tool
```

Each arrow needs its own interpretation rule. There is no universal “sanitize” operation that makes arbitrary text safe for every destination.

## 4.3.6.2 Stop a title from becoming a command

The first search implementation interpolates the title into SQL. A quotation mark in the title can then change where the database thinks a string ends. Rejecting one suspicious substring is fragile because the application has still mixed data with the query language.

Use a fixed SQL statement with bound parameters instead:

```python
return db.execute('SELECT title FROM documents WHERE tenant=? AND title=?',
                  (context.tenant, title)).fetchall()
```

This fragment is the body of `search`. The database receives the statement structure separately from the values. In our test, the text `' OR 1=1 --` is looked up as a literal title and matches nothing. The tenant predicate remains in the fixed query, so searching for Beta's `Private` also yields nothing for Acme. Parameterization prevents this value from changing SQL structure; authorization supplies the tenant restriction. Neither replaces the other.

Bound parameters generally represent values, not arbitrary table names or ordering expressions. If the interface supports sorting, map a small set of public sort choices to predefined SQL fragments rather than interpolating untrusted identifiers. Apply database least privilege as a second containment boundary, not as permission to keep string-concatenated queries.

The preview has a related but distinct interpreter. Cross-site scripting, XSS, occurs when untrusted content executes as script in a browser under the site's authority. For a title placed strictly in an HTML text node, `html.escape` changes `<` and `>` into text representations, so the browser displays a script-like title rather than creating that element.

```python
return '<h1>' + html.escape(title, quote=True) + '</h1>'
```

This fragment has a narrow context: text between fixed heading tags. It is not a safe way to construct JavaScript, CSS, arbitrary URLs, or rich HTML. Prefer a framework's correctly configured automatic escaping for ordinary templates; if rich HTML is a genuine requirement, use a maintained sanitizer with an explicit allowed markup policy. Disabling escaping because the text came from a model repeats the same trust mistake with a different author.

## 4.3.6.3 Stop an import field from choosing network privilege

Suppose the feature accepts any URL and fetches it from the backend. The backend may reach services that the user's browser cannot. Server-side request forgery, SSRF, exploits that difference by making the server request an unintended destination, such as an internal administrative service.

Acme's first version only needs one documentation connector. Instead of accepting a general URL, the interface accepts a connector identifier and maps it to a fixed configured destination. The reference's `connector_target('manual')` succeeds; supplying a loopback URL as that identifier fails before any network operation. This is a smaller product capability with a smaller authority surface.

A general URL importer requires more engineering: restrict schemes and destinations, handle hostname resolution and address families, prevent access to private or metadata endpoints as appropriate, and apply a policy to redirects as well as the initial address. A hostname check followed by an unrestricted fetch can be undermined by changed resolution or a redirect. Enforce outbound network restrictions independently where possible, and bound response size, decompression, time, and redirect count. The local example deliberately makes no outbound requests and does not claim to implement this general URL-fetching policy.

The same reasoning applies when a large language model, LLM, proposes a tool call. Prompt injection is input that attempts to redirect a model's behavior; indirect injection can arrive inside retrieved or imported content. Labeling that content as untrusted helps the model interpret it, but a prompt is not an authorization enforcement boundary. The server must independently validate tool names, arguments, target resources, and the authenticated caller's current authority.

In the reference, a proposed `read` for `(acme,7)` passes. A proposed read for `(beta,7)` fails even if the model produced syntactically valid JSON. A proposed delete fails because no such operation is authorized. A Boolean document ID also fails: Python considers bool a subclass of int, so the explicit `type(value) is int` check is deliberate for this small fixture. Validation establishes argument shape; policy establishes authority.

## 4.3.6.4 Preserve the boundary when a dependency fails

The permission store becomes unavailable. A broad exception handler that returns “allow” to keep imports working has transformed an availability failure into unauthorized access. Our policy lookup lets the operational exception propagate before the effect occurs. At the HTTP boundary, translate it into a controlled service error rather than an unhandled traceback or permission grant. HTTP 503 means the service cannot currently handle the request; it is different from HTTP 403, a completed authorization decision refusing permission.

A10:2025 makes this class of exceptional-condition handling explicit. Define failure behavior close to consequential operations: deny uncertain authority, roll back incomplete database work, release resources, and preserve enough internal context to investigate. Do not claim external side effects rolled back merely because a database transaction did; [4.1.2](QA-4.1.2-http-idempotency.md#topic-4-1-2) develops that boundary.

Useful security events record who attempted what against which authorized resource boundary, the outcome, and a correlation identifier. Avoid raw credentials, secrets, unnecessary personal data, and full private prompts in logs. Structure fields so attacker-controlled newlines do not impersonate separate log events, restrict log access, and alert on meaningful patterns. Merely emitting a file does not establish detection or response; test that an actionable signal reaches its intended operator.

## 4.3.6.5 Inspect the importer before it runs

Runtime checks cannot protect a deployment whose build already contains malicious code. For A03, inventory dependencies, review their provenance, pin resolved versions and artifact hashes where supported, scan for known issues, protect build credentials, and test updates. Pinning gives reproducibility; it does not make a vulnerable or malicious pinned version safe. Keep the update and review process active.

A08 asks whether software and data arriving at a trust boundary have the integrity required before use. Do not load an untrusted Python pickle as ordinary document data: deserialization can execute code. A signature can establish that a configured key approved an artifact, but the trustworthiness of the signer and approval pipeline still matters. A signed malicious package remains malicious.

For A02 and A04, review actual deployed configuration and key ownership: disable public debug output, restrict administrative interfaces, use protected transport, protect stored sensitive data as required, and rotate credentials with a deliberate recovery plan. Password storage needs a dedicated password-hashing design; hashing passwords once with a fast general-purpose digest is not an acceptable shortcut. The previous lessons cover token and session acceptance rather than a complete password system.

A06 asks whether the intended behavior itself can be abused. A perfectly authenticated user can repeatedly submit an expensive import and exhaust the model budget. Bound body size and computational work, apply quotas, and decide who may approve costly actions. [4.3.7](README.md#topic-4-3-7) develops admission and abuse prevention rather than trying to patch this with input escaping.

## 4.3.6.6 Run focused boundary checks

Save as `security_boundaries.py`; run `python security_boundaries.py`. Tested on CPython 3.13.11 with SQLite 3.45.1, standard library only. The context and membership lookup are trusted fixtures. `effects` records permitted tool dispatches instead of accessing a model or external service. It does not implement document-level visibility beyond the tenant check, a network fetcher, a web renderer, or a complete security scanner.

```python file=security_boundaries.py
import html
import sqlite3
from contextlib import closing
from dataclasses import dataclass


@dataclass(frozen=True)
class Context:
    subject: str
    tenant: str


CONNECTORS = {'manual': 'https://docs.example/manual.txt'}


def search(db, context, title):
    return db.execute('SELECT title FROM documents WHERE tenant=? AND title=?',
                      (context.tenant, title)).fetchall()


def title_html(title):
    return '<h1>' + html.escape(title, quote=True) + '</h1>'


def connector_target(name):
    if name not in CONNECTORS:
        raise ValueError('unapproved connector')
    return CONNECTORS[name]


def permitted(context, resource_tenant, action, membership_lookup):
    # A lookup outage propagates; it is never converted to permission.
    roles = membership_lookup(context.subject, context.tenant)
    return (context.tenant == resource_tenant and action == 'read'
            and 'viewer' in roles)


def execute_proposal(context, proposal, membership_lookup, effects):
    if set(proposal) != {'action', 'tenant', 'document'}:
        raise ValueError('unexpected tool arguments')
    if (type(proposal['document']) is not int
            or proposal['document'] <= 0):
        raise ValueError('invalid document')
    if not permitted(context, proposal['tenant'], proposal['action'], membership_lookup):
        raise PermissionError('tool action denied')
    effects.append((context.tenant, proposal['document']))


def main():
    context = Context('alice', 'acme')
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('CREATE TABLE documents(tenant TEXT,title TEXT)')
        db.executemany('INSERT INTO documents VALUES (?,?)',
                       [('acme', 'Guide'), ('beta', 'Private')])
        assert search(db, context, 'Guide') == [('Guide',)]
        assert search(db, context, "' OR 1=1 --") == []
        assert search(db, context, 'Private') == []
    assert title_html('<script>x</script>') == '<h1>&lt;script&gt;x&lt;/script&gt;</h1>'
    assert connector_target('manual') == 'https://docs.example/manual.txt'
    try:
        connector_target('http://127.0.0.1/private')
    except ValueError:
        pass
    else:
        raise AssertionError('arbitrary destination accepted')
    lookup = lambda subject, tenant: {'viewer'} if (subject, tenant) == ('alice', 'acme') else set()
    effects = []
    execute_proposal(context, {'action': 'read', 'tenant': 'acme', 'document': 7}, lookup, effects)
    for proposal in (
        {'action': 'read', 'tenant': 'beta', 'document': 7},
        {'action': 'delete', 'tenant': 'acme', 'document': 7},
        {'action': 'read', 'tenant': 'acme', 'document': True},
    ):
        try:
            execute_proposal(context, proposal, lookup, effects)
        except (ValueError, PermissionError):
            pass
        else:
            raise AssertionError('bad proposal accepted')
    def unavailable(*args):
        raise ConnectionError('policy store unavailable')
    try:
        execute_proposal(context, {'action': 'read', 'tenant': 'acme', 'document': 7},
                         unavailable, effects)
    except ConnectionError:
        pass
    else:
        raise AssertionError('outage granted permission')
    assert effects == [('acme', 7)]
    print('SQL/data, HTML context, connector, tool authority and outage checks passed')


if __name__ == '__main__':
    main()
```

The executed output was `SQL/data, HTML context, connector, tool authority and outage checks passed`. The final assertion shows that only the one authorized dispatch was recorded; invalid proposals and policy-store failure did not create effects. The HTML check verifies escaped output bytes, not real-browser execution. No penetration test, dependency audit, production secret review, live alert delivery, or LLM-resistance benchmark is claimed.

## 4.3.6.7 Try reviewing a change across boundaries

**Exercise:** A teammate says, “Pydantic accepts the model's JSON, so we can trust its requested tenant and URL.” Identify two missing decisions and propose tests.

**Explanation:** Parsing does not prove that Alice is authorized for the proposed tenant, nor that the backend is permitted to contact the proposed destination. Keep tenant authority in trusted request context and apply an independent connector or egress policy. Test a valid-shaped Beta request from Alice, a valid-shaped internal destination, and an unavailable policy store. Each must fail before the protected effect. Valid syntax is necessary for processing, not sufficient authority for action.

**Review variation:** Trace one imported document through storage, preview, retrieval, tool dispatch, and logging. For each transition, name the receiving interpreter or authority, the exact protection, and evidence that a negative case fails. Then identify one build-time risk and one deployed-configuration risk that these code tests cannot establish. That distinction is how a useful security review grows beyond a collection of payload tests.

The recurring failure is allowing data to cross a boundary with more authority than its source possesses. OWASP's categories help us look systematically, while concrete denied operations tell us whether a particular boundary is actually enforced.

## Sources

- [OWASP Top 10:2025](https://top10.owasp.org/2025/) — verified category names and the list's awareness scope; linked category pages provide the broader risk descriptions.
- [OWASP A10:2025 Mishandling of Exceptional Conditions](https://top10.owasp.org/2025/A10_2025-Mishandling_of_Exceptional_Conditions/) — failure handling, unsafe error disclosure, and failing-open risks.
- [OWASP SQL Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html) — parameterized queries, restricted dynamic identifiers, and least privilege.
- [OWASP Cross Site Scripting Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html) — context-specific encoding, safe text handling, and HTML sanitization boundaries.
- [OWASP Server Side Request Forgery Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) — allowlists, resolution, redirects, and network-layer containment.
- [OWASP LLM01:2025 Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) — the separate GenAI risk taxonomy, indirect injection, and limiting tool authority; not a web Top 10 category number.

Verified on: 2026-12-13

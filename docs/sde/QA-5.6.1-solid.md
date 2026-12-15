<a id="topic-5-6-1"></a>
# 5.6.1 SOLID

Guide's first report method reads a document, opens a database connection, formats a summary, and sends an email. Changing an email template now risks breaking document lookup. A storage migration requires reviewing presentation code. The method works, but unrelated changes keep arriving at the same place.

Low-level design concerns the objects, functions, and interactions inside that service. Object-oriented programming groups behavior with the state it operates on. Neither requires a class for every noun. We will use the report problem to derive SOLID: five design principles whose initials name five different questions about change.

## 5.6.1.1 Separate changes that come from different decisions

Suppose `report(tenant, key)` contains SQL, whitespace cleanup, and an email provider call. The database team changes connection handling while the product team changes report layout. Both edit the same method even though neither change needs the other's reasoning. Separate document reading, rendering, and delivery so each decision has a place to live.

This is the **single responsibility principle**: group behavior that changes for the same reason and separate independent reasons to change. “One method per class” does not follow. A reader might legitimately contain connection management, query execution, and row decoding because those pieces implement one storage responsibility. Conversely, a tiny method can still mix two independent policies.

Our runnable slice stops before email. The input is tenant `acme` and document key `guide`; storage returns `"  Acme guide  "`, and the plain renderer must return `"Acme guide\n"`. Tenant and key together identify the stored object. This is data scoping, not authentication: a caller-facing service must establish the tenant from trusted identity before invoking this slice.

## 5.6.1.2 Make variation explicit without freezing the design

Start with this partial construction:

```python
class Reports:
    def __init__(self, reader, render):
        self.reader = reader
        self.render = render
```

`self` is the particular report-service instance. It remembers two supplied collaborators: an object that can read and a callable that can render. A callable is anything usable with parentheses to produce a result, including an ordinary function. The constructor receives dependencies instead of creating a database or choosing a global renderer internally.

The **open/closed principle** asks us to support a known dimension of extension without repeatedly editing stable orchestration. Supplying a different renderer adds uppercase output without adding another branch to `Reports.create`. This does not mean code must never change. A new requirement to stream gigabyte documents could invalidate the current string-returning interface; hiding that change behind another class would not solve it.

## 5.6.1.3 A replacement must preserve meaning

A reader's promise is more than a method name. Here, `read(tenant, key)` returns the exact stored string and raises `KeyError` for a missing scoped key. An alleged replacement that silently returns another tenant's document is incompatible even if its Python signature matches. A replacement that returns an empty string on absence also breaks a caller that distinguishes an empty document from a missing one.

The **Liskov substitution principle** concerns this behavioral compatibility. A substitute must not demand stricter inputs or weaken promised results. The contract function in the example checks one successful read and one absence. It is useful evidence for this small fixture, not a proof over every reader implementation.

The partial interface is:

```python
class Reader(Protocol):
    def read(self, tenant: str, key: str) -> str: ...
```

`Protocol` describes required operations for structural typing: an implementation can satisfy this shape without inheriting from `Reader`. The annotations describe strings; the ellipsis marks a declaration without an implementation body. An annotation does not automatically enforce types or the behavioral promise at runtime. We execute representative contract checks separately.

## 5.6.1.4 Give each caller the interface it needs

A report should not require `delete`, `reindex`, and `grant_access` merely because a large storage client has those methods. The **interface segregation principle** keeps a caller's dependency focused on the operations it uses. Our `Reader` has one operation because reporting only reads. A maintenance workflow can depend on a different capability without inflating this one.

The **dependency inversion principle** says higher-level policy should depend on a suitable abstraction rather than a particular low-level mechanism. `Reports` describes reporting policy; `MemoryReader` supplies this fixture's storage mechanism. Passing a collaborator is dependency injection, a construction technique. It achieves useful inversion only when the receiving code depends on an appropriate contract rather than merely accepting a concrete database client by argument.

```text
report policy -> read contract <- memory implementation
      |
      +--------> supplied renderer
```

The arrow into the read contract represents reliance on its meaning, not a network hop. Runtime calls still reach the memory implementation. This extra boundary costs names and indirection, so keep a simple local function when there is no meaningful variation or testing boundary.

## 5.6.1.5 Follow the call and run the contract

The central partial method is:

```python
def create(self, tenant, key):
    return self.render(self.reader.read(tenant, key))
```

For `("acme", "guide")`, lookup returns the padded string; `strip()` removes its surrounding whitespace; the plain renderer appends a newline. The uppercase renderer consumes the same stored value but returns `ACME GUIDE`. Neither renderer changes how the document is found. A missing Beta key raises before rendering starts, preserving the distinction between absence and an empty report.

Python 3.13 and its standard library are sufficient. The complete file includes the small contract check and both outputs; it neither contacts a database nor sends mail.

Runnable file: [report_service.py](code/5.6.1/report_service.py). From `docs/sde`, run `python code/5.6.1/report_service.py`. The complete file is reproduced below.

```python file=report_service.py
"""Separate report policy from storage and presentation; no external I/O."""
from typing import Protocol


class Reader(Protocol):
    def read(self, tenant: str, key: str) -> str: ...


class MemoryReader:
    def __init__(self, records):
        self.records = dict(records)

    def read(self, tenant, key):
        return self.records[(tenant, key)]


class Reports:
    def __init__(self, reader: Reader, render):
        self.reader = reader
        self.render = render

    def create(self, tenant, key):
        return self.render(self.reader.read(tenant, key))


def plain(text):
    return text.strip() + "\n"


def contract(reader):
    assert reader.read("acme", "guide") == "  Acme guide  "
    try:
        reader.read("beta", "guide")
    except KeyError:
        pass
    else:
        raise AssertionError("missing scoped key must raise KeyError")


if __name__ == "__main__":
    reader = MemoryReader({("acme", "guide"): "  Acme guide  "})
    contract(reader)
    service = Reports(reader, plain)
    assert service.create("acme", "guide") == "Acme guide\n"
    assert Reports(reader, lambda text: text.strip().upper()).create(
        "acme", "guide") == "ACME GUIDE"
    print("reader contract and two report formats passed")
```

## 5.6.1.6 Try a replacement that looks compatible

Exercise: replace `MemoryReader.read` with `return self.records.get((tenant, key), "")`. Which check fails, and why could the apparently friendlier behavior be dangerous? Then consider adding a `delete` method to `Reader` only because a backup job needs it.

Solution: the missing-key check fails because absence no longer raises `KeyError`. A caller might now deliver an empty report and record success for an object that never existed. Give the backup job its own needed capability; reporting has no reason to depend on deletion. These corrections protect observable behavior and dependency scope, rather than a preferred number of classes.

The executable checks cover fixed scoped lookup and renderer replacement. They do not establish authorization, durable storage, concurrent mutation safety, or delivery reliability.

A useful abstraction preserves the decisions a caller is entitled to rely on while allowing an independent mechanism to change. SOLID helps locate those boundaries; it cannot decide them without understanding the work and its failures.

## Sources

- [Design Principles and Design Patterns](https://wnmurphy.com/assets/pdf/Robert_C._Martin_-_2000_-_Principles_and_Patterns.pdf) — Robert C. Martin, 2000, original text hosted in a mirror; open/closed, interface segregation, and dependency inversion.
- [The Single Responsibility Principle](https://blog.cleancoder.com/uncle-bob/2014/05/08/SingleReponsibilityPrinciple.html) — Robert C. Martin, 2014; reasons to change and responsibility boundaries.
- [A Behavioral Notion of Subtyping](https://www.cs.cmu.edu/~wing/publications/LiskovWing94.pdf) — Liskov and Wing, 1994; behavioral compatibility beyond matching method signatures.
- [PEP 544: Protocols](https://peps.python.org/pep-0544/) — Structural interface declarations; the example uses Python 3.13.

Verified on: 2026-12-15

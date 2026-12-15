<a id="topic-5-6-4"></a>
# 5.6.4 Factory pattern

Guide's report export endpoint supports JSON and CSV. JSON needs no column configuration; CSV needs a stable column order. The request handler now contains constructor details as well as authentication, document selection, and response handling. We want one place to turn a validated format choice into a ready-to-use exporter.

## 5.6.4.1 Move construction to the place that knows configuration

A **factory** is an operation that creates or selects objects behind a stable construction interface. Our caller asks for an exporter by a small format name and receives an object with `export(rows)`. The factory knows how each object is initialized. The caller knows what work it wants done.

The rows are already authorized metadata, here `[{"document": "guide", "revision": 2}]`. JSON, JavaScript Object Notation, represents structured values with named fields. CSV, comma-separated values, represents rows under a header. We require equivalent field values after parsing, not identical bytes or identical types: CSV carries revision `2` as text unless a reader applies a schema.

This is a simple factory function. A **Factory Method** in the narrower design-pattern vocabulary delegates construction through an overridable method. An **Abstract Factory** supplies a related family of products, such as a mutually compatible reader and writer. Those larger structures are unnecessary for two export implementations. Distinguishing them prevents an interview answer from claiming that every constructor wrapper implements all three patterns.

## 5.6.4.2 Build the configured object in two decisions

First define the allowed choices. This partial registry maps a trusted name to a builder:

```python
builders = {"json": JsonExporter,
            "csv": lambda: CsvExporter(("document", "revision"))}
```

A Python class is callable: calling `JsonExporter()` constructs an instance. The CSV entry is a no-argument function that calls its constructor with the required column tuple. The common builder shape hides the different constructor signatures. It does not hide export errors or promise compatible behavior automatically.

Then reject unknown choices before invoking anything:

```python
if kind not in builders:
    raise ValueError("unsupported export format")
return builders[kind]()
```

For `csv`, dictionary lookup returns the small builder, and the trailing parentheses invoke it. The constructed exporter remembers `("document", "revision")`; it can now produce a header even for an empty row list. For `yaml`, the guard raises before construction. Do not replace this allowlist with `eval`, a request-selected import, or arbitrary class lookup. A format field must not become authority to execute code.

## 5.6.4.3 Follow the exporter after it leaves the factory

The JSON exporter materializes the rows and serializes them. `sort_keys=True` provides predictable key ordering in this fixture. It is not a complete canonicalization scheme for signatures. The CSV exporter opens an in-memory text buffer, writes the header once, and writes the rows through `DictWriter`. Passing field values through a CSV library handles delimiters and quoting better than concatenating strings by hand.

The factory decides construction; the exporter decides serialization. Compare [5.6.3](QA-5.6.3-strategy-pattern.md#topic-5-6-3): strategy is about substituting behavior during an operation, while factory is about obtaining a configured participant. They can cooperate, but neither requires the other.

```text
validated format -> factory -> ready exporter
                                  |
authorized rows ------------------+-> output text
```

Authorization happens before those rows enter the exporter. Output escaping also depends on the consumer: valid CSV quoting alone does not establish spreadsheet formula safety for untrusted text. A spreadsheet download needs a separately chosen policy for formula-like cells, with tests against the intended consumer. This fixture exports a fixed safe document label and makes no such general safety claim.

## 5.6.4.4 Decide who owns the created resource

Our exporters contain no external connections and each factory call creates a fresh instance. That makes ownership simple. If a future exporter opens a file or network client, decide who closes it and whether one instance may serve concurrent requests. A factory that silently caches a mutable exporter can introduce cross-request state even though construction looks harmless.

The name `make_exporter` conveys fresh construction here. If the implementation starts returning shared clients, document that lifetime explicitly or choose a different API. Validate configuration when constructing a provider adapter, but keep slow external calls out of an incidental constructor when they make failure timing surprising.

## 5.6.4.5 Execute the construction boundary

Python 3.13 standard library is sufficient. Parsing each output back demonstrates the intended values; a separate identity assertion checks fresh construction. Unsupported format tests verify the allowlist, not a complete hostile-input audit.

Runnable file: [export_factory.py](code/5.6.4/export_factory.py). From `docs/sde`, run `python code/5.6.4/export_factory.py`. The complete file is reproduced below.

```python file=export_factory.py
"""Allowlisted exporter construction; no dynamic imports or provider calls."""
import csv
import io
import json


class JsonExporter:
    def export(self, rows):
        return json.dumps(list(rows), sort_keys=True)


class CsvExporter:
    def __init__(self, columns):
        self.columns = tuple(columns)

    def export(self, rows):
        output = io.StringIO(newline="")
        writer = csv.DictWriter(output, fieldnames=self.columns)
        writer.writeheader()
        writer.writerows(rows)
        return output.getvalue()


def make_exporter(kind):
    builders = {"json": JsonExporter,
                "csv": lambda: CsvExporter(("document", "revision"))}
    if kind not in builders:
        raise ValueError("unsupported export format")
    return builders[kind]()


if __name__ == "__main__":
    rows = [{"document": "guide", "revision": 2}]
    assert json.loads(make_exporter("json").export(rows)) == rows
    body = make_exporter("csv").export(rows)
    assert list(csv.DictReader(io.StringIO(body))) == [
        {"document": "guide", "revision": "2"}]
    assert make_exporter("json") is not make_exporter("json")
    for unknown in ("yaml", "os.system"):
        try:
            make_exporter(unknown)
        except ValueError:
            pass
        else:
            raise AssertionError("unknown construction accepted")
    print("JSON/CSV round trips, fresh construction, and allowlist passed")
```

## 5.6.4.6 Try adding one product

Exercise: add a line-oriented JSON exporter, producing one JSON object per line. Which code should change? Would accepting a fully qualified Python class name from the request make that extension easier to trust?

Solution: add the exporter and one allowlisted builder. Existing request orchestration can continue calling `export(rows)`. A request-supplied class path broadens execution authority and bypasses the construction policy; keeping a short supported name makes the extension explicit and reviewable. Large exports should additionally define streaming and memory limits instead of materializing all rows.

The local run verifies serialization and construction only. It does not implement HTTP negotiation, download authorization, file persistence, or streaming backpressure.

Construction is a policy boundary: it decides which implementations exist and what configuration they receive. Keep that decision small enough that a caller can trust the object it gets without knowing every constructor detail.

## Sources

- [A Tour of the 23 GoF Design Patterns](https://cmu-17-214.github.io/s2023/slides/21-design-patterns-tour.pdf) — Carnegie Mellon University, 2023; pattern intent and participant relationships, supporting the distinction developed in this lesson.
- [Python 3.13 Classes](https://docs.python.org/3.13/tutorial/classes.html) — Class construction and per-instance configuration.
- [Python 3.13 CSV](https://docs.python.org/3.13/library/csv.html) — DictWriter and DictReader behavior used for the round trip.
- [Python 3.13 JSON](https://docs.python.org/3.13/library/json.html) — Serialization and parsing used by the JSON exporter.

Verified on: 2026-12-15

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

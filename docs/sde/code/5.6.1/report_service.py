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

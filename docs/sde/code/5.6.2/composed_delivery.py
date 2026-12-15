"""Compose independently varying formatting and transport policies."""
class Delivery:
    def __init__(self, render, send):
        self.render = render
        self.send = send

    def deliver(self, tenant, text):
        body = self.render(text)
        self.send(tenant, body)
        return body


def plain(text):
    return text.strip()


def compact(text):
    return " ".join(text.split())


class RecordingSender:
    def __init__(self):
        self.sent = []

    def __call__(self, tenant, body):
        self.sent.append((tenant, body))


if __name__ == "__main__":
    email, inbox = RecordingSender(), RecordingSender()
    assert Delivery(plain, email).deliver("acme", " A\n B ") == "A\n B"
    assert Delivery(compact, email).deliver("acme", " A\n B ") == "A B"
    assert Delivery(compact, inbox).deliver("beta", " C ") == "C"
    assert email.sent == [("acme", "A\n B"), ("acme", "A B")]
    assert inbox.sent == [("beta", "C")]
    def fail(tenant, body):
        raise OSError("transport unavailable")
    try:
        Delivery(plain, fail).deliver("acme", "x")
    except OSError:
        pass
    else:
        raise AssertionError("delivery failure must remain visible")
    print("three compositions, isolated state, and failure propagation passed")

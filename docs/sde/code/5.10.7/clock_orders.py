"""Synthetic physical timestamps, Lamport counters, and two-component vectors."""
class Clock:
    def __init__(self, node, size=2):
        self.node, self.scalar = node, 0
        self.vector = [0] * size

    def event(self):
        self.scalar += 1
        self.vector[self.node] += 1
        return self.scalar, tuple(self.vector)

    def receive(self, scalar, vector):
        if len(vector) != len(self.vector):
            raise ValueError("vector membership mismatch")
        self.scalar = max(self.scalar, scalar) + 1
        self.vector = [max(local, remote) for local, remote in zip(self.vector, vector)]
        self.vector[self.node] += 1
        return self.scalar, tuple(self.vector)


def before(left, right):
    if len(left) != len(right):
        raise ValueError("vector membership mismatch")
    return all(a <= b for a, b in zip(left, right)) and any(
        a < b for a, b in zip(left, right))


if __name__ == "__main__":
    physical_send = 1000 + 20
    physical_receive = 1005 - 20
    assert physical_receive < physical_send
    a, b = Clock(0), Clock(1)
    sent = a.event()
    independent = b.event()
    assert sent == (1, (1, 0)) and independent == (1, (0, 1))
    assert not before(sent[1], independent[1])
    assert not before(independent[1], sent[1])
    received = b.receive(*sent)
    assert received == (2, (1, 2)) and before(sent[1], received[1])
    concurrent = a.event()
    assert concurrent == (2, (2, 0))
    assert not before(concurrent[1], received[1]) and not before(received[1], concurrent[1])
    a.receive(*received)
    assert a.vector == [3, 2] and a.scalar == 3
    print("physical receive appears earlier; logical receive follows send")
    print("equal scalar values and vector incomparability expose distinct questions")

"""Single-group, single-currency expense facts and retained intent IDs."""
from dataclasses import dataclass
from threading import RLock


def equal_shares(cents, people):
    names = sorted(people)
    if (type(cents) is not int or cents <= 0 or not names
            or len(set(names)) != len(names)):
        raise ValueError("positive integer cents and unique participants required")
    quotient, remainder = divmod(cents, len(names))
    return {name: quotient + (i < remainder) for i, name in enumerate(names)}


@dataclass(frozen=True)
class Entry:
    identity: str
    kind: str
    postings: tuple
    meaning: tuple


class Ledger:
    def __init__(self, group, members, currency="INR"):
        self.group, self.currency = group, currency
        self._members = frozenset(members)
        if not group or not self._members:
            raise ValueError("group and members required")
        self._entries = {}
        self._lock = RLock()

    def balances(self):
        with self._lock:
            result = {member: 0 for member in self._members}
            for entry in self._entries.values():
                for member, cents in entry.postings:
                    result[member] += cents
            return result

    def _record(self, identity, kind, postings, meaning):
        if not isinstance(identity, str) or not identity:
            raise ValueError("intent identity required")
        entry = Entry(identity, kind, tuple(sorted(postings.items())), meaning)
        existing = self._entries.get(identity)
        if existing is not None:
            if existing != entry:
                raise ValueError("intent identity reused with different meaning")
            return existing
        assert sum(postings.values()) == 0
        self._entries[identity] = entry
        return entry

    def expense(self, identity, payer, cents, shares):
        shares = dict(shares)
        if (payer not in self._members or type(cents) is not int or cents <= 0
                or not shares or not set(shares) <= self._members
                or any(type(x) is not int or x < 0 for x in shares.values())
                or sum(shares.values()) != cents):
            raise ValueError("invalid expense allocation")
        postings = {person: -share for person, share in shares.items()}
        postings[payer] = postings.get(payer, 0) + cents
        meaning = (payer, cents, tuple(sorted(shares.items())))
        with self._lock:
            return self._record(identity, "expense", postings, meaning)

    def settle(self, identity, sender, recipient, cents):
        if (not isinstance(identity, str) or not identity
                or sender not in self._members or recipient not in self._members
                or sender == recipient or type(cents) is not int or cents <= 0):
            raise ValueError("invalid settlement")
        postings, meaning = {sender: cents, recipient: -cents}, (sender, recipient, cents)
        with self._lock:
            if identity in self._entries:
                return self._record(identity, "settlement", postings, meaning)
            balance = self.balances()
            if cents > min(-balance[sender], balance[recipient]):
                raise ValueError("settlement exceeds current debt or credit")
            return self._record(identity, "settlement", postings, meaning)


if __name__ == "__main__":
    ledger = Ledger("office", ("alice", "bob", "carol"))
    shares = equal_shares(100, ("carol", "bob", "alice"))
    assert shares == {"alice": 34, "bob": 33, "carol": 33}
    original = ledger.expense("lunch-1", "alice", 100, shares)
    assert ledger.expense("lunch-1", "alice", 100, shares) == original
    assert ledger.balances() == {"alice": 66, "bob": -33, "carol": -33}
    before = ledger.balances()
    try:
        ledger.expense("lunch-1", "bob", 100, shares)
    except ValueError:
        pass
    else:
        raise AssertionError("conflicting intent accepted")
    assert ledger.balances() == before
    for payer, amount, allocation in (
            ("alice", 100, {"bob": 99}),
            ("alice", True, {"bob": 1}),
            ("outsider", 100, shares),
            ("alice", 100, {"outsider": 100})):
        try:
            ledger.expense("invalid", payer, amount, allocation)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid expense accepted")
        assert ledger.balances() == before
    receipt = ledger.settle("bob-pay", "bob", "alice", 33)
    assert ledger.settle("bob-pay", "bob", "alice", 33) == receipt
    ledger.settle("carol-pay", "carol", "alice", 33)
    assert set(ledger.balances().values()) == {0}
    try:
        ledger.settle("excess", "bob", "alice", 1)
    except ValueError:
        pass
    else:
        raise AssertionError("excess settlement accepted")
    from concurrent.futures import ThreadPoolExecutor
    other = Ledger("other", ("alice", "bob", "carol"))
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: other.expense("one", "alice", 100, shares), range(20)))
    assert other.balances()["alice"] == 66
    print("remainder split, conserved balances, intent replay/conflict, settlements, race passed")

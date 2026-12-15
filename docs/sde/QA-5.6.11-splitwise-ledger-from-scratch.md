<a id="topic-5-6-11"></a>
# 5.6.11 Code a Splitwise ledger from scratch

Three Guide colleagues split a lunch costing 100 cents. A floating-point division gives repeating thirds, and rounding each share independently can lose or invent a cent. Later Bob's settlement request is retried after a lost response. We need precise shares, an explainable balance history, and a way to recognize the same logical action twice.

This is a hypothetical expense-sharing exercise inspired by the familiar product category. It does not describe Splitwise's implementation, integrations, or private business rules.

## 5.6.11.1 Decide what a balance means before storing one

A **ledger** is a retained record of financial facts from which balances can be explained. Each **posting** is one signed change to a member's balance. Positive means the group owes the member; negative means the member owes the group. We model one fixed group and one currency, INR, with integer minor units. INR identifies Indian rupees; this fixture calls each hundredth a cent generically in code, corresponding to a paisa for INR.

If Alice pays 100 and consumes a share of 34, her net credit is 66. Bob and Carol each owe 33. The postings are Alice +66, Bob -33, Carol -33, which sum to zero. Expenses redistribute obligations; they do not create net group value. This is an internal obligation ledger, not a bank balance or proof that money moved.

The group has one `Ledger` instance with fixed members. The caller must select it from authenticated group membership; accepting a group string from a request is not sufficient authorization. A full service needs durable uniqueness scoped by group plus intent identity. This object's dictionary supplies only the within-instance portion.

## 5.6.11.2 Divide the indivisible remainder deliberately

The partial equal split is:

```python
quotient, remainder = divmod(cents, len(names))
return {name: quotient + (i < remainder) for i, name in enumerate(names)}
```

`divmod(100, 3)` returns quotient 33 and remainder 1. Sort member IDs so the policy is deterministic, then give one extra minor unit to the first `remainder` members. `enumerate` supplies each member's zero-based position. The comparison is a Boolean; in this arithmetic it contributes one when true and zero otherwise. Alice receives 34, Bob 33, Carol 33.

This remainder rule is a product choice, not universal fairness. Repeated alphabetical allocation can systematically assign the extra unit to the same person. A different policy could rotate the starting member using a retained expense sequence. Whatever policy is chosen must make the shares sum exactly to the expense and remain stable on replay.

## 5.6.11.3 Record facts that explain the projection

The partial expense posting construction is:

```python
postings = {person: -share for person, share in shares.items()}
postings[payer] = postings.get(payer, 0) + cents
```

Start by charging each participant their consumed share. Then credit the payer for the full amount they advanced. The payer need not be a participant: if Alice pays for Bob's entire meal, Bob gets -100 and Alice +100. Validate all member identities, positive integer amount, nonnegative integer shares, and their exact sum before recording anything. Booleans are rejected as amounts even though Python permits Boolean integer arithmetic.

`Entry` keeps immutable tuples for postings and meaning. Balances are calculated by adding all retained postings into a fresh dictionary. This costs O(p) work for p total postings, but avoids a separate mutable balance projection in this teaching version. A large durable ledger would maintain an indexed projection with a reconciliation procedure, while preserving authoritative journal facts.

```text
expense intent -> validate shares -> retained entry
                                          |
all retained postings --------------------+-> balances
```

There is no edit-in-place API for old entries. Corrections would need explicit reversal and replacement facts with their own identities and validation. Deleting history merely to make the displayed number look right destroys the explanation for that number.

## 5.6.11.4 Recognize intent before repeating its effect

The same amount and shares can describe two genuine lunches. Use a caller-supplied logical identity such as `lunch-1`, and retain its complete meaning. A repeated identity with identical payer, amount, and shares returns the retained entry. Reusing it with a different payer raises instead of silently treating the conflict as a retry.

The original meaning is retained separately from net postings. Two different allocations can occasionally produce the same net effect; equality of balances alone does not prove equality of business intent. This follows the request-fingerprint reasoning in [5.4.1](QA-5.4.1-idempotent-consumers-and-idempotency-keys.md#topic-5-4-1).

One lock protects check-and-record. The fixture uses `RLock`, a reentrant lock, because settlement calls `balances()` while already holding that lock. An ordinary non-reentrant lock would deadlock in that nested call. Reentrancy is an intentional local implementation choice, not an excuse for arbitrary nested locking.

## 5.6.11.5 Settle obligations without rewriting the lunch

If Bob pays Alice 33 externally, recording that fact adds Bob +33 and Alice -33. Bob reaches zero; Alice falls from +66 to +33. Carol's identical settlement clears the remaining balance. Under this simplified policy, a new settlement cannot exceed the sender's current debt or the recipient's current credit.

Replay must be checked before applying those current-balance limits. After Bob's first accepted settlement his debt is already zero, but a retry should return the old receipt rather than fail as excessive. A conflicting retained identity still raises. This is evidence of retained local recording only: the script neither transfers money nor verifies a bank receipt. A real integration must reconcile external settlement evidence and authorization separately.

Net balances do not preserve pairwise debt restrictions. If the product forbids replacing “Bob owes Carol” with “Bob owes Alice” through netting, store the bilateral obligations as well. A greedy debtor-to-creditor simplification can reduce a net ledger to zero, but should not be advertised as globally minimizing payments without an appropriate proof and stated constraints.

## 5.6.11.6 Run the conserved-balance checks

Python 3.13 standard library is sufficient. The run checks the one-unit remainder, invalid allocations without balance changes, duplicate and conflicting expense identities, duplicate settlements after debt reaches zero, refusal of excessive payment, and twenty concurrent submissions of one expense identity.

Runnable file: [expense_ledger.py](code/5.6.11/expense_ledger.py). From `docs/sde`, run `python code/5.6.11/expense_ledger.py`. The complete file is reproduced below.

```python file=expense_ledger.py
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
```

## 5.6.11.7 Try a payer outside the split

Exercise: Alice pays 100 for Bob alone. Give the postings and explain whether splitting the same expense into two different request IDs should be deduplicated. Then propose an entry that reverses the original lunch without deleting it.

Solution: Alice gets +100 and Bob -100. Distinct request IDs represent distinct logical intents here, so both would be recorded; clients must retain an identity across uncertain retries. A reversal negates each original posting, references the original entry, and has its own unique identity. The full feature must additionally prevent repeated reversal and define whether later settlements affect eligibility.

The checks establish selected local accounting properties. Journal persistence, concurrent processes, multi-currency conversion, fraud controls, and external payment reconciliation remain outside this implementation.

A balance is an answer; a ledger preserves the reasons for that answer. Exact allocation and stable intent identity let a repeated request recover its result without quietly becoming a second financial fact.

## Sources

- [Python 3.13 Data Classes](https://docs.python.org/3.13/library/dataclasses.html) — Retained immutable entry records.
- [Python 3.13 Threading](https://docs.python.org/3.13/library/threading.html#rlock-objects) — Reentrant lock behavior used by the nested balance read.
- [Making retries safe with idempotent APIs](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/) — AWS Builders Library; retained caller intent and conflicts, applied to the local journal boundary.

Verified on: 2026-12-15

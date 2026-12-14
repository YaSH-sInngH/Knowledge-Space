# Chapter 21: Object-Oriented Design Foundations

## Roadmap

This chapter is written one concept at a time, in Python, because short, runnable code lets us measure what each idea buys. The concepts are not tied to the language. Every section follows the same path: something breaks, an idea replaces the break, and we count what the idea costs.

- [x] 1. The Opening Hook and the Method
- [x] 2. Objects, Classes and Encapsulation
- [x] 3. Constructors and Keeping Objects Valid
- [x] 4. Abstraction: Interfaces and Abstract Types
- [x] 5. Polymorphism
- [x] 6. Inheritance and Its Limits
- [x] 7. Association, Aggregation and Composition
- [x] 8. Procedural Versus Object-Oriented Thinking
- [x] 9. Takeaway

---

## 1. The Opening Hook and the Method

### 1.1 The headache

A team inherits a billing system. Accounts are plain dictionaries, a name and a balance, passed from function to function across five modules: checkout, refunds, subscriptions, an admin console, and a nightly batch job. The business rule is simple: a balance must never go below zero. And it is enforced the way such rules usually are, by each module that withdraws money remembering to check first.

Four of the five do. The fifth, written in a hurry two years ago, checks the balance on the main path and not on a retry path nobody tested. Every few weeks an account goes negative, support fixes the number by hand, and someone adds a sixth check somewhere in the hope that it helps. Nobody can say with confidence where the rule lives, because it lives everywhere.

The cure is old and unglamorous. Put the data and the rule that guards it in one place, and make that place the only door. This chapter is about that idea and the handful of ideas that grow out of it: classes, interfaces, polymorphism, inheritance and composition. They are usually taught as vocabulary to memorize. Here each one is introduced because something breaks without it, and each is measured.

### 1.2 Building the vocabulary

A **caller** is any piece of code that uses another piece. The headache above is about callers: every module that withdraws money is a caller of the account.

An **object** is a bundle of **state**, the values it remembers, and **behavior**, the operations that read or change that state. A **class** is a template that says what state and behavior its objects have, and an **instance** is one object made from it. The Python tutorial puts it in one line: "Classes provide a means of bundling data and functionality together." A function that belongs to an object is a **method**.

The **interface** of an object is the set of operations its callers are allowed to use. An **invariant** is a fact that must be true of an object's state at all times, such as "the balance is never negative." And **encapsulation** is the practice of keeping the state inside the object so that it changes only through the object's own methods. The methods then become the single place where the invariant is checked, and callers cannot get around them.

The word that does the work is "single." One guard can be reviewed, tested and fixed once. Five guards can each be wrong in a different way.

### 1.3 What a scattered rule costs

Compare two arrangements of the same rule.

```text
 Scattered rule                 One guard
 --------------                 ---------
 checkout --[check]--\          checkout --\
 refunds  --[check]---\         refunds  ---\
 subscr.  --[check]----> data   subscr.  ----> Account --> data
 admin    --[check]---/         admin    ---/   (one check)
 batch    --[forgot]-/          batch    --/
```

On the left, the rule is a habit that five authors must each keep. On the right it is a property of the account. Three further costs of scattering will come up in later sections: adding a new kind of account means editing every place that looks at the kind, testing one rule means running the whole system, and changing how a balance is stored means touching every module. For now we measure the first cost, because it is the one that loses money.

### 1.4 An experiment: how many accounts break?

We simulate 1,000 accounts that start with a balance of 100, and 100,000 withdrawal requests of 1 to 60 units, each at a random account. A caller that forgets the check with some small probability stands in for the careless module. The experiment runs three arrangements: dictionaries with the check repeated in every caller, an `Account` object whose only way to take money out is its own `withdraw` method, and the same object when callers reach past it and change the stored balance directly.

```python
import random


# Style A: the account is a plain dict; every module that
# withdraws repeats the balance check, and may forget it.
def withdraw_in_module(acct, amount, forgets):
    if forgets or acct["balance"] >= amount:
        acct["balance"] -= amount
        return True
    return False


# Style B: the rule lives in one place, inside the object.
class Account:
    def __init__(self, balance):
        self._balance = balance

    @property
    def balance(self):
        return self._balance

    def withdraw(self, amount):
        if amount > self._balance:
            return False
        self._balance -= amount
        return True


def run(style, requests=100_000, accounts=1_000,
        bug=0.02, seed=7):
    """How many accounts ever went below zero?"""
    rng = random.Random(seed)
    if style == "dict":
        book = [{"balance": 100} for _ in range(accounts)]
    else:
        book = [Account(100) for _ in range(accounts)]
    broken = set()
    for _ in range(requests):
        i = rng.randrange(accounts)
        amount = rng.randint(1, 60)
        forgets = rng.random() < bug      # a caller skips it
        if style == "dict":
            withdraw_in_module(book[i], amount, forgets)
            bad = book[i]["balance"] < 0
        elif style == "object":
            book[i].withdraw(amount)      # the only way in
            bad = book[i].balance < 0
        else:                             # object, but bypassed
            if forgets:
                book[i]._balance -= amount
            else:
                book[i].withdraw(amount)
            bad = book[i].balance < 0
        if bad:
            broken.add(i)
    return len(broken)
```

The measure is the number of accounts that ever went below zero. The "forgets" rate is an assumption, and we try three values.

| Chance a caller skips the check | Dictionaries, check in every caller | Object, one guard | Object, callers bypass it |
|---|---|---|---|
| 0.1% | 82 of 1,000 accounts | 0 | 82 |
| 0.5% | 345 | 0 | 345 |
| 2% | 853 | 0 | 853 |

Even a one-in-a-thousand lapse broke 82 accounts, since in this model nothing brings an account back above zero once it has dipped below. The single guard let nothing through at any rate, because no caller could reach the balance except through `withdraw`.

The third column deserves attention. When callers are free to reach past the method, the object protects nothing, and its numbers are identical to the dictionaries'. The class did not fail. The door was open. Python itself says so: "'Private' instance variables that cannot be accessed except from inside an object don't exist in Python," and the convention is only that "a name prefixed with an underscore (e.g. `_spam`) should be treated as a non-public part of the API." In languages with enforced privacy the compiler keeps callers out. In Python, the team's reviews and tools have to do it. Either way, the idea is the same, and the measurement shows what is lost when it is only an idea.

### 1.5 The method for this chapter

Every section asks the same three questions, so the chapter reads as one argument:

1. **What breaks without it?** Name the failure, and measure it where we can.
2. **What replaces it?** Name the mechanism and what it promises, in one sentence.
3. **What does it cost?** Extra code, extra indirection, or a rule the team has to keep.

The sections take the ideas in the order the failures appear.

```text
 what breaks                     what replaces it        section
 ---------------------------     --------------------    -------
 data changed from anywhere      objects, encapsulation     2
 objects built half-finished     constructors, invariants   3
 callers know too much           interfaces, abstraction    4
 a branch per kind, everywhere   polymorphism               5
 copy-paste across variants      inheritance (and limits)   6
 how parts relate is unclear     association, composition   7
 which style fits which job      procedural vs object       8
```

### 1.6 Common misconceptions

**"Object-oriented means using classes."** A class that is only a bag of public fields, with the rules elsewhere, is a dictionary with extra syntax. The experiment's third column is exactly that.

**"Private fields make the data safe."** They keep callers out only if the language or the team enforces it. Python does not, and the bypass column shows the cost of assuming otherwise.

**"More classes means better design."** Each class should earn its place by guarding an invariant or hiding a decision. Classes that guard nothing are indirection with no benefit.

**"Objects model the real world."** They model the rules your program must keep. A bank account object does not resemble a bank account. It remembers a number and refuses to let it go negative.

*We start with the first break, data that anyone can change, and with the object that takes custody of it.*

## 2. Objects, Classes and Encapsulation

### 2.1 The headache

Compliance calls the billing team with a new requirement: every change to an account's balance must leave an audit entry, saying what happened, how much, and what the balance became. The system has six functions that touch balances, scattered across modules, and the first estimate is an afternoon.

It does take an afternoon. A developer adds one line after each of the four places that change a balance, the tests pass, and the change ships. Two sprints later someone adds a transfer feature between accounts, writes it the natural way, and the audit log quietly goes missing for every transfer. Nobody notices until an auditor asks why two accounts changed by the same amount and only one of them says why.

The first change was cheap, and its cheapness was the trap. It fixed the code that existed, and did nothing for the code that was about to be written. This section follows that story twice, once with dictionaries and once with a class, and counts what each costs now and what each costs next.

### 2.2 Building the vocabulary

A class has **attributes**, the named pieces of state its objects carry, and **methods**, the functions that act on them. Inside a method, **`self`** is Python's name for the object the method is running on, so `self._balance` means "this account's balance." A **mutator** is a method that changes state, such as `charge`. A **property** is a method that callers read as if it were an attribute, and a property with no matching setter is read-only. That is how an account can show its balance without allowing it to be assigned.

Chapter 21's first section defined encapsulation as keeping state inside the object so that it changes only through the object's methods. The practical form is a **single door**: one method, used by every mutator, that is the only code allowed to write the balance. The next section's constructor, `__init__`, which sets up an object's starting state, is the only other writer.

One rule of thumb will come up repeatedly. **Tell, don't ask** means telling an object what you want done, `account.charge(10)`, rather than asking for its data and deciding yourself, `if account["balance"] >= 10`. When callers ask, they take on the object's rules. When they tell, the object keeps them.

### 2.3 The first change: the dictionary wins

Here is the dictionary version after the audit change, the one the team shipped.

```python
def charge(acct, price):
    if acct["balance"] >= price:
        acct["balance"] = round(acct["balance"] - price, 2)
        acct["log"].append(("charge", price, acct["balance"]))
        return True
    return False


def refund(acct, price):
    acct["balance"] = round(acct["balance"] + price, 2)
    acct["log"].append(("refund", price, acct["balance"]))


def renew(acct, plan_price, months):
    return charge(acct, round(plan_price * months, 2))


def adjust(acct, delta):
    if acct["balance"] + delta >= 0:
        acct["balance"] = round(acct["balance"] + delta, 2)
        acct["log"].append(("adjust", delta, acct["balance"]))


def add_interest(acct, rate):
    acct["balance"] = round(acct["balance"] * (1 + rate), 2)
    acct["log"].append(("interest", rate, acct["balance"]))


def show(acct):
    return f"{acct['name']}: ${acct['balance']:.2f}"
```

And here is the object version, which keeps the same operations but has to do more to get there.

```python
class Account:
    def __init__(self, name, balance=0.0):
        self.name = name
        self._balance = balance
        self._log = []

    @property
    def balance(self):
        return self._balance

    @property
    def log(self):
        return tuple(self._log)          # a copy, not the list

    def _apply(self, kind, amount, new_balance):
        """The only place the balance changes."""
        self._balance = round(new_balance, 2)
        self._log.append((kind, amount, self._balance))

    def charge(self, price):
        if self._balance >= price:
            self._apply("charge", price, self._balance - price)
            return True
        return False

    def refund(self, price):
        self._apply("refund", price, self._balance + price)

    def adjust(self, delta):
        if self._balance + delta >= 0:
            self._apply("adjust", delta, self._balance + delta)

    def add_interest(self, rate):
        self._apply("interest", rate, self._balance * (1+rate))

    def show(self):
        return f"{self.name}: ${self._balance:.2f}"


def renew(acct, plan_price, months):
    return acct.charge(round(plan_price * months, 2))
```

We measured both changes as lines added or removed against each version's own starting point.

| Style | Lines changed | Where |
|---|---|---|
| Dictionaries | 4 | one line in each of the four mutating functions |
| Object | 18 | all inside `Account`, none in `renew` or any other caller |

The dictionary version is the cheaper change by a wide margin, four lines against eighteen. The object version had to add a log, a read-only way to see it, and the `_apply` method, and then rewrite each mutator to call `_apply` instead of assigning the balance itself. If the story ended here, the dictionary would be the right engineering choice, and many real teams make it.

### 2.4 The next change: where the cost lands

Now the transfer feature arrives. Each style gets the code a competent developer would write by following what the file already does.

```python
# The new feature, written the natural way in each style.
def transfer_dict(src, dst, amount):
    if src["balance"] >= amount:
        src["balance"] = round(src["balance"] - amount, 2)
        dst["balance"] = round(dst["balance"] + amount, 2)


def transfer_obj(src, dst, amount):
    if src.charge(amount):
        dst.refund(amount)
```

The dictionary developer sees that balances are fields, and changes two fields. The object developer sees that accounts have `charge` and `refund`, and calls them. Neither is careless. Each used what the code offered.

We replayed 10,000 random operations over 100 accounts, each equally likely to be a charge, a refund, an adjustment, an interest credit or a transfer, and compared, for every account an operation touched, whether its balance changed and whether its log grew.

| Style | Balance changes | Changes with no audit entry |
|---|---|---|
| Dictionaries | 11,482 | 3,612 (31.5%) |
| Object | 11,482 | 0 |

Every unaudited change in the dictionary run came from a transfer, which changes two accounts and wrote no entry for either. In the object version, `charge` and `refund` already went through `_apply`, so a feature built from them is audited without its author doing anything. A count of the lines that assign a balance tells the same story. The dictionary version has four of them, in four different functions, and each is a place to forget. The object version has two: the constructor and `_apply`.

Notice what the single door bought. It did not make the first change cheaper. It made the *second* change correct, with no extra effort and no reminder in the code review.

### 2.5 A real story: GitHub and the form that could set anything

On March 4, 2012, a GitHub user "exploited a security vulnerability in the public key update form," as GitHub's own post-mortem put it. The user added a public key to the `rails` organization, which gave him the ability to push to the project, and pushed a new file as a demonstration. GitHub found he had "compromised three accounts (rails and two others that appear to have been proofs of concept)." Its stated root cause was "a failure to properly check incoming form parameters," a flaw called mass assignment, and the fix was deployed within about an hour of the attack, which GitHub timed at 8:49 am and 9:53 am Pacific.

Chris Shiflett's write-up shows how little was needed: the attacker added one hidden field to his own copy of the form, `public_key[user_id]`, set to the numeric ID of the Rails project, and the application obediently attached his key to that account. The web framework copied every submitted field into the model object, and so any caller could set any attribute. Shiflett quotes the standing warning: "without declaring `attr_accessible` or `attr_protected`, malicious users can set any column value in your database."

Read it as the third column of our first experiment, at a much larger scale. The object had a door, and an automatic copier was standing beside it that skipped the door. The remedy was to declare which attributes the outside world may set, which is a way of writing down the object's interface. The lesson for your own classes is the same: if a field should never be set by a caller, make the code say so, and do not rely on callers behaving.

### 2.6 What a class should expose

Three habits follow from the experiments.

**Expose actions, not fields.** `charge`, `refund` and `adjust` carry the rules. A `set_balance` method on every class is the dictionary again with a method call on the front, since it lets any caller write any value and then it has nowhere to check anything.

**Never hand out the real internals.** A read-only property protects nothing if what it returns can be changed. The two small classes below differ in one line.

```python
class LeakyLog:
    def __init__(self):
        self._log = ["charge 10", "refund 5"]

    @property
    def log(self):
        return self._log             # the real list


class SafeLog:
    def __init__(self):
        self._log = ["charge 10", "refund 5"]

    @property
    def log(self):
        return tuple(self._log)      # a copy


if __name__ == "__main__":
    for cls in (LeakyLog, SafeLog):
        acct = cls()
        try:
            acct.log.clear()             # a careless caller
        except AttributeError as err:
            print(cls.__name__, "refused:", err)
        print(cls.__name__, "entries left:", len(acct.log))
```

Run against a careless caller that tries to clear the log, the leaky class lost both entries, with no error. The safe class returned a tuple, and the attempt failed with "'tuple' object has no attribute 'clear'," leaving both entries in place.

**Keep the door narrow.** The fewer methods that can change state, the fewer places the invariants must be defended. In the audit example, all four mutators share one writer.

### 2.7 What it costs

The cost is real, and it is not speed. We timed a million `charge` calls in each style on this machine, on the version of each from before the audit change: about 270 nanoseconds per call for the dictionary function and 233 for the method, with the timing harness's own call included in both. That is a difference within the noise, and in neither case anywhere near a database round trip.

The cost is code and thinking. The first change took 18 lines instead of 4. The class needs a name, a constructor and a shape that callers can learn. And there is a rule to keep, which is that new code inside the class must go through `_apply`, so the class itself needs review whenever someone adds a mutator. The door is only as good as the discipline to use it.

### 2.8 Which style for which job?

- State with rules that must hold at all times (money, inventory, permissions): **a class with a single door**.
- Data that only moves between steps, with no rules attached (a row read from a file, a parsed request): **a plain record** is fine, and a class would only add ceremony.
- A language or framework that copies request fields into your objects: **declare the settable fields explicitly**, as GitHub learned.
- A collection or record you hand to callers: **a copy, or a read-only view**, never the original.

### 2.9 Common misconceptions

**"Encapsulation makes the first change easier."** In our measurement it made it harder, 18 lines against 4. It makes later changes safer, and that is a different thing.

**"Getters and setters are encapsulation."** A getter and setter for every field is a dictionary in costume. Methods named for what the business does are encapsulation.

**"A read-only property is safe."** Not if it returns the object's own list or dictionary. The leaky class above lost its whole log through a read-only property.

**"Objects are slower."** In this test the method call was no slower than the dictionary function. Measure before worrying, since for most backend code the dominant costs are elsewhere.

### 2.10 What we traded away

We chose a class and paid 14 more lines on the first change in return for a second change that needed no care. We chose a single door and accepted that every future mutator must use it. And we accepted that the whole arrangement rests on callers going through the method, a promise that Python keeps only by convention.

*A door only helps if the object is in a valid state before anyone uses it, and the next section is about the moment of creation, when an object has to be built correct or not built at all.*

## 3. Constructors and Keeping Objects Valid

### 3.1 The headache

On a Monday morning, finance finds invoices with negative totals in the billing system. Customers are being "invoiced" a minus sign, which means the company owes them money. On the same morning, the invoicing job has been crashing intermittently, and its error message reads that something of type `NoneType` has no attribute `upper`. The crash points at the invoice-formatting code, so the team spends the day reading invoice-formatting code.

The bug is somewhere else entirely. An order object is created empty, and its fields are filled in over the next few steps by whichever piece of code happens to have the data. A mobile app sent a negative quantity. A partner integration left the currency blank. Both orders were accepted, passed through pricing, tax and shipping untouched, and exploded or misbehaved at the very end, a long way from the mistake.

The question this section answers is when an object should be allowed to exist. The answer is strict and simple: only when it is valid. The sooner a bad one is refused, the closer the error is to its cause.

### 3.2 Building the vocabulary

A **constructor** is the code that runs when an object is created. In Python it is the method `__init__`. Its job is to set up the object's starting state, and, as we will argue, to refuse to create the object if that state would be invalid. **Fail fast** means rejecting bad input at the earliest point that can see it, with a message naming what was wrong, instead of passing it along.

A **dataclass** is a Python shortcut: a decorator that writes the constructor, the equality check and a readable display for a class that mainly holds values. A dataclass can define `__post_init__`, a method the generated constructor calls once the fields are set, which is the natural home for validation. The docs say it "will be called by the generated `__init__()`." A dataclass created with `frozen=True` refuses any later assignment to its fields, with a `FrozenInstanceError`.

An **immutable** object cannot change after it is created, and a **mutable** one can. A **value object** is an object defined entirely by its values, such as an amount of money or an address, where two with the same fields are interchangeable. Value objects are good candidates for immutability. **Aliasing** is two names referring to the same object, so a change through one name shows up through the other. And an **enum** is a type with a fixed list of allowed values, each with a name.

### 3.3 What must it do?

- No object exists in an invalid state, not even for a moment.
- A rejected input produces an error that names the field.
- Data that several parts of the program share cannot be changed by one of them behind the others' backs.
- States and categories are not free text.

The numbers below come from experiments on made-up traffic: 10,000 orders, of which 1% arrive broken, which is an assumption about how often real inputs go wrong.

### 3.4 Experiment: create empty, or valid-or-nothing

The first experiment feeds the same 10,000 incoming orders through two styles of order object into the same pricing and invoicing steps. In the loose style the order is created empty and the fields are assigned afterwards. In the strict style the order is a frozen dataclass whose `__post_init__` refuses a non-positive quantity, a negative price or a missing currency.

```python
import random
from dataclasses import dataclass


# --- Style 1: create empty, fill in later --------------------
class LooseOrder:
    def __init__(self):
        self.quantity = None
        self.unit_price = None
        self.currency = None


def build_loose(raw):
    order = LooseOrder()
    order.quantity = raw["quantity"]
    order.unit_price = raw["unit_price"]
    order.currency = raw["currency"]
    return order


# --- Style 2: an order is valid or it does not exist ---------
@dataclass(frozen=True)
class Order:
    quantity: int
    unit_price: float
    currency: str

    def __post_init__(self):
        if self.quantity <= 0:
            raise ValueError(f"bad quantity: {self.quantity}")
        if self.unit_price < 0:
            raise ValueError(f"bad price: {self.unit_price}")
        if not self.currency:
            raise ValueError("currency is required")


# --- The pipeline both styles feed ---------------------------
def total_with_tax(order):
    subtotal = order.quantity * order.unit_price      # price
    return round(subtotal * 1.2, 2)                   # tax


def invoice_line(order):
    money = f"{total_with_tax(order):.2f}"
    return f"{money} {order.currency.upper()}"


def raw_orders(n, bad_rate, rng):
    for _ in range(n):
        raw = {"quantity": rng.randint(1, 5),
               "unit_price": round(rng.uniform(5, 50), 2),
               "currency": "usd"}
        if rng.random() < bad_rate:
            if rng.random() < 0.5:
                raw["quantity"] = -raw["quantity"]    # UI bug
            else:
                raw["currency"] = None                # missing
        yield raw


def run(n=10_000, bad_rate=0.01, seed=11):
    rng = random.Random(seed)
    loose = {"ok": 0, "negative": 0, "crashed": 0}
    strict = {"ok": 0, "rejected": 0}
    for raw in raw_orders(n, bad_rate, rng):
        order = build_loose(raw)
        try:
            line = invoice_line(order)
            key = "negative" if line.startswith("-") else "ok"
            loose[key] += 1
        except AttributeError:
            loose["crashed"] += 1
        try:
            invoice_line(Order(**raw))
            strict["ok"] += 1
        except ValueError:
            strict["rejected"] += 1
    return loose, strict
```

About 1% of the incoming orders are broken: half have a negative quantity and half a missing currency. The results:

| Style | Good orders invoiced | Bad orders invoiced with a negative total | Bad orders crashing the invoicing step | Bad orders rejected at creation |
|---|---|---|---|---|
| Create empty, fill later | 9,899 | 55 | 46 | 0 |
| Valid or nothing | 9,899 | 0 | 0 | 101 |

The loose style let all 101 broken orders through. Fifty-five of them did the worst thing a bug can do, which is succeed: they produced well-formed invoices for negative amounts, and nothing complained. The other 46 crashed at the last step with `'NoneType' object has no attribute 'upper'`, a message that says nothing about currency, orders or partners. The strict style stopped all 101 where they were created, with messages like `currency is required` and `bad quantity: -2`, each naming the field that was wrong.

The difference is not that the strict style found errors the loose style could not. It is *where* the error appears, and so how much work it takes to find. A rejected input is an event someone can handle: return an error to the client, put the message in a queue for review, and count it. A silent negative invoice is a surprise on a Monday morning.

### 3.5 Experiment: the shared thing that changes underneath you

Validity can be lost after creation, too, when an object is shared and one holder changes it. We tested two classic ways. The first is a mutable default: a function's default argument is created once, when the function is defined, so every call that uses the default gets the same list. The second is a shared address: 1,000 orders point at one default address object, and 50 of them change their city.

```python
import random
from dataclasses import dataclass, replace


# A default that is shared by every caller ------------------
class LeakyCart:
    def __init__(self, items=[]):            # one list, ever
        self.items = items


class Cart:
    def __init__(self, items=None):
        self.items = [] if items is None else list(items)


def carts_with_foreign_items(cart_class, n=1_000, adders=50):
    carts = [cart_class() for _ in range(n)]
    who = random.Random(5).sample(range(n), adders)
    for i in who:
        carts[i].items.append(f"item-{i}")
    return sum(1 for i, c in enumerate(carts)
               if any(x != f"item-{i}" for x in c.items))


# One address object shared by many orders ------------------
@dataclass
class Address:
    street: str
    city: str


@dataclass(frozen=True)
class FrozenAddress:
    street: str
    city: str


def orders_changed_by_others(kind, n=1_000, editors=50):
    home = kind("1 Main St", "Springfield")   # shared
    orders = [home] * n
    who = set(random.Random(8).sample(range(n), editors))
    for i in who:
        if kind is Address:
            orders[i].city = "Shelbyville"       # edit in place
        else:
            orders[i] = replace(orders[i], city="Shelbyville")
    return sum(1 for i, a in enumerate(orders)
               if a.city != "Springfield" and i not in who)
```

| Case | Carts or orders affected by someone else's change |
|---|---|
| Cart with `items=[]` as the default | 1,000 of 1,000 carts held items they never added |
| Cart with `items=None` and a fresh list | 0 |
| Mutable `Address`, 50 orders edit the city | 950 other orders changed city |
| Frozen address, edits make a new object | 0 |

With the shared default, adding one item to one cart put it into every cart. With the shared address, the 50 editors moved 950 other customers to Shelbyville. Making the address frozen removed the problem by construction: the attempt to assign a field fails with `FrozenInstanceError: cannot assign to field 'city'`, and a legitimate edit builds a new object with `replace`, leaving everyone else's address alone. Python's dataclass docs are candid that this is an emulation, noting that "It is not possible to create truly immutable Python objects," so a determined caller can still get around it. They also guard the first trap in their own domain: a dataclass raises `ValueError` for an unhashable default, "the assumption is that if a value is unhashable, it is mutable," and offers `default_factory` as the fix.

### 3.6 Experiment: states that cannot be misspelled

A status stored as free text accepts anything. We fed 10,000 status updates, each one of `placed`, `paid`, `shipped` or `delivered`, with a 0.5% chance of a one-letter slip, into two stores. The text store kept whatever it was given. The enum store converted each update with `Status(word)`.

```python
import random
from enum import Enum

FLOW = ["placed", "paid", "shipped", "delivered"]


class Status(Enum):
    PLACED = "placed"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"


def typo(word, rng):
    """Drop one letter, the way a tired developer might."""
    i = rng.randrange(len(word))
    return word[:i] + word[i + 1:]


def run(updates=10_000, rate=0.005, seed=2):
    rng = random.Random(seed)
    as_text = {}                      # plain strings
    as_enum, refused = {}, 0
    for n in range(updates):
        word = rng.choice(FLOW)
        if rng.random() < rate:
            word = typo(word, rng)
        as_text[n] = word             # accepted blindly
        try:
            as_enum[n] = Status(word)
        except ValueError:
            refused += 1
    unknown = sum(1 for w in as_text.values() if w not in FLOW)
    return unknown, refused
```

The text store ended with **54 orders in a status that does not exist**, such as `shiped`, and nothing had complained. Any report counting orders by status would silently skip them. The enum store refused all 54 at the moment of assignment. The idea behind it has a name worth remembering: **make illegal states unrepresentable**, which means choosing types so that an invalid value cannot even be written down.

### 3.7 A real story: Ariane 5 and the three variables left unprotected

On 4 June 1996 the first Ariane 5 rocket veered off course and was destroyed shortly after launch. The inquiry board's report traces the failure to the inertial reference system, the on-board unit that tells the rocket where it is. Its software tried "a data conversion from 64-bit floating point to 16-bit signed integer value," and the number was too large to fit, which "resulted in an Operand Error." The inertial reference systems "ceased to function almost simultaneously at around H0 + 36.7 seconds," which the report puts at about 30 seconds after lift-off.

The detail that belongs in this section is why the fault was not caught. The report says "operations involving seven variables were at risk of leading to an Operand Error," that protection was added to four of them, and that "three of the variables were left unprotected," including the one for horizontal bias. The stated reasoning was that they were "either physically limited or that there was a large margin of safety," and for the horizontal-bias variable the report concludes that this reasoning "turned out to be faulty."

Read it with this section's lens. An assumption about the range of a value, that it will never be large, lived in the designers' judgment and not in the code. Nothing forced the question at the point where the value was created, and a value outside the assumed range went straight through. A constructor that checks its range turns a private assumption into a public rule, and when the assumption is wrong, the failure is a named error at the boundary and not a crash somewhere downstream. The report does not frame it as a constructor problem, and a checked type is only one of several defenses it implies, so take this as a reading of the story and not the inquiry's conclusion.

### 3.8 What it costs

Validation has costs, and they are worth naming. Someone must decide what happens to the 101 rejected orders, since "raise an error" only moves the question to the caller: return a rejection to the client, queue the message for review, or log and drop. Frozen objects make every change a copy, which is cheap for an address and wasteful for a large structure edited in a loop. Validation code is code, and it can be wrong: a check that is stricter than the business rule rejects good orders, which in a payment path is its own outage. And Python's immutability is by convention and by effort, as the docs say, so it protects against accidents and not against attackers.

### 3.9 Which tool for which job?

- Any object with rules about its values: **validate in the constructor**, and raise an error that names the field.
- Values with no identity of their own (money, addresses, coordinates, dates): **frozen value objects**.
- Optional collections or dictionaries as parameters: **default to `None` and build a fresh one inside**, or use a default factory.
- Fixed sets of categories (statuses, kinds, roles): **an enum**, never free text.
- Large mutable structures edited in a hot loop: **mutable inside, with a narrow interface**, as in the last section, and validation at the door.

### 3.10 Common misconceptions

**"Validation belongs in the UI."** The UI is one caller. The mobile app, the partner integration and the batch job are others, and the object is the only place all of them pass through.

**"Fail fast means crash."** It means refuse early with a clear error. What the caller does with the refusal, such as retrying, queuing or showing a message, is a separate decision.

**"Immutable means slow."** Immutable objects copy on change, and for small value objects that cost disappears next to everything else. We did not measure it here, so treat that as a rule of thumb and test it for your data.

**"A default argument is fresh on every call."** It is created once. In our test, one `items=[]` default made all 1,000 carts share a list.

**"Strings are flexible."** They are also unchecked. Fifty-four misspelled statuses went in and stayed there.

### 3.11 What we traded away

We chose validated construction and gained errors that name their cause, in exchange for rejections that someone has to handle. We chose frozen values and gained freedom from action at a distance, and paid with a copy for every change. We chose enums and gave up the convenience of arbitrary strings, in return for a status that cannot be misspelled.

*A valid object is still only useful if callers know what they may ask of it, and as objects multiply the question becomes how little a caller should have to know, which is the subject of the next section on abstraction.*

## 4. Abstraction: Interfaces and Abstract Types

### 4.1 The headache

The company's payment provider announces new pricing, and finance asks for a quote from a second provider. The engineer assigned to "see what switching would take" runs a search for the provider's function name and finds six places that call it: checkout, a retry job, subscription renewal, an admin tool, the nightly batch and a receipt page. Each one builds the provider's request in the provider's format and then inspects the response in the provider's format, comparing a status field to the exact string `"succeeded"`.

None of this was careless. When the code was written, there was one provider, and calling it directly was the shortest path. But the provider's way of doing things has now leaked into six places, and the estimate for supporting a second one is no longer "write a new client." It is "visit every call site."

This section is about drawing a line between what callers need to know ("charge this amount to this card and tell me if it worked") and what only one piece of code needs to know ("provider A wants cents under a key called `amount_cents`"). Drawing the line costs something, and we measure both sides.

### 4.2 Building the vocabulary

**Abstraction** means describing something by what it does and hiding how it does it. An **implementation** is a particular way of doing it. The **interface** from the first section, the operations callers may use, now becomes a formal **contract**: what each operation takes, what it returns, and how it fails. A caller that depends only on the contract is indifferent to which implementation stands behind it.

An **adapter** is a small class that translates one provider's dialect into the contract. An **abstract base class**, or ABC, is a class that exists to be inherited from and says which methods its children must supply, with an **abstract method** being one that is declared and not implemented. Python's docs state the consequence plainly: "A class that has a metaclass derived from `ABCMeta` cannot be instantiated unless all of its abstract methods and properties are overridden."

Python also supports **duck typing**, the habit of calling a method on an object without checking its class, on the principle that if it has the method, it will do. A **protocol** is a way of writing the contract for duck typing down: a class satisfies it simply by having the right methods, with no inheritance required. The typing documentation calls this "a static equivalent of duck typing."

### 4.3 What must it do?

- Callers depend on a contract, never on a provider's details.
- Adding a provider means adding code, not editing callers.
- An implementation that breaks the contract is caught early and loudly.
- The abstraction is honest about where it leaks.

### 4.4 Experiment: supporting a second provider

We wrote the same six call sites two ways and then added a second provider, whose API is shaped differently: provider A takes `amount_cents` and returns a dictionary with a `status` field, while provider B takes a decimal `total` string and returns an object with `ok` and `reference`. In the direct style, each call site speaks the provider's dialect. Here is one of the six before and after support for B.

```python
def renew(client, plan_cents, months, token):
    total = plan_cents * months
    r = client.create_charge(amount_cents=total, source=token)
    return r["status"] == "succeeded"
```

```python
def renew(client, provider, plan_cents, months, token):
    total = plan_cents * months
    if provider == "A":
        r = client.create_charge(amount_cents=total,
                                 source=token)
        return r["status"] == "succeeded"
    return _pay_b(client, total, token).ok
```

In the interface style, the call sites ask a gateway to `charge` and read a receipt. All six fit in the file below.

```python
# Call sites depend only on what any gateway promises.
def checkout(gw, cents, token):
    return gw.charge(cents, token).ok


def retry_failed(gw, items):
    return sum(gw.charge(c, t).ok for c, t in items)


def renew(gw, plan_cents, months, token):
    return gw.charge(plan_cents * months, token).ok


def admin_charge(gw, cents, token):
    r = gw.charge(cents, token)
    return r.reference if r.ok else None


def nightly_batch(gw, invoices):
    return sum(gw.charge(i["cents"], i["token"]).ok
               for i in invoices)


def receipt_ref(gw, cents, token):
    return gw.charge(cents, token).reference
```

And the gateways: the contract as an abstract class, and one adapter per provider, with provider B's adapter being everything the second provider cost.

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class Receipt:
    ok: bool
    reference: str


class PaymentGateway(ABC):
    """What callers may rely on, whatever the provider."""

    @abstractmethod
    def charge(self, cents, token):
        """Take `cents` from `token`; return a Receipt."""

    @abstractmethod
    def refund(self, reference):
        """Give a charge back; return True when it worked."""


class GatewayA(PaymentGateway):
    def __init__(self, client):
        self.client = client

    def charge(self, cents, token):
        r = self.client.create_charge(amount_cents=cents,
                                      source=token)
        return Receipt(r["status"] == "succeeded", r["id"])

    def refund(self, reference):
        return self.client.create_refund(charge=reference)["ok"]


class GatewayB(PaymentGateway):
    def __init__(self, client):
        self.client = client

    def charge(self, cents, token):
        r = self.client.pay(total=f"{cents / 100:.2f}",
                            currency="USD", token=token)
        return Receipt(r.ok, r.reference)

    def refund(self, reference):
        return self.client.reverse(reference).ok
```

We ran one scenario through every call site against fake versions of both providers: a good charge, a failing one, a retry batch, a renewal, an admin charge, a nightly batch and a receipt. All the combinations behaved the same, with the yes-or-no outcomes identical, and what each style cost to get there is in the table.

| Cost of supporting provider B | Direct style | Interface style |
|---|---|---|
| Existing lines edited | 66, across all six call sites | 0 |
| New code | a helper and a branch at every site | one 13-line adapter |
| Callers of the six functions | each must now pass a `provider` argument | unchanged |

The last row for the direct style is not counted in the 66, since every function that calls these six now also needs to know which provider to name. The interface style has a price of its own, and it is paid first. With only provider A, the direct version is 38 lines in total, and the interface version, callers plus contract plus adapter, is 58. With both providers it is 62 against 71. The direct style grows by about 24 lines per added provider and the interface style by about 13, so on raw line count the two draw level near a third provider, which is an extrapolation and not a measurement. Line count is not the main benefit. The main one is that a change to provider B can no longer break checkout, and that every call site can be tested against a fake gateway with no network.

### 4.5 Experiment: catching a broken implementation at startup

A contract is only worth something if breaking it is noticed. Suppose a new gateway class forgets to implement `refund`. In plain duck-typed Python, nothing complains until the first refund request arrives. With an abstract base class, the class cannot even be created. We tested both: a stream of requests of which 2% are refunds, run 2,000 times against a gateway that lacks the method and has no base class.

```python
import random
from abc import ABC, abstractmethod


class Gateway(ABC):
    @abstractmethod
    def charge(self, cents, token): ...

    @abstractmethod
    def refund(self, reference): ...


class ForgetfulGateway(Gateway):         # forgot refund()
    def charge(self, cents, token):
        return True


class ForgetfulPlain:                    # same, no base class
    def charge(self, cents, token):
        return True


def served_before_failure(gateway, rate, rng, limit=10_000):
    """Requests handled before the missing method is called."""
    for served in range(limit):
        try:
            if rng.random() < rate:
                gateway.refund("ch_1")
            else:
                gateway.charge(100, "tok")
        except AttributeError:
            return served
    return limit


def trials(count=2_000, rate=0.02):
    rng = random.Random(4)
    bad = ForgetfulPlain()
    runs = sorted(served_before_failure(bad, rate, rng)
                  for _ in range(count))
    mean = sum(runs) / count
    quiet = sum(1 for r in runs if r >= 100) / count
    return mean, runs[count // 2], quiet
```

The abstract version refused to start, with a message naming the exact problem: `Can't instantiate abstract class ForgetfulGateway without an implementation for abstract method 'refund'`. The plain version handled requests happily until a refund arrived. On average it served about 50 requests before failing, with a median of 34, and in 13.3% of the runs it served 100 or more requests without a single refund, which means a 100-request smoke test after deployment would have passed it 13.3% of the time. That figure follows directly from the 2% refund rate, since 0.98 raised to the 100th power is about 0.13.

### 4.6 Protocols: the contract without the inheritance

An abstract base class asks implementations to inherit from it. Sometimes they cannot, for instance because the class comes from a third-party library. A protocol states the contract as a shape. The tiny example below has a class that inherits from nothing and still satisfies it.

```python
from typing import Protocol, runtime_checkable


@runtime_checkable
class CanCharge(Protocol):
    def charge(self, cents, token): ...


class Homegrown:                  # inherits from nothing
    def charge(self, cents, token):
        return True


class NoCharge:
    def pay(self, cents, token):
        return True
```

The first check printed `True` and the second `False`. Two cautions come from the documentation. Protocol checking is mostly the job of a static type checker, the tool that reads code without running it. And the runtime check we used is shallow: "The runtime implementation only checks that all protocol members exist, not that they have the correct type." A protocol catches a missing method and does not catch a method that returns the wrong thing.

### 4.7 A real story: the Python database API, and the one thing it could not hide

Python's database interface is an abstraction in daily use. PEP 249 describes its purpose as encouraging "similarity between the Python modules that are used to access databases," so that code written against one database driver mostly works against another. The shared shape (open a connection, get a cursor, execute a statement, fetch rows) hides a great deal.

It does not hide everything, and the PEP says so in the open. It defines a module constant called `paramstyle` that tells you "the type of parameter marker formatting expected by the interface," and lists five possibilities: `qmark`, as in `WHERE name=?`; `numeric`, as in `WHERE name=:1`; `named`, as in `WHERE name=:name`; `format`, as in `WHERE name=%s`; and `pyformat`, as in `WHERE name=%(name)s`. The standard library's `sqlite3` reports `qmark`. A query written with question marks is therefore tied to drivers that accept them, and a driver declaring one of the other styles expects different markers. The abstraction covers the verbs and not the punctuation inside the SQL, and anything portable has to ask the driver which style it speaks.

That is what a leaky abstraction looks like in production: not a failure, but a documented place where the contract stops. The PEP does the honest thing, which is to state where.

### 4.8 What it costs

Abstraction is a bet that something will vary. Betting wrongly has two costs. The first is the up-front code we counted: 20 more lines with one provider, for flexibility nobody has used yet. The second is subtler: a contract written around the first provider's shape bakes in that shape. If provider B supported partial refunds and the contract's `refund` takes only a reference, either the contract grows or the feature leaks around it. The safest time to design a contract is when there are at least two implementations to compare, and the worst time is before there is one.

### 4.9 Which tool for which job?

- Several implementations exist, or are planned in the near term (providers, storage back ends, notification channels): **a contract, with adapters**.
- Implementations you must write and control: **an abstract base class**, so missing methods fail at creation.
- Implementations from libraries you cannot change: **a protocol**, checked by a type checker.
- One implementation and no plan for a second: **call it directly**, and extract the contract when the second arrives.
- Tests that must not touch the network: **a fake that satisfies the contract**.

### 4.10 Common misconceptions

**"Interfaces are for the day the provider changes."** They also pay every day, in tests, and in making a change to one provider unable to break callers.

**"An abstract base class is overhead."** It cost two decorators and bought a startup failure with a message that names the missing method, instead of a mid-traffic failure on the first refund.

**"A good abstraction hides everything."** It hides what callers do not need. The database API leaves the parameter style visible on purpose, because hiding it was not possible.

**"Design the interface first, then find implementations."** An interface drawn from one example copies its accidents. Two real implementations teach you what is common.

### 4.11 What we traded away

We chose a contract and paid for it up front, 58 lines where 38 would do, in return for a second provider that cost 13 new lines and no edits. We chose an abstract class and accepted inheritance, in return for refusing to start with a missing method. We accepted that a contract written too early can enshrine the first provider's quirks.

*A contract becomes useful the moment more than one thing can stand behind it, and the interesting question is how the program picks between them at the moment of a call, which is polymorphism, and the next section.*

## 5. Polymorphism

### 5.1 The headache

A small shipping module has three kinds of delivery: standard, express and freight. Five questions can be asked of any shipment: what it costs, what the label says, how many days it takes, what insurance costs and what note goes on the customs form. Each question is its own function, and each function opens with the same ladder: if the kind is standard, do this; otherwise if it is express, do that; otherwise freight.

Then sales announces same-day delivery for Monday. The engineer who adds it knows the five functions exist and edits four of them. She misses insurance. Nothing crashes, because the ladder ends in a bare `else`, which is where every kind it does not recognize falls. Same-day parcels are insured at the freight rate, a quarter of what was intended, and the first anyone hears of it is a claims report.

The bug is easy to blame on carelessness, but the structure invited it. The knowledge "what is a same-day shipment?" was scattered across five ladders, and the code gave no way to find out that one rung was missing. This section is about the alternative, in which that knowledge lives in one place and a missing piece is refused instead of absorbed.

### 5.2 Building the vocabulary

**Polymorphism** means "many shapes": one call, written once, behaving differently depending on what it is called on. In `shipment.price(2.0)`, the caller does not say which kind of shipment it holds, and each kind answers in its own way.

The mechanism underneath is **dynamic dispatch**, which means the language decides which method to run at the moment of the call, by looking at the actual class of the object in hand and not at anything written in the calling code. The older alternative is a **branch on a tag**: the code carries a string such as `"express"` and an `if` ladder inspects it. The two do the same job. They differ in where the knowledge about each kind lives.

A **registry** is a lookup table from a name to a class, so that data (a string from a request, a row from a database) can be turned into the right object. A **silent fallthrough** is a branch that catches everything not matched above it, like our bare `else`, and treats it as if it were the last case.

One more term, because the trade-off in this section needs it. Every system with several kinds of thing and several operations on them is a grid: kinds down one side, operations across the other. Code organized by operation (the ladders) keeps each column together. Code organized by kind (the classes) keeps each row together. Which one you chose decides which kind of change is cheap.

```text
              price  label  eta  insurance  customs
  standard      .      .     .       .         .   <- one class
  express       .      .     .       .         .
  freight       .      .     .       .         .
  same_day      .      .     .       .         .

  ^ one ladder per column (procedural)
  -> one class per row (object-oriented)
```

### 5.3 What must it do?

- Adding a new kind of shipment touches as few existing places as possible.
- A kind that is only half defined is refused, not silently run with the wrong rules.
- An unknown kind in incoming data fails loudly.
- The price of the mechanism is measured, not assumed.

### 5.4 Experiment: adding a kind, then adding an operation

We wrote the shipping rules both ways. Here is the ladder version of two of the five operations. The other three have the same shape.

```python
def price(kind, kg):
    if kind == "standard":
        return 5 + 1.2 * kg
    elif kind == "express":
        return 12 + 2.5 * kg
    else:                                # freight
        return 40 + 0.6 * kg
```

```python
def insurance(kind, value):
    if kind == "standard":
        return value * 0.010
    elif kind == "express":
        return value * 0.015
    else:
        return value * 0.005
```

And the object version: an abstract base class listing what every kind must answer, one class per kind, and a registry that turns a name into an object.

```python
from abc import ABC, abstractmethod


class Shipping(ABC):
    @abstractmethod
    def price(self, kg): ...

    @abstractmethod
    def label(self): ...

    @abstractmethod
    def eta_days(self): ...

    @abstractmethod
    def insurance(self, value): ...

    @abstractmethod
    def customs_note(self): ...


class Standard(Shipping):
    def price(self, kg):
        return 5 + 1.2 * kg

    def label(self):
        return "Standard"

    def eta_days(self):
        return 5

    def insurance(self, value):
        return value * 0.010

    def customs_note(self):
        return ""


class Express(Shipping):
    def price(self, kg):
        return 12 + 2.5 * kg

    def label(self):
        return "Express"

    def eta_days(self):
        return 2

    def insurance(self, value):
        return value * 0.015

    def customs_note(self):
        return "Priority"


class Freight(Shipping):
    def price(self, kg):
        return 40 + 0.6 * kg

    def label(self):
        return "Freight"

    def eta_days(self):
        return 9

    def insurance(self, value):
        return value * 0.005

    def customs_note(self):
        return "Pallet manifest required"


KINDS = {
    "standard": Standard,
    "express": Express,
    "freight": Freight,
}


def make(kind):
    return KINDS[kind]()
```

We checked that the two versions agree on every question for every kind, and then made two changes to each, counting by diffing the files. The first adds same-day delivery. Here is everything the object version needed for it:

```python
class SameDay(Shipping):
    def price(self, kg):
        return 30 + 4.0 * kg

    def label(self):
        return "Same-day"

    def eta_days(self):
        return 0

    def insurance(self, value):
        return value * 0.020

    def customs_note(self):
        return "Domestic only"
```

plus one new line in the registry, `"same_day": SameDay,`. The second change adds a sixth operation, carbon emitted per shipment, to all four kinds.

| Change | Ladder version | Object version |
|---|---|---|
| Add the kind `same_day` | 10 new lines in 5 existing functions | 18 new lines in 2 places (a class and a registry line) |
| Existing lines edited or removed | 0 | 0 |
| Existing places touched | 5 | 0 |
| Add the operation `co2_kg` | 11 new lines in 1 new function | 15 new lines in 5 places (the base and every class) |

The table is deliberately two-sided. Adding a kind is the case the object version wins, since nothing that already works is opened, and adding an operation is the case it loses, since every class must be visited. A ladder version is the reverse. Programmers have long known this as the **expression problem**: you can make one direction cheap by organizing along it, and you pay for it in the other. Neither style is simply better. The honest question is which change your system will see more of. Shipping carriers appear a few times a year, and operations on them are fairly fixed, so rows are the better axis here. A system with a handful of document types and a growing list of things to do with them could easily want the opposite.

### 5.5 Experiment: forgetting a piece

Back to the headache. We built the ladder version with same-day added everywhere except insurance, and compared it with the correct one. Then we ran the same mistake on the object side, a `SameDay` class that never defines `insurance`.

```python
import c21_s5_proc_v2 as good
import c21_s5_proc_v2_missed as missed

rows = []
for kind in ["standard", "express", "freight", "same_day"]:
    a = good.insurance(kind, 1000)
    b = missed.insurance(kind, 1000)
    rows.append((kind, a, b))
    print(f"{kind:9} intended {a:6.2f}   shipped {b:6.2f}")
wrong = [k for k, a, b in rows if a != b]
print("wrong kinds:", wrong)

# Same mistake on the object side: the method is simply missing.
from abc import ABC, abstractmethod


class Shipping(ABC):
    @abstractmethod
    def price(self, kg): ...

    @abstractmethod
    def insurance(self, value): ...


class SameDay(Shipping):
    def price(self, kg):
        return 30 + 4.0 * kg


try:
    SameDay()
except TypeError as e:
    print("TypeError:", e)
```

The output:

```text
standard  intended  10.00   shipped  10.00
express   intended  15.00   shipped  15.00
freight   intended   5.00   shipped   5.00
same_day  intended  20.00   shipped   5.00
wrong kinds: ['same_day']
TypeError: Can't instantiate abstract class SameDay without an
    implementation for abstract method 'insurance'
```

Three kinds agree, and the fourth is wrong by a factor of four with no error anywhere. On the object side, the same omission cannot get past the first line that creates a `SameDay`: the abstract class refuses, and the message names the missing method. The ladder's bare `else` is what turned a forgotten rung into a plausible-looking number. A ladder can be written to fail instead, by ending in `raise ValueError(kind)`, and that discipline is worth having. But it is discipline, which is a promise made by every future editor, while the abstract class is a rule the language enforces. The registry gives the same protection to data. Asking it for `"same-day"`, with a hyphen where the key has an underscore, raises a `KeyError` at once.

The wrong-value case deserves one more sentence. A fallthrough does not just hide a missing rung. It also converts every typo and every new kind from a future upstream system into freight, quietly, for as long as nobody checks.

### 5.6 What dispatch costs

Dynamic dispatch has a reputation for being slow, so we timed it. Three ways of getting a price for one of four kinds, one million calls each, best of five runs, using the standard library's `timeit` module:

```python
import timeit
import c21_s5_proc_v2 as proc
import c21_s5_oop_v2 as oop

TABLE = {
    "standard": lambda kg: 5 + 1.2 * kg,
    "express": lambda kg: 12 + 2.5 * kg,
    "freight": lambda kg: 40 + 0.6 * kg,
    "same_day": lambda kg: 30 + 4.0 * kg,
}
objs = {k: oop.make(k) for k in TABLE}
N = 1_000_000
kinds = ["standard", "express", "freight", "same_day"]


def run(fn):
    def go():
        for k in kinds:
            fn(k)
    t = timeit.repeat(go, number=N // 4, repeat=5)
    return min(t) / N * 1e9


chain = lambda k: proc.price(k, 2.0)
print("if/elif chain  %5.0f ns" % run(chain))
table = lambda k: TABLE[k](2.0)
print("dict of funcs  %5.0f ns" % run(table))
meth = lambda k: objs[k].price(2.0)
print("method on obj  %5.0f ns" % run(meth))
```

On this machine: if-ladder 107 ns, dictionary of functions 99 ns, method on an object 102 ns, where **ns** means nanoseconds, billionths of a second. The three are within about 8 ns of each other, and rerunning can reorder them. A single database query takes thousands of times longer than the spread between them. Dispatch method is not a performance decision in code like this.

### 5.7 A real story: Knight Capital and a flag that meant two things

On 1 August 2012, Knight Capital Group, a firm that routed stock orders for customers, lost more than $460 million in about 45 minutes. The US Securities and Exchange Commission's 2013 order against the firm gives the mechanics, and it makes a good case study in what happens when behavior is chosen by a tag and the tag's meaning drifts.

In late July, Knight deployed new code to its order-routing system. According to the SEC, the new code "also repurposed a flag that was formerly used to activate the Power Peg code", an old routine that had long been unused. The new code was to be copied to eight servers, and "one of Knights technicians did not copy the new code to one of the eight SMARS computer servers", with no second technician reviewing the deployment and, per the order, no written procedure requiring one. When trading opened on 1 August, the flag arrived on orders, and the system's behavior now depended on which version of the code was reading it. The SEC reports that the router "rapidly sent more than 4 million orders into the market when attempting to fill just 212 customer orders," and that Knight traded more than 397 million shares.

We should be careful about what this proves. The failure was in deployment, review and dead code left in place, and object-oriented design would not by itself have prevented it. The part that rhymes with this section is narrower. A single flag selected between behaviors, the set of behaviors changed, and nothing forced every reader of the flag to agree on what it meant. That is the same hazard as our bare `else`, with the stakes turned up: a tag whose meaning is spread across many places is a tag whose meaning can quietly disagree.

### 5.8 Which tool for which job?

- Kinds change often, operations are stable (carriers, payment methods, notification channels): **a class per kind**, with the registry for incoming names.
- Operations change often, kinds are stable (reports, exports, and analyses over a fixed set of document types): **ladders or functions per operation**, ended with a branch that raises.
- Two or three kinds and one operation, written once: **a plain ladder** or a dictionary of functions is shorter and perfectly safe.
- Incoming strings from outside your system: **always through a registry or a checked conversion**, so an unknown value is an error.

### 5.9 Common misconceptions

**"Polymorphism means inheritance."** Dispatch only needs several objects that answer the same call. Our classes inherit from an abstract base here, but a protocol, as in the last section, gives the same dispatch without it.

**"If-ladders on a type are always a code smell."** A three-branch ladder in one function is clearer than three classes. The smell is the same ladder repeated in five functions, which is what grows when kinds multiply.

**"Polymorphic code is slower."** We measured a spread of about 8 ns on three styles, which is smaller than the noise between runs.

**"Adding a class is always the cheap change."** Only for a new kind. A new operation was the expensive direction in our table.

### 5.10 What we traded away

We chose rows over columns. Adding same-day delivery went from touching five functions to touching none that existed, and a half-defined kind became a creation-time error instead of a quarterly claims report. In return, adding the carbon operation meant visiting every class, and the whole behavior of one operation is no longer on a single screen. We also accepted a small amount of ceremony, an abstract class and a registry, for a style that makes the right mistakes loud.

*Our classes so far have each stood alone beside a shared contract, and the obvious next temptation is to let one class borrow another's code by inheriting from it, which is powerful, easy to misuse, and the subject of the next section.*

---

## 6. Inheritance and Its Limits

### 6.1 The headache

Three notification classes, one each for email, text message and push, each contain the same eight lines: try to send, and if that fails try again, up to three times. The retry rule is a business decision, and in March it changes to five tries. Someone edits the email class and the text class and goes home. Push keeps giving up after three, and the gap shows up as a slowly rising count of customers who never received a password reset.

Inheritance exists to prevent exactly this. The shared rule goes in one parent class, each channel becomes a child that supplies only what is different, and a change to the rule is a change to one place. It is a good idea, and it is also the most overused one in the object-oriented toolbox, because the same mechanism that shares a rule also welds the child to the parent's internals. This section measures both sides: what the sharing buys, and three ways the weld hurts.

### 6.2 Building the vocabulary

**Inheritance** is a class receiving the attributes and methods of another class. The class being inherited from is the **parent**, also called the **base class** or **superclass**, and the receiving class is the **child**, **derived class** or **subclass**. A child may **override** a method, which means defining its own version to be used instead of the parent's, and may call the parent's version through `super()`, Python's way of saying "the parent's behavior here."

Inheritance is usually justified by an **is-a** relationship: an email notifier *is a* notifier. The test with teeth is **substitutability**: anywhere the program accepts the parent, a child must work without surprising the caller. A child that cannot honor the parent's promises is a misuse, whatever the nouns suggest.

A **template method** is a parent method that fixes the steps of a procedure, such as "try, check, retry," and leaves one or two steps for children to fill in. And the **fragile base class problem** is the name for this: a change inside a parent, one that looks harmless to anyone reading only the parent, breaks a child, because the child's correctness quietly depended on how the parent did its work.

The alternative to inheriting is **composition**: a class that holds another object and passes calls on to it, a pattern called **delegation**. The next section treats composition properly. Here we use it as the comparison.

```text
   Inheritance                    Composition
   -----------                    -----------
      Notifier                    Retrying -----> any sender
      /   |   \                      |            (email, sms,
  Email  Sms  Push                   v             push ...)
                                  holds a sender
   child IS-A parent              wrapper HAS-A sender
   fixed when the class is        chosen when the object is
   written                        built
```

### 6.3 What must it do?

- A shared rule lives in exactly one place.
- Writing a child never requires reading the parent's source to stay correct.
- A change inside the parent cannot silently break children.
- Variants combine freely, without a class for every combination.

### 6.4 Experiment: sharing a rule, and what it saves

Back to the headache. We wrote the notification classes two ways, with the retry loop copied into each class and with the loop in a parent that has the three channels fill in a `_deliver` step. Here is the shared version, a template method with three small children.

```python
from c21_s6_net import deliver


class Notifier:
    """Shared rule: try up to 3 times, then give up."""

    def send(self, msg):
        for attempt in range(1, 4):
            if self._deliver(msg):
                return attempt
        return 0

    def _deliver(self, msg):
        raise NotImplementedError


class Email(Notifier):
    def _deliver(self, msg):
        return deliver("email", msg)


class Sms(Notifier):
    def _deliver(self, msg):
        return deliver("sms", msg)


class Push(Notifier):
    def _deliver(self, msg):
        return deliver("push", msg)
```

Each class sends through a simulated flaky network in which every try succeeds 60% of the time. We sent 10,000 messages through each channel in each version, from the same random seed.

```text
inherited: {'Email': 9366, 'Sms': 9360, 'Push': 9332}
copied:    {'Email': 9366, 'Sms': 9360, 'Push': 9332}
same: True
```

The two arrangements deliver exactly the same messages. The copy version is the same length as the inherited version, 19 non-blank lines each, so inheritance did not save typing at three channels. What it saved was edits. The retry rule appears at 1 place in the inherited version and at 3 in the copied one, and that gap is the March incident: the number of places that must change together is the number of places someone can forget.

This is inheritance at its best, and it has a recognizable shape. The children are small. They supply a step and do not override the parent's decisions. Each really is a kind of the parent, and the parent was designed to be extended, with `_deliver` declared as the place to do it.

### 6.5 Experiment: the parent changes, the child breaks

Now the first way the weld hurts. A team writes a `Bag` class with `add` and `add_all`, and a child, `CountingBag`, that counts how many items were added. The author reads the parent, sees that `add_all` loops over `add`, and writes the child to count in `add` alone. It works, and the tests pass.

```python
class Bag:
    def __init__(self):
        self.items = []

    def add(self, item):
        self.items.append(item)

    def add_all(self, items):
        for item in items:          # leans on add()
            self.add(item)
```

Months later someone speeds up the parent by letting `add_all` extend the list in one step. As far as the parent is concerned, its promises are unchanged: everything passed to `add_all` ends up in the bag.

```python
class Bag:
    def __init__(self):
        self.items = []

    def add(self, item):
        self.items.append(item)

    def add_all(self, items):
        self.items.extend(items)    # no longer calls add()
```

Here is the child, written against the first version, followed by the same child built the other way, as a wrapper that holds a bag and counts on its own.

```python
import importlib


def inheriting(Bag):
    class CountingBag(Bag):
        """Written and tested against Bag v1."""

        def __init__(self):
            super().__init__()
            self.added = 0

        def add(self, item):
            self.added += 1
            super().add(item)
        # add_all not overridden: v1 calls add() per item
    return CountingBag


def wrapping(Bag):
    class CountingBag:
        def __init__(self):
            self._bag = Bag()
            self.added = 0

        def add(self, item):
            self.added += 1
            self._bag.add(item)

        def add_all(self, items):
            self.added += len(items)
            self._bag.add_all(items)

        def size(self):
            return len(self._bag.items)
    return CountingBag


def size_of(bag):
    if hasattr(bag, "size"):
        return bag.size()
    return len(bag.items)


if __name__ == "__main__":
    for label, maker in [("inherits", inheriting),
                         ("wraps", wrapping)]:
        for version in ("v1", "v2"):
            Bag = importlib.import_module(
                "c21_s6_bag_" + version).Bag
            bag = maker(Bag)()
            bag.add("a")
            bag.add_all(["b", "c", "d"])
            print(f"{label:9} on base {version}: counted "
                  f"{bag.added}, holds {size_of(bag)}")
```

We added one item and then three more through `add_all`, and compared what each version counted with what the bag really holds.

```text
inherits  on base v1: counted 4, holds 4
inherits  on base v2: counted 1, holds 4
wraps     on base v1: counted 4, holds 4
wraps     on base v2: counted 4, holds 4
```

On the old parent, both are right. On the new one, the inheriting child counts 1 for a bag that holds 4, with no error and no failing test unless someone wrote one for exactly this path. The wrapper counts 4 on both, because it counts in its own methods, before handing anything over, and never depended on how the parent did its work. The child inherited an *implementation detail*, namely that `add_all` happens to call `add`, which was never part of the parent's promise. Joshua Bloch's *Effective Java*, Item 18, "Favor composition over inheritance," shows the mirror image with a set that counts its additions. There the parent's `addAll` is, in the book's words, "implemented on top of its add method," so a child that counts in both places double-counts: expected three, got six. The child there broke because the parent used its own methods, and ours broke because it stopped.

### 6.6 Experiment: inheriting from a built-in that does not use its own door

The second way is closer to home. Python lets you subclass built-in types such as `dict`, and a common first move is to make a dictionary that refuses negative values by overriding `__setitem__`, the method behind `d[key] = value`. We tried it, and then tried to get a negative number in by four routes. The second class does the same override on `UserDict`, a class in the standard library that is written in Python and wraps a real dictionary. Its documentation notes that the need for it has been "partially supplanted by the ability to subclass directly from `dict`," while keeping the underlying dictionary reachable as an attribute.

```python
from collections import UserDict


def check(value):
    if value < 0:
        raise ValueError(f"negative: {value}")


class SubDict(dict):
    def __setitem__(self, key, value):
        check(value)
        super().__setitem__(key, value)


class WrapDict(UserDict):
    def __setitem__(self, key, value):
        check(value)
        super().__setitem__(key, value)


ROUTES = {
    "d['a'] = -1":     lambda cls: _set(cls),
    "d.update(...)":   lambda cls: _upd(cls),
    "d.setdefault()":  lambda cls: _sdf(cls),
    "cls(a=-1)":       lambda cls: cls(a=-1),
}


def _set(cls):
    d = cls()
    d["a"] = -1
    return d


def _upd(cls):
    d = cls()
    d.update({"a": -1})
    return d


def _sdf(cls):
    d = cls()
    d.setdefault("a", -1)
    return d


def bad_values(cls, route):
    try:
        d = ROUTES[route](cls)
    except ValueError:
        return 0
    return sum(1 for v in d.values() if v < 0)


if __name__ == "__main__":
    for cls in (SubDict, WrapDict):
        print(cls.__name__)
        for route in ROUTES:
            print(f"  {route:15} bad stored: "
                  f"{bad_values(cls, route)}")
```

```text
SubDict
  d['a'] = -1     bad stored: 0
  d.update(...)   bad stored: 1
  d.setdefault()  bad stored: 1
  cls(a=-1)       bad stored: 1
WrapDict
  d['a'] = -1     bad stored: 0
  d.update(...)   bad stored: 0
  d.setdefault()  bad stored: 0
  cls(a=-1)       bad stored: 0
```

| Route for a negative value | Subclass of `dict` | Subclass of `UserDict` |
|---|---|---|
| `d['a'] = -1` | refused | refused |
| `d.update({...})` | **stored** | refused |
| `d.setdefault('a', -1)` | **stored** | refused |
| `cls(a=-1)` | **stored** | refused |

Three of four routes walked past the override. On the built-in `dict`, `update`, `setdefault` and the constructor write to the table directly instead of calling our `__setitem__`. The override guarded one door of a building with four. In our test the `UserDict` version held because its other methods route through `__setitem__`, which is exactly the property our `Bag` parent lost in its second version. We ran this on Python 3.13, and nothing we read promises that either behavior will stay as it is, which is the point: a child built on an unpromised detail is built on sand.

### 6.7 A real story: Java's Properties, which is a table that says it holds strings

Java's `Properties` class stores configuration settings, and its keys and values are supposed to be strings. The Java documentation declares it as `public class Properties extends Hashtable<Object,Object>`: a table of anything to anything, specialized by convention to a table of strings to strings. And the docs say, with some candor, what that inheritance did to the contract: "Because Properties inherits from Hashtable, the put and putAll methods can be applied to a Properties object. Their use is strongly discouraged as they allow the caller to insert entries whose keys or values are not Strings."

The child promised more than the parent could keep, and the parent's methods stayed open. Every caller who has a `Properties` object also has `put`, and nothing prevents them from putting a number in. This is our dictionary experiment in a library that millions of programs use. The class gives the correct way to write (`setProperty`) and cannot remove the wrong way, because removing an inherited method would break the is-a promise it was built on. Reading it as a lesson in design and not a criticism of a library from another era: the parent's full surface becomes the child's surface, and the child can only add rules, not take doors away.

### 6.8 Experiment: counting classes when features combine

The third way inheritance hurts is arithmetic. Suppose the notifications need three optional extras, logging, retrying and throttling, in any combination across three channels. With inheritance, each combination is a class: three channels times eight on-or-off choices of extras is 24 classes, before anyone writes the fourth extra, which would double the number. (Multiple inheritance with mixins can reduce that, but then the order in which parents are searched decides behavior, and that is its own source of surprises.)

With composition, each extra is a wrapper that holds any sender and forwards to it. We built all 24 combinations from six classes and sent a message through each.

```python
from itertools import product


# Three channels, written once.
class Email:
    def send(self, msg):
        return f"email:{msg}"


class Sms:
    def send(self, msg):
        return f"sms:{msg}"


class Push:
    def send(self, msg):
        return f"push:{msg}"


# Three extras, each wrapping any channel.
class Logged:
    def __init__(self, inner):
        self.inner = inner

    def send(self, msg):
        return "log(" + self.inner.send(msg) + ")"


class Retried:
    def __init__(self, inner):
        self.inner = inner

    def send(self, msg):
        return "retry(" + self.inner.send(msg) + ")"


class Throttled:
    def __init__(self, inner):
        self.inner = inner

    def send(self, msg):
        return "slow(" + self.inner.send(msg) + ")"


def build(channel, extras):
    obj = channel()
    for extra in extras:
        obj = extra(obj)
    return obj


if __name__ == "__main__":
    channels = [Email, Sms, Push]
    extras = [Logged, Retried, Throttled]
    combos = 0
    for ch in channels:
        for mask in product([False, True], repeat=3):
            chosen = [e for e, on in zip(extras, mask) if on]
            build(ch, chosen).send("hi")
            combos += 1
    print("working combinations:", combos)
    print("classes written:", len(channels) + len(extras))
    print("one example:",
          build(Sms, [Logged, Retried]).send("hi"))
```

```text
working combinations: 24
classes written: 6
one example: retry(log(sms:hi))
```

All 24 combinations worked, from 6 classes written once, and the choice of extras is made when the object is built, not when the class is written. A fourth extra costs one class instead of doubling the number of subclasses. One thing to watch is that wrapper order matters: `build(Sms, [Logged, Retried])` produced `retry(log(sms:hi))`, so the retry sits outside the log, and swapping the two changes what gets logged.

### 6.9 What it costs

Inheritance's costs are mostly invisible at the moment of writing and visible at the moment of changing. The child is coupled to the parent in ways the parent's public interface does not show, so the parent's authors cannot safely improve their code without reading every child, and the child's authors cannot safely trust the parent without reading its source. Deep hierarchies make this worse, because a method's behavior is spread over several files. Composition has costs too: every forwarded method is a small piece of boilerplate, a wrapper has to forward everything callers need, and the object graph is built at runtime, so reading the class no longer tells you the full behavior.

### 6.10 Which tool for which job?

- A small family where children differ in one or two steps and the parent is designed for it: **inheritance with a template method**, as in the notifiers.
- A parent you do not control (a library class, a framework base): **composition**, or the library's own wrapper type, as `UserDict` is for `dict`.
- Behavior that combines in many ways (logging, retrying, caching, throttling): **wrappers that hold the thing they decorate**.
- An is-a relationship that fails the substitutability test (a child that must refuse some of the parent's operations): **do not inherit**. `Properties` shows the cost.
- Sharing only a few lines: **a function**. Not every reuse needs a class.

### 6.11 Common misconceptions

**"Inheritance is for code reuse."** Reuse is a side effect. The reason to inherit is that a child can stand in for its parent. Inheriting only to borrow code ties the child to the parent for no benefit in return.

**"A deeper hierarchy is a better model."** Each level adds a place where behavior may be overridden, and the answer to "where does this method come from?" gets slower to find.

**"If the parent's tests pass, the children are fine."** In the `Bag` experiment the parent's contract held and the child broke. The parent's tests cannot see the child.

**"Subclassing a built-in is the simple way."** It is the short way. Three of four routes into our `dict` subclass bypassed the guard.

**"Composition is always better."** For the notifiers, the inherited version has 1 retry site against 3 and is no longer than the copied one. Composition is the better default, and inheritance remains the right tool when the family is small, the parent is yours, and the children are true specializations.

### 6.12 What we traded away

We chose a parent for the shared retry rule and gained a single place to change it, in exchange for children that depend on how the parent works. We then saw what that dependency costs: a counting child that went wrong when a parent's internals changed, and a dictionary guard that three routes walked past. We took wrappers for combinable features and gave up the clarity of reading one class for its whole behavior, in return for 6 classes instead of 24.

*Wrapping one object around another is already a relationship between objects, and objects relate to each other in several distinct ways, with different lifetimes and different ownership, which is the subject of the next section on association, aggregation and composition.*

---

## 7. Association, Aggregation and Composition

### 7.1 The headache

A support engineer is asked to clean up the orders table, so she deletes the 200 oldest orders. A week later finance reports that revenue for an old quarter has changed, even though nobody touched it. The order lines, the rows that say which product and how many, are still in the database, and they now point at orders that do not exist. Reports that join lines to orders skip them. Reports that only sum lines still count them. The company has two answers to "what did we sell?" and no way to tell which is right.

Her colleague, meanwhile, is trying to retire ten discontinued products. The delete command works, and it also removes every order line that mentioned them, which means the company has just erased the sales history of its own best-sellers. Same operation, deleting one thing, and two opposite disasters.

The difference between those two cases is not in the code that deletes. It is in a decision nobody wrote down: when this thing goes away, what happens to the things that point at it? This section is about the three ways objects can hold on to each other, and the fact that each one answers that question differently.

### 7.2 Building the vocabulary

Start with the plainest link. An **association** is any relationship in which one object knows about another, as when a meeting is handed an employee in order to send an invitation. Neither owns the other, and the link can be as short as one method call.

An **aggregation** is an association with a "whole and parts" flavor in which the parts have a life of their own. A team holds employees, and if the team is disbanded the employees still exist and move on. A **composition** is stronger: the whole creates its parts and owns them, so they have no meaning without it. An order's lines are made when the order is made, belong to nobody else, and make no sense once the order is gone.

The measuring stick for all three is **lifetime**: what happens to the other party when this one is deleted. In practice the line between association and aggregation is blurry, and teams argue about which word applies. The experiments below sidestep the argument by asking only what survives what.

Three more terms, which are the failures that follow when lifetime is left undecided. An **orphan** is a part that outlived its owner, like an order line whose order is gone. A **dangling reference** is a link pointing at something that no longer exists. And a **cascade** is a deletion that automatically follows the links and deletes what depended on the thing, which is the right behavior for a composition and a disaster for an association.

Databases have a tool for exactly this. A **foreign key** is a column that holds the identifier of a row in another table, and **referential integrity** is the database's promise that every such identifier points at a row that exists. A foreign key can say what happens on deletion, and that setting is where the lifetime decision gets written down.

```text
   Association        Aggregation        Composition
   -----------        -----------        -----------
   Meeting ..> Emp    Team ---> Emp      Order ===> Line
   (uses briefly)     (holds, shares)    (makes, owns)

   Emp outlives       Emp outlives       Line dies with
   the meeting        the team           the order
```

### 7.3 What must it do?

- Every relationship has a stated answer to "what happens when the other side is deleted?"
- Parts that belong to a whole disappear with it, leaving no orphans.
- Things that merely refer to something are protected from losing it, or fail loudly.
- Callers do not need to know the shape of a whole's internals to use it.

### 7.4 Experiment: who outlives whom

Python can show lifetimes directly. The code below builds an order that creates its own lines, a team that is handed employees made elsewhere, and a meeting that only borrows an employee for one call. We delete the order and the team and then ask, with weak references that do not keep anything alive on their own, which of the things inside are still there.

```python
import gc
import weakref


class Line:
    def __init__(self, sku):
        self.sku = sku


class Employee:
    def __init__(self, name):
        self.name = name


class Order:
    """Composition: the order makes its lines and owns them."""

    def __init__(self, skus):
        self.lines = [Line(s) for s in skus]


class Team:
    """Aggregation: the team holds employees made elsewhere."""

    def __init__(self, members):
        self.members = list(members)


class Meeting:
    """Association: knows an employee only for one call."""

    def invite(self, employee):
        return f"invite sent to {employee.name}"


def alive_after_delete():
    order = Order(["a", "b"])
    line_refs = [weakref.ref(x) for x in order.lines]

    staff = [Employee("Asha"), Employee("Ben")]
    team = Team(staff)
    staff_refs = [weakref.ref(x) for x in staff]

    del order, team
    gc.collect()
    lines = sum(r() is not None for r in line_refs)
    people = sum(r() is not None for r in staff_refs)
    return lines, people


if __name__ == "__main__":
    lines, people = alive_after_delete()
    print("order lines still alive:", lines)
    print("team employees still alive:", people)
    print(Meeting().invite(Employee("Asha")))
```

```text
order lines still alive: 0
team employees still alive: 2
invite sent to Asha
```

All of the order's lines are gone and both employees are still alive. The employees survive because the caller's own `staff` list still holds them. That is aggregation seen from the inside: the team did not make them and did not own them, so deleting the team could not remove them. The lines went because nothing but the order held them. The three shapes also look different in code. In a composition the whole constructs its parts, as `Order.__init__` does. In an aggregation the parts arrive from outside, as with `Team(members)`. In an association the other object appears only as a method argument, as with `invite(employee)`. The shape of the constructor tells you who owns what.

One caution: this run relies on how CPython, the standard Python, frees objects, and other language runtimes decide on their own schedule when memory comes back. In a database, where nothing is freed automatically, the same question has to be answered by rules.

### 7.5 Experiment: deleting with and without a policy

We built a small store of 50 products, 1,000 orders and 1 to 5 order lines per order, where each line points at an order and a product. First we deleted the 200 oldest orders, once deleting only the order and once deleting its lines with it.

```python
import random


def build(seed=21, orders=1_000, products=50):
    rng = random.Random(seed)
    store = {
        "products": {p: f"product-{p}"
                     for p in range(products)},
        "orders": {o: {"customer": o % 97}
                   for o in range(orders)},
        "lines": [],            # (order_id, product_id, qty)
    }
    for o in range(orders):
        for _ in range(rng.randint(1, 5)):
            store["lines"].append(
                (o, rng.randrange(products), rng.randint(1, 4)))
    return store


def lines_without_order(store):
    return sum(1 for o, p, q in store["lines"]
               if o not in store["orders"])


def lines_without_product(store):
    return sum(1 for o, p, q in store["lines"]
               if p not in store["products"])


# --- deleting an order: three policies ------------------------
def delete_order_naive(store, order_id):
    del store["orders"][order_id]


def delete_order_cascade(store, order_id):
    del store["orders"][order_id]
    store["lines"] = [l for l in store["lines"]
                      if l[0] != order_id]


# --- deleting a product: three policies -----------------------
def delete_product(store, pid, policy):
    used = [l for l in store["lines"] if l[1] == pid]
    if policy == "restrict" and used:
        return False                       # refused
    del store["products"][pid]
    if policy == "cascade":                # lines vanish too
        store["lines"] = [l for l in store["lines"]
                          if l[1] != pid]
    return True


if __name__ == "__main__":
    # Part 1: remove 200 old orders.
    for name, fn in [("naive", delete_order_naive),
                     ("cascade", delete_order_cascade)]:
        s = build()
        for o in range(200):
            fn(s, o)
        print(f"orders: {name:8} orphan lines:",
              lines_without_order(s))

    # Part 2: try to remove 10 products that were sold.
    for policy in ("none", "restrict", "cascade"):
        s = build()
        before = len(s["lines"])
        refused = 0
        for pid in range(10):
            ok = delete_product(s, pid, policy)
            refused += not ok
        print(f"products: {policy:8} refused {refused:2}  "
              f"history lost {before - len(s['lines']):3}  "
              f"dangling {lines_without_product(s):3}")
```

```text
orders: naive    orphan lines: 587
orders: cascade  orphan lines: 0
products: none     refused  0  history lost   0  dangling 632
products: restrict refused 10  history lost   0  dangling   0
products: cascade  refused  0  history lost 632  dangling   0
```

| Deleting 200 orders | Orphan lines left behind |
|---|---|
| Delete the order only | 587 |
| Delete the order and its lines (cascade) | 0 |

Lines are a composition of the order, so cascading is correct, and skipping it leaves 587 lines pointing at nothing. Next we tried to delete ten products that had been sold, under three policies.

| Deleting 10 sold products | Deletes refused | Sales history lost | Lines pointing at a missing product |
|---|---|---|---|
| No policy | 0 | 0 | 632 |
| Restrict (refuse while referenced) | 10 | 0 | 0 |
| Cascade (delete the lines too) | 0 | 632 | 0 |

Here the right policy is the opposite. A line refers to a product the way a meeting refers to an employee: it is an association, and the product outlives any one order. Cascading from products to lines is how a clean-up becomes data loss, with 632 lines of history gone. Restricting is the careful answer, because the delete refuses and says why. Doing nothing leaves 632 dangling references, which is the same damage as the orphans in the first table, found later. Notice that the two tables use the same words, "delete a thing and see what depends on it," and need opposite answers. No rule of the form "always cascade" or "never cascade" is right, which is why the policy has to be a decision attached to each relationship.

### 7.6 Experiment: reaching through the whole

Composition raises a different problem. If an order contains a customer, which contains an address, which contains a city, then any code that needs the city can reach through all three. We wrote five small functions that way (a shipping label, a tax zone, a courier code, a banner and an invoice line), and a second version in which they ask the order, `order.ship_city()`, and the order asks its customer, who asks the address. Here is the second arrangement.

```python
class Address:
    def __init__(self, street, city):
        self.street = street
        self.city = city

    def city_name(self):
        return self.city


class Customer:
    def __init__(self, name, address):
        self.name = name
        self.address = address

    def city_name(self):
        return self.address.city_name()


class Order:
    def __init__(self, customer):
        self.customer = customer

    def ship_city(self):
        return self.customer.city_name()


# Callers ask the order, and nothing else.
def label(order):
    return order.ship_city().upper()


def tax_zone(order):
    return "metro" if order.ship_city() in (
        "Pune", "Delhi") else "other"


def courier(order):
    return order.ship_city()[:3] + "-" + order.customer.name


def banner(order):
    return f"Ship to {order.ship_city()}"


def invoice_line(order):
    return f"{order.customer.name}, {order.ship_city()}"
```

Then the address team renames the field `city` to `locality`, and we made that change in both versions, checking by diff.

| One field renamed | Reaching through (5 callers) | Asking the order |
|---|---|---|
| Lines edited | 6 | 2 |
| Of which in callers | 5 | 0 |
| Cost of the arrangement | none | 3 small forwarding methods, 6 lines |

When callers reach through, each of them knows the shape of the order, the customer and the address, so a change to the deepest object touches every one. When they ask, only the address and its one forwarding method knew. The guideline for this is called the **Law of Demeter**, which says an object should talk only to its immediate collaborators and not to their collaborators. A chain like `order.customer.address.city` is the symptom the law warns about. The price, as the table says, is the forwarding methods, and the cost grows with the number of questions callers ask: forwarding every field of every part is its own kind of mess.

### 7.7 A real story: two policies in one schema, and a deletion at the wrong level

The PostgreSQL manual shows the lifetime decision written down in a schema. Its example is a store with products, orders and the order items that connect them, and it states the policy in a sentence: "when someone wants to remove a product that is still referenced by an order (via `order_items`), we disallow it. If someone removes an order, the order items are removed as well." The table definition does it with two keywords, `ON DELETE RESTRICT` on the product link and `ON DELETE CASCADE` on the order link. The manual says what the second does in one line, that "when a referenced row is deleted, row(s) referencing it should be automatically deleted as well," and notes there are further options that set the reference to null or a default instead. Our two tables above are that example, run as code. We used the manual for PostgreSQL 8.0, which the page itself marks as no longer supported, and the policy is described the same way as an illustration of what foreign keys can express.

The cost of getting the level wrong appears in Atlassian's review of its April 2022 outage. By its account, the team that asked for the cleanup "provided the IDs of the entire cloud site where the apps were to be deleted," and the deletion interface "assumed the input was correct," so that "if a site ID is passed, a site would be deleted." The result was "an immediate deletion of 883 sites (representing 775 customers)," and the outage "spanned up to 14 days for a subset of these customers." One of Atlassian's stated lessons was that deletion "should only happen as a soft-delete," where data is marked deleted and kept for a retention period before being erased.

The parallel to this section is loose and worth stating carefully. The intended target was a part, an app within a site, and the operation was run against the whole. Atlassian's review describes no failure of object modeling. It points to how the request was specified, an interface that trusted its input and missing safeguards around deletion. What the story shares with ours is the shape of the hazard: a delete that can be aimed at an owner or at a part, and no safeguard between the two.

### 7.8 What it costs

Writing the policy down costs thought, once per relationship, and constraints in the database cost some work on each write and each delete. Cascades carry their own danger, as the products table showed, so a team that turns them on everywhere has replaced orphans with data loss. Restrict has a cost of its own: it makes deletion annoying, since someone must first deal with what refers to the thing. And forwarding methods to avoid reaching through add code that grows with the number of questions asked.

### 7.9 Which tool for which job?

- Parts that make no sense alone (order lines, a document's paragraphs, a form's fields): **composition**, with the whole creating them and a cascade on delete.
- Things that exist independently and are shared (products, employees, customers): **aggregation or association**, with **restrict** or a soft-delete on removal.
- Something used for one operation only: **pass it as an argument** and keep no reference.
- Deleting anything that matters: **mark it deleted first**, erase after a retention period, as Atlassian's review recommends.
- Code reading deep into another object's parts: **add a method on the nearest owner** and ask that.

### 7.10 Common misconceptions

**"Cascade is a convenience, so turn it on."** In our test, cascading from products to lines erased 632 lines of history. Cascade belongs on compositions only.

**"The database will keep references valid."** Only if the schema declares foreign keys and what happens on deletion. With no policy, 632 lines dangled in our run.

**"Aggregation versus composition is a drawing convention."** The distinction has a behavioral test, which is whether the part can outlive the whole. If it can, the whole must not delete it. If it cannot, the whole must not leave it behind.

**"Deeper access is more flexible."** Reaching through the whole made a one-field rename cost 6 edits instead of 2.

**"Soft delete is only a backup habit."** It also lets a mistaken deletion be undone before it is permanent, which was the gap in the Atlassian incident.

### 7.11 What we traded away

We chose to decide ownership for every relationship, and paid with thought and a few extra lines for forwarding methods. In return we got deletion that removes what it should and refuses what it must, and a field rename that stays inside the object that owns the field. We accepted that restrict makes cleanup harder, and that no single setting suits every relationship.

*We now have the three levels that the rest of the book builds on, the single object, the family of objects and the web of objects that hold each other, and it is time to step back and ask when this whole style of thinking pays for itself, which is what the next section does by setting procedural and object-oriented thinking side by side.*

---

## 8. Procedural Versus Object-Oriented Thinking

### 8.1 The headache

Two code reviews land in the same week. On the first, a senior engineer comments on a small script that reads a web server's log and prints the three paths with the most server errors: "We're an object-oriented shop. Please make this a class." Two days later the script has five classes and a pipeline object, and everyone who reads it needs a map.

On the second, a different team defends the opposite habit. Their shopping carts are plain dictionaries passed to plain functions, because "functions are simpler." Four different parts of the system build carts, and a fifth, added next quarter, builds one with a negative quantity that nobody catches until the totals look odd.

Both teams are following a slogan, and the slogan is the problem. Neither style is the grown-up one. They are tools with different strengths, and the useful skill is telling which problem you are holding. This section puts the same two problems through both styles, measures the result, and finishes with a short test you can apply on Monday.

### 8.2 Building the vocabulary

**Procedural thinking** treats a program as a sequence of steps. Data sits in plain structures such as lists, dictionaries and records, and **functions** act on it, one after another. The program's shape is the order of the steps.

**Object-oriented thinking** treats a program as a set of objects, each of which owns some data together with the rules for it, and which cooperate by asking one another to do things. The program's shape is the set of responsibilities.

Two supporting terms. A **pure function** gives the same output for the same input and changes nothing outside itself, which makes it easy to test and to reason about. A **pipeline** is a chain of steps in which each step's output is the next step's input, with nothing remembered between runs.

The two styles differ in what they make easy. Procedural code makes it easy to see the whole flow and to add a step. Object code makes it easy to defend rules about data over time, and to add new kinds of a thing. Most real systems need both, in different corners.

```text
   Does the data have rules that must always hold?
        |                       |
       no                      yes
        |                       |
   plain data +            an object that owns
   functions               the data and the rules
        |                       |
   Do the kinds keep multiplying?
        |                       |
       no                      yes
        |                       |
   a plain branch          a contract + one class
   is fine                 per kind (section 5)
```

### 8.3 What must it do?

- The style fits the shape of the problem, so no step is ceremony.
- A rule that must always hold has exactly one place to live.
- Adding the change we expect most is cheap.
- The two styles mix without friction.

### 8.4 Experiment: a pipeline, written both ways

First problem: take 10,000 web-server log lines of the form `path status agent`, keep the server errors (status 500 and above), count them by path, and report the top three. We wrote it as four small functions chained together, and as four classes with a `run` method plus a `Pipeline` that runs them in order.

```python
from collections import Counter


def parse(lines):
    for line in lines:
        path, status, agent = line.split()
        yield {"path": path, "status": int(status),
               "agent": agent}


def only_errors(records):
    return (r for r in records if r["status"] >= 500)


def count_paths(records):
    return Counter(r["path"] for r in records)


def top(counts, n=3):
    return counts.most_common(n)


def report(lines):
    return top(count_paths(only_errors(parse(lines))))
```

```python
from collections import Counter


class Parser:
    def run(self, lines):
        out = []
        for line in lines:
            path, status, agent = line.split()
            out.append({"path": path, "status": int(status),
                        "agent": agent})
        return out


class ErrorFilter:
    def run(self, records):
        return [r for r in records if r["status"] >= 500]


class PathCounter:
    def run(self, records):
        return Counter(r["path"] for r in records)


class TopN:
    def __init__(self, n=3):
        self.n = n

    def run(self, counts):
        return counts.most_common(self.n)


class Pipeline:
    def __init__(self, steps):
        self.steps = steps

    def run(self, data):
        for step in self.steps:
            data = step.run(data)
        return data


def report(lines):
    steps = [Parser(), ErrorFilter(), PathCounter(), TopN()]
    return Pipeline(steps).run(lines)
```

On 10,000 generated lines both versions printed exactly the same answer.

```text
[('/search', 74), ('/pay', 67), ('/cart', 61)]
```

| Pipeline | Procedural | Object-oriented |
|---|---|---|
| Non-blank lines | 14 | 30 |
| Add a "drop bot traffic" step: lines added | 4 | 6 |
| Lines edited in existing code | 1 | 1 |

The object version is more than twice as long and bought nothing. No step remembers anything between runs, there is no rule about the data that someone could break, and there is no family of kinds waiting to grow. The classes are wrappers around functions, and the `Pipeline` is a loop that the first version expressed by nesting calls. Adding the step cost nearly the same in both, since the cost of a pipeline step is the step. A **class with one method and no state** is the sign: it is a function that has been given a costume.

### 8.5 Experiment: carts with rules, written both ways

Second problem: a shopping cart priced in whole cents, with two kinds of coupon, a percentage and a fixed amount, and four places in the system that build carts. We wrote it as plain dictionaries and functions, with a branch on the coupon kind, and as a `Cart` class with a `Coupon` family, the pattern from section 5.

```python
def subtotal(cart):
    return sum(p * q for p, q in cart["items"])


def discount(cart, coupon):
    kind = coupon["kind"]
    if kind == "percent":
        return subtotal(cart) * coupon["value"] // 100
    elif kind == "fixed":
        return min(coupon["value"], subtotal(cart))
    raise ValueError(f"unknown coupon: {kind}")


def total(cart, coupon):
    return subtotal(cart) - discount(cart, coupon)


def receipt(cart, coupon):
    kind = coupon["kind"]
    if kind == "percent":
        note = f"{coupon['value']}% off"
    elif kind == "fixed":
        note = f"{coupon['value']} off"
    else:
        raise ValueError(f"unknown coupon: {kind}")
    return f"total {total(cart, coupon)} ({note})"


# Four places that build carts, as in a real code base.
def cart_from_web(rows):
    return {"items": [(r["price"], r["qty"]) for r in rows]}


def cart_from_app(pairs):
    return {"items": list(pairs)}


def cart_from_reorder(old):
    return {"items": list(old["items"])}


def cart_from_admin(price, qty):
    return {"items": [(price, qty)]}
```

```python
from abc import ABC, abstractmethod


class Coupon(ABC):
    @abstractmethod
    def discount(self, subtotal): ...

    @abstractmethod
    def note(self): ...


class Percent(Coupon):
    def __init__(self, value):
        self.value = value

    def discount(self, subtotal):
        return subtotal * self.value // 100

    def note(self):
        return f"{self.value}% off"


class Fixed(Coupon):
    def __init__(self, value):
        self.value = value

    def discount(self, subtotal):
        return min(self.value, subtotal)

    def note(self):
        return f"{self.value} off"


class Cart:
    def __init__(self, items):
        self.items = list(items)

    def subtotal(self):
        return sum(p * q for p, q in self.items)

    def total(self, coupon):
        sub = self.subtotal()
        return sub - coupon.discount(sub)

    def receipt(self, coupon):
        return f"total {self.total(coupon)} ({coupon.note()})"

    @classmethod
    def from_web(cls, rows):
        return cls([(r["price"], r["qty"]) for r in rows])

    @classmethod
    def from_app(cls, pairs):
        return cls(pairs)

    @classmethod
    def from_reorder(cls, old):
        return cls(old.items)

    @classmethod
    def from_admin(cls, price, qty):
        return cls([(price, qty)])
```

Both price a cart of 2,000 cents identically: 1,800 with 10% off and 1,700 with a 300 discount. Then two changes arrived, each applied to a clean copy of the base. The first adds a third coupon kind, a percentage with a cap on how much it can take off. The second adds a rule that every item must have a positive quantity and a non-negative price. We counted by diffing.

| Cart | Procedural | Object-oriented |
|---|---|---|
| Non-blank lines to start | 29 | 42 |
| New coupon kind: lines added, places touched | 5 lines in 2 existing functions | 8 lines in 1 new class |
| Existing lines edited for the new kind | 0, but two ladders must both be found | 0 |
| Quantity rule: lines added, places touched | 10 lines in 5 places (a checking function and all 4 builders) | 3 lines in 1 place (the constructor) |
| Existing lines edited for the rule | 4 | 0 |
| A fifth builder, written next quarter | must remember to call the check | cannot avoid it |

We confirmed that after the change every builder refused a zero quantity in both versions. The last row is a reasoning step and not a measurement, but the first section's experiment is its evidence: a rule that lives in four callers is a rule four people must remember, and the dictionary version's check is a function that a new builder is free not to call.

The object version started larger, 42 lines against 29, and it is the version where a change to the rules is one edit. That is the trade in one table: pay in size up front, and collect when the rules change or the number of builders grows. If this cart had one builder and no rules, the 13 extra lines would be pure cost.

### 8.6 A real story: the Linux kernel, object thinking in a procedural language

The Linux kernel is written in C, which has no classes, no inheritance and no method syntax, and it faces the problem of this chapter every day: dozens of filesystems must plug into the same system calls. Its documentation describes the Virtual File System layer, the VFS, as "an abstraction within the kernel which allows different filesystem implementations to coexist."

The mechanism will look familiar. The VFS defines structures of function pointers: a `struct file_operations`, which "describes how the VFS can manipulate an open file," and a `struct inode_operations`, "which describes the methods that can be performed on individual inodes," where an inode is the kernel's record for one file or directory. Each filesystem provides its own table, and the documentation says who does it: "Whoever sets up the inode is responsible for filling in the 'i_op' field." The core of the kernel then calls through whichever table the file carries, without knowing which filesystem it belongs to.

That is a contract, a family of implementations and dispatch at the moment of the call, which are sections 4 and 5 of this chapter, built from structures and pointers. The kernel documentation does not use the phrase "object-oriented," and calling it that is our reading and not theirs. The point of the story is that the ideas in this chapter are about how responsibilities are divided, and a language's class syntax is one convenient way to express them and not the only one.

### 8.7 What it costs

Choosing by problem shape has a cost too: a code base that uses both styles needs conventions about where each belongs, or newcomers cannot predict what they will find. Defaulting to objects everywhere costs the 16 extra lines the pipeline needed, multiplied across a system, plus the map that readers need. Defaulting to functions everywhere costs, as the cart showed, rules that live in many places and are defended by memory.

### 8.8 Which tool for which job?

- A flow of data through steps, with nothing remembered (log processing, report generation, format conversion): **plain functions chained together**.
- Data with rules that must always hold (money, inventory, permissions, anything with a state machine): **an object that owns the data and checks the rules**, as in sections 2 and 3.
- Several kinds of a thing, with new kinds expected: **a contract and a class per kind**, as in sections 4 and 5.
- Values with no identity (an amount, an address): **frozen records plus plain functions**.
- A class with one method and no state: **a function**.
- A system with both of the first two: **both**, with objects at the boundary that guard the data and functions in the middle that transform it.

### 8.9 Common misconceptions

**"Object-oriented is the professional style."** The pipeline in our experiment was 30 lines as objects and 14 as functions, with the same answer.

**"Functions are simpler, always."** The cart's quantity rule needed 5 places in the functional version and 1 in the object version.

**"Pick one style per project."** The decision is per problem, and often per module. A system can parse with functions and guard accounts with objects.

**"Object-oriented needs a class-based language."** The Linux kernel does it with tables of function pointers in C.

**"Classes make code reusable."** A class that wraps one function adds a name to remember and a place to look. Reuse comes from clear contracts, and either style can offer them.

### 8.10 What we traded away

We chose to let the problem decide, which costs a convention and some judgment in place of a slogan. In return the pipeline stayed at 14 lines and the cart rule stayed at 1 place. We accepted that a team now has to explain why one module is made of functions and another of classes, and that the test we gave, rules over time and kinds that multiply, is a heuristic and not a law.

*That leaves one task for this chapter: gather what the eight sections measured into a short summary of what to carry forward, which is the takeaway.*

---

## 9. Takeaway

Every idea in this chapter answers one question: when something changes, how many places must you remember to fix? Put a rule in one door, build objects valid or not at all, let callers depend on a contract, and decide who owns what when it is deleted. Then use that machinery only where the problem has rules to defend or kinds that multiply, and plain functions everywhere else.

---

## Sources

- Python Software Foundation, "The Python Tutorial, section 9: Classes" (Python 3 documentation), including section 9.6 on private variables. The experiment's caller error rates, account counts and request amounts are assumptions chosen for this section.
- GitHub, "Public Key Security Vulnerability and Mitigation" (GitHub blog, March 4, 2012), the company's own account; Chris Shiflett, "Hacking Rails (and GitHub)" (March 5, 2012). The audit-log comparison, replay counts and timings were produced by code written for this section on one machine, and the two toy codebases are ours.
- Python Software Foundation, "dataclasses: Data Classes" (Python 3 documentation), on frozen instances, post-init processing and mutable defaults; Inquiry Board, "Ariane 5, Flight 501 Failure: Report by the Inquiry Board" (Paris, 19 July 1996), sections 1.1, 2.1, 2.2 and 3.1, read from a university-hosted copy. The order, aliasing and status experiments use made-up traffic with an assumed 1% input error rate and a 0.5% slip rate.
- Python Software Foundation, "abc: Abstract Base Classes" (Python 3 documentation); "Protocols and structural subtyping" (Python typing documentation); PEP 249, "Python Database API Specification v2.0" (introduction and the `paramstyle` global). The payment-provider code, both fake provider SDKs and the 2% refund rate are ours, and line counts come from diffs of the files shown.
- US Securities and Exchange Commission, press release 2013-222, "SEC Charges Knight Capital With Violations of Market Access Rule" (October 16, 2013), and the accompanying administrative order, paragraphs 13, 15 and 17, read from a legal-database copy. The shipping rules, the forgotten-insurance test and the timings are ours, produced on one machine; the timing spread can reorder between runs.
- Oracle/OpenJDK, `java.util.Properties` (Java SE API documentation), on inheriting from `Hashtable` and the discouraged `put` and `putAll`; Python Software Foundation, "collections: Container datatypes" (Python 3 documentation), on `UserDict`; Joshua Bloch, *Effective Java*, Item 18 "Favor composition over inheritance," read from a university course copy. The notifier, bag, dictionary and combination experiments are ours, run on Python 3.13 on one machine, with an assumed 60% success rate per delivery try.
- PostgreSQL Global Development Group, "Constraints" (PostgreSQL 8.0 documentation, an unsupported release), on foreign keys and `ON DELETE` actions; Atlassian, "Post-incident review on the April 2022 outage" (Atlassian engineering blog). The lifetime, delete-policy and field-rename experiments are ours, run on Python 3.13 with made-up data (1,000 orders, 50 products), and line counts come from diffs of the files shown.
- The Linux Kernel documentation, "Overview of the Linux Virtual File System" (docs.kernel.org, 6.12 edition), on `file_operations`, `inode_operations` and filling in `i_op`. The log-pipeline and cart experiments are ours, run on Python 3.13 with 10,000 generated log lines and hand-picked cart prices in cents, and line counts come from diffs of the files shown.

Verified on: 2026-12-11
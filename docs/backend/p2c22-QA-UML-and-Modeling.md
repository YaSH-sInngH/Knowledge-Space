# Chapter 22: UML and Modeling

## Topics in this chapter

- Class diagrams, object diagrams
- Sequence diagrams, activity diagrams, state diagrams, use case diagrams
- Database schema design at LLD level (tables, indexes, constraints)
- API contracts at class/module level

## How the chapter is organized

This chapter is written one idea at a time, in Python and plain-text diagrams, because a drawing is easiest to trust when the code behind it can be run and measured. Each section starts from something that goes wrong, introduces the diagram that prevents it, and counts what it costs.

Every Python block begins with a comment giving its file name, such as `# file: c22_s2_model.py`. When a later block says `import c22_s2_model`, it means the block that carries that name, and each such file is shown in full before it is imported.

1. The Opening Hook and the Method
2. Class and Object Diagrams: What Exists and How It Connects
3. Sequence Diagrams: Who Calls Whom, and in What Order
4. Use Case and Activity Diagrams: Goals, Steps and Branches
5. State Diagrams: What a Thing May Do Next
6. Database Schema Design at the LLD Level
7. API Contracts at the Class and Module Level
8. Keeping Diagrams Honest
9. Takeaway

---

## 1. The Opening Hook and the Method

### 1.1 The headache

Two teams build a library system from the same one-page spec. It says: *A member borrows books. A book has an author. A member has a library card. Members can reserve books.* Four sentences, no one is confused, and both teams finish on time.

Integration week is a different story. Team A's loans table lets a member hold five books at once, while Team B's screen shows exactly one. Team A stores any number of authors per book, and Team B's import file has one author column. Team A treats a replacement card as a second card, and Team B treats it as a mistake and rejects it. Every one of these choices is a reasonable reading of the spec. Nobody lied, and nobody was careless.

The spec was not wrong. It was *under-determined*: each sentence is silent on a number, how many of one thing go with one of the other, and every silence is a coin flip someone makes alone. This chapter is about the drawings that stop the flip. They are not the point on their own. A diagram is useful when it forces an answer that prose let you skip.

### 1.2 Building the vocabulary

A **model** is a deliberately simplified description of a system, keeping what matters for the question at hand and leaving the rest out. A **diagram** is a drawing of part of a model. **UML**, the Unified Modeling Language, is a standard vocabulary for such drawings. The standards body that maintains it describes it as a specification defining "a graphical language for visualizing, specifying, constructing, and documenting" the artifacts of distributed object systems.

The word that matters in the headache is **multiplicity**: how many objects may sit at each end of a relationship. "A member borrows books" says nothing about it. A diagram that writes `1` on one end and `0..*` (zero or more) on the other says everything. The chapter before this one, on object-oriented design, introduced the relationships themselves, namely association, aggregation, composition and inheritance, and the diagrams here are how we draw them.

UML has many diagram types, and its reference material groups them into **structure diagrams**, which show what exists and how it is connected, and **behavior diagrams**, which show what happens and in what order. This chapter uses six, and each one exists to answer one question.

```text
 Diagram     asks                           kind
 ---------   ----------------------------   ---------
 Class       what kinds of things exist,    structure
             and how are they related?
 Object      what does one real snapshot    structure
             look like?
 Sequence    who calls whom, in what order? behavior
 Activity    what steps and decisions,      behavior
             and what can run in parallel?
 State       what states can a thing be in, behavior
             and which moves are allowed?
 Use case    who uses the system, for what  behavior
             goal?
```

Finally, there are three ways people use these drawings, and Martin Fowler's names for them are worth borrowing. In **sketch** mode, diagrams are informal and selective, drawn to talk about an idea: "The essence of sketching is selectivity," and "the focus is communication rather than completeness." In **blueprint** mode, the aim is completeness: "a detailed design for a programmer to code up," with every decision laid out. In the third, the diagrams are themselves the program. Nearly all backend teams live in sketch mode, and this chapter does too, with one exception: where a drawing is cheap to check by machine, we check it.

### 1.3 What must it do?

- A model pins down one reading wherever prose allows several.
- It is cheap enough to draw, and to redraw when the answer changes.
- Where possible, it is checked against running behavior, so it cannot quietly go stale.
- It shows only what the reader needs, since a diagram of everything is a diagram of nothing.

### 1.4 Experiment: one spec, sixteen programs

We took the four sentences and gave each a hidden question with two plausible answers: may a member hold one loan or several, may a book have one author or several, may a member have one card or several, and may a book have one reservation or a queue. Two answers on each of four questions makes 16 readings. For each reading we built a real SQLite schema that enforces it, using a uniqueness constraint where the answer is "one," and then fired four ordinary business events at it: borrowing two books, recording a second author, issuing a replacement card, and holding a book for a second member.

```python
# file: c22_s1_readings.py
import itertools
import sqlite3

# Four ordinary sentences, each readable two ways:
#   1. "A member borrows books."   one at a time, or several?
#   2. "A book has an author."     one author, or several?
#   3. "A member has a card."      one card, or several?
#   4. "Members reserve books."    one hold, or a queue?
QUESTIONS = ["loans", "authors", "cards", "reservations"]


def build(reading):
    """reading[i] True means 'many' is allowed."""
    db = sqlite3.connect(":memory:")
    one = lambda many, col: "" if many else f", UNIQUE({col})"
    db.executescript(f"""
        CREATE TABLE loan(member INT, book INT
            {one(reading[0], 'member')});
        CREATE TABLE written(book INT, author INT
            {one(reading[1], 'book')});
        CREATE TABLE card(member INT, no INT
            {one(reading[2], 'member')});
        CREATE TABLE reserve(book INT, member INT
            {one(reading[3], 'book')});
    """)
    return db


def accepts(db, sql_pair):
    """True when both inserts of an event are accepted."""
    try:
        for sql in sql_pair:
            db.execute(sql)
        return True
    except sqlite3.IntegrityError:
        return False


EVENTS = {
    "borrow 2 books":
        ["INSERT INTO loan VALUES (1, 10)",
         "INSERT INTO loan VALUES (1, 11)"],
    "book, 2 authors":
        ["INSERT INTO written VALUES (10, 1)",
         "INSERT INTO written VALUES (10, 2)"],
    "replacement card":
        ["INSERT INTO card VALUES (1, 100)",
         "INSERT INTO card VALUES (1, 101)"],
    "2 hold same book":
        ["INSERT INTO reserve VALUES (10, 1)",
         "INSERT INTO reserve VALUES (10, 2)"],
}


def profile(reading):
    return tuple(accepts(build(reading), sqls)
                 for sqls in EVENTS.values())


if __name__ == "__main__":
    readings = list(itertools.product([False, True], repeat=4))
    profiles = {r: profile(r) for r in readings}
    print("readings of the four sentences:", len(readings))
    print("distinct behaviours:", len(set(profiles.values())))
    same = sum(1 for a in readings for b in readings
               if a == b)
    pairs = len(readings) ** 2
    print(f"two readers agree on {same} of {pairs} pairs "
          f"({same / pairs:.2%})")
    print()
    print("reading  borrow2  2authors  newcard  2holds")
    for r in readings:
        code = "".join("M" if x else "1" for x in r)
        a, b, c, d = (int(x) for x in profiles[r])
        print(f"{code:8} {a:^7}  {b:^8}  {c:^7}  {d:^6}")
```

```text
readings of the four sentences: 16
distinct behaviours: 16
two readers agree on 16 of 256 pairs (6.25%)

reading  borrow2  2authors  newcard  2holds
1111        0        0         0       0   
111M        0        0         0       1   
11M1        0        0         1       0   
11MM        0        0         1       1   
1M11        0        1         0       0   
1M1M        0        1         0       1   
1MM1        0        1         1       0   
1MMM        0        1         1       1   
M111        1        0         0       0   
M11M        1        0         0       1   
M1M1        1        0         1       0   
M1MM        1        0         1       1   
MM11        1        1         0       0   
MM1M        1        1         0       1   
MMM1        1        1         1       0   
MMMM        1        1         1       1   
```

Each row is one reading of the same four sentences, with `1` meaning the system accepted the event and `0` that it refused. Every row is different. The prose supports 16 distinct programs, and no test written from the prose alone could fail any of them for being the wrong one.

The second figure is the one that explains the headache. If two readers each pick a reading independently and with equal odds, they land on the same one in 16 of 256 pairs, or 6.25%. That equal-odds assumption is generous to disagreement, since real teams share habits and many readings are unlikely, so treat 6.25% as an upper bound on the damage and not a forecast. But the size of the space matters more than the figure. Each extra ambiguous sentence doubles it: ten of them would give 1,024 readings.

### 1.5 Experiment: write the number down once

Now the same four sentences, with the diagram added. This is the whole class diagram, small enough to read in a glance, and every line of it carries a multiplicity.

```text
 +--------+ 1       0..* +--------+
 | Member |--------------|  Loan  |
 +--------+              +--------+
   | 1
   | 0..1
 +--------+
 |  Card  |  (the active card)
 +--------+

 +--------+ 1..*    1..* +--------+
 |  Book  |--------------| Author |
 +--------+              +--------+
   | 1
   | 0..*
 +-------------+
 | Reservation |
 +-------------+
```

To see whether this removes the ambiguity, we wrote the diagram's multiplicities as data and generated the schema from it, using the same builder and the same four events.

```python
# file: c22_s1_pinned.py
from c22_s1_readings import QUESTIONS, EVENTS, build, accepts

# The diagram, written down as data: the largest number of links
# one end may have to the other. "*" means no limit.
DIAGRAM = {
    "loans":        "*",    # Member 1 ---- 0..* Loan
    "authors":      "*",    # Book   1..* ---- 1..* Author
    "cards":        "1",    # Member 1 ---- 0..1 ActiveCard
    "reservations": "*",    # Book   1 ---- 0..* Reservation
}


def reading_from(diagram):
    return tuple(diagram[q] == "*" for q in QUESTIONS)


db_outcomes = [accepts(build(reading_from(DIAGRAM)), sqls)
               for sqls in EVENTS.values()]
print("diagram says:", reading_from(DIAGRAM))
for name, ok in zip(EVENTS, db_outcomes):
    print(f"  {name:18} {'accepted' if ok else 'refused'}")
```

```text
diagram says: (True, True, False, True)
  borrow 2 books     accepted
  book, 2 authors    accepted
  replacement card   refused
  2 hold same book   accepted
```

One reading survived, and so one behavior. Notice what else happened, though. The diagram says a member has at most one active card (`0..1`), and with that written down, the replacement-card event was refused. The drawing did not just resolve an ambiguity. It exposed a missing process: to issue a new card, the system must first retire the old one. In the prose version this question surfaced in integration week as a rejected card. With a number on the line it surfaced at the whiteboard, when changing it was free.

### 1.6 What it costs

Drawing costs time, and a diagram that is not updated costs more than no diagram, because it makes confident false statements. The sketch mode we use is cheap for exactly that reason: it is selective, informal and short-lived, and a drawing that has outlived its usefulness can be thrown away without ceremony. The blueprint mode costs real effort to keep complete and in step with the code, which is why the last section of this chapter looks at keeping diagrams honest by machine. And a diagram can claim a precision the thinking behind it does not have, so a `1..*` on a line only helps if someone decided it.

### 1.7 Which tool for which job?

- A conversation about a design, or a review: **a sketch**, on a whiteboard or in text, showing only the relevant part.
- A fact that must be exact and survive staff turnover (multiplicities, states, constraints): **write it where code can check it**, such as a schema or a state table, and draw from that.
- A new teammate learning a system: **a few diagrams generated from the code**, which cannot drift.
- Something obvious from the code in one screen: **no diagram**.

### 1.8 Common misconceptions

**"UML is for big upfront design."** The mode most teams use is the sketch, which Fowler describes as selective and informal, drawn to help people talk.

**"The diagram is the documentation."** A diagram answers one question. Without the question and the date it answered, it is decoration.

**"More diagrams means a better design."** Our own spec needed one diagram with four numbers on it. The value was in the numbers.

**"A diagram must be valid UML to be useful."** Fowler notes that sketchers "aren't really that bothered about wading through the detail of the UML standard," and the sketch works anyway, as long as the people reading it agree on the meaning of the lines.

### 1.9 What we traded away

We chose to spend a few minutes drawing and deciding numbers early, and we gave up the speed of starting to code from a paragraph of prose. In return, the same four sentences stopped meaning sixteen programs and started meaning one, and a missing business rule appeared before any code existed. We also accepted that a drawing can go out of date, which is why checking it against code comes later in the chapter.

*We start with the structure diagrams, since everything else in the chapter hangs on knowing which things exist and how they connect, in the next section on class and object diagrams.*

## 2. Class and Object Diagrams: What Exists and How It Connects

### 2.1 The headache

A payroll job needs to find who approves an expense, so it starts at the employee and walks up the management chain until it reaches someone with the right authority. It has run quietly for two years. One Monday it never finishes. The cause is in the data: two employees were entered, by two different administrators on the same afternoon, as each other's manager. The job walks from one to the other and back, forever.

Nothing here contradicts the design. The class diagram had a box called `Employee` with a line back to itself marked `0..1`, meaning each employee has at most one manager. The database column is a foreign key to the same table. Both are correct, and both permit a loop. The class diagram described what shape the data may take. It said nothing about which shapes are sensible.

That is the first thing to learn about structure diagrams, and the reason this section has two of them. A **class diagram** shows what *can* exist. An **object diagram** shows what *does* exist at one moment. The gap between the two is where bugs hide, and we will measure it.

### 2.2 Building the vocabulary

A **class diagram** draws each class as a box, with its name and, if needed, its attributes and operations, and draws the relationships between classes as lines. The relationships are the ones from the object-oriented chapter. An **association** is a plain "knows about" link. An **aggregation** is a "has" link where the parts live on their own, and a **composition** is a "has" link where the parts die with the whole. **Generalization** is inheritance, drawn from child to parent. UML draws aggregation with a hollow diamond and composition with a filled one. In plain text we cannot draw diamonds, so this chapter uses a small set of arrows instead:

```text
 A --> B     association       A knows about B
 A o-> B     aggregation       A holds B, B lives on its own
 A *-> B     composition       A owns B, B dies with A
 A --|> B    generalization    A is a kind of B
```

Each end of a line can carry a **multiplicity**, which says how many objects may sit at that end: `1` exactly one, `0..1` at most one, `0..*` any number, and `1..*` at least one. A line can also carry a **role name**, such as `manager`, which says what the link means, and an arrowhead for **navigability**, which says which side holds the reference. An **object diagram** looks similar but shows **instances**: boxes labelled `name : Class`, with the actual links between them at one moment in time. Where a class diagram says "an order has many lines," an object diagram says "order #1 has these two lines."

```text
 Class diagram                 Object diagram
 ----------------              -----------------------
 Order *-> 0..* OrderLine      o1 : Order
                                  |-- l1 : OrderLine
                                  '-- l2 : OrderLine
 (what is allowed)             (what is true right now)
```

### 2.3 What must it do?

- Show every relationship with its multiplicity, so no reader has to guess.
- Make ownership visible, since it decides what happens on deletion.
- Be producible from the code, so that the drawing and the program cannot disagree for long.
- Show where the diagram stops being enough, and say what else must enforce the rest.

### 2.4 Experiment: a correct diagram that permits nonsense

We took the manager link from the headache and counted how many snapshots it allows against how many make business sense. For a company of `n` employees, each one has either no manager or any of the `n` employees as a manager, so the diagram allows `(n + 1)` choices per employee. The business rule we want is that following the manager links never leads back to where it started. The code tries every combination for small companies and counts, and it also checks whether a real database, with its foreign key switched on, would stop the loop.

```python
# file: c22_s2_cycles.py
import itertools
import sqlite3

# Class diagram:  Employee 0..1 ---- manager ----> Employee
# Which snapshots (object diagrams) does that picture allow?


def has_cycle(manager_of):
    """manager_of maps employee -> manager (or None)."""
    for start in manager_of:
        seen, cur = set(), start
        while cur is not None:
            if cur in seen:
                return True
            seen.add(cur)
            cur = manager_of[cur]
    return False


def snapshots(n):
    people = range(n)
    options = [None, *people]
    for combo in itertools.product(options, repeat=n):
        yield dict(zip(people, combo))


def count(n):
    allowed = legal = 0
    for snap in snapshots(n):
        allowed += 1
        legal += not has_cycle(snap)
    return allowed, legal


def sqlite_accepts_a_cycle():
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("""CREATE TABLE emp(
        id INTEGER PRIMARY KEY,
        manager INTEGER REFERENCES emp(id))""")
    db.execute("INSERT INTO emp VALUES (1, NULL)")
    db.execute("INSERT INTO emp VALUES (2, 1)")
    db.execute("UPDATE emp SET manager = 2 WHERE id = 1")
    return db.execute("SELECT id, manager FROM emp").fetchall()


if __name__ == "__main__":
    for n in (2, 3, 4, 5):
        allowed, legal = count(n)
        print(f"{n} employees: diagram allows {allowed:5}, "
              f"business allows {legal:4} "
              f"({legal / allowed:.0%})")
    print("sqlite, foreign key ON:", sqlite_accepts_a_cycle())
```

```text
2 employees: diagram allows     9, business allows    3 (33%)
3 employees: diagram allows    64, business allows   16 (25%)
4 employees: diagram allows   625, business allows  125 (20%)
5 employees: diagram allows  7776, business allows 1296 (17%)
sqlite, foreign key ON: [(1, 2), (2, 1)]
```

| Employees | Snapshots the diagram allows | Snapshots with no loop | Share legal |
|---|---|---|---|
| 2 | 9 | 3 | 33% |
| 3 | 64 | 16 | 25% |
| 4 | 625 | 125 | 20% |
| 5 | 7,776 | 1,296 | 17% |

At five employees, five of every six shapes the diagram permits are broken in one way or another, and the share keeps falling as the company grows. These counts also include an employee who is their own manager, which is the shortest possible loop. We noted in passing that the legal counts match the formula `(n + 1)` raised to the power `n - 1` for these four sizes, but we checked no further than that.

The last line of the output is the headache in miniature. With foreign keys on and every insert valid, the database accepted employee 1 managed by 2 and employee 2 managed by 1, because a foreign key only checks that the manager exists. Nothing in either diagram or schema rules out a loop. UML lets you write a constraint next to a line in braces, such as `{acyclic}`, and that is the right thing to draw, since it states the rule. Drawing it does not enforce it. Enforcement is a check in the single place that sets a manager, the narrow door from the object-oriented chapter, or a trigger in the database.

### 2.5 Experiment: draw it from the code

A hand-drawn class diagram starts to age the moment it is finished, so we tried the opposite direction: read the classes and print the relationships. The model is a small order system written as Python dataclasses.

```python
# file: c22_s2_model.py
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Address:
    street: str
    city: str


@dataclass
class OrderLine:
    sku: str
    qty: int


@dataclass
class Customer:
    name: str
    address: Address = field(
        metadata={"link": "association"})


@dataclass
class Employee:
    name: str


@dataclass
class Team:
    members: list[Employee] = field(
        metadata={"link": "aggregation"})


@dataclass
class Order:
    customer: Customer = field(
        metadata={"link": "association"})
    lines: list[OrderLine] = field(
        metadata={"link": "composition"})
    coupon: Optional[str] = None


@dataclass
class PriorityOrder(Order):
    rush_fee: int = 0
```

The generator reads each class's fields. A field typed `list[X]` becomes `0..*`, one typed `Optional[X]` becomes `0..1`, and a plain `X` becomes `1`. Inheritance comes from the base classes. Scalar fields such as a name or a quantity are attributes, and are left out of the picture.

```python
# file: c22_s2_draw.py
import dataclasses
import inspect
import typing

import c22_s2_model as model

MARK = {"association": "-->", "aggregation": "o->",
        "composition": "*->"}


def multiplicity(tp):
    """Read 'how many' off a type hint."""
    origin = typing.get_origin(tp)
    if origin is list:
        return "0..*", typing.get_args(tp)[0]
    if origin is typing.Union:
        inner = [a for a in typing.get_args(tp)
                 if a is not type(None)]
        return "0..1", inner[0]
    return "1", tp


def lines_for(cls):
    out = []
    for base in cls.__bases__:
        if base is not object:
            out.append(f"{cls.__name__} --|> {base.__name__}")
    own = set(f.name for f in dataclasses.fields(cls))
    for base in cls.__bases__:
        if dataclasses.is_dataclass(base):
            own -= set(f.name for f in dataclasses.fields(base))
    for f in dataclasses.fields(cls):
        if f.name not in own:
            continue
        hint = typing.get_type_hints(cls)[f.name]
        mult, target = multiplicity(hint)
        if inspect.isclass(target) and \
                dataclasses.is_dataclass(target):
            kind = f.metadata.get("link", "association")
            out.append(f"{cls.__name__} {MARK[kind]} "
                       f"{mult:4} {target.__name__}"
                       f"   [{f.name}]")
    return out


if __name__ == "__main__":
    classes = [c for _, c in inspect.getmembers(model)
               if inspect.isclass(c)
               and dataclasses.is_dataclass(c)]
    for cls in classes:
        for line in lines_for(cls):
            print(line)
```

```text
Customer --> 1    Address   [address]
Order --> 1    Customer   [customer]
Order *-> 0..* OrderLine   [lines]
PriorityOrder --|> Order
Team o-> 0..* Employee   [members]
```

Reading the output as a class diagram: a `Customer` knows exactly one `Address`, an `Order` knows exactly one `Customer` and *owns* any number of `OrderLine`s, a `Team` merely holds employees, and a `PriorityOrder` is a kind of `Order`. The `coupon` field is absent because it is a plain string and not a class.

There is a lesson in what the generator could not do. It reads multiplicity from the type hints, but nothing in a type says whether `lines` are owned by the order or merely held, so we had to tag each link with its kind in the field's metadata. That is exactly the decision the previous chapter said must be written down for every relationship, and the code, left to itself, was silent. A diagram generated from code is only as informative as the code is explicit.

### 2.6 Experiment: the object diagram sees what the class diagram cannot

Now the reverse problem. We built three situations that have the identical class diagram, with every `Customer` knowing exactly one `Address`, and drew an object snapshot of each. A function walks the live objects, gives each a label such as `Address#1`, and lists the links, so two links that lead to the same object get the same label.

```python
# file: c22_s2_snapshot.py
import copy
import dataclasses

import c22_s2_model as m


def snapshot(roots):
    """List each object once, with the links between them."""
    names, rows, seen = {}, [], set()

    def label(obj):
        if id(obj) not in names:
            n = sum(1 for o in names.values()
                    if o.startswith(type(obj).__name__))
            names[id(obj)] = f"{type(obj).__name__}#{n + 1}"
        return names[id(obj)]

    def walk(obj):
        if not dataclasses.is_dataclass(obj):
            return
        if id(obj) in seen:
            return
        seen.add(id(obj))
        me = label(obj)
        for f in dataclasses.fields(obj):
            val = getattr(obj, f.name)
            kids = val if isinstance(val, list) else [val]
            for kid in kids:
                if dataclasses.is_dataclass(kid):
                    rows.append((me, f.name, label(kid)))
                    walk(kid)

    for r in roots:
        walk(r)
    return names, rows


def show(title, orders):
    names, rows = snapshot(orders)
    print(title)
    for a, field, b in rows:
        if field == "address":
            print(f"  {a:10} {field:9} -> {b}")
    print(f"  address objects: "
          f"{sum(1 for n in names.values() if 'Address' in n)}")


home = m.Address("1 Main St", "Springfield")
asha = m.Customer("Asha", home)
orders = [m.Order(asha, []) for _ in range(3)]
show("three orders, one customer:", orders)

pairs = [m.Customer("Asha", home) for _ in range(3)]
orders2 = [m.Order(c, []) for c in pairs]
show("three customers sharing one address:", orders2)

copies = [m.Customer("Asha", copy.copy(home)) for _ in range(3)]
orders3 = [m.Order(c, []) for c in copies]
show("three customers, own addresses:", orders3)
```

```text
three orders, one customer:
  Customer#1 address   -> Address#1
  address objects: 1
three customers sharing one address:
  Customer#1 address   -> Address#1
  Customer#2 address   -> Address#1
  Customer#3 address   -> Address#1
  address objects: 1
three customers, own addresses:
  Customer#1 address   -> Address#1
  Customer#2 address   -> Address#2
  Customer#3 address   -> Address#3
  address objects: 3
```

In the first case, three orders share one customer, which is ordinary. In the second, three different customers all point at the same `Address#1`. In the third, each has its own. The class diagram cannot tell the second and third apart, because it has no way to say whether the `1` on the address end is per customer or shared. The object diagram shows it in one line: one address object against three. This is the shared-address trap measured in the object-oriented chapter, where 50 edits to one shared address moved 950 other orders, and the object diagram is how you would have spotted it in review before it did.

### 2.7 A real story: the one-name assumption

In June 2010, Patrick McKenzie published an essay titled "Falsehoods Programmers Believe About Names," which is a list of assumptions that systems make and that real people break. Its list opens with the line "People have exactly one canonical full name." Others on the list include "People have exactly one full name which they go by," "People's names fit within a certain defined amount of space," and "People's names are written in ASCII."

Read as a class diagram, the first falsehood is a multiplicity: `Person 1 --> 1 Name`. The true relationship is closer to `Person 1 --> 1..* Name`, a person having several names that are used in different settings, and the shape of the code then changes. A single `name` column becomes a table, and any code that assumes one value has to ask which. The essay is not an incident report, and it describes no particular outage. It is a catalogue of multiplicities that were drawn as `1` by default, and its value to this section is that the default is where the damage hides.

### 2.8 What it costs

A class diagram is cheap to draw and expensive to keep right. A hand-drawn one drifts, and a generated one is only as good as the code's own explicitness, as the ownership tags showed. Object diagrams cost more, since they are about one moment, and a diagram of every moment is the database itself, so they are best used for the few snapshots that explain a bug or a rule. And both leave out the rules that span several objects, like our no-loop constraint, which have to be written beside the picture and enforced somewhere else.

### 2.9 Which tool for which job?

- A design conversation about which things exist and how they relate: **a hand-drawn class diagram, with multiplicities on every line**.
- A diagram that must always match the code: **generate it from the classes**, and keep ownership explicit in the code.
- Explaining a bug, a data problem or an edge case: **an object diagram of just that situation**.
- A rule that spans objects (no loops, totals that must add up): **write it as a constraint next to the diagram, and enforce it at the single door**.
- Fields that are only data (names, numbers, flags): **leave them out** of the picture unless the reader needs them.

### 2.10 Common misconceptions

**"If the class diagram is right, the data is right."** At five employees, 6,480 of the 7,776 shapes the manager link allows contained a loop.

**"A foreign key enforces the relationship."** It enforces that the target exists. Our database accepted two employees managing each other with every foreign key valid.

**"Arrows and diamonds are decoration."** They carry the ownership decision, and the generator could not draw them without being told.

**"One `1` on a line is safe."** The one-name essay lists what a default of `1` assumed about people. Every multiplicity is a claim.

### 2.11 What we traded away

We chose to treat the class diagram as a statement of what may exist, and not of what must be true, and accepted that a second kind of rule has to be written next to it. We chose a generated diagram and gave up freedom of layout and prose labels, in exchange for a picture that cannot lie about the code. And we chose to draw object diagrams sparingly, for the snapshots that explain something.

*A structure diagram says what exists, but not what happens at run time, when objects call each other in a particular order and a difference in order can be the difference between correct and broken, which is the job of the next section on sequence diagrams.*

## 3. Sequence Diagrams: Who Calls Whom, and in What Order

### 3.1 The headache

Support starts getting the same ticket. A customer buys the last unit of something, sees a charge on their card, and then a refund for the same amount a day later, with an email saying the item sold out. The money came back, so strictly nothing went wrong. But the customer spent a day believing they had bought something that did not exist, and some of them called their bank.

The code review that approved this was careful. The checkout function calls the payment service, which works. It calls the inventory service, which works. On failure it issues a refund, which also works. Every piece is correct. The problem is the order, and the order is invisible in the code: `charge` sits on line 40 of one file and `reserve` on line 71 of the next, with a refund tucked into an error branch. Nobody reading either file sees the sequence.

A **sequence diagram** exists to make that order the first thing you see. It is the diagram for questions about *when*: what happens first, who is waiting for whom, what repeats, and what happens when a step fails.

### 3.2 Building the vocabulary

A sequence diagram shows **participants** side by side as columns, each with a vertical line under it called a **lifeline**, which represents that participant over time. Time runs downward. A **message** is an arrow from one lifeline to another, labelled with what is being asked, and the vertical order of the arrows is the order in which things happen. A synchronous message is one where the sender waits for an answer, and that answer is drawn as a **reply**, usually a dashed arrow back. To keep diagrams narrow enough for a page, ours omit replies and say so, since in a synchronous call the reply is implied.

Real flows are rarely a straight line, so UML adds boxes around parts of the diagram called **combined fragments**, with a keyword in the corner: `alt` for alternatives (success path or failure path), `opt` for a step that happens only sometimes, `loop` for a repetition and `par` for steps that run at the same time. Our text diagrams fold a repetition into one arrow with a count, such as `get_line x50`, which does the work of a `loop` box.

```text
 Checkout         Payment        Inventory
     |-charge-------->               |
     |-reserve-------|--------------->
     |-refund-------->               |
        time runs downward
```

This is a sequence diagram of one real run, generated by code, and it shows the ordering problem from the headache without a word of explanation: money is taken, then stock is checked, then the money is given back. In UML the lifelines carry little boxes of their own, and arrows have different heads for different kinds of message. Our version keeps only what the question needs.

### 3.3 What must it do?

- Show the order of messages at a glance, since order is what the diagram is for.
- Show the failure path next to the success path, because the failure path is where the damage is.
- Make repetition visible, so a hundred calls cannot hide behind one line of code.
- Come from running code where possible, since a diagram of what the program does beats a diagram of what someone remembers.

### 3.4 Experiment: draw the order from a real run

We built a tiny checkout in two versions, differing only in order. Version A takes payment and then reserves stock. Version B reserves stock and then takes payment. Every call between the participants goes through a recorder, a small class that logs each message, and a function turns the log into the diagram. That means the diagrams below are not drawn by hand. They are what the code did.

```python
# file: c22_s3_trace.py
class Recorder:
    """Collects every message sent between named actors."""

    def __init__(self):
        self.msgs = []

    def send(self, src, dst, name, *args):
        self.msgs.append((src.name, dst.name, name))
        return getattr(dst, name)(*args)


class Actor:
    def __init__(self, name, rec):
        self.name, self.rec = name, rec

    def call(self, dst, method, *args):
        return self.rec.send(self, dst, method, *args)


def collapse(msgs):
    """Fold a run of identical messages into one."""
    out = []
    for m in msgs:
        if out and out[-1][0] == m:
            out[-1][1] += 1
        else:
            out.append([m, 1])
    return [(m, n) for m, n in out]


def draw(msgs, order, gap=16):
    """Draw messages as an ASCII sequence diagram."""
    base = len(order[0]) // 2 + 1
    col = {a: base + i * gap for i, a in enumerate(order)}
    width = col[order[-1]] + 2
    head = ""
    for a in order:
        head = head.ljust(col[a] - len(a) // 2) + a
    rows = [head.rstrip()]
    life = lambda: [" "] * width
    for (src, dst, name), n in collapse(msgs):
        row = life()
        for a in order:
            row[col[a]] = "|"
        lo, hi = sorted((col[src], col[dst]))
        for x in range(lo + 1, hi):
            if row[x] != "|":
                row[x] = "-"
        label = name if n == 1 else f"{name} x{n}"
        start = lo + 2
        room = gap - 3
        for i, ch in enumerate(label[:room]):
            if row[start + i] != "|":
                row[start + i] = ch
        if col[src] < col[dst]:
            row[hi] = ">"
        else:
            row[lo] = "<"
        rows.append("".join(row).rstrip())
    return "\n".join(rows)
```

```python
# file: c22_s3_flows.py
import random

from c22_s3_trace import Actor, Recorder, draw


class Inventory(Actor):
    def __init__(self, rec, in_stock=True):
        super().__init__("Inventory", rec)
        self.in_stock = in_stock

    def reserve(self):
        return self.in_stock

    def release(self):
        return True


class Payment(Actor):
    def __init__(self, rec, approves=True):
        super().__init__("Payment", rec)
        self.approves = approves
        self.charged = self.refunded = 0

    def charge(self):
        if self.approves:
            self.charged += 1
        return self.approves

    def refund(self):
        self.refunded += 1
        return True


class CheckoutA(Actor):
    """Take the money first, then reserve the stock."""

    def place(self, pay, inv):
        if not self.call(pay, "charge"):
            return "declined"
        if not self.call(inv, "reserve"):
            self.call(pay, "refund")
            return "sold out"
        return "ok"


class CheckoutB(Actor):
    """Reserve the stock first, then take the money."""

    def place(self, pay, inv):
        if not self.call(inv, "reserve"):
            return "sold out"
        if not self.call(pay, "charge"):
            self.call(inv, "release")
            return "declined"
        return "ok"


def one(style, stock, approves):
    rec = Recorder()
    pay, inv = Payment(rec, approves), Inventory(rec, stock)
    style("Checkout", rec).place(pay, inv)
    return rec.msgs


def run(style, n=10_000, seed=3):
    rng = random.Random(seed)
    refunds = released = ok = 0
    for _ in range(n):
        stock = rng.random() >= 0.03        # 3% sold out
        approves = rng.random() >= 0.05     # 5% declined
        rec = Recorder()
        pay, inv = Payment(rec, approves), Inventory(rec, stock)
        res = style("Checkout", rec).place(pay, inv)
        refunds += pay.refunded
        released += sum(m[2] == "release" for m in rec.msgs)
        ok += res == "ok"
    return ok, refunds, released


if __name__ == "__main__":
    order = ["Checkout", "Payment", "Inventory"]
    for style in (CheckoutA, CheckoutB):
        print(style.__name__, "- item sold out:")
        print(draw(one(style, False, True), order))
        print()
    for style in (CheckoutA, CheckoutB):
        ok, refunds, released = run(style)
        print(f"{style.__name__}: ok {ok}, customer refunds "
              f"{refunds}, silent releases {released}")
```

```text
CheckoutA - item sold out:
 Checkout         Payment        Inventory
     |-charge-------->               |
     |-reserve-------|--------------->
     |-refund-------->               |

CheckoutB - item sold out:
 Checkout         Payment        Inventory
     |-reserve-------|--------------->

CheckoutA: ok 9204, customer refunds 281, silent releases 0
CheckoutB: ok 9204, customer refunds 0, silent releases 498
```

The two diagrams show the item-sold-out case. Version A charges, discovers there is no stock, and refunds. Version B discovers there is no stock first and never touches the money. We then ran each version on 10,000 simulated orders, with 3% of items sold out and 5% of cards declined, and counted what each one made the customer or the company do.

| 10,000 orders | Version A: charge first | Version B: reserve first |
|---|---|---|
| Orders completed | 9,204 | 9,204 |
| Refunds the customer can see | 281 | 0 |
| Stock reservations released and never seen | 0 | 498 |

Both versions complete exactly the same orders. They differ in the price of the failures. Version A turns every sold-out order into a charge and a refund that shows on a statement, 281 of them. Version B turns every declined card into a reservation that is made and then released, 498 of them, which only the company sees. Neither is simply better: B holds stock for the length of a payment attempt, which on a very hot item can mean it looks sold out for a few seconds longer than it should. The point of the diagram is that the choice is now visible and can be made on purpose.

### 3.5 Experiment: make the repetition visible

A sequence diagram is also the quickest way to spot a loop that the code hides. A service loads an order and its lines. The naive version fetches the order and then asks the database for each line one at a time. The batched version asks for all the lines in a single message.

```python
# file: c22_s3_loop.py
from c22_s3_trace import Actor, Recorder, draw


class Db(Actor):
    def __init__(self, rec, n_lines):
        super().__init__("Database", rec)
        self.n_lines = n_lines

    def get_order(self):
        return list(range(self.n_lines))

    def get_line(self, line_id):
        return line_id

    def get_lines(self, ids):
        return list(ids)


class Service(Actor):
    def show_naive(self, db):
        ids = self.call(db, "get_order")
        return [self.call(db, "get_line", i) for i in ids]

    def show_batched(self, db):
        ids = self.call(db, "get_order")
        return self.call(db, "get_lines", ids)


def trace(method, n_lines):
    rec = Recorder()
    db, svc = Db(rec, n_lines), Service("Service", rec)
    getattr(svc, method)(db)
    return rec.msgs


if __name__ == "__main__":
    order = ["Service", "Database"]
    for method in ("show_naive", "show_batched"):
        msgs = trace(method, 50)
        print(f"{method}, 50 lines: {len(msgs)} messages")
        print(draw(msgs, order))
        print()
    for n in (5, 50, 500):
        a = len(trace("show_naive", n))
        b = len(trace("show_batched", n))
        print(f"lines {n:3}: naive {a:3} messages, batched {b}")
```

```text
show_naive, 50 lines: 51 messages
 Service        Database
    |-get_order----->
    |-get_line x50-->

show_batched, 50 lines: 2 messages
 Service        Database
    |-get_order----->
    |-get_lines----->

lines   5: naive   6 messages, batched 2
lines  50: naive  51 messages, batched 2
lines 500: naive 501 messages, batched 2
```

For an order with 50 lines the naive version sends 51 messages and the batched version sends 2. The diagram is where the difference shows up, as the line `get_line x50` that no one wrote on purpose. Across sizes the gap grows without limit: 6 messages against 2 for 5 lines, 501 against 2 for 500. This is the N+1 query problem, one query to find the items and then N more to fetch each of them, and it is hard to see in code because the loop is one innocent-looking line. In a sequence diagram it is the longest arrow on the page.

### 3.6 Experiment: when the reply is lost

The hardest thing a sequence diagram shows is the case in which an arrow arrives and the reply does not. A client sends a charge request, the server processes it, and the reply is lost on the way back. From the client's side, the request and the reply look the same as a request that never arrived. So it sends it again.

```text
 Client             Server           Card network
   |                 |                    |
   |--charge #1----->|--charge----------->|
   |                 |<-ok----------------|
   | X reply lost    |                    |
   | (client times out)                   |
   |--charge #2----->|--charge----------->| <- again
   |<---ok-----------|                    |
```

We simulated 10,000 payments in which 2% of replies are lost and the client retries up to three times. We tried three setups: retries with a fresh request every time, retries that send a request identifier the server ignores, and retries that send an identifier the server remembers and answers from memory.

```python
# file: c22_s3_retry.py
import random
import uuid


class Server:
    """Charges cards. Optionally remembers request ids."""

    def __init__(self, dedupe):
        self.dedupe = dedupe
        self.seen = {}
        self.charges = 0

    def charge(self, request_id):
        if self.dedupe and request_id in self.seen:
            return self.seen[request_id]   # same answer
        self.charges += 1
        self.seen[request_id] = "ok"
        return "ok"


def pay(server, rng, lose_reply, use_key, tries=3):
    key = str(uuid.UUID(int=rng.getrandbits(128)))
    for attempt in range(tries):
        rid = key if use_key else f"{key}-{attempt}"
        result = server.charge(rid)
        if rng.random() >= lose_reply:     # reply arrived
            return result
    return "gave up"


def run(dedupe, use_key, n=10_000, lose=0.02, seed=9):
    rng = random.Random(seed)
    server = Server(dedupe)
    for _ in range(n):
        pay(server, rng, lose, use_key)
    return server.charges - n


if __name__ == "__main__":
    print("payments: 10,000, replies lost 2% of the time")
    cases = [("retry, no key", False, False),
             ("retry, key sent, ignored", False, True),
             ("retry, key sent, honored", True, True)]
    for label, dedupe, use_key in cases:
        extra = run(dedupe, use_key)
        print(f"  {label:26} extra charges: {extra}")
```

```text
payments: 10,000, replies lost 2% of the time
  retry, no key              extra charges: 197
  retry, key sent, ignored   extra charges: 197
  retry, key sent, honored   extra charges: 0
```

| 10,000 payments, 2% of replies lost | Extra charges |
|---|---|
| Retry with a fresh request each time | 197 |
| Retry with an identifier, server ignores it | 197 |
| Retry with an identifier, server honors it | 0 |

About 2% of customers, 197 of 10,000, were charged twice, which matches the 2% loss rate. Sending an identifier alone changed nothing, because a key the server does not check protects no one. When the server remembers the identifier and answers a repeat from memory, the duplicates vanish.

### 3.7 A real story: the retry that Stripe designed around

Stripe's engineering blog describes this exact diagram in a post from 22 February 2017, written by Brandur Leach. It explains that after a network failure "the success of the operation is ambiguous from the perspective of the client," and that the client then "doesn't know whether retrying the operation is safe." The remedy it describes is the one our third setup used: "a client generates a unique ID to identify just that operation," and when a request arrives again with the same identifier after the first one succeeded, "the server simply replies with a cached result of the successful operation."

The sequence diagram is the right tool to explain it, because the whole problem sits in one place the code cannot show: the instant between the server finishing the work and the client hearing about it. Our own experiment is a toy, and the post covers more than this one case. What it shows for our purposes is that the situation drawn above, a lost reply followed by a retry, is the one a production payments API is designed around.

### 3.8 What it costs

A sequence diagram shows one scenario, so a real feature needs several: the happy path, each important failure, and the retry case. They are also easy to get wrong in the other direction, as a picture so full of `alt` boxes and arrows that nobody reads it. A recorded diagram, like ours, shows exactly one run, which is accurate but not exhaustive. And our diagrams omit replies, timing and concurrency, which means they cannot show how long anything takes or what runs in parallel. We did not measure parallelism in this section.

### 3.9 Which tool for which job?

- Debating the order of two or three steps: **a quick hand-drawn sequence diagram**, with the failure path drawn next to the success path.
- Understanding what a real request does: **record the calls and generate the diagram**.
- A suspected N+1 or other repetition: **count messages per request** and look for the arrow with the big multiplier.
- Anything that crosses a network and can time out: **draw the lost-reply case explicitly**, then decide what makes a retry safe.
- A single in-process function with no collaborators: **no diagram**; read the code.

### 3.10 Common misconceptions

**"If every step is correct, the flow is correct."** Both checkout versions were made of correct steps, and only one avoided 281 customer-visible refunds.

**"A retry is always harmless."** Retrying without a server-side check gave 197 duplicate charges in 10,000 payments.

**"Sending an idempotency key makes a request safe."** In our run the identifier made no difference until the server remembered it.

**"The number of lines of code shows the number of calls."** One line of the naive loader produced 50 messages.

### 3.11 What we traded away

We chose to draw interactions from recorded runs, and gave up the freedom to draw things that did not happen, such as a scenario nobody has tried. In exchange the diagram cannot disagree with the program. We chose to leave out replies and timing, so the pictures stay narrow and readable, at the cost of saying nothing about speed or concurrency.

*A sequence diagram follows one conversation between components, but the person at the start of it has goals, and the flows have branches that no single run covers, which is where use case diagrams and activity diagrams come in, in the next section.*

## 4. Use Case and Activity Diagrams: Goals, Steps and Branches

### 4.1 The headache

A checkout flow has six decisions in it: is the buyer a member or a guest, is there a coupon, does it ship at home or abroad, is it paid by card or wallet, is there gift wrap, and is the delivery standard or express. The test plan is thorough by the usual measure. There is one test for the normal case and one more for each unusual branch, seven tests in all, and every box and arrow in the flow is exercised at least once. The tests pass. The release goes out.

Two weeks later finance notices that customers abroad who use a coupon are being charged tax on the price *before* the discount. No test ever combined those two choices. Each branch was tested alone, and the bug lives only where two of them meet.

It is tempting to say "test more," but the count shows why that is a trap. Six yes-or-no decisions make 64 distinct routes through the flow, and a seventh would make 128. You cannot test them all, so you need to choose, and to choose you must first be able to *see* the routes. That is the job of the **activity diagram**, and its companion, the **use case diagram**, answers the question one step earlier: whose goals is this flow serving in the first place?

### 4.2 Building the vocabulary

A **use case** is a goal that someone wants to accomplish with the system, named as a short verb and noun, such as "borrow a book" or "waive a fine." An **actor** is a *role* that wants it, and not a particular person: a librarian and an administrator may be the same human on different days. A **use case diagram** draws actors on the outside, goals inside a box called the **system boundary**, and a line from each actor to each goal they pursue. UML also allows two links between goals: an **include** means one goal always contains another, such as "borrow a book" including "check the member's fines," and an **extend** means a goal can optionally be added on to another one. Each use case has a **main flow**, the straightforward path to success, and **alternate flows** for the variations and failures.

```text
                  +------ Library system ------+
 [Member] --------|-- (borrow a book)          |
          --------|-- (return a book)          |
          --------|-- (pay a fine)             |
                  |                            |
 [Librarian] -----|-- (return for a member)    |
             -----|-- (waive a fine)           |
                  |                            |
 [Admin] ---------|-- (remove a member)        |
                  +----------------------------+
```

An **activity diagram** draws one flow as a graph. Each **action** is a rounded box, shown as `[like this]` here. A **decision** is a diamond, shown as `<like this>`, with a condition on each outgoing arrow called a **guard**, and a **merge** is where the branches join again. A **fork** splits the flow into steps that run at the same time, a **join** waits for all of them, and the flow begins at a **start** node and finishes at an **end** node. A **path** is any single route from start to end. Three words describe how thoroughly a set of tests exercises the paths, and they differ in cost. **Branch coverage** means every outcome of every decision happens at least once. **Pairwise coverage** means every pair of outcomes from two different decisions happens together at least once. **Path coverage** means every route is run.

```text
   (start)
      |
   <coupon?> --yes--> [apply discount]
      |no                    |
      +----------<-----------+
      |
   <ships abroad?> --yes--> [add import duty]
      |no                         |
      +-------------<-------------+
      |
   ===== fork =====
    |              |
 [charge card]  [reserve stock]
    |              |
   ===== join =====
      |
   (end)
```

### 4.3 What must it do?

- Name who wants each goal, so no one is forgotten and no feature is built for nobody.
- Show every decision in a flow, so the number of routes can be counted and not guessed.
- Choose tests by the structure of the flow, not by hunch.
- Be checkable, so a goal with no implementation, or an implementation with no goal, is found by a program.

### 4.4 Experiment: check the goals against the code

We wrote a library system's use case diagram as data, a set of pairs of an actor and a goal, and listed the routes the code base actually exposes, keyed by the same pairs. A few lines compare them in both directions.

```python
# file: c22_s4_usecases.py
# The use case diagram, written as data: (actor, goal).
USE_CASES = {
    ("Member", "borrow a book"),
    ("Member", "return a book"),
    ("Member", "reserve a book"),
    ("Member", "pay a fine"),
    ("Librarian", "check a book out for a member"),
    ("Librarian", "return a book for a member"),
    ("Librarian", "waive a fine"),
    ("Admin", "remove a member"),
}

# What the code base actually offers, by (actor, goal).
ROUTES = {
    ("Member", "borrow a book"): "POST /loans",
    ("Member", "return a book"): "POST /returns",
    ("Member", "reserve a book"): "POST /holds",
    ("Member", "pay a fine"): "POST /fines/pay",
    ("Librarian", "check a book out for a member"):
        "POST /loans",
    ("Librarian", "waive a fine"): "POST /fines/waive",
    ("Admin", "remove a member"): "DELETE /members/{id}",
    ("Admin", "export all members"): "GET /members.csv",
}

if __name__ == "__main__":
    wanted, built = USE_CASES, set(ROUTES)
    print("goals with no route (users will ask for them):")
    for actor, goal in sorted(wanted - built):
        print(f"  {actor}: {goal}")
    print("routes with no goal (who is this for?):")
    for actor, goal in sorted(built - wanted):
        print(f"  {actor}: {goal}  [{ROUTES[(actor, goal)]}]")
```

```text
goals with no route (users will ask for them):
  Librarian: return a book for a member
routes with no goal (who is this for?):
  Admin: export all members  [GET /members.csv]
```

Two findings, one from each direction. The first is a goal with no route: the librarian can check a book out for a member but, in this code, cannot return one on the member's behalf, so the first phone call at the front desk will turn into a request for a new feature, or into a developer editing the database. The second is a route with no goal: nobody wrote down who exports all members, or why, which is exactly what you want to ask before a feature like that reaches production. Neither is a bug in the code. Both are gaps in a conversation that the diagram, written as data, made visible.

### 4.5 Experiment: count the routes, then choose the tests

Now the checkout from the headache. The six decisions are encoded as data, and a small function computes what the business rules say the total should be. A second function is the version that "shipped," identical except for one planted bug: when a coupon and an overseas destination appear together, tax is charged before the discount. (The bug is our own invention, modelled on a common kind of mistake.) We then built three test sets and ran each against the buggy version.

```python
# file: c22_s4_paths.py
import itertools
import random

# Six decisions in a checkout flow; 0 is the usual branch.
DECISIONS = [
    ("who", ["member", "guest"]),
    ("coupon", ["none", "coupon"]),
    ("ship to", ["domestic", "abroad"]),
    ("pay with", ["card", "wallet"]),
    ("gift wrap", ["no", "yes"]),
    ("speed", ["standard", "express"]),
]
N = len(DECISIONS)


def spec_total(path):
    """What the business rules say the total should be."""
    base = 100
    if path[1]:
        base -= 20                     # coupon
    tax = base * (0.18 if path[2] else 0.05)
    extra = 3 * path[4] + 10 * path[5] + 2 * path[3]
    return round(base + tax + extra, 2)


def built_total(path):
    """The spec, plus one planted bug: abroad + coupon."""
    total = spec_total(path)
    if path[1] and path[2]:
        total += 0.18 * 20             # tax before coupon
    return round(total, 2)


def caught(tests):
    return any(spec_total(p) != built_total(p) for p in tests)


def all_paths():
    return list(itertools.product([0, 1], repeat=N))


def edge_cover():
    """Usual branch, then flip one decision at a time."""
    base = (0,) * N
    flips = []
    for i in range(N):
        p = list(base)
        p[i] = 1
        flips.append(tuple(p))
    return [base] + flips


def pairs_of(path):
    return {(i, path[i], j, path[j])
            for i in range(N) for j in range(i + 1, N)}


def pairwise_cover():
    """Greedy: keep adding the path covering most new pairs."""
    need = set()
    for p in all_paths():
        need |= pairs_of(p)
    chosen = []
    while need:
        best = max(all_paths(),
                   key=lambda p: len(pairs_of(p) & need))
        chosen.append(best)
        need -= pairs_of(best)
    return chosen


def random_hit_rate(k, trials=10_000, seed=5):
    rng = random.Random(seed)
    paths = all_paths()
    hits = sum(caught(rng.sample(paths, k))
               for _ in range(trials))
    return hits / trials


if __name__ == "__main__":
    paths = all_paths()
    print("decisions:", N, " distinct paths:", len(paths))
    suites = [("one test per branch", edge_cover()),
              ("every pair of choices", pairwise_cover()),
              ("every path", paths)]
    for name, tests in suites:
        verdict = "CAUGHT" if caught(tests) else "missed"
        print(f"{name:22} {len(tests):3} tests  bug {verdict}")
    k = len(edge_cover())
    print(f"{k} random tests catch the bug "
          f"{random_hit_rate(k):.0%} of the time")
```

```text
decisions: 6  distinct paths: 64
one test per branch      7 tests  bug missed
every pair of choices    7 tests  bug CAUGHT
every path              64 tests  bug CAUGHT
7 random tests catch the bug 88% of the time
```

| Test set | Tests | Catches the coupon-and-abroad bug? |
|---|---|---|
| One normal path, then flip one decision at a time (branch coverage) | 7 | No |
| Chosen so every pair of choices appears together (pairwise) | 7 | Yes |
| Every path | 64 | Yes |
| 7 random paths, over 10,000 trials | 7 | 88% of the time |

The first two sets are the same size and give opposite results. Branch coverage touches all 12 outcomes of the six decisions, so it looks complete, yet no single test contains two unusual choices, and a bug that needs two to appear is invisible. The pairwise set covers all 60 pairs of choices from different decisions, which guarantees some test combines coupon with abroad, and it cost the same seven tests. A set of 7 random paths happens to find this bug 88% of the time, but the figure rests on our bug needing exactly one pair, and it falls for bugs that need three decisions to line up. We did not measure that.

What the diagram bought is the ability to count and to choose. Without it, "the checkout has seven branches" feels like enough, and with it, 64 routes and 60 pairs make the real number plain. The routes were not hidden in the code. They were hidden in the way anyone reads code, one branch at a time.

### 4.6 A real story: the second `goto fail`

In February 2014, Apple shipped fixes for a bug in the code that checks the secure connections its devices make. Adam Langley published an analysis on 22 February. The bug sat in the step that verifies a server's signature during the handshake that sets up an encrypted connection, in a function written as a series of checks that jump to a label called `fail` on error. His post points at the problem in four words: "Note the two `goto fail` lines in a row." The second one was not inside any `if`, so it always ran, and it jumped to the end of the function with a result of success, skipping the signature check entirely. As he put it: "There's no proof that the server possesses the private key matching the public key in its certificate." The post lists iOS before 7.0.6 and OS X before 10.9.2 as affected, and notes that browsers that used a different security library were not.

Read it as an activity diagram. The flow has a decision, "is the signature valid?", with a "no" branch that leads to failure. In the code that shipped, that check could never run, because the line before it always sent control to the end. Langley observes that "neither GCC 4.8.2 or Clang 3.3 from Xcode make a peep about the dead code," so the compilers did not warn. And exercising the "invalid signature" path, as he explains, takes an unusual test rig, one that can send a handshake that is deliberately wrong, which is precisely the sort of route that a branch-by-branch plan skips or assumes. It is a single-decision version of our experiment: a path that existed in the design, was unreachable in the code, and that no test walked.

### 4.7 What it costs

A use case list takes a conversation with the people who will use the system, and the cost is that those people are busy. An activity diagram is quick to draw for one flow and unreadable for twenty decisions, since the number of routes doubles with each one. Pairwise selection assumes that bugs involve few decisions at a time, an assumption that holds often but not always, and our own search for a covering set was a simple greedy one that does not promise the smallest possible set. And all of these diagrams describe intended flows, so a path the design never imagined will not be on the page.

### 4.8 Which tool for which job?

- Deciding what to build and for whom: **a use case list of actor and goal pairs**, kept as data you can compare with the real routes.
- Understanding one workflow with branches or parallel steps: **an activity diagram** of that flow alone.
- Choosing tests for a flow with many independent decisions: **pairwise selection**, plus extra tests for any combination you already know is risky.
- A decision whose failure branch matters (security checks, payments): **a dedicated test that forces that branch**.
- A single linear function with no decisions: **no diagram**.

### 4.9 Common misconceptions

**"Every branch tested means every behavior tested."** Seven tests touched all 12 outcomes of our flow and missed a bug that needed two of them together.

**"More tests is the only fix for missed combinations."** The pairwise set found the bug with seven tests, as few as branch coverage used.

**"An actor is a person."** An actor is a role. One person can play several, and a program can play one too.

**"Use cases are just a requirements formality."** A few lines comparing them with the routes found a missing goal and an orphaned feature.

**"Unreachable code is harmless."** In the Apple bug, the unreachable code was the security check itself.

### 4.10 What we traded away

We chose to write down goals and flows before building them, and gave up the speed of starting from a feature list. In return we found a missing goal and an unowned feature in a few lines of code, and found a combination bug with the same seven tests that had missed it. We accepted that a diagram of a flow with many decisions stops being a picture and becomes a count, and that we are choosing tests on a model of the flow and not on the flow itself.

*Both diagrams in this section describe actions and decisions, and neither says what condition the thing being acted on is in before and after, which is the question the next section on state diagrams answers.*

## 5. State Diagrams: What a Thing May Do Next

### 5.1 The headache

An order is paid, and two things happen within the same second. The warehouse system marks it shipped, and the customer, who has just changed their mind, presses cancel. Both requests succeed. A parcel leaves the building, and the customer's money is queued to be refunded. Support sees an order that is "shipped" in one screen and "refund due" in another, and nobody can say what the truth is.

The order object that allowed this keeps four yes-or-no fields: `paid`, `shipped`, `cancelled`, `refunded`. Each method checks whatever field it cares about. `ship` checks that the order is paid. `cancel` checks that it has not shipped. Both checks pass when the two requests overlap, and neither knows about the other. No single line of code is wrong, but the object has no idea what it *is*, only what four flags happen to say, and some of the sixteen combinations of four flags describe orders that cannot exist.

A **state diagram** is the tool for that. It lists the situations a thing can be in, and the only moves allowed between them. This section shows what happens when that list is implicit (four flags), when it is written down (a table), and when two requests race for the same move.

### 5.2 Building the vocabulary

A **state** is a named situation that an object can be in, such as `created`, `paid` or `shipped`. An **event** is something that happens to it, such as `pay` or `cancel`. A **transition** is a move from one state to another in response to an event, and each transition may have a **guard**, a condition that must hold for the move to be allowed, and an **action**, something done when the move happens, like sending an email. A state diagram, which UML calls a state machine diagram, draws states as boxes and transitions as arrows labelled with the event. It marks where the object begins, the **initial state**, and where it can finish, the **final states**.

The same information fits in a **state table**: a lookup from a pair of current state and event to the next state. If a pair is not in the table, that move does not exist. We will use that form as the source of truth, and draw from it.

Two ideas from earlier chapters come back. In the object-oriented chapter, "make illegal states unrepresentable" meant choosing types in which a bad combination cannot even be written down, and a single state name does that where four flags do not. And something is **atomic** when it happens entirely or not at all, with no other operation able to see it half done. A **race condition** is a bug whose outcome depends on the timing of two operations, and an **interleaving** is one particular ordering of their steps.

```text
                    +--pay--> [paid] --ship--> [shipped]
 (start)--> [created]            |
                    |          cancel
                  cancel         v
                    v        [refund_due] --refund--> [refunded]
               [cancelled]
```

### 5.3 What must it do?

- Name every state an object can be in, so no combination is accidental.
- Allow only the moves written down, and refuse the rest loudly.
- Be checkable by a program for missing, unreachable and stuck states.
- Make each transition atomic, so two overlapping requests cannot both win.

### 5.4 Experiment: four flags against one state

We modelled the order both ways and let every sequence of events run. The flag version has the four fields and the guards from the headache. The table version has one state name and the transitions drawn above. A search tries every event from every state it reaches, which finds all reachable states without relying on random luck. The code also lists the six combinations of the four flags that make business sense (created, paid, shipped, cancelled with nothing to refund, cancelled with a refund due, and cancelled and refunded).

```python
# file: c22_s5_flags.py
from collections import deque

EVENTS = ["pay", "ship", "cancel", "refund"]

# (paid, shipped, cancelled, refunded): the sensible ones
LEGAL = {
    (0, 0, 0, 0),    # created
    (1, 0, 0, 0),    # paid
    (1, 1, 0, 0),    # shipped
    (0, 0, 1, 0),    # cancelled, nothing to refund
    (1, 0, 1, 0),    # cancelled, refund due
    (1, 0, 1, 1),    # cancelled and refunded
}


# --- Style 1: four flags; each event checks only its own
def step_flags(s, event):
    paid, shipped, cancelled, refunded = s
    if event == "pay" and not cancelled:
        paid = 1
    elif event == "ship" and paid:
        shipped = 1
    elif event == "cancel" and not shipped:
        cancelled = 1
    elif event == "refund" and paid:
        refunded = 1
    return (paid, shipped, cancelled, refunded)


# --- Style 2: one state, and a table of the moves that exist
TABLE = {
    ("created", "pay"): "paid",
    ("created", "cancel"): "cancelled",
    ("paid", "ship"): "shipped",
    ("paid", "cancel"): "refund_due",
    ("refund_due", "refund"): "refunded",
}


def step_table(state, event):
    return TABLE.get((state, event), state)   # no move: stay


def reachable(start, step):
    seen, queue = {start}, deque([start])
    while queue:
        cur = queue.popleft()
        for e in EVENTS:
            nxt = step(cur, e)
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


if __name__ == "__main__":
    flags = reachable((0, 0, 0, 0), step_flags)
    bad = sorted(flags - LEGAL)
    print("flags: combinations possible:", 2 ** 4)
    print("flags: reachable by events  :", len(flags))
    print("flags: reachable and nonsense:", len(bad))
    for s in bad:
        print("   ", dict(zip(("paid", "shipped", "cancelled",
                               "refunded"), s)))
    states = reachable("created", step_table)
    print("table: reachable states     :", len(states))
    print("table:", ", ".join(sorted(states)))
```

```text
flags: combinations possible: 16
flags: reachable by events  : 10
flags: reachable and nonsense: 4
    {'paid': 1, 'shipped': 0, 'cancelled': 0, 'refunded': 1}
    {'paid': 1, 'shipped': 1, 'cancelled': 0, 'refunded': 1}
    {'paid': 1, 'shipped': 1, 'cancelled': 1, 'refunded': 0}
    {'paid': 1, 'shipped': 1, 'cancelled': 1, 'refunded': 1}
table: reachable states     : 6
table: cancelled, created, paid, refund_due, refunded, shipped
```

Four flags allow 16 combinations, and the events reach 10 of them. Six are sensible and four are nonsense: an order refunded while still active, an order shipped and refunded, an order shipped and cancelled, and one that is all three. Each of the four is reached by an ordinary-looking sequence of events, for instance pay, cancel and then ship, because `ship` checks only that the order is paid and `cancel` leaves the paid flag on. The table version reaches exactly six states, and has no way to hold anything else, since an order carries one state name and every move out of a name is in the table.

### 5.5 Experiment: let a program read the diagram

Because the table is data, a program can check it. We wrote a small checker that draws the table as arrows, finds every state reachable from the start, and then reports two kinds of fault: a state that nothing leads into (unreachable), and a state with no moves out that is not a declared final state (a dead end). We ran it on the correct table and on three broken copies, each with one mistake of the kind that happens when a diagram is edited by hand.

```python
# file: c22_s5_check.py
START = "created"
TERMINAL = {"shipped", "cancelled", "refunded"}

GOOD = {
    ("created", "pay"): "paid",
    ("created", "cancel"): "cancelled",
    ("paid", "ship"): "shipped",
    ("paid", "cancel"): "refund_due",
    ("refund_due", "refund"): "refunded",
}


def diagram(table):
    for (src, event), dst in table.items():
        print(f"  [{src}] --{event}--> [{dst}]")


def problems(table, start=START, terminal=TERMINAL):
    states = {start, *table.values()}
    states |= {s for s, _ in table}
    seen, todo = {start}, [start]
    while todo:
        cur = todo.pop()
        for (src, _), dst in table.items():
            if src == cur and dst not in seen:
                seen.add(dst)
                todo.append(dst)
    found = []
    for s in sorted(states - seen):
        found.append(f"unreachable state: {s}")
    for s in sorted(states):
        exits = [1 for (src, _) in table if src == s]
        if not exits and s not in terminal:
            found.append(f"dead end (not terminal): {s}")
    return found


def variants():
    missing = dict(GOOD)
    del missing[("refund_due", "refund")]    # forgot
    orphan = dict(GOOD)
    orphan[("on_hold", "release")] = "paid"  # no way in
    stuck = dict(GOOD)
    stuck[("paid", "audit")] = "in_review"   # no way out
    return [("complete table", GOOD),
            ("forgot a move", missing),
            ("orphan state", orphan),
            ("stuck state", stuck)]


if __name__ == "__main__":
    print("the table, drawn:")
    diagram(GOOD)
    print()
    for name, table in variants():
        found = problems(table) or ["no problems"]
        print(f"{name}: {'; '.join(found)}")
```

```text
the table, drawn:
  [created] --pay--> [paid]
  [created] --cancel--> [cancelled]
  [paid] --ship--> [shipped]
  [paid] --cancel--> [refund_due]
  [refund_due] --refund--> [refunded]

complete table: no problems
forgot a move: dead end (not terminal): refund_due
orphan state: unreachable state: on_hold
stuck state: dead end (not terminal): in_review
```

The correct table passes. Forgetting the refund move leaves `refund_due` with nowhere to go, so every order that is cancelled after payment would wait forever, and the checker names it. A state that nothing enters (`on_hold`) and a state that nothing leaves (`in_review`) are each found. None of these faults crashes anything. They show up as orders that quietly stop moving, which is the kind of failure customers find first. These checks cover only the shape of the diagram, and they say nothing about whether the right moves exist, which is still a design question.

### 5.6 Experiment: two requests, one move

Now the headache itself. A paid order receives `ship` and `cancel` at once. Each request is two steps, a read of the state and then a write of the new one if the state read was `paid`. The code tries every interleaving of those four steps, 6 in all, and runs them twice: once with the read and write as separate steps, and once with them as a single indivisible step.

```python
# file: c22_s5_race.py
import itertools

# A paid order gets two requests at once: SHIP from the
# warehouse and CANCEL from the customer. Each is two steps:
# read the state, then write the new one if it said "paid".


def run(order_of_steps, atomic):
    state = {"now": "paid"}
    seen = {}
    effects = []
    for who, step in order_of_steps:
        if atomic:                  # read + write as one step
            if step == "read":
                if state["now"] == "paid":
                    state["now"] = "shipped" if who == "ship" \
                        else "refund_due"
                    effects.append(who)
            continue
        if step == "read":
            seen[who] = state["now"]
        elif seen[who] == "paid":   # act on what was read
            state["now"] = "shipped" if who == "ship" \
                else "refund_due"
            effects.append(who)
    return state["now"], effects


def interleavings():
    steps = [("ship", "read"), ("ship", "write"),
             ("cancel", "read"), ("cancel", "write")]
    for perm in itertools.permutations(steps):
        if perm.index(steps[0]) < perm.index(steps[1]) and \
                perm.index(steps[2]) < perm.index(steps[3]):
            yield perm


if __name__ == "__main__":
    for atomic in (False, True):
        runs = [run(p, atomic) for p in interleavings()]
        both = sum(1 for _, fx in runs if len(fx) == 2)
        print(f"atomic={atomic}: {len(runs)} interleavings, "
              f"both requests succeeded in {both}")
        for final, fx in sorted(set((f, tuple(e))
                                    for f, e in runs)):
            print(f"   final state {final:11} effects {fx}")
```

```text
atomic=False: 6 interleavings, both requests succeeded in 4
   final state refund_due  effects ('cancel',)
   final state refund_due  effects ('ship', 'cancel')
   final state shipped     effects ('cancel', 'ship')
   final state shipped     effects ('ship',)
atomic=True: 6 interleavings, both requests succeeded in 0
   final state refund_due  effects ('cancel',)
   final state shipped     effects ('ship',)
```

| Read and write as two steps | Read and write as one step |
|---|---|
| Both requests succeed in 4 of 6 interleavings | Both succeed in 0 of 6 |
| Final state records one request and forgets the other | One request wins, the other is refused |

In four of the six orderings, both requests saw `paid`, both acted, and the state ended up as whichever wrote last. The side effects of both still happened: a parcel shipped and a refund queued. The order's final state is a lie about what the company did. With the check and the write made one step, the second request finds the state already changed and is refused. In a database, that means a conditional write, an update that only applies when the current state is still what the caller expected, or taking a lock for the duration. Either way the table says which moves exist, and atomicity says only one request can make a given move.

### 5.7 A real story: Therac-25

Between 1985 and 1987, six accidents involving massive overdoses of radiation occurred with a medical machine called the Therac-25. Nancy Leveson and Clark Turner's investigation, published in 1993, is the standard account. The report reminds readers that "most accidents are system accidents; that is, they stem from complex interactions between various components and activities." It concludes that "the basic mistakes here involved poor software-engineering practices" and that "the particular coding error is not as important as the general unsafe design of the software overall."

The mechanics, though, are a lesson in state. In one accident, in Tyler, Texas, in March 1986, an operator entered a treatment mode and then moved the cursor up to edit it, and the report says that "data-entry speed during editing was the key factor in producing the error condition." Setting the machine's bending magnets takes about eight seconds, and the report explains that edits made after the first pass of the relevant software routine "will not be recognized." From the operator's side the edit had been made, while the machine went on with its setup without recognizing it, and the report names the situation in plain terms: "A potential race condition is set up." The report also describes an accident at Yakima, where the overexposure occurred when the operator hit the "set" button at "the precise moment that Class3 rolled over to zero," a variable that was one byte wide and could hold at most 255.

Read through this section, it is two things we measured: a pair of operations whose outcome depends on timing, and a state held in a flag whose value does not mean what the screen says. That is our reading and not the report's own framing, and the investigation's conclusion points past any single defect. Its value here is as a reminder of what the stakes can be when the state of a machine is a loose set of variables and the order of two events is left to chance.

### 5.8 What it costs

A state diagram has a cost in rigidity. Every new situation needs a named state and transitions, and the table grows quickly, since a thing with a few independent aspects (shipping status and payment status, say) can need a state for each combination unless it is modelled as two smaller machines. Atomic transitions cost something too: a lock can slow every caller down, and a conditional write can fail and force the caller to try again, so the code must handle a refusal. And the checker we wrote looks at shape and not at meaning, so a table that is complete but wrong passes.

### 5.9 Which tool for which job?

- An object that moves through a lifecycle (orders, payments, tickets, jobs): **a named state and a table of transitions**, drawn from the table.
- Independent aspects of one object: **separate small state machines**, one per aspect, so the table does not multiply.
- A move that two requests might attempt together: **an atomic check-and-write**, such as a conditional update, with the refused caller told so.
- A hand-edited diagram: **run a checker** for unreachable states and dead ends in your build.
- A thing with two states and no rules about order: **a boolean** is fine.

### 5.10 Common misconceptions

**"Each guard is correct, so the object is correct."** Every method in our flag version had a sensible guard, and four nonsense states were reachable.

**"Booleans are simpler than states."** Four booleans allow 16 combinations to our 6 states.

**"Race conditions are rare."** In our test, 4 of 6 orderings of two overlapping requests produced a double success.

**"If the diagram is complete, the system is correct."** The checker finds missing and stuck states and says nothing about whether the right moves exist.

**"The last write wins, so the data is consistent."** The final state was one of two valid values while the side effects of both requests had happened.

### 5.11 What we traded away

We chose an explicit state and a transition table, and gave up the flexibility of flipping any flag at any time. In exchange, the four nonsense states vanished, a program can check the diagram, and overlapping requests cannot both win. We accepted that the table grows with each new situation, that atomic moves can make callers wait or retry, and that the explicit table makes every change to the lifecycle a deliberate edit.

*A state machine decides which moves are allowed, but the rule has to live somewhere that survives a restart and covers every program that touches the data, which is the database, and so the next section turns to schema design at the low-level design level: tables, indexes and constraints.*

## 6. Database Schema Design at the LLD Level

### 6.1 The headache

For eighteen months the application has been careful. It validates every order before it saves one: the quantity must be positive, the status must be one of six words, and the customer must exist. Then a second program arrives, a data import script written by another team, which talks to the database directly. It is careful too, in its own way, with its own checks, written by someone who read the spec once.

By the time anyone looks, the table holds orders with a status of `shiped`, order lines with a quantity of minus three, orders pointing at a customer who was never created, and the same email address on two accounts. Every one of those rules was enforced somewhere. None of them was enforced where the data lives, so each program was free to forget.

This is the argument for pushing rules down into the schema. The application is one writer among several, now or later: a migration script, an admin console, a second service, someone typing in a database shell at midnight. A rule held in the database holds for all of them. This section takes the class and state diagrams from the earlier sections and turns them into tables, constraints and indexes, and measures what each one catches or costs.

### 6.2 Building the vocabulary

A **table** stores one kind of thing, with one **row** per thing and one **column** per attribute. A **primary key** is the column that identifies a row uniquely, and a **foreign key** is a column holding the primary key of a row in another table, which is how relationships are stored. A **constraint** is a rule the database checks on every write, and refuses to break: `NOT NULL` forbids a missing value, `UNIQUE` forbids a repeat, `CHECK` enforces a condition on the row, and a foreign key forbids pointing at a row that does not exist. A **trigger** is a piece of code the database runs automatically when a row changes, and it can veto the change.

An **index** is a separate lookup structure the database keeps in step with a table, so that finding rows by a column does not mean reading the whole table. A **covering index** is one that contains every column a query needs, so the table itself need not be touched. The database's chosen method for a query is its **query plan**, which can be displayed with the command `EXPLAIN QUERY PLAN`, where a `SCAN` means it reads every row and a `SEARCH` means it jumps straight to the matching ones. The cost of an index is paid on every write, since each insert must update the table and every index on it.

At the LLD level, a schema is largely a translation of drawings we already have.

| The diagram says | The schema says |
|---|---|
| A class | A table |
| An attribute that must exist | A column with `NOT NULL` |
| `1` to `0..*` between two classes | A foreign key on the "many" side |
| Composition (parts die with the whole) | Foreign key with `ON DELETE CASCADE` |
| Association (the target outlives the link) | Foreign key with `ON DELETE RESTRICT` |
| A value that must be unique | `UNIQUE` |
| The states of a state diagram | A `status` column with a `CHECK` on its values |
| The transitions of a state diagram | A table of allowed moves, guarded by a trigger |

### 6.3 What must it do?

- Refuse a bad write no matter which program makes it.
- Store the diagram's rules, including multiplicity, ownership and legal moves, where code can't bypass them.
- Make the common queries fast, and say which queries those are.
- Cost no more on writes than the reads it saves.

### 6.4 Experiment: the second writer

We built a small order schema twice. The loose version has tables and columns and nothing else, as a first draft often does. The strict version follows the mapping above: `NOT NULL`, `UNIQUE` on email, a `CHECK` on status and on quantity, foreign keys from orders to customers (restrict) and from lines to orders (cascade) and to products (restrict). Then a loader script, standing in for that second program, wrote 2,000 customers, 20 sign-up retries with repeated emails, 10,000 orders and 20,000 order lines, with about 1% of each kind of mistake mixed in: a misspelled status, a customer that does not exist, a negative quantity. An audit query counted the bad rows left behind in each configuration.

```python
# file: c22_s6_constraints.py
import random
import sqlite3

LOOSE = """
CREATE TABLE customer(id INTEGER PRIMARY KEY, email TEXT);
CREATE TABLE product(id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INT,
                    status TEXT);
CREATE TABLE line(order_id INT, product_id INT, qty INT);
"""

STRICT = """
CREATE TABLE customer(
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL UNIQUE);
CREATE TABLE product(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL);
CREATE TABLE orders(
  id INTEGER PRIMARY KEY,
  customer_id INT NOT NULL
    REFERENCES customer(id) ON DELETE RESTRICT,
  status TEXT NOT NULL DEFAULT 'created'
    CHECK (status IN ('created', 'paid', 'shipped',
         'cancelled', 'refund_due', 'refunded')));
CREATE TABLE line(
  order_id INT NOT NULL
    REFERENCES orders(id) ON DELETE CASCADE,
  product_id INT NOT NULL
    REFERENCES product(id) ON DELETE RESTRICT,
  qty INT NOT NULL CHECK (qty > 0),
  PRIMARY KEY (order_id, product_id));
"""

AUDIT = {
    "duplicate emails":
        "SELECT COALESCE(SUM(n - 1), 0) FROM "
        "(SELECT COUNT(*) n FROM customer "
        "GROUP BY email HAVING n > 1)",
    "misspelled status":
        "SELECT COUNT(*) FROM orders WHERE status NOT IN "
        "('created','paid','shipped','cancelled',"
        "'refund_due','refunded')",
    "orders with no customer":
        "SELECT COUNT(*) FROM orders WHERE customer_id NOT IN "
        "(SELECT id FROM customer)",
    "non-positive qty":
        "SELECT COUNT(*) FROM line WHERE qty <= 0",
    "lines with no order":
        "SELECT COUNT(*) FROM line WHERE order_id NOT IN "
        "(SELECT id FROM orders)",
}


def load(db, seed=4):
    """A second writer: a script that does its own checking."""
    rng = random.Random(seed)
    refused = 0

    def put(sql, args):
        nonlocal refused
        try:
            db.execute(sql, args)
        except sqlite3.IntegrityError:
            refused += 1

    for p in range(1, 51):
        put("INSERT INTO product VALUES (?, ?)", (p, f"p{p}"))
    for c in range(1, 2001):
        put("INSERT INTO customer VALUES (?, ?)",
            (c, f"u{c}@x.io"))
    for c in range(2001, 2021):                # sign-up retries
        dup = f"u{rng.randint(1, 2000)}@x.io"
        put("INSERT INTO customer VALUES (?, ?)", (c, dup))
    for o in range(1, 10_001):
        cust = rng.randint(1, 2000)
        if rng.random() < 0.01:
            cust = 99_999                  # no such customer
        status = rng.choice(["created", "paid", "shipped"])
        if rng.random() < 0.01:
            status = "shiped"              # typo
        put("INSERT INTO orders VALUES (?, ?, ?)",
            (o, cust, status))
        for p in rng.sample(range(1, 51), 2):
            qty = rng.randint(1, 5)
            if rng.random() < 0.01:
                qty = -qty                 # sign error
            put("INSERT INTO line VALUES (?, ?, ?)",
                (o, p, qty))
    return refused


def trial(schema, foreign_keys):
    db = sqlite3.connect(":memory:")
    if foreign_keys:
        db.execute("PRAGMA foreign_keys = ON")
    db.executescript(schema)
    refused = load(db)
    stored = {k: db.execute(q).fetchone()[0]
              for k, q in AUDIT.items()}
    return refused, stored


if __name__ == "__main__":
    cases = [("no constraints", LOOSE, False),
             ("constraints, foreign keys OFF", STRICT, False),
             ("constraints, foreign keys ON", STRICT, True)]
    for name, schema, fk in cases:
        refused, stored = trial(schema, fk)
        print(f"{name}: writes refused {refused}")
        for k, v in stored.items():
            print(f"    bad rows stored, {k}: {v}")
```

```text
no constraints: writes refused 0
    bad rows stored, duplicate emails: 20
    bad rows stored, misspelled status: 105
    bad rows stored, orders with no customer: 101
    bad rows stored, non-positive qty: 196
    bad rows stored, lines with no order: 0
constraints, foreign keys OFF: writes refused 321
    bad rows stored, duplicate emails: 0
    bad rows stored, misspelled status: 0
    bad rows stored, orders with no customer: 101
    bad rows stored, non-positive qty: 0
    bad rows stored, lines with no order: 209
constraints, foreign keys ON: writes refused 829
    bad rows stored, duplicate emails: 0
    bad rows stored, misspelled status: 0
    bad rows stored, orders with no customer: 0
    bad rows stored, non-positive qty: 0
    bad rows stored, lines with no order: 0
```

| Bad rows stored | No constraints | Constraints, foreign keys off | Constraints, foreign keys on |
|---|---|---|---|
| Duplicate emails | 20 | 0 | 0 |
| Misspelled statuses | 105 | 0 | 0 |
| Orders with no customer | 101 | 101 | 0 |
| Non-positive quantities | 196 | 0 | 0 |
| Lines with no order | 0 | 209 | 0 |
| **Total** | **422** | **310** | **0** |

The loose schema stored 422 bad rows without complaint. The strict schema with every foreign key enforced stored none. The middle column is the one to study. With the same strict schema, but foreign keys not switched on, 310 bad rows still got in: the 101 orders with no customer, and 209 lines whose order was refused for its misspelled status while the lines themselves went through. That is a half-failed write, a parent refused and its children kept. With foreign keys on, the loader's refusals rose from 321 to 829, since the 101 orders with no customer were now refused too, along with the lines of every refused order.

### 6.5 Experiment: the state diagram, in the schema

The status column's `CHECK` stops a misspelled state, but it does not stop an *illegal move* between two valid ones. We took the order lifecycle from the last section, five legal moves among six states, and stored it as data in a `move` table. A trigger, which the database runs before any change to `status`, refuses any change that has no row in that table. We then fired 5,000 random status updates at 1,000 orders, with and without the trigger.

```python
# file: c22_s6_states.py
import random
import sqlite3

STATES = ["created", "paid", "shipped",
          "cancelled", "refund_due", "refunded"]
MOVES = [("created", "paid"), ("created", "cancelled"),
         ("paid", "shipped"), ("paid", "refund_due"),
         ("refund_due", "refunded")]

BASE = """
CREATE TABLE orders(id INTEGER PRIMARY KEY, status TEXT NOT NULL
    CHECK (status IN ('created','paid','shipped',
                      'cancelled','refund_due','refunded')));
CREATE TABLE move(src TEXT, dst TEXT, PRIMARY KEY (src, dst));
"""

GUARD = """
CREATE TRIGGER only_legal_moves
BEFORE UPDATE OF status ON orders
WHEN NOT EXISTS (SELECT 1 FROM move
                 WHERE src = OLD.status AND dst = NEW.status)
BEGIN
  SELECT RAISE(ABORT, 'illegal move');
END;
"""


def make(with_guard):
    db = sqlite3.connect(":memory:")
    db.executescript(BASE + (GUARD if with_guard else ""))
    db.executemany("INSERT INTO move VALUES (?, ?)", MOVES)
    db.executemany("INSERT INTO orders VALUES (?, 'created')",
                   [(i,) for i in range(1, 1001)])
    return db


def hammer(with_guard, tries=5000, seed=6):
    rng = random.Random(seed)
    db = make(with_guard)
    accepted_illegal = refused = 0
    for _ in range(tries):
        oid = rng.randint(1, 1000)
        cur = db.execute("SELECT status FROM orders WHERE id=?",
                         (oid,)).fetchone()[0]
        new = rng.choice([x for x in STATES if x != cur])
        try:
            db.execute("UPDATE orders SET status=? WHERE id=?",
                       (new, oid))
            if (cur, new) not in MOVES:
                accepted_illegal += 1
        except sqlite3.DatabaseError:
            refused += 1
    return accepted_illegal, refused


def two_requests():
    """SHIP and CANCEL arrive for one paid order."""
    db = make(True)
    db.execute("UPDATE orders SET status='paid' WHERE id=1")
    sql = ("UPDATE orders SET status=? "
           "WHERE id=1 AND status='paid'")
    first = db.execute(sql, ("shipped",)).rowcount
    second = db.execute(sql, ("refund_due",)).rowcount
    final = db.execute("SELECT status FROM orders WHERE id=1")
    return first, second, final.fetchone()[0]


if __name__ == "__main__":
    for guard in (False, True):
        bad, refused = hammer(guard)
        print(f"guard={guard}: illegal moves accepted {bad}, "
              f"refused {refused}")
    first, second, final = two_requests()
    print("conditional update, two requests:")
    print(f"  ship rows changed {first}, cancel rows changed "
          f"{second}, final {final}")
```

```text
guard=False: illegal moves accepted 3944, refused 0
guard=True: illegal moves accepted 0, refused 3765
conditional update, two requests:
  ship rows changed 1, cancel rows changed 0, final shipped
```

Without the trigger, 3,944 of the 5,000 updates were illegal moves, such as `created` straight to `refunded`, and all were accepted. With it, none got through, and 3,765 were refused. The last lines show the atomic move from the previous section, now in SQL. Each request says `UPDATE ... WHERE id = 1 AND status = 'paid'`. The first changed one row and became `shipped`. The second found the status no longer `paid`, so it changed zero rows, and the caller reads that count as "refused." That is the check and the write made indivisible, because the database performs them as one step.

### 6.6 Experiment: what an index buys, and what it costs

Our order table has 200,000 rows across 5,000 customers, and the most common question asked of it is "show this customer's ten most recent orders." We tried it with no index, with an index on the customer, with a composite index on the customer and the creation time, and with two further indexes on top (one the query cannot use). For each we looked at the query plan, timed 200 queries and timed the bulk load.

```python
# file: c22_s6_index.py
import random
import sqlite3
import time

ROWS = 200_000
CUSTOMERS = 5_000


def build(indexes):
    db = sqlite3.connect(":memory:")
    db.execute("""CREATE TABLE orders(
        id INTEGER PRIMARY KEY, customer_id INT, created INT,
        total INT)""")
    for ddl in indexes:
        db.execute(ddl)
    rng = random.Random(1)
    rows = [(i, rng.randint(1, CUSTOMERS),
             rng.randint(0, 10**7), rng.randint(1, 500))
            for i in range(ROWS)]
    t = time.perf_counter()
    db.executemany("INSERT INTO orders VALUES (?,?,?,?)", rows)
    return db, time.perf_counter() - t


QUERY = ("SELECT id FROM orders WHERE customer_id = ? "
         "ORDER BY created DESC LIMIT 10")


def plan(db):
    rows = db.execute("EXPLAIN QUERY PLAN " + QUERY, (42,))
    return [r[3] for r in rows.fetchall()]


def timed(db, n=200):
    rng = random.Random(2)
    ids = [rng.randint(1, CUSTOMERS) for _ in range(n)]
    t = time.perf_counter()
    for c in ids:
        db.execute(QUERY, (c,)).fetchall()
    return (time.perf_counter() - t) / n * 1000


CASES = [
    ("no index", []),
    ("index (customer_id)",
     ["CREATE INDEX i1 ON orders(customer_id)"]),
    ("index (customer_id, created)",
     ["CREATE INDEX i2 ON orders(customer_id, created)"]),
    ("three indexes",
     ["CREATE INDEX i1 ON orders(customer_id)",
      "CREATE INDEX i2 ON orders(customer_id, created)",
      "CREATE INDEX i3 ON orders(created, total)"]),
]

if __name__ == "__main__":
    print(f"{ROWS:,} orders, {CUSTOMERS:,} customers")
    for name, ddl in CASES:
        db, load = build(ddl)
        print(name)
        for step in plan(db):
            print("   plan:", step)
        print(f"   query {timed(db):8.3f} ms   "
              f"load {load:5.2f} s")
```

```text
200,000 orders, 5,000 customers
no index
   plan: SCAN orders
   plan: USE TEMP B-TREE FOR ORDER BY
   query    6.435 ms   load  0.12 s
index (customer_id)
   plan: SEARCH orders USING INDEX i1 (customer_id=?)
   plan: USE TEMP B-TREE FOR ORDER BY
   query    0.034 ms   load  0.25 s
index (customer_id, created)
   plan: SEARCH orders USING COVERING INDEX i2 (customer_id=?)
   query    0.004 ms   load  0.28 s
three indexes
   plan: SEARCH orders USING COVERING INDEX i2 (customer_id=?)
   query    0.004 ms   load  0.66 s
```

| Setup | Query (ms) | Load 200,000 rows (s) |
|---|---|---|
| No index | 6.435 | 0.12 |
| Index on `customer_id` | 0.034 | 0.25 |
| Index on `(customer_id, created)` | 0.004 | 0.28 |
| Three indexes | 0.004 | 0.66 |

With no index, the plan is a `SCAN`, reading all 200,000 rows and then sorting what it finds. A plain index on the customer turns it into a `SEARCH`, roughly 190 times faster in this run, though the database still sorts the customer's rows afterwards. The composite index is better because its entries are already stored in order of customer and then creation time, so the ten newest are simply the last ten entries, no sort is needed, and the index alone answers the query. That is why the plan says `COVERING INDEX`, and the query is over a thousand times faster than the scan. The order of columns in that index matters: it is useful because the column we filter by comes first and the one we sort by comes second.

The right-hand column is the price. One index roughly doubled the load time and three indexes made it more than five times slower, and the extra two indexes did nothing for this query, since the planner chose the composite one. The PostgreSQL documentation says it plainly: an index "adds overhead to data manipulation operations," and "indexes that are seldom or never used in queries should be removed." Timings are from one machine and one run, so treat the ratios as an order of magnitude and not as a benchmark.

### 6.7 A real story: foreign keys that were declared and not enforced

Our middle column is not a contrived case. The SQLite documentation states that "foreign key constraints are disabled by default (for backwards compatibility)," and that they must be switched on separately by each application connection. The schema in our experiment declared every foreign key correctly, and a developer reading it would reasonably believe those rules held. They did not, until the connection said so.

This is not an outage story, and we know of no particular incident to attach to it. It is a documented default that makes a drawing and a schema agree on paper while the database ignores one of them. The lesson holds for any database: a constraint you have not tested is a hope, and the cheapest test is the one we ran, which is to try to write something bad and see what comes back.

### 6.8 What it costs

Constraints cost writes a little time, and they cost flexibility: a loader that used to push anything through now stops at the first bad row, which is the point, but the team needs a plan for the rejected ones. Triggers hide logic in the database, where fewer people look, and a table of legal moves has to be kept in step with the state diagram it came from. Indexes cost write speed and space, as the load times showed, and an index that no query uses is pure cost. Finally, none of this replaces application-level validation, which gives users friendly messages. The schema is the last line, not the only one.

### 6.9 Which tool for which job?

- A field that must always exist, or never repeat: **`NOT NULL`** and **`UNIQUE`**.
- A fixed set of values or a numeric range: **`CHECK`**, or a lookup table for values that change.
- A relationship between tables: **a foreign key**, with **cascade for parts and restrict for things that outlive the link**, and a test that proves it is enforced.
- A lifecycle: **a status column, a table of legal moves and a trigger**, plus conditional updates for the atomic step.
- The one or two queries that dominate traffic: **an index shaped for exactly those**, with the filter column first and the sort column second.
- Everything else: **no index**, until a plan or a timing says otherwise.

### 6.10 Common misconceptions

**"The application validates, so the database doesn't need to."** The application is one writer. Our loader stored 422 bad rows into the loose schema.

**"Declaring a foreign key enforces it."** In SQLite it does not unless switched on, and 310 bad rows got in.

**"More indexes make everything faster."** Three indexes made the load more than five times slower, and two of them were never used by the query.

**"A `CHECK` on status enforces the lifecycle."** It enforces the vocabulary. Without the trigger, 3,944 of 5,000 random updates were illegal moves, all accepted.

**"An index on the filter column is enough."** The composite index that also covered the sort was about eight times faster than the plain one in our run.

### 6.11 What we traded away

We chose to put rules into the schema, and gave up the freedom of a table that accepts anything. In return, a second writer, a script or a late-night shell cannot put 422 bad rows in. We chose indexes for the queries that matter and accepted slower writes. We accepted that triggers and a move table need to be kept in step with the state diagram, and that a constraint is only worth having once someone has seen it refuse something.

*A schema describes data at rest, and the last thing to design is how the code around it is called: the promises a class or module makes about its inputs, outputs and failures, which is the subject of the next section on API contracts at the class and module level.*

## 7. API Contracts at the Class and Module Level

### 7.1 The headache

A pricing module has been in the codebase for two years. Its public function is `place_order(items, coupon_pct)`, and three teams call it. Nobody wrote down what it accepts. Nobody wrote down what it returns when something is wrong, either, because nobody thought "wrong" was a case.

Then a marketing script passes a coupon of 150. The function does the arithmetic it was always going to do and returns a total of minus 1.57. No error, no log line, a happily negative number that flows into an invoice. A week later a different caller passes a quantity as the text `"3"`, and the program dies four calls deep with a `TypeError` that names a line in a helper nobody at the call site has ever read.

Both failures have the same root. The function never said what it expected, so each caller guessed, and the guesses were never compared. This section is about writing the promise down at the boundary of a class or module, checking it where the call enters, and noticing the quieter version of the same problem: callers who come to rely on things the function never promised at all.

### 7.2 Building the vocabulary

An **API** (application programming interface) is the set of functions, classes and values that one piece of code offers to another. At the class and module level, that means the public methods and functions, and no more. A **contract** is the written agreement between the caller and the code being called: what the caller must provide, what the code will deliver, and what happens when either side fails.

A **precondition** is what must be true before the call, and it is the caller's duty. A **postcondition** is what will be true after a successful call, and it is the function's promise. An **invariant** is something that stays true for an object across every call, such as "the balance is never negative." The **error contract** is the part people skip: which failures raise an exception, which return a special value, and which are simply not allowed. **Design by contract** is the name for working this way, with all four written down and, where possible, checked at runtime.

A **decorator** is a Python function that wraps another function to add behaviour around it, which is how we will attach checks without touching the body. A **traceback** is the list of function calls active when an error happened, and each entry in it is a **frame**. A short traceback means the failure was caught near the door, and a long one means the bad input travelled before it did damage.

One more term, from the second half of the section. **Hyrum's Law** is the observation that once an API has enough users, every observable behaviour of it gets depended on by somebody, whether or not it was promised. The distinction to keep in mind is between **promised behaviour** (written in the contract) and **observable behaviour** (everything a caller can actually see happen).

```text
 CALLER                         FUNCTION
 ------                         --------
 owes: valid input  -------->   promises: a result
 (precondition)                 that fits the promise
                                (postcondition)

                    <--------   or a named refusal
                                (error contract)

 True between every two calls: the invariant
```

### 7.3 What must it do?

- Say, in one place, what a caller must provide.
- Refuse bad input at the entry, with a message that names the argument.
- Make the failure path as clear as the success path: raise or return, but say which.
- Leave behaviour that is not promised visibly unpromised, so nobody builds on it by accident.

### 7.4 Experiment: the same module, with and without a contract

We wrote a small three-layer module, shown below. `place_order` calls `subtotal`, which calls `line_total` for each item, and then applies a coupon.

```python
# file: c22_s7_orders.py
def line_total(price, qty):
    return price * qty


def subtotal(items):
    return sum(line_total(p, q) for p, q in items)


def apply_coupon(amount, pct):
    return amount - amount * pct / 100


def place_order(items, coupon_pct=0):
    total = apply_coupon(subtotal(items), coupon_pct)
    return round(total, 2)
```

Then we wrote the contract as a decorator, about twenty-five lines, and attached it to the same function.

```python
# file: c22_s7_contract.py
import functools
import inspect


class ContractError(Exception):
    pass


def contract(requires=(), ensures=None):
    """requires: (message, test) pairs, test(**args) -> bool.
    ensures: test(result, **args) -> bool."""
    def wrap(fn):
        sig = inspect.signature(fn)

        @functools.wraps(fn)
        def inner(*a, **k):
            bound = sig.bind(*a, **k)
            bound.apply_defaults()
            for msg, test in requires:
                if not test(**bound.arguments):
                    raise ContractError(
                        f"{fn.__name__}: {msg}")
            out = fn(*a, **k)
            if ensures and not ensures(out, **bound.arguments):
                raise ContractError(
                    f"{fn.__name__}: broke its promise")
            return out
        return inner
    return wrap
```

The decorator reads the function's signature, matches the call's arguments to names, runs each precondition, calls the real function, and then runs the postcondition on the result. A failed check raises `ContractError` with the function name and a plain sentence. Here is the guarded entry point, wrapping the unchanged body.

```python
# file: c22_s7_guarded.py
from c22_s7_contract import contract
import c22_s7_orders as plain


def _num(x):
    return (isinstance(x, (int, float))
            and not isinstance(x, bool))


def _item_ok(it):
    return (len(it) == 2 and _num(it[0]) and it[0] > 0
            and isinstance(it[1], int) and it[1] > 0)


@contract(
    requires=[
        ("items must be a non-empty list",
         lambda items, coupon_pct:
         isinstance(items, list) and len(items) > 0),
        ("each item must be (price > 0, whole qty > 0)",
         lambda items, coupon_pct:
         all(_item_ok(i) for i in items)),
        ("coupon_pct must be a number from 0 to 100",
         lambda items, coupon_pct:
         _num(coupon_pct) and 0 <= coupon_pct <= 100),
    ],
    ensures=lambda out, items, coupon_pct:
        0 <= out <= sum(p * q for p, q in items) + 0.005,
)
def place_order(items, coupon_pct=0):
    return plain.place_order(items, coupon_pct)
```

The driver makes 10,000 calls. About 3% of them carry one of four caller mistakes, chosen at random: a coupon outside 0 to 100, a negative quantity, an empty basket, and a quantity given as text. The rate and the mix are our assumption, picked to be plausible and not measured from any real system. Both versions got the identical list of calls.

```python
# file: c22_s7_calls.py
import random
import traceback

import c22_s7_orders as plain
import c22_s7_guarded as guarded
from c22_s7_contract import ContractError

rng = random.Random(22)
KINDS = ["coupon out of range", "negative quantity",
         "empty basket", "quantity as text"]


def make_call():
    items = [(round(rng.uniform(1, 40), 2), rng.randint(1, 5))
             for _ in range(rng.randint(1, 4))]
    pct = rng.choice([0, 0, 5, 10, 20])
    kind = None
    if rng.random() < 0.03:
        kind = rng.choice(KINDS)
        if kind == KINDS[0]:
            pct = rng.choice([150, -20, 101])
        elif kind == KINDS[1]:
            items[0] = (items[0][0], -items[0][1])
        elif kind == KINDS[2]:
            items = []
        else:
            items[0] = (items[0][0], str(items[0][1]))
    return items, pct, kind


calls = [make_call() for _ in range(10000)]


def run(fn):
    tally = {"ok": 0, "silent wrong result": 0,
             "refused at the door": 0, "crash deep inside": 0}
    depths, shown, good_diff = [], {}, 0
    for items, pct, kind in calls:
        try:
            out = fn(items, pct)
        except ContractError as e:
            tally["refused at the door"] += 1
            depths.append(len(traceback.extract_tb(
                e.__traceback__)))
            shown.setdefault(kind, str(e))
        except Exception as e:
            tally["crash deep inside"] += 1
            depths.append(len(traceback.extract_tb(
                e.__traceback__)))
            shown.setdefault(kind, type(e).__name__)
        else:
            if kind:
                tally["silent wrong result"] += 1
                shown.setdefault(kind, f"returned {out}")
            else:
                tally["ok"] += 1
                if out != plain.place_order(items, pct):
                    good_diff += 1
    return tally, depths, shown, good_diff


bad = sum(1 for c in calls if c[2])
print(f"{len(calls)} calls, {bad} with a caller mistake")
for name, fn in [("no contract", plain.place_order),
                 ("with contract", guarded.place_order)]:
    t, d, s, g = run(fn)
    print(f"\n{name}:")
    for k, v in t.items():
        print(f"  {k:<22}{v:>6}")
    if d:
        print(f"  frames in traceback: {min(d)} to {max(d)}")
    print(f"  good calls with a different answer: {g}")
    for k in KINDS:
        print(f"  {k}:\n    {s.get(k)}")
```

```text
10000 calls, 302 with a caller mistake

no contract:
  ok                      9698
  silent wrong result      222
  refused at the door        0
  crash deep inside         80
  frames in traceback: 5 to 5
  good calls with a different answer: 0
  coupon out of range:
    returned -1.57
  negative quantity:
    returned -15.74
  empty basket:
    returned 0.0
  quantity as text:
    TypeError

with contract:
  ok                      9698
  silent wrong result        0
  refused at the door      302
  crash deep inside          0
  frames in traceback: 2 to 2
  good calls with a different answer: 0
  coupon out of range:
    place_order: coupon_pct must be a number from 0 to 100
  negative quantity:
    place_order: each item must be (price > 0, whole qty > 0)
  empty basket:
    place_order: items must be a non-empty list
  quantity as text:
    place_order: each item must be (price > 0, whole qty > 0)
```

Of the 302 calls with a mistake, the unguarded module did something worse than complain in all of them. In 222 it returned a number: a negative total, an inflated total, a zero-value order. In the other 80 it crashed five frames deep, inside `line_total`, which is the function that happened to meet the text first. The guarded module refused all 302 at the door, two frames deep, with a message that names the argument and the rule. And for the 9,698 good calls the answers were identical in both versions, which is the check that matters most. A contract that changes what correct callers get is a different function.

```text
 no contract                  with contract
 -----------                  -------------
 place_order                  place_order   <-- refused here
   subtotal                   (nothing else runs)
     line_total  <-- crash
 (or no crash, bad number
  goes into the invoice)
```

The silent 222 are the dangerous ones. A crash at least announces itself, and a team will look. A negative total sits in the database until someone reconciles accounts.

### 7.5 Experiment: finding promises nobody made

The second problem is subtler, because the function is correct and the callers are the ones who are wrong. Suppose a helper called `dedupe(items)` has this comment: "Unique items. Order is not promised." Its first implementation uses `dict.fromkeys`, which happens to keep the order in which items were first seen. Nothing in the comment says so, but anyone who runs it a few times sees it.

We wrote ten small callers. Four of them lean on the order: the first item, the last item, a comma-joined list, and a zip with another list. Six do not: a count, a membership test, a sorted copy, a set, the longest name and the total letters. Then we wrapped `dedupe` in a version that shuffles its output on purpose, with a seeded random generator, and ran each caller 200 times against it, comparing with what the honest version returned.

```python
# file: c22_s7_chaos.py
import random


def dedupe(items):
    """Unique items. Order is NOT promised."""
    return list(dict.fromkeys(items))


def shuffled(fn, seed):
    rng = random.Random(seed)

    def wrapper(items):
        out = fn(items)
        rng.shuffle(out)
        return out
    return wrapper


PRICES = [3, 5, 8]
CALLERS = {
    "first item": lambda d, xs: d(xs)[0],
    "last item": lambda d, xs: d(xs)[-1],
    "comma list": lambda d, xs: ",".join(d(xs)),
    "zip with prices": lambda d, xs: list(zip(d(xs), PRICES)),
    "how many": lambda d, xs: len(d(xs)),
    "contains fig": lambda d, xs: "fig" in d(xs),
    "sorted": lambda d, xs: sorted(d(xs)),
    "as a set": lambda d, xs: set(d(xs)),
    "longest name": lambda d, xs: max(map(len, d(xs))),
    "total letters": lambda d, xs: sum(map(len, d(xs))),
}
data = ["pear", "apple", "pear", "fig", "apple"]
RUNS = 200

print(f"{RUNS} shuffled runs of dedupe on:")
print(data)
for name, call in CALLERS.items():
    want = call(dedupe, data)
    bad = sum(call(shuffled(dedupe, s), data) != want
              for s in range(RUNS))
    print(f"{name:<16}{bad:>4} of {RUNS} differ")
```

```text
200 shuffled runs of dedupe on:
['pear', 'apple', 'pear', 'fig', 'apple']
first item       138 of 200 differ
last item        139 of 200 differ
comma list       172 of 200 differ
zip with prices  172 of 200 differ
how many           0 of 200 differ
contains fig       0 of 200 differ
sorted             0 of 200 differ
as a set           0 of 200 differ
longest name       0 of 200 differ
total letters      0 of 200 differ
```

The six independent callers never changed. The four order-dependent ones changed a lot: the first and last item in about 69% of runs, and the comma list and the zip in 86%. Those are close to what arithmetic predicts. With three unique items there are six possible orders and only one matches the original, so a caller that needs the whole sequence breaks five times in six (83%), and one that needs a single end breaks two times in three (67%).

The point of the trick is the timing. A real change to `dedupe`, a faster implementation that uses a set, say, will break those four callers some day, in production, with no test failing near the cause. A shuffle in the test environment breaks them today, on a developer's laptop, and the stack trace points at the caller that was wrong.

### 7.6 A real story: when "undocumented" becomes "relied on"

The observation has a name. The page that states it gives the law as: "With a sufficient number of users of an API, it does not matter what you promise in the contract: all observable behaviors of your system will be depended on by somebody." The author of that page says the observation is theirs and that credit goes to Titus Winters "for actually naming it" Hyrum's Law. Its own example is about speed: an interface may make no promise about performance, and consumers still come to expect a certain level of it.

Python's dictionaries give a clean illustration of the line between observable and promised. The Python 3.7 release notes say that "the insertion-order preservation nature of dict objects has been declared to be an official part of the Python language spec." Read carefully, the sentence says the property was declared in 3.7, and a program that counted on it before that declaration was counting on something the language had not yet promised. We did not find, on the page we read, a statement of what the status was in earlier versions, so we draw no stronger claim than that.

Go's documentation takes the opposite approach for its maps. The Go blog states that "the iteration order is not specified and is not guaranteed to be the same from one iteration to the next," and adds that "if you require a stable iteration order you must maintain a separate data structure that specifies that order." That is the contract written down plainly, a promise not to promise. Our shuffling wrapper does the same job on purpose in tests: it makes the unpromised thing unreliable, so that nobody can lean on it unnoticed.

### 7.7 What it costs

Checks cost time on every call. Ours are cheap, but a precondition that scans a large list on every call can dominate a hot path, and the usual answer is to run full checks in tests and at the outer boundary, and lighter ones inside. Contracts also cost words: someone has to decide what the function really promises, and that conversation is harder than writing the body. A postcondition can be wrong too, in which case it refuses good results, so contracts need tests of their own. And a contract can be written so tightly that it forbids reasonable uses, which makes callers work around it.

### 7.8 Which tool for which job?

- Input a caller could plausibly get wrong: **a precondition at the entry, with a message that names the argument.**
- A guarantee about the result: **a postcondition**, checked in tests at least.
- Something true across all calls on an object: **an invariant**, checked after each public method in tests.
- A failure that callers should handle: **a documented exception type or return value, and only one of them.**
- Behaviour you do not want relied on: **write "not promised" next to it, and in tests deliberately vary it**, as the shuffle did.
- Untrusted input from outside the program: **full validation at the outer edge**, with the inner contracts as a second net.

### 7.9 Common misconceptions

**"Python is dynamic, so type mistakes will be caught."** Eventually, and far from the cause. Our text quantity travelled five frames before it failed, and the empty basket and the out-of-range coupon were never caught at all.

**"A contract is documentation."** Documentation can drift. A check at the entry runs on every call, and 302 bad calls were refused where they arrived.

**"If it is not documented, nobody depends on it."** In our test, four of ten small callers depended on an order that was never promised, and the shuffle found them in a few lines of test code.

**"Strict contracts slow callers down."** They slowed nobody who was correct: all 9,698 good calls got the same answers.

**"Validation and contracts are the same thing."** Validation protects the program from the outside world. A contract says what two parts of your own code owe each other, and it can be lighter or turned off in production when the cost matters.

### 7.10 What we traded away

We chose to refuse bad calls loudly at the door, and gave up a little speed and the comfort of a function that accepts anything. In return, silent wrong totals became named, early errors. We chose to treat unpromised behaviour as unreliable on purpose, which makes tests a little noisier and callers a little more disciplined. And we accepted that someone has to write down what the function promises, which is the work contracts were always meant to force.

*We now have six kinds of drawing, a schema and a set of contracts, and every one of them starts to rot the day the code changes, so the last working section is about keeping diagrams honest: generating them from code and checking them for drift.*

## 8. Keeping Diagrams Honest

### 8.1 The headache

A new engineer joins and is handed the architecture diagram on day one. It is a handsome drawing, pinned in the wiki, and it takes her an afternoon to absorb. On day three she starts a change that follows it faithfully: orders go through the inventory service, which talks to the pricing service. Her reviewer reads the pull request and says, gently, that pricing was folded into the orders service a year ago, and that the diagram has been wrong since.

Nobody was lazy. Whoever merged that change had a deadline, the diagram lived in a different tool from the code, and updating it was nobody's acceptance criterion. Each small omission was reasonable. Together they turned a useful picture into a confident false statement, which is worse than no picture, because a blank page at least invites a question.

Every earlier section of this chapter produced something that can go stale: a class diagram, a sequence of calls, a state table, a schema, a set of contracts. This section is about the unglamorous part of modelling, which is making sure the drawings stay true after the first week. The method is the one we have been using all along, in smaller doses: draw from the code, and let a program notice when the two disagree.

### 8.2 Building the vocabulary

**Drift** is the gradual gap that opens between a description and the thing it describes, because one changes and the other does not. A **source of truth** is the one place where a fact is allowed to be edited; every other copy is derived from it or checked against it. A **generated diagram** is one produced by a program from the source of truth, so it cannot be edited into disagreement. A **drift check** is a program that compares a diagram that has been saved in the repository with what the code says now, and reports the difference.

A **diagram as text** is a drawing stored as plain text that a tool renders into a picture, so it can sit in the repository next to the code, be read in a code review, and show changes line by line. **Continuous integration**, usually shortened to CI, is an automated system that builds and tests the code on every proposed change. A check that fails the build when it finds a problem is called a **gate**: the change cannot be merged until the problem is fixed.

```text
 code (source of truth)
    |
    +--> generator --> diagram saved in repo
    |                       |
    +--> drift check <------+
              |
              +--> gate: fail the build on any difference
```

### 8.3 What must it do?

- Have exactly one place where each fact is edited, and derive the drawing from it.
- Notice, automatically and quickly, when a drawing and the code disagree.
- Say what disagrees, in terms of lines, so the fix is obvious.
- Check the places where the same rule is written twice, such as a state table in code and a move table in a schema.

### 8.4 Experiment: a drift check on the class diagram

In section 2 we wrote a generator that reads dataclasses and prints the relationships between them. Here we use it as the checker. The diagram saved in the repository is the generator's output at one moment, five lines. Then the code moves on: a customer gains several addresses, an order gains an optional invoice, and a team's `members` field is renamed `staff`. The check regenerates the lines from the new code and compares them with the saved ones.

The "later" version of the code is a second copy of the section 2 model, with those three changes made. It is a plain file, shown here so that the checker below has something to import.

```python
# file: c22_s8_model2.py
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Address:
    street: str
    city: str


@dataclass
class OrderLine:
    sku: str
    qty: int


@dataclass
class Invoice:
    number: str


@dataclass
class Customer:
    name: str
    addresses: list[Address] = field(
        metadata={"link": "association"})


@dataclass
class Employee:
    name: str


@dataclass
class Team:
    staff: list[Employee] = field(
        metadata={"link": "aggregation"})


@dataclass
class Order:
    customer: Customer = field(
        metadata={"link": "association"})
    lines: list[OrderLine] = field(
        metadata={"link": "composition"})
    invoice: Optional[Invoice] = field(
        default=None, metadata={"link": "association"})


@dataclass
class PriorityOrder(Order):
    rush_fee: int = 0
```

The checker itself imports both versions of the model and the generator from section 2.

```python
# file: c22_s8_drift.py
import dataclasses
import inspect

import c22_s2_draw as draw
import c22_s2_model as v1
import c22_s8_model2 as v2


def generate(module):
    classes = [c for _, c in inspect.getmembers(module)
               if inspect.isclass(c)
               and dataclasses.is_dataclass(c)
               and c.__module__ == module.__name__]
    out = set()
    for cls in classes:
        out |= set(draw.lines_for(cls))
    return out


def check(committed, module):
    now = generate(module)
    stale = sorted(committed - now)
    missing = sorted(now - committed)
    return stale, missing


committed = generate(v1)            # the diagram in the repo
print("committed diagram:", len(committed), "lines")
for name, mod in [("code unchanged", v1), ("code, later", v2)]:
    stale, missing = check(committed, mod)
    print(f"\n{name}:")
    if not stale and not missing:
        print("  diagram matches code")
    for s in stale:
        print("  stale  :", s)
    for m in missing:
        print("  missing:", m)
```

```text
committed diagram: 5 lines

code unchanged:
  diagram matches code

code, later:
  stale  : Customer --> 1    Address   [address]
  stale  : Team o-> 0..* Employee   [members]
  missing: Customer --> 0..* Address   [addresses]
  missing: Order --> 0..1 Invoice   [invoice]
  missing: Team o-> 0..* Employee   [staff]
```

With unchanged code the check says nothing, which matters as much as anything: a check that cries wolf gets switched off. After the changes, it names every disagreement. The customer's single address (`1`) is stale, and the new `0..* Address` link is missing. The new invoice link is missing. The renamed field shows as one stale line and one missing line, since to a program a rename is a removal plus an addition. Nobody had to remember the three changes. The program found them, and told us which lines of the picture are wrong.

The second finding is quieter. The multiplicity of the customer's address changed from `1` to `0..*`, a change a reader of the old diagram would never have guessed from the file names. It is exactly the kind of change section 1 warned about, where a number on a line is a decision, and now the decision's reversal is visible in the diff.

### 8.5 Experiment: how fast hand-kept diagrams decay

How much does it matter? We built a toy: a code base with 30 relationships, and 200 changes, each of which adds, removes or replaces one relationship. After each change, the author updates the diagram by the same single step with a probability we chose, 70%. That figure is our assumption and not a measurement of any team. We ran it two ways. In the first, nothing checks the diagram. In the second, a gate fails the build whenever the diagram was not updated, and the author fixes it on the spot.

```python
# file: c22_s8_decay.py
import random

# Code relationships are numbered edges. A change adds, removes
# or replaces one edge. After a change the author edits the
# diagram by the same single step with probability P_UPDATE
# (our assumption, not a measurement).
P_UPDATE = 0.70
CHANGES = 200
MARKS = (25, 50, 100, 200)


def simulate(gated, seed=8):
    rng = random.Random(seed)
    code = set(range(30))
    diagram = set(code)
    nxt, blocked, report = 30, 0, {}
    for n in range(1, CHANGES + 1):
        kind = rng.choice(["add", "remove", "replace"])
        gone = rng.choice(sorted(code))
        new = nxt
        nxt += 1
        drop = {gone} if kind != "add" else set()
        add = {new} if kind != "remove" else set()
        code = (code - drop) | add
        if rng.random() < P_UPDATE:
            diagram = (diagram - drop) | add
        elif gated:
            blocked += 1             # build fails: fix now
            diagram = (diagram - drop) | add
        if n in MARKS:
            report[n] = len(diagram ^ code)
    return report, blocked


print(f"{CHANGES} changes, diagram updated {P_UPDATE:.0%}")
print("wrong lines after change number:")
for name, gated in [("by hand", False),
                    ("checked in build", True)]:
    rep, blocked = simulate(gated)
    cells = "  ".join(f"{n}:{v:>2}" for n, v in rep.items())
    print(f"  {name:<17}{cells}   blocked {blocked}")
```

```text
200 changes, diagram updated 70%
wrong lines after change number:
  by hand          25: 6  50:18  100:28  200:37   blocked 0
  checked in build 25: 0  50: 0  100: 0  200: 0   blocked 67
```

By hand, the diagram was wrong in 6 lines after 25 changes, in 18 after 50, in 28 after 100 and in 37 after 200. In a code base this small, that is more than the number of relationships it started with. Forgotten updates do not cancel out, they pile up, because a forgotten change is never remembered later. With the gate, the diagram was never wrong at merge time. The price was 67 failed builds out of 200 changes, one for each time the author would have forgotten, which is why a gate must be fast and its messages clear. A failure that says which lines differ costs a minute. A failure that says only "diagram out of date" costs an argument.

### 8.6 Experiment: one rule, written in three places

The last section's trouble is the sneakiest, because each copy looks fine on its own. The order lifecycle from sections 5 and 6 now exists in the state table in code, in the `move` table in the database, and in the arrows of the diagram drawn from the first. When someone adds a move in one place and not the others, nothing complains until a real order takes that path.

The check below compares the code's table with the schema's table, then walks 1,000 simulated orders along the code's rules and counts how many get refused by the schema's rules. First it runs on the tables as written. Then someone adds a move, `shipped` to `returned`, in code only.

```python
# file: c22_s8_cross.py
import random

import c22_s5_check as s5
import c22_s6_states as s6

# One lifecycle, three places it is written down:
#   1. the state table in code      (section 5)
#   2. the move table in the schema (section 6)
#   3. the arrows in the diagram    (section 5, drawn from 1)
CODE = {(src, dst) for (src, _), dst in s5.GOOD.items()}
SCHEMA = set(s6.MOVES)


def compare(code, schema):
    return sorted(code - schema), sorted(schema - code)


def run_orders(code, schema, n=1000, seed=3):
    """Walk orders by the code's rules; count refusals."""
    rng = random.Random(seed)
    refused = moved = 0
    for _ in range(n):
        cur = "created"
        while True:
            options = sorted(d for s, d in code if s == cur)
            if not options:
                break
            nxt = rng.choice(options)
            if (cur, nxt) in schema:
                moved += 1
                cur = nxt
            else:
                refused += 1
                break
    return moved, refused


def show(name, code, schema):
    only_code, only_schema = compare(code, schema)
    print(f"{name}:")
    if not only_code and not only_schema:
        print("  code and schema agree")
    for pair in only_code:
        print("  in code only:  ", " -> ".join(pair))
    for pair in only_schema:
        print("  in schema only:", " -> ".join(pair))
    moved, refused = run_orders(code, schema)
    print(f"  1000 orders: {moved} moves ok, {refused} refused")


show("as written", CODE, SCHEMA)
later = CODE | {("shipped", "returned")}
show("code gains a move", later, SCHEMA)
```

```text
as written:
  code and schema agree
  1000 orders: 1805 moves ok, 0 refused
code gains a move:
  in code only:   shipped -> returned
  1000 orders: 1781 moves ok, 245 refused
```

As written, the two tables agree and all 1,805 moves go through. After the code-only change, the comparison names the one move that exists in code and nowhere else. Without it, the symptom would have arrived the hard way: 245 of the 1,000 orders took the new move and were refused by the database, because roughly a quarter of orders reach `shipped` and, in this toy, `returned` is the only way onward from there. Those would have shown up as errors in production, in the code path that had passed its tests. The diagram would have been correct about the code and wrong about the system.

### 8.7 A real story: diagrams that live beside the docs

For years, the only way to put a diagram in a Markdown file on GitHub was to draw it elsewhere and embed a picture. The GitHub blog post announcing support for Mermaid, a text language for diagrams, from 14 February 2022 and written by Martin Woodward and Adam Biagianti, puts it this way: "the only way to include pictures and diagrams in your Markdown files on GitHub has been to embed an image." Its pitch is to "keep your diagrams up to date with your docs," and it describes the result as "fast, easily editable, and vector-based diagrams right in your documentation."

The post does not make the argument about version control and review that follows from it, so that part is our reading and not GitHub's: a drawing stored as text is a file like any other. It changes in the same pull request as the code it describes, it appears in the same diff, and a reviewer can ask why one line moved. That is the same principle as our generated lines, reached from the other direction. What both have in common is that the diagram stops being an object in a separate tool, which somebody must remember to open.

### 8.8 What it costs

Generated diagrams are only as informative as the code, which section 2 showed: ownership had to be tagged by hand, because types alone did not say it. A drift check works on text, so it flags a pure reordering or a renamed field that a reader would shrug at, and teams spend some time on noise. A gate slows every change by the time the check takes, and a flaky one trains people to ignore it. And checks compare copies of a fact; they do not say whether the fact is right. A table that agrees in three places can still describe the wrong lifecycle.

### 8.9 Which tool for which job?

- A diagram that must always match the code: **generate it**, and keep ownership explicit in the code.
- A hand-drawn diagram worth keeping: **store it as text in the repository, next to the code it describes**.
- A rule written in more than one place (state tables, schemas, API shapes): **a test that compares the copies**, and names the difference.
- A diagram only needed for one conversation: **throw it away afterwards**, and say so.
- A check people complain about: **make its message name the lines that differ**, or remove it.

### 8.10 Common misconceptions

**"We will update the diagram when we remember."** Our diagram, updated 70% of the time, was wrong in 37 lines after 200 changes.

**"A wrong diagram is no worse than none."** It is worse, because it is believed. The new engineer built on a service that no longer existed.

**"A gate on diagrams is bureaucracy."** It blocked 67 of 200 changes in our toy, and each block was a fix that would otherwise have been forgotten.

**"If the code and the schema both pass their tests, they agree."** Each side passed its own tests, and 245 of 1,000 orders were refused until a comparison named the extra move.

**"Generated means correct."** Generated means consistent with the code. It cannot say whether the code is what you meant.

### 8.11 What we traded away

We chose to derive diagrams from code wherever we can, and gave up the freedom to draw anything we like, in exchange for pictures that cannot disagree with the program. We chose to fail the build on a mismatch, and accepted a few blocked changes and the occasional noisy check. And we chose to compare the places where one rule is written several times, accepting that the comparison proves agreement and not correctness.

*We have now drawn structure, order, goals, branches, states, schemas and contracts, and kept them honest, so what remains is to gather the whole chapter into a few lines you can carry with you, which is the takeaway.*

## 9. Takeaway

A diagram earns its place by forcing an answer that prose let you skip, whether that is a number on a line, an order of calls, a branch nobody tested, a move that should not exist or a promise at the door. Draw each one from the code where you can, enforce the rules where code cannot bypass them, and let a program tell you the day a picture stops being true.

---

## Sources

- Object Management Group, "UML: Unified Modeling Language," About UML page (omg.org), for the definition quoted in section 1.2; "UML 2.5 Diagrams Overview" (uml-diagrams.org), for the grouping of diagrams into structure and behavior types. The site notes that some diagram entries it lists sit outside the official taxonomy, so the six diagrams used here are a teaching selection and not a count of the standard.
- Martin Fowler, "UML Mode," "UML as Sketch" and "UML as Blueprint" (martinfowler.com bliki), for the three modes and the quotations in sections 1.2 and 1.8. The sixteen-reading experiment is ours, run on Python 3.13 with SQLite from the standard library, and its equal-odds assumption is stated in the text.
- Patrick McKenzie, "Falsehoods Programmers Believe About Names" (kalzumeus.com, originally written June 16, 2010). The manager-loop counts, the generated class diagram and the object snapshots are ours, run on Python 3.13 with SQLite from the standard library, and the diagram generator reads dataclasses and type hints only.
- Brandur Leach, "Designing robust and predictable APIs with idempotency" (Stripe blog, February 22, 2017). The checkout-ordering, loop and lost-reply experiments are ours, run on Python 3.13 with made-up failure rates (3% sold out, 5% declined, 2% replies lost), and the sequence diagrams are drawn by a small recorder-and-renderer shown in the section.
- Adam Langley, "Apple's SSL/TLS bug" (ImperialViolet, February 22, 2014). The use-case comparison and the six-decision checkout experiment are ours, run on Python 3.13; the coupon-and-abroad bug is planted for illustration, and the test sets are built by a simple greedy search that does not promise the smallest possible set.
- Nancy Leveson and Clark Turner, "An Investigation of the Therac-25 Accidents" (IEEE Computer, July 1993), read from an MIT course copy of the paper in parts, for the quotations in section 5.7. The order-lifecycle, state-table checker and interleaving experiments are ours, run on Python 3.13, with the six legal flag combinations chosen by us as the business rule.
- SQLite documentation, "SQLite Foreign Key Support" (sqlite.org), on foreign keys being disabled by default; PostgreSQL documentation, "Indexes: Introduction" (postgresql.org), on the write cost of indexes. The constraint, trigger and index experiments are ours, run on Python 3.13 with SQLite from the standard library, on made-up data with a 1% mistake rate. The index timings come from one run on one machine and are given as orders of magnitude.
- Hyrum's Law page (hyrumslaw.com), for the statement quoted in section 7.6 and its credit to Titus Winters; Python documentation, "What's New In Python 3.7" (docs.python.org), for the sentence on dict insertion order; the Go blog, "Go maps in action" (go.dev), for the passage on iteration order. The contract-decorator and shuffled-order experiments are ours, run on Python 3.13, with a 3% mistake rate and a four-in-ten order-dependent mix of callers chosen by us.
- Martin Woodward and Adam Biagianti, "Include diagrams in your Markdown files with Mermaid" (GitHub blog, February 14, 2022, updated July 23, 2024), for the quotations in section 8.7; the point about review and version control that follows is our reading and not the post's. The drift check, the decay simulation and the three-copy comparison are ours, run on Python 3.13, and the 70% update rate in the simulation is an assumption chosen for illustration.

Verified on: 2026-12-12

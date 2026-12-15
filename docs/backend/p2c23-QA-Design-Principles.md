# Chapter 23: Design Principles

## Topics in this chapter

- SOLID (single responsibility, open-closed, Liskov substitution, interface segregation, dependency inversion)
- GRASP, DRY, KISS, YAGNI
- Law of Demeter, composition over inheritance
- Coupling and cohesion, modularity and interfaces
- Dependency injection and inversion of control

## How the chapter is organized

This chapter is written one idea at a time, in Python, because a principle is a claim about what a change will cost, and a claim like that is easier to trust when you can run both designs and count. Each section starts from a change that hurt, names the principle that would have made it cheaper, and then measures it, including the cases where the principle does not help.

Every Python block begins with a comment giving its file name, such as `# file: c23_s1_d1.py`. When a later block says `import c23_s1_changes`, it means the block that carries that name, which is shown in full before it is imported.

1. The Opening Hook and the Method
2. Single Responsibility, Coupling and Cohesion
3. Open-Closed: Extending Without Editing
4. Liskov Substitution and Interface Segregation
5. Dependency Inversion, Dependency Injection and Inversion of Control
6. DRY, KISS and YAGNI: Principles That Pull Against Each Other
7. GRASP: Deciding Who Does the Work
8. Law of Demeter, Composition Over Inheritance and Modularity
9. Takeaway

---

## 1. The Opening Hook and the Method

### 1.1 The headache

The product manager asks for something small. Customers have been complaining that dates on invoices read `03/04/2026`, and nobody can tell whether that is March or April. Please show the month as a word.

The developer who picks it up expects a ten-minute job, and it is nine places. The invoice template builds a date string. So does the email that carries the invoice, the PDF exporter, the CSV report that finance pulls on Fridays, and the admin screen. Each one was written separately, and each one reaches into the order record to take the date apart in its own way. One of them splits on the slash, which means it breaks on the new format and nothing warns about it. Two of the nine are in code that another team owns.

The change was small. The work was large, because the decision about how a date is written was not kept in one place. It had leaked into every piece of code that touched a date.

Design principles are old, hard-won advice about exactly this: where to draw lines through a program so that the changes you will want later stay inside one box. They are usually taught as a list of slogans to memorize, five letters from one acronym and a handful of three-letter ones. Those slogans make more sense after you have watched a principle save a change, and also after you have seen one fail to. That is how this chapter goes.

### 1.2 Building the vocabulary

A **module** is a piece of a program that can be worked on, replaced and understood without opening the rest: a function, a class, a file or a whole package, depending on the scale you are thinking at. Its **interface** is what other code is allowed to know about it. A **design decision** is a choice that could have gone another way, such as how dates are written, how lines of text are stored in memory or how a list is sorted.

**Information hiding** means a module keeps one such decision to itself, so that when the decision changes, only that module does. The phrase comes from a 1972 paper by David Parnas, which we will meet again below. **Coupling** is how much one module needs to know about another, and a change in a highly coupled module spreads. **Cohesion** is how closely the parts inside one module belong together, and a module with low cohesion has several unrelated reasons to change. The two ideas are close neighbors. Coupling is measured between modules and cohesion inside one, but both are really asking how far a change travels.

A **design principle** is a rule of thumb for dividing code so that the changes you expect stay local. It is different from a **design pattern**, which is a named, reusable solution to a recurring problem and is the subject of the next chapter. A principle says what to aim for, and a pattern is one way to get there. A principle is also different from a law. It holds in some settings and costs more than it saves in others, and part of the skill is telling which setting you are in.

One more word, because the whole chapter leans on it. A **change** here means a concrete edit someone will actually have to make, such as "write the date as a word" or "store the data differently." A principle earns its keep only if it makes some particular change cheaper, and the honest way to test that is to make the change in two designs and count what it touched.

### 1.3 What must it do?

- A design principle should predict which changes will be cheap and which will be expensive.
- It should name a cost, since every dividing line is paid for in extra code or extra indirection.
- It should be checkable, ideally by making a real change and counting the damage.
- It should say when it does not apply.

### 1.4 Experiment: one program, cut two ways, four changes

In 1972 David Parnas compared two ways of dividing the same small program, and the comparison is still the best introduction to the subject. The program is a **KWIC index**, short for "key word in context." It takes lines of text and prints every circular shift of every line in alphabetical order. A **circular shift** moves the first word to the end, so `Data Structures and Algorithms` has the shifts `Structures and Algorithms Data`, `and Algorithms Data Structures` and `Algorithms Data Structures and`, plus the line itself. The index lists them all, sorted, so a reader can find every line that contains a given word.

Parnas described two ways to split it into modules. In the first, "the criterion used was to make each major step in the processing a module": read the input, make the shifts, alphabetize, write the output, and a control module to call them in order. In the second, each module was "characterized by its knowledge of a design decision which it hides from all others." Both programs do the same job. He argued the second was better because the likely changes stayed inside single modules, and he argued it by reasoning about the design.

We will count instead. Here is the first division, one module for each step in the flowchart, with the shared tables that every step reads.

```python
# file: c23_s1_d1.py
# ---- module: Shared tables
LINES = []      # each line is a list of words
SHIFTS = []     # one (line number, first word) per shift
ORDER = []      # the shifts, in alphabetical order


# ---- module: Input
def read_input(text):
    for raw in text.split("\n"):
        if raw.strip():
            LINES.append(raw.split())


# ---- module: Circular shift
def make_shifts():
    for i, words in enumerate(LINES):
        for start in range(len(words)):
            SHIFTS.append((i, start))


# ---- module: Alphabetizing
def alphabetize():
    def key(pair):
        i, start = pair
        words = LINES[i]
        rotated = words[start:] + words[:start]
        return [w.lower() for w in rotated]
    ORDER.extend(sorted(SHIFTS, key=key))


# ---- module: Output
def write_output():
    out = []
    for i, start in ORDER:
        words = LINES[i]
        out.append(" ".join(
            words[start:] + words[:start]))
    return out


# ---- module: Master control
def main(text):
    read_input(text)
    make_shifts()
    alphabetize()
    return write_output()
```

And the second, where each module hides one decision. The line storage hides how the lines are kept, the circular shifter hides whether shifts are stored or computed, and the alphabetizer hides when and how the sorting is done. The other modules can reach all of this only through the small interface each one offers.

```python
# file: c23_s1_d2.py
# ---- module: Line storage
class LineStorage:
    def __init__(self):
        self._lines = []

    def add_line(self, text):
        self._lines.append(text.split())

    def line_count(self):
        return len(self._lines)

    def word_count(self, i):
        return len(self._lines[i])

    def word(self, i, k):
        return self._lines[i][k]


# ---- module: Input
def read_input(text, store):
    for raw in text.split("\n"):
        if raw.strip():
            store.add_line(raw)


# ---- module: Circular shifter
class CircularShifter:
    def __init__(self, store):
        self._store = store
        self._index = [
            (i, s)
            for i in range(store.line_count())
            for s in range(store.word_count(i))]

    def count(self):
        return len(self._index)

    def word_count(self, n):
        i, _ = self._index[n]
        return self._store.word_count(i)

    def word(self, n, k):
        i, s = self._index[n]
        size = self._store.word_count(i)
        return self._store.word(i, (s + k) % size)


# ---- module: Alphabetizer
class Alphabetizer:
    def __init__(self, shifter):
        def key(n):
            return [shifter.word(n, k).lower()
                    for k in range(shifter.word_count(n))]
        self._order = sorted(range(shifter.count()), key=key)

    def ith(self, k):
        return self._order[k]


# ---- module: Output
def write_output(shifter, alpha):
    out = []
    for k in range(shifter.count()):
        n = alpha.ith(k)
        words = [shifter.word(n, j)
                 for j in range(shifter.word_count(n))]
        out.append(" ".join(words))
    return out


# ---- module: Master control
def main(text):
    store = LineStorage()
    read_input(text, store)
    shifter = CircularShifter(store)
    alpha = Alphabetizer(shifter)
    return write_output(shifter, alpha)
```

```text
 Division 1 (a box per step)
   Input -> Shift -> Sort -> Output
      \       |        |       /
       '---- shared tables ----'
   everyone knows the layout

 Division 2 (a box per decision)
   Input    Shift    Sort    Output
      \       |       |       /
       '--- Line storage ---'
   only line storage knows the layout
```

Division 2 is longer: 53 lines of code against 30, once blank lines and comments are left out. Now four changes, taken from the kind of decisions Parnas listed as likely to change. The input arrives with semicolons between lines instead of newlines. The lines are stored as one string each instead of a list of words. The shifts are stored explicitly instead of as an index into the lines. The alphabetizing is done on demand instead of all at once. For each change we wrote the natural edit in each design. This is the file of edits, each one a piece of old text and the text that replaces it, with the module it lives in.

```python
# file: c23_s1_changes.py
# Each change is a list of (design, module, old text, new text).
# The new text is the natural edit for that change.

CHANGES = {}

CHANGES["input: ';' between lines"] = [
    ("d1", "Input", 'text.split("\\n")', 'text.split(";")'),
    ("d2", "Input", 'text.split("\\n")', 'text.split(";")'),
]

CHANGES["store lines as strings"] = [
    ("d1", "Input",
     "LINES.append(raw.split())", "LINES.append(raw)"),
    ("d1", "Circular shift",
     "for i, words in enumerate(LINES):\n"
     "        for start in range(len(words)):",
     "for i, line in enumerate(LINES):\n"
     "        for start in range(len(line.split())):"),
    ("d1", "Alphabetizing",
     "words = LINES[i]", "words = LINES[i].split()"),
    ("d1", "Output",
     "words = LINES[i]", "words = LINES[i].split()"),
    ("d2", "Line storage",
     "self._lines.append(text.split())",
     "self._lines.append(text)"),
    ("d2", "Line storage",
     "return len(self._lines[i])",
     "return len(self._lines[i].split())"),
    ("d2", "Line storage",
     "return self._lines[i][k]",
     "return self._lines[i].split()[k]"),
]

CHANGES["keep shifts, no index"] = [
    ("d1", "Circular shift",
     "for i, words in enumerate(LINES):\n"
     "        for start in range(len(words)):\n"
     "            SHIFTS.append((i, start))",
     "for words in LINES:\n"
     "        for start in range(len(words)):\n"
     "            rot = words[start:] + words[:start]\n"
     "            SHIFTS.append(rot)"),
    ("d1", "Alphabetizing",
     "    def key(pair):\n"
     "        i, start = pair\n"
     "        words = LINES[i]\n"
     "        rotated = words[start:] + words[:start]\n"
     "        return [w.lower() for w in rotated]\n",
     "    def key(shift):\n"
     "        return [w.lower() for w in shift]\n"),
    ("d1", "Output",
     "    for i, start in ORDER:\n"
     "        words = LINES[i]\n"
     "        out.append(\" \".join(\n"
     "            words[start:] + words[:start]))",
     "    for shift in ORDER:\n"
     "        out.append(\" \".join(shift))"),
    ("d2", "Circular shifter",
     "        self._index = [\n"
     "            (i, s)\n"
     "            for i in range(store.line_count())\n"
     "            for s in range(store.word_count(i))]\n",
     "        self._shifts = []\n"
     "        for i in range(store.line_count()):\n"
     "            words = [store.word(i, k) for k in\n"
     "                     range(store.word_count(i))]\n"
     "            for s in range(len(words)):\n"
     "                rot = words[s:] + words[:s]\n"
     "                self._shifts.append(rot)\n"),
    ("d2", "Circular shifter",
     "return len(self._index)", "return len(self._shifts)"),
    ("d2", "Circular shifter",
     "        i, _ = self._index[n]\n"
     "        return self._store.word_count(i)",
     "        return len(self._shifts[n])"),
    ("d2", "Circular shifter",
     "        i, s = self._index[n]\n"
     "        size = self._store.word_count(i)\n"
     "        return self._store.word(i, (s + k) % size)",
     "        return self._shifts[n][k]"),
]

CHANGES["alphabetize on demand"] = [
    ("d1", "Alphabetizing",
     "    ORDER.extend(sorted(SHIFTS, key=key))",
     "    import heapq\n"
     "    global ORDER\n"
     "    heap = [(key(p), p) for p in SHIFTS]\n"
     "    heapq.heapify(heap)\n"
     "    ORDER = (heapq.heappop(heap)[1]\n"
     "             for _ in range(len(heap)))"),
    ("d2", "Alphabetizer",
     "class Alphabetizer:",
     "import heapq\n\n\nclass Alphabetizer:"),
    ("d2", "Alphabetizer",
     "        self._order = sorted("
     "range(shifter.count()), key=key)\n"
     "\n"
     "    def ith(self, k):\n"
     "        return self._order[k]",
     "        self._heap = [(key(n), n)\n"
     "                      for n in range(shifter.count())]\n"
     "        heapq.heapify(self._heap)\n"
     "        self._got = []\n"
     "\n"
     "    def ith(self, k):\n"
     "        while len(self._got) <= k:\n"
     "            item = heapq.heappop(self._heap)\n"
     "            self._got.append(item[1])\n"
     "        return self._got[k]"),
]
```

The measuring script applies each change, checks the result against an independent answer produced by a short reference program, and counts how many modules had to be edited. The count is not a judgment call. The module where the decision lives is counted as one. Every other module is counted only if leaving its edit out makes the program give a wrong answer or crash, so an edit that was merely tidy does not count.

```python
# file: c23_s1_measure.py
import difflib
from c23_s1_changes import CHANGES

LINES = ["Pattern Oriented Software",
         "Data Structures and Algorithms",
         "Software Design Principles"]
PLAIN = "\n".join(LINES)
SEMI = ";".join(LINES)
MARK = "# ---- module: "


def oracle():
    shifts = []
    for line in LINES:
        w = line.split()
        shifts += [w[s:] + w[:s] for s in range(len(w))]
    shifts.sort(key=lambda r: [x.lower() for x in r])
    return [" ".join(r) for r in shifts]


def blocks(source):
    parts = source.split(MARK)[1:]
    return {p.split("\n", 1)[0]: p for p in parts}


def build(design, patches, skip=None):
    base = open(f"c23_s1_{design}.py").read()
    parts = blocks(base)
    for d, module, old, new in patches:
        if d != design or module == skip:
            continue
        assert old in parts[module], (module, old)
        parts[module] = parts[module].replace(old, new, 1)
    return "".join(MARK + p for p in parts.values())


def passes(source, text):
    space = {}
    try:
        exec(source, space)
        return space["main"](text) == oracle()
    except Exception:
        return False


def changed_lines(design, source):
    base = open(f"c23_s1_{design}.py").read()
    diff = difflib.unified_diff(base.split("\n"),
                                source.split("\n"), n=0)
    return sum(1 for d in diff
               if d[0] in "+-" and d[:3] not in ("+++", "---"))


print("base programs match the oracle:",
      all(passes(open(f"c23_s1_{d}.py").read(), PLAIN)
          for d in ("d1", "d2")))
print()
print(f"{'change':<26}{'design':<12}{'modules':>8}{'lines':>7}")
for name, patches in CHANGES.items():
    text = SEMI if "input" in name else PLAIN
    for design in ("d1", "d2"):
        full = build(design, patches)
        assert passes(full, text), (name, design)
        mods = list(dict.fromkeys(m for d, m, _, _ in patches
                                  if d == design))
        needed = mods[:1]            # where the decision lives
        for module in mods[1:]:      # who else breaks?
            partial = build(design, patches, skip=module)
            if not passes(partial, text):
                needed.append(module)
        label = "1 flowchart" if design == "d1" else "2 hiding"
        print(f"{name:<26}{label:<12}{len(needed):>8}"
              f"{changed_lines(design, full):>7}")
        print("    ", ", ".join(needed))
```

```text
base programs match the oracle: True

change                    design       modules  lines
input: ';' between lines  1 flowchart        1      2
     Input
input: ';' between lines  2 hiding           1      2
     Input
store lines as strings    1 flowchart        4     10
     Input, Circular shift, Alphabetizing, Output
store lines as strings    2 hiding           1      6
     Line storage
keep shifts, no index     1 flowchart        3     18
     Circular shift, Alphabetizing, Output
keep shifts, no index     2 hiding           1     20
     Circular shifter
alphabetize on demand     1 flowchart        1      7
     Alphabetizing
alphabetize on demand     2 hiding           1     13
     Alphabetizer
```

| Change | Modules edited, division 1 | Modules edited, division 2 | Lines changed, 1 | Lines changed, 2 |
|---|---|---|---|---|
| Input uses semicolons | 1 | 1 | 2 | 2 |
| Lines stored as strings | 4 | 1 | 10 | 6 |
| Shifts stored, no index | 3 | 1 | 18 | 20 |
| Alphabetize on demand | 1 | 1 | 7 | 13 |
| **Total** | **9** | **4** | | |

The result is mixed, and that makes it useful. Two of the four changes cost the same in both: a new input format lives in the input module either way, and the on-demand sort stayed inside one module in both designs, because the first division's alphabetizer happened to hand its result to the output as a sequence that any producer could fill. The other two changes are where the decision to hide something paid off. Changing how lines are stored touched four modules in the first division and one in the second, and keeping the shifts instead of an index touched three against one.

Two further points keep this honest. The line counts do not follow the module counts: the second division needed *more* edited lines for the last two changes, 20 against 18 and 13 against 7, because its modules carry an interface that has to be kept consistent. What it bought was containment, not a smaller diff. And this is a toy of about fifty lines with my own implementation of both designs. It shows the shape of the effect and not its size in a real system, and a different author might write the first division with less shared knowledge than I did.

### 1.5 The method for this chapter

The experiment is the template for what follows. Each section names a principle, shows the change that hurts without it, applies the principle, and counts again. It also looks for the change the principle does not help, since the two-out-of-four result above is the usual outcome and not an exception.

```text
 principle                    protects against           section
 ---------------------------- -------------------------  -------
 one reason to change         a rule changes             2
 extend without editing       a new kind arrives         3
 substitutable subtypes       a caller meets a new kind  4
 depend on contracts          a collaborator is replaced 5
 say it once, keep it simple  a fact changes             6
 give work to the right class a new feature lands        7
 talk to neighbors only       a deep detail changes      8
```

### 1.6 A real story: the paper that started it

The comparison above comes from Parnas's "On the Criteria To Be Used in Decomposing Systems into Modules," published in *Communications of the ACM*, volume 15, number 12, in December 1972, pages 1053 to 1058. Its subject is the same problem we opened with: how to cut a system into pieces. The paper says that its two modularizations differ in the criterion used, and it lists the decisions likely to change: the input format, keeping all the lines in memory, packing characters several to a word, indexing the circular shifts instead of storing them, and alphabetizing once instead of on demand.

The paper's most useful move for this chapter is a change of what a module is. It says that "module" is considered to be a responsibility assignment rather than a subprogram. A module, on that reading, is not a chunk of code that happens to fit on a screen. It is a promise to know about one thing. The experiment above is our version of his argument, and it is not his: he reasoned from the list of likely changes, and we made the changes and counted. Our program also leaves out the character packing, which does not translate to Python.

### 1.7 What it costs

Principles cost code up front. The second division was 53 lines against 30, and every call between modules passes through an interface that has to be designed and kept stable. If the decisions that were hidden never change, that extra code was never used, and a reader has more to read for nothing. Choosing what to hide is a bet on which changes are coming. A wrong bet is the real cost: you have a hard boundary around a decision that never moved, and nothing around the one that did.

### 1.8 Which tool for which job?

- A decision that is likely to change, such as a storage format, a vendor, a rule that the business revises: **a module that hides it**, with a small interface.
- A decision that is fixed by the problem, such as the order of the alphabet: **leave it visible**, since hiding it buys nothing.
- A short script run once: **no structure at all**.
- A disagreement about where a line should go: **list the changes you expect and count which design touches fewer modules**.

### 1.9 Common misconceptions

**"Principles are rules, and following more of them means better design."** They are bets about change. In our four changes, two cost the same under either design.

**"Splitting code into steps makes it modular."** The first division had one module per step and four of them knew how lines were stored.

**"Modular means smaller diffs."** The second design touched fewer modules and sometimes more lines.

**"Information hiding is about private fields."** It is about which decision each module keeps to itself. Private fields are one tool for it, and a module can hide a decision with no private fields at all.

**"Good design is visible in a diagram."** The two divisions look alike on a slide. The difference appeared only when something changed.

### 1.10 What we traded away

We chose to judge designs by the changes they survive, and gave up the comfort of judging them by how tidy they look. In return, two designs that produce the same output became comparable in a table. We accepted that a toy cannot predict the size of the effect in a real system, and that someone has to guess which changes are coming, which is the part no measurement can do for you.

*The second division's best feature was that each module has a single decision to look after, and the next section takes that idea, the single responsibility principle, and shows how to find what a module's one reason to change actually is.*

## 2. Single Responsibility, Coupling and Cohesion

### 2.1 The headache

Three people in three departments each asked for a small change to the same payroll code, in the same quarter. Accounting wanted overtime pay to start after 35 hours instead of 40. Operations wanted nothing at all. The database team wanted the employee record saved in a new table layout.

Accounting's change shipped first. A week later the operations manager, who had not asked for anything, noticed that her weekly hours report was wrong. Employees who worked 38 hours showed up as having 3 hours of "extra" time. Nobody had touched the report code. The report had borrowed a small helper from the pay code, and the helper had moved.

The bug was not careless work. Each person did exactly what they were asked. The trouble was that one block of code was answering to three different bosses, and a request from one of them landed on the other two.

### 2.2 Building the vocabulary

The **single responsibility principle**, usually shortened to SRP, says a module should have one reason to change. Robert C. Martin put it this way in a 2014 post on his Clean Code blog: "The Single Responsibility Principle (SRP) states that each software module should have one and only one reason to change." That raises the obvious question of what counts as a reason, and the same post answers by tying the word to people: "This principle is about people." Changes are requested by people, and a reason to change is a person or group whose needs the module serves. Call that group an **actor**.

His own example is a Java `Employee` class with three methods: `calculatePay`, `reportHours` and `save`. The post gives only the method names and short descriptions, with no code behind them, and assigns each method to a different executive: the CFO for pay, the COO for the hours report and the CTO for saving to the database. Three actors, one class. The code in this section is our own Python version of that example, and the numbers are ours.

Two older words help us see what the principle is protecting. **Cohesion** is how strongly the pieces inside one module belong together: do its methods work on the same data and the same job? **Coupling** is how strongly one module depends on the inside of another, so that a change in one forces a change in the other. The aim is high cohesion inside a module and low coupling between modules. They are two views of the same line: a line drawn well puts things that change together on one side and things that change separately on opposite sides.

The nearest neighbor of SRP is not "a class does one thing". A class with ten methods can do one thing, and a class with one method can serve two actors. What matters is who will ask for the next change.

### 2.3 What must it do?

Before any measuring, fix the behavior we want to protect. Pay is the hourly rate for regular hours plus one and a half times the rate for hours above a cap. The report prints how many hours were regular and how many were extra. Saving appends the employee to a store. At the start, accounting's cap and operations' cap are both 40.

Here is the one-class version, written the way it usually is: the rule for where regular hours end lives in one helper, and both pay and report call it, because that looks like removing duplication.

```python
# file: c23_s2_employee.py
CAP = 40            # overtime starts after this many hours


class Employee:
    def __init__(self, name, hours, rate):
        self.name = name
        self.hours = hours
        self.rate = rate
        self.rows = []

    def _regular_hours(self):
        return min(self.hours, CAP)

    def calculate_pay(self):          # accounting's rule
        extra = self.hours - self._regular_hours()
        return (self._regular_hours() * self.rate
                + extra * self.rate * 1.5)

    def report_hours(self):           # operations' rule
        reg = self._regular_hours()
        extra = self.hours - reg
        return f"{self.name}: {reg} regular, {extra} extra"

    def save(self):                   # the database team's rule
        self.rows.append((self.name, self.hours, self.rate))
        return len(self.rows)
```

Notice what holds the three methods together. `_regular_hours` is used by two of them, and all three read `hours` or `name`. Nothing here looks wrong to a casual reader.

### 2.4 Can a tool see the problem?

A natural first idea is to measure cohesion mechanically. One well-known family of measures, called LCOM (lack of cohesion of methods), asks how many separate groups a class's methods fall into. Two methods are in the same group if they use the same field or one calls the other. A class whose methods form one group is cohesive. A class that falls into three unrelated groups is really three classes sharing a name.

Our ruler reads the source with Python's `ast` module, which turns code into a tree we can inspect, and counts those groups. It skips `__init__`, because the constructor touches every field and would glue everything together. This is a simplified version of the idea, written by us, not a reproduction of any published tool.

```python
# file: c23_s2_ruler.py
import ast


def components(cls):
    """Connected groups of methods (not counting __init__, which
    touches everything). Methods are linked if they touch the
    same self.attribute or one calls the other."""
    meths = {}
    for n in cls.body:
        is_fn = isinstance(n, (ast.FunctionDef,
                               ast.AsyncFunctionDef))
        if is_fn and n.name != "__init__":
            attrs = set()
            for x in ast.walk(n):
                if (isinstance(x, ast.Attribute)
                        and isinstance(x.value, ast.Name)
                        and x.value.id == "self"):
                    attrs.add(x.attr)
            meths[n.name] = attrs
    names = set(meths)
    # a self.name that is another method counts as a call
    links = {m: {a for a in meths[m] if a in names}
             for m in names}
    field = {m: meths[m] - names for m in names}
    seen, groups = set(), []
    for m in sorted(names):
        if m in seen:
            continue
        stack, grp = [m], set()
        while stack:
            cur = stack.pop()
            if cur in grp:
                continue
            grp.add(cur)
            for o in names:
                if (o in links[cur] or cur in links[o]
                        or field[cur] & field[o]):
                    stack.append(o)
        seen |= grp
        groups.append(sorted(grp))
    return groups


def ruler(source):
    out = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ClassDef):
            out[node.name] = components(node)
    return out
```

We try it on three files: the one-class `Employee`; a split version in which each actor owns its own class; and a small `ReportTool` that mixes row collection with mail formatting.

```python
# file: c23_s2_split.py
class PayRules:                       # owned by accounting
    PAY_CAP = 40

    def __init__(self, hours, rate):
        self.hours = hours
        self.rate = rate

    def pay(self):
        reg = min(self.hours, self.PAY_CAP)
        extra = self.hours - reg
        return reg * self.rate + extra * self.rate * 1.5


class HoursReport:                    # owned by operations
    SHIFT_CAP = 40

    def __init__(self, name, hours):
        self.name = name
        self.hours = hours

    def line(self):
        reg = min(self.hours, self.SHIFT_CAP)
        extra = self.hours - reg
        return f"{self.name}: {reg} regular, {extra} extra"


class EmployeeStore:                  # owned by the DB team
    def __init__(self):
        self.rows = []

    def save(self, name, hours, rate):
        self.rows.append((name, hours, rate))
        return len(self.rows)
```

```python
# file: c23_s2_mixed.py
class ReportTool:
    def __init__(self):
        self.rows = []
        self.sender = "ops@example.com"
        self.template = "Hello {}"

    def add(self, row):               # collects rows
        self.rows.append(row)

    def total(self):
        return sum(self.rows)

    def render_mail(self, who):       # builds mail text
        return self.template.format(who)

    def mail_from(self):
        return self.sender
```

```python
# file: c23_s2_run1.py
from c23_s2_ruler import ruler

files = ["c23_s2_employee.py", "c23_s2_split.py",
         "c23_s2_mixed.py"]
for f in files:
    print(f)
    for cls, g in ruler(open(f).read()).items():
        print(f"  {cls:<14}{len(g)} group(s)")
        for grp in g:
            print("      ", ", ".join(grp))
```

```text
c23_s2_employee.py
  Employee      1 group(s)
       _regular_hours, calculate_pay, report_hours, save
c23_s2_split.py
  PayRules      1 group(s)
       pay
  HoursReport   1 group(s)
       line
  EmployeeStore 1 group(s)
       save
c23_s2_mixed.py
  ReportTool    3 group(s)
       add, total
       mail_from
       render_mail
```

The ruler flags `ReportTool`, which falls into three groups, and calls `Employee` perfectly cohesive. That second verdict is the important one. The methods share `hours` and a helper, so by the ruler's definition they belong together. They do belong together in the data they read. They do not belong together in who will ask for changes. Cohesion measured from the code sees what the methods touch. SRP is about whom they answer to, and that is information that lives outside the code, in the company.

### 2.5 What does the shared helper cost?

So we test the real question directly. Take a thousand employees whose weekly hours are spread evenly between 20 and 60 (an assumption of ours, not data from any company), at a rate of 20. Run the pay and the report, then let accounting change its cap from 40 to 35 and run both again. For the one-class version, that means changing the one shared constant. For the split version, accounting changes `PayRules.PAY_CAP`, the only constant it owns.

```python
# file: c23_s2_change.py
import random
import c23_s2_employee as god
from c23_s2_split import PayRules, HoursReport

random.seed(7)
staff = [(f"e{i}", random.randint(20, 60), 20)
         for i in range(1000)]          # hours 20..60, ours


def god_run():
    out = []
    for name, h, r in staff:
        e = god.Employee(name, h, r)
        out.append((e.calculate_pay(), e.report_hours()))
    return out


def split_run():
    return [(PayRules(h, r).pay(), HoursReport(n, h).line())
            for n, h, r in staff]


before_g, before_s = god_run(), split_run()

# Accounting: overtime pay now starts after 35 hours.
god.CAP = 35
PayRules.PAY_CAP = 35
after_g, after_s = god_run(), split_run()

for label, b, a in [("one class", before_g, after_g),
                    ("split", before_s, after_s)]:
    pay = sum(x[0] != y[0] for x, y in zip(b, a))
    rep = sum(x[1] != y[1] for x, y in zip(b, a))
    print(f"{label:<10} pay lines changed: {pay:>4}"
          f"   report lines changed: {rep:>4}")
```

```text
one class  pay lines changed:  591   report lines changed:  591
split      pay lines changed:  591   report lines changed:    0
```

Pay changed for 591 of the 1,000 employees in both designs, which is what accounting asked for. The difference is the report. In the one-class design it changed for the same 591 people, and nobody asked for that. In the split design, 0 report lines changed.

The two designs also show something uncomfortable about the split. Both classes started with a cap of 40, so it looks as if we copied a number. Section 6 returns to that. For now, the point is that the two 40s are two separate facts that happened to be equal on the day we wrote the code. Accounting decides when overtime is paid. Operations decides what counts as a regular shift. They agreed once. They are not obliged to agree forever, and merging them into one constant would have quietly removed operations' right to differ.

### 2.6 Is a high group count a bad sign?

The ruler found one clean example, so we check how it behaves on code that real people wrote. Python's standard library is installed on this machine, so we run the ruler over every top-level module in it, on every class with at least four methods besides `__init__`. Small classes are skipped because two or three methods cannot show much.

```python
# file: c23_s2_stdlib.py
import ast, glob, os, sysconfig, collections
from c23_s2_ruler import components

root = sysconfig.get_paths()["stdlib"]
count = collections.Counter()
big = []
for path in glob.glob(os.path.join(root, "*.py")):
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except (SyntaxError, UnicodeDecodeError):
        continue
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            n = len([m for m in node.body
                     if isinstance(m, ast.FunctionDef)
                     and m.name != "__init__"])
            if n < 4:
                continue              # too small to judge
            g = len(components(node))
            count[min(g, 4)] += 1
            if g >= 4:
                big.append((g, n, os.path.basename(path),
                            node.name))

total = sum(count.values())
print(f"classes with 4+ methods besides __init__: {total}")
for k in sorted(count):
    lab = f"{k}" if k < 4 else "4+"
    print(f"  {lab:>2} group(s): {count[k]:>4}"
          f"  ({100*count[k]/total:.0f}%)")
print("examples with 4+ groups:")
for g, n, f, c in sorted(big, reverse=True)[:5]:
    print(f"  {f}: {c}  ({n} methods, {g} groups)")
```

```text
classes with 4+ methods besides __init__: 272
   1 group(s):  123  (45%)
   2 group(s):   54  (20%)
   3 group(s):   28  (10%)
  4+ group(s):   67  (25%)
examples with 4+ groups:
  _pydecimal.py: Context  (80 methods, 65 groups)
  fractions.py: Fraction  (43 methods, 28 groups)
  enum.py: EnumType  (22 methods, 22 groups)
  typing.py: IO  (20 methods, 20 groups)
  numbers.py: Complex  (19 methods, 19 groups)
```

A quarter of the classes fall into four or more groups, and the top of the list does not look like a gallery of bad design. `Context` in `_pydecimal.py` has 80 methods in 65 groups, and `Fraction` has 43 methods in 28 groups. Both are number-like types made of many separate operations, such as add, subtract and compare, and those operations do not have to share fields or call each other to belong to one idea. `IO` in `typing.py` and `Complex` in `numbers.py` look like descriptions of an interface, where each method is a promise that some other class will keep. We looked at these names and counts only; we did not read each class closely, and we did not audit the rest. What we can say is that the ruler counted what it could see, and that a reasonable explanation was available each time we looked.

The lesson is to treat a low-cohesion score as a question and not a verdict. It points at classes worth a look. It cannot tell you that a class mixes actors, and a high score can describe a well-designed class.

### 2.7 How to find the actors

If a tool cannot find them, a person has to ask. Three questions work well in practice, and none of them needs code.

First, for each method, ask who would file the ticket if it were wrong. Second, if two methods share a helper, ask whether the helper's rule belongs to one actor or whether two actors merely agree today. Third, look at the history: if the same file is changed by unrelated people for unrelated reasons, it has more than one actor, whatever the cohesion score says.

The post we quoted does not settle every case. It raises the question of whether a bug fix or a refactoring counts as a reason to change and leaves it to the reader, so it is a guide to where to look and not a procedure that returns an answer.

### 2.8 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A class's methods share nothing at all | Split by the groups the ruler finds | A disconnected group is almost always a separate idea |
| Methods share data but answer to different teams | Split by actor, and let each own its rules | The shared helper is the coupling, not the data |
| One actor, many small methods | Leave it together | Splitting adds files and no safety |
| A shared rule that really is one fact | Keep one copy | Splitting a true shared fact creates a drift bug |

### 2.9 Common misconceptions

**"A class should do one thing."** The post's wording is about reasons to change, and a class that does a single thing can still have two owners. `Employee` was doing one thing, pay-related record keeping, and had three.

**"Splitting always lowers coupling."** It lowers coupling between actors and raises the number of classes someone has to find. In the toy, three small classes replace one. If only one actor ever touches the code, the cost is paid and the benefit never comes.

**"A good cohesion score means the design is fine."** The ruler gave the one-class `Employee` a perfect score on the very day it hid a three-owner bug.

### 2.10 What we traded away

We chose to define a responsibility by the person who asks for the change, and gave up a rule a machine can check. In return, the bug in 2.1, where an edit by one actor altered another's output, disappeared in the experiment: 591 report lines changed before the split and 0 after. The cost is a judgment call that depends on knowing your organization, and a handful of extra classes, and our experiment cannot tell you how many actors a real system has.

*We took the two caps apart because two teams will change them separately; the next section asks what a design looks like when the change is to add something new, and why the safest way to add it is to leave the existing code alone.*

## 3. Open-Closed: Extending Without Editing

### 3.1 The headache

A drawing tool supports circles and squares. Product wants triangles. The developer searches the codebase for the word `square` and finds it in three functions that compute area, describe a shape in words and scale it. Each has a chain of `if` checks on the kind of shape, and each needs a new branch. She adds all three, runs the tests, ships. Two weeks later a bug report arrives: copying a triangle to the clipboard crashes. A fourth function, in a file she never opened, has the same chain of checks, and nobody told it about triangles.

The code she changed was already tested and in production. Every edit to it was a chance to break something that worked, and every function she forgot was a bug that waited for a user to find it.

### 3.2 Building the vocabulary

The **open-closed principle** says a module should be open for extension and closed for modification. Open means you can make it do new things. Closed means you do that without opening up its source and editing it. The phrase comes from Bertrand Meyer's 1988 book *Object Oriented Software Construction*, according to Robert C. Martin, whose column "The Open-Closed Principle" in *The C++ Report* is the version most programmers have read. Martin's 2014 post puts the idea in plain words: "You should be able to extend the behavior of a system *without having to modify that system.*"

Two bits of vocabulary make the examples easier to read. A **type code** is a field that records what kind of thing an object is, such as the string `"circle"`. A chain of `if` checks on it, or the older `switch` statement, is the shape the headache above took. **Polymorphism** means calling the same method on objects of different kinds and letting each kind answer in its own way, so the caller never asks what kind it holds. A **registry** is a lookup table that code adds itself to, so that adding an entry does not require editing the code that reads the table.

Martin's column uses exactly this example, a C function that loops over a list of shapes and switches on a type code to draw each one. He says that to add triangles you must modify that function, and that in a real application the same switch would appear in many functions, so each new shape means finding and editing all of them. His 2014 post names that problem *shotgun surgery*, a term he credits to Martin Fowler's *Refactoring*: one small feature that needs small edits scattered across existing code.

The nearest neighbor of this principle is the previous one. Single responsibility says what a module should be about. Open-closed says how a module should behave when something new arrives. The two push in the same direction, but the second one is about additions.

### 3.3 What must it do?

Fix the behavior first. We have shapes with three operations: `area`, `describe` and `scale`, plus a `report` that lists shapes with their areas, and a `make` that builds a shape from its kind name. Circles and squares exist now. When a change arrives, every one of these must still give the right answer, checked against numbers we work out by hand, such as the area of a circle of radius 1 being pi and of a 3-by-4 right triangle being 6.

Here are three designs of the same program. The first is the one from the headache: shapes are plain records with a type code, and each operation is a function with a chain of checks.

```python
# file: c23_s3_ladder.py
import math


def make(kind, *size):
    return {"kind": kind, "size": list(size)}


def area(s):
    if s["kind"] == "circle":
        return math.pi * s["size"][0] ** 2
    if s["kind"] == "square":
        return s["size"][0] ** 2
    raise ValueError(s["kind"])


def describe(s):
    if s["kind"] == "circle":
        return f"circle r={s['size'][0]}"
    if s["kind"] == "square":
        return f"square side={s['size'][0]}"
    raise ValueError(s["kind"])


def scale(s, k):
    if s["kind"] == "circle":
        return make("circle", s["size"][0] * k)
    if s["kind"] == "square":
        return make("square", s["size"][0] * k)
    raise ValueError(s["kind"])


def report(shapes):
    return [f"{describe(s)}: {area(s):.2f}" for s in shapes]
```

The second gives each kind its own class with the three operations as methods. The `make` function that builds shapes from names still has a chain of checks.

```python
# file: c23_s3_classes.py
import math


class Circle:
    def __init__(self, r):
        self.r = r

    def area(self):
        return math.pi * self.r ** 2

    def describe(self):
        return f"circle r={self.r}"

    def scale(self, k):
        return Circle(self.r * k)


class Square:
    def __init__(self, side):
        self.side = side

    def area(self):
        return self.side ** 2

    def describe(self):
        return f"square side={self.side}"

    def scale(self, k):
        return Square(self.side * k)


def make(kind, *size):
    if kind == "circle":
        return Circle(*size)
    if kind == "square":
        return Square(*size)
    raise ValueError(kind)


def report(shapes):
    return [f"{s.describe()}: {s.area():.2f}" for s in shapes]
```

The third is the same classes, but each class registers itself under its name, so `make` is a table lookup.

```python
# file: c23_s3_registry.py
import math

KINDS = {}


def kind(name):
    def register(cls):
        KINDS[name] = cls
        return cls
    return register


@kind("circle")
class Circle:
    def __init__(self, r):
        self.r = r

    def area(self):
        return math.pi * self.r ** 2

    def describe(self):
        return f"circle r={self.r}"

    def scale(self, k):
        return Circle(self.r * k)


@kind("square")
class Square:
    def __init__(self, side):
        self.side = side

    def area(self):
        return self.side ** 2

    def describe(self):
        return f"square side={self.side}"

    def scale(self, k):
        return Square(self.side * k)


def make(name, *size):
    return KINDS[name](*size)


def report(shapes):
    return [f"{s.describe()}: {s.area():.2f}" for s in shapes]
```

```text
 What has to change for each new request?

              new KIND          new OPERATION
 ladder       every function    one new function
 classes      one new class     every class
              (+ make)
 registry     one new class     every class
```

### 3.4 Experiment: three changes, three designs

We make three changes in each design. First, a new kind: right triangles with legs `a` and `b`. Second, a new operation: perimeter. Third, a change to the report: list the largest shape first. For each, the file below holds the natural edit, written as pieces of old text, their replacements and any new code added at the end.

```python
# file: c23_s3_changes.py
# Each change: design -> (edits as (old, new), appended text)
S = 'raise ValueError(s["kind"])'

TRIANGLE_LADDER = [
    ('return s["size"][0] ** 2\n    ' + S,
     'return s["size"][0] ** 2\n'
     '    if s["kind"] == "triangle":\n'
     '        a, b = s["size"]\n'
     '        return a * b / 2\n    ' + S),
    ("return f\"square side={s['size'][0]}\"\n    " + S,
     "return f\"square side={s['size'][0]}\"\n"
     '    if s["kind"] == "triangle":\n'
     '        a, b = s["size"]\n'
     '        return f"triangle legs={a}x{b}"\n    ' + S),
    ('return make("square", s["size"][0] * k)\n    ' + S,
     'return make("square", s["size"][0] * k)\n'
     '    if s["kind"] == "triangle":\n'
     '        a, b = s["size"]\n'
     '        return make("triangle", a * k, b * k)\n    ' + S),
]

TRIANGLE_CLASS = '''

class Triangle:
    def __init__(self, a, b):
        self.a = a
        self.b = b

    def area(self):
        return self.a * self.b / 2

    def describe(self):
        return f"triangle legs={self.a}x{self.b}"

    def scale(self, k):
        return Triangle(self.a * k, self.b * k)
'''

TRIANGLE_REG = TRIANGLE_CLASS.replace(
    "\nclass Triangle",
    '\n\n@kind("triangle")\nclass Triangle', 1)

SORT_L = ('for s in shapes]',
          'for s in sorted(shapes, key=area,\n'
          '                    reverse=True)]')
SORT_C = ('for s in shapes]',
          'for s in sorted(shapes, reverse=True,\n'
          '                    key=lambda s: s.area())]')

CHANGES = {
    "new kind: triangle": {
        "ladder": (TRIANGLE_LADDER, ""),
        "classes": ([('    raise ValueError(kind)',
                      '    if kind == "triangle":\n'
                      '        return Triangle(*size)\n'
                      '    raise ValueError(kind)')],
                    TRIANGLE_CLASS),
        "registry": ([], TRIANGLE_REG),
    },
    "new operation: perimeter": {
        "ladder": ([], '''

def perimeter(s):
    if s["kind"] == "circle":
        return 2 * math.pi * s["size"][0]
    if s["kind"] == "square":
        return 4 * s["size"][0]
    raise ValueError(s["kind"])
'''),
        "classes": ([
            ("return Circle(self.r * k)",
             "return Circle(self.r * k)\n\n"
             "    def perimeter(self):\n"
             "        return 2 * math.pi * self.r"),
            ("return Square(self.side * k)",
             "return Square(self.side * k)\n\n"
             "    def perimeter(self):\n"
             "        return 4 * self.side")], ""),
    },
    "report sorted by area": {
        "ladder": ([SORT_L], ""),
        "classes": ([SORT_C], ""),
    },
}
CHANGES["new operation: perimeter"]["registry"] = \
    CHANGES["new operation: perimeter"]["classes"]
CHANGES["report sorted by area"]["registry"] = \
    CHANGES["report sorted by area"]["classes"]
```

The measuring script applies each change, checks every operation against hand-computed answers, and then counts how many of the *existing* functions and classes had their code changed. Added functions and classes are not counted, because adding is what the principle allows.

```python
# file: c23_s3_measure.py
import ast, math
from c23_s3_changes import CHANGES

DESIGNS = ["ladder", "classes", "registry"]


def build(design, change):
    src = open(f"c23_s3_{design}.py").read()
    edits, extra = CHANGES[change][design]
    for old, new in edits:
        assert src.count(old) == 1, (design, old)
        src = src.replace(old, new)
    return src + extra


def run(src):
    space = {}
    exec(src, space)
    return space


def val(space, op, shape, *args):
    if hasattr(shape, op):
        return getattr(shape, op)(*args)
    return space[op](shape, *args)


def ok(a, b):
    return abs(a - b) < 1e-9


def check(change, space):
    mk = space["make"]
    c, q = mk("circle", 1), mk("square", 2)
    good = (ok(val(space, "area", c), math.pi)
            and ok(val(space, "area", q), 4)
            and val(space, "describe", q) == "square side=2"
            and val(space, "describe", val(
                space, "scale", q, 3)) == "square side=6")
    if "triangle" in change:
        t = mk("triangle", 3, 4)
        good = (good and ok(val(space, "area", t), 6)
                and val(space, "describe", t)
                == "triangle legs=3x4"
                and val(space, "describe",
                        val(space, "scale", t, 2))
                == "triangle legs=6x8")
    if "perimeter" in change:
        good = (good
                and ok(val(space, "perimeter", c), 2 * math.pi)
                and ok(val(space, "perimeter", q), 8))
    if "sorted" in change:
        lines = space["report"](
            [mk("square", 1), mk("circle", 2), mk("square", 3)])
        good = good and lines[0].startswith("circle r=2")
    return good


def top_defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def touched(before, after):
    b, a = top_defs(before), top_defs(after)
    edited = sorted(n for n in b if b[n] != a.get(n))
    added = sorted(n for n in a if n not in b)
    return edited, added


print(f"{'change':<26}{'design':<10}{'edited':>7}  added")
for change in CHANGES:
    for design in DESIGNS:
        before = open(f"c23_s3_{design}.py").read()
        after = build(design, change)
        assert check(change, run(after)), (change, design)
        edited, added = touched(before, after)
        print(f"{change:<26}{design:<10}{len(edited):>7}  "
              f"{', '.join(added) or '-'}")
        print("    edited:", ", ".join(edited) or "-")
```

```text
change                    design     edited  added
new kind: triangle        ladder          3  -
    edited: area, describe, scale
new kind: triangle        classes         1  Triangle
    edited: make
new kind: triangle        registry        0  Triangle
    edited: -
new operation: perimeter  ladder          0  perimeter
    edited: -
new operation: perimeter  classes         2  -
    edited: Circle, Square
new operation: perimeter  registry        2  -
    edited: Circle, Square
report sorted by area     ladder          1  -
    edited: report
report sorted by area     classes         1  -
    edited: report
report sorted by area     registry        1  -
    edited: report
```

| Change | ladder | classes | registry |
|---|---|---|---|
| New kind: triangle | 3 edited | 1 edited (`make`) | 0 edited |
| New operation: perimeter | 0 edited | 2 edited | 2 edited |
| Report sorted by area | 1 edited | 1 edited | 1 edited |

Read the table by columns of the matrix in the diagram. The class designs make new kinds cheap and new operations expensive, because the new method has to go into every class. The ladder is the mirror image: a new operation is one new function, and a new kind touches every function. The registry removes the last edit a new kind needed in the classes design, the line in `make`. That line is why the middle design is not fully closed. The code that says "build the right class for this name" knew every class.

The third row is the one to remember. Sorting the report is a change none of the three designs was built to absorb, and it costs one edit everywhere. Martin's column makes the same point with a requirement that all circles be drawn before any squares. He writes that no significant program can be fully closed, and that closure has to be chosen strategically, against the kinds of change the designer judges most probable. A design that is closed against new shapes is open to everything else.

### 3.5 Which change is likely?

Strategic closure means guessing which axis will grow. We can simulate what the guess is worth. Start with 2 kinds and 3 operations. Make 30 requests, each either a new kind or a new operation, where the shares are our assumptions and not data from any project. Each request costs what our table measured: a new kind edits as many existing functions as there are operations in the ladder design, and a new operation edits as many classes as there are kinds in the class designs. The script first checks that this rule reproduces the measured table at 2 kinds and 3 operations, and then runs 1,000 random streams for each mix.

```python
# file: c23_s3_stream.py
import random

random.seed(11)


def cost(design, new_kind, kinds, ops):
    """Existing definitions edited by one request."""
    if design == "ladder":
        return ops if new_kind else 0
    if design == "classes":
        return 1 if new_kind else kinds
    return 0 if new_kind else kinds          # registry


# the model must agree with the measured table (2 kinds, 3 ops)
assert [cost("ladder", k, 2, 3) for k in (1, 0)] == [3, 0]
assert [cost("classes", k, 2, 3) for k in (1, 0)] == [1, 2]
assert [cost("registry", k, 2, 3) for k in (1, 0)] == [0, 2]


def stream(share_new_kinds, requests=30, trials=1000):
    total = {"ladder": 0, "classes": 0, "registry": 0}
    for _ in range(trials):
        kinds, ops = 2, 3
        for _ in range(requests):
            new_kind = random.random() < share_new_kinds
            for d in total:
                total[d] += cost(d, new_kind, kinds, ops)
            if new_kind:
                kinds += 1
            else:
                ops += 1
    return {d: total[d] / trials for d in total}


print("30 requests; share that are a new kind of shape")
print(f"{'share':>6}{'ladder':>9}{'classes':>9}"
      f"{'registry':>10}")
for share in (0.9, 0.5, 0.1):
    r = stream(share)
    print(f"{share:>6.0%}{r['ladder']:>9.0f}"
          f"{r['classes']:>9.0f}{r['registry']:>10.0f}")
```

```text
30 requests; share that are a new kind of shape
 share   ladder  classes  registry
   90%      120       73        46
   50%      154      153       138
   10%       48       96        93
```

If nine in ten requests are new kinds, the average stream edits 120 existing definitions in the ladder, 73 with classes and 46 with the registry. If nine in ten are new operations, the ladder wins with 48 edits against 96 and 93. At an even mix, the three designs land at 154, 153 and 138 edits, and closure bought very little. This is a model built on our own cost rule, and real edits vary in size. It shows the direction of the effect and where the ladder stops being the worse choice.

### 3.6 A real story: the 1990s shapes column

The example we used was not invented for this chapter. It comes from Martin's column, which describes `DrawAllShapes`, a function that walks a list of shapes and calls the right drawing routine for each. The page gives the version with the switch, a closed version, and the extra requirement about ordering that the closed version cannot absorb. It gives no publication date for the column, and it cites Meyer's book for the principle. Our Python uses different operations and different numbers, so the counts above are ours, not Martin's.

What the column adds, and what our experiment confirms, is the honest limit. The principle does not promise that you will never edit existing code. It asks you to decide, ahead of time, which edits you will refuse to make, and to build the seams for exactly those.

### 3.7 What it costs

The class designs have more pieces: one class per kind, and in the registry design a decorator and a table that a newcomer has to learn to find. Someone reading `make` in the registry version cannot see which kinds exist without searching for the places that register them. The ladder's chain of checks is longer to maintain and easier to read, because everything about `area` is on one screen.

There is also the cost of being wrong. If the axis you opened is the one that never grows, you have paid for the seam and used it once.

### 3.8 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| Kinds keep arriving, operations are stable | Classes, with a registry | New kind needs no edits to existing code |
| Operations keep arriving, kinds are stable | Functions with a chain of checks | New operation is one added function |
| Both grow often | Pick the likelier one and accept the other | No design is closed on both axes |
| One kind and three operations, unlikely to grow | The plainest code | A seam nobody uses is just more code |

### 3.9 Common misconceptions

**"Closed for modification means you may never edit a file."** The sorted report took one edit in all three designs, and nothing about the principle forbids it. It limits which edits a *new feature* should force.

**"Classes automatically satisfy it."** The class design still edited `make` for a new kind, and edited every class for a new operation.

**"A registry is always better."** It was best when new kinds were common and no better than classes otherwise, and at 10% new kinds it was far worse than the ladder, 93 edits against 48.

### 3.10 What we traded away

We bought cheap new kinds, and the price was expensive new operations and a little more machinery to read. In the experiment the trade was measurable: a triangle took 3 edits in the ladder, 1 with plain classes and 0 with a registry, and a perimeter took 0, 2 and 2. We cannot tell you which axis your product will grow along, and the whole value of the principle depends on that guess.

*The classes design only works if a triangle can really be used anywhere a circle can; the next section asks what that promise means, and what breaks when a new kind quietly does not keep it.*

## 4. Liskov Substitution and Interface Segregation

### 4.1 The headache

The last section ended on a promise: a new kind of shape can go anywhere an old kind can. Here is how that promise gets broken without anyone noticing.

A team has a `Rectangle` class with `set_width` and `set_height`. A banner-sizing function takes any rectangle, sets its width to 10, and reports the new area. It has run for a year. Then someone remarks that a square is a kind of rectangle, so `Square` becomes a subclass, and the type checker is happy and the tests for `Square` itself pass. The banner function starts returning wrong areas for some customers. Nothing crashed, and nothing in the logs mentions it.

The second half of the section has a cousin of this story. A `Door` class has grown a method that only some doors need, and every other door has to carry a do-nothing version of it. Months later someone asks the timer to lock every door at night, and three doors never lock.

### 4.2 Building the vocabulary

A **subtype** is a kind of thing that can be used wherever another kind is expected. The **Liskov substitution principle**, shortened to LSP, says that the word "can" has to be taken seriously. Barbara Liskov and Jeannette Wing put it in their 1994 paper "A Behavioral Notion of Subtyping" in *ACM Transactions on Programming Languages and Systems*: the relationship "should ensure that any property proved about supertype objects also holds for its subtype objects." The paper states the requirement formally as a property provable about objects of type T that should also be true for objects of any subtype S, and says its rules "place constraints not just on the signatures of an object's methods, but also on their behavior."

Three words from that sentence. A **signature** is a method's name, its parameters and what it returns, the part a type checker can see. **Behavior** is what the method actually does, the part it cannot. A **precondition** is what a method requires of the caller before it runs, and a **postcondition** is what it promises afterward. The paper's rules say a subtype's method must accept at least what the supertype's method accepted, which the paper words as "the pre-condition rule ensures the subtype's method can be called at least in any state required by the supertype," and may promise more than the supertype did, since its postcondition "can be stronger." It also covers exceptions: a caller of the supertype "should not expect to handle an unknown exception." Chapter 22 called these ideas contracts, and this is the same idea applied to inheritance.

The **interface segregation principle**, or ISP, comes from a different column by Robert C. Martin, the fourth Engineering Notebook column in *The C++ Report* (1996, copyright Object Mentor). It reads: "Clients should not be forced to depend upon interfaces that they do not use." A **client** here is any code that calls a class. A "fat" interface, in the column's words, belongs to "classes whose interfaces are not cohesive", and the column's name for the damage is interface pollution: its door example says "The interface of Door has been polluted with an interface that it does not require."

The nearest neighbors are the two ideas just before. Open-closed was about adding new kinds safely, and LSP is the condition under which that is true. Single responsibility was about what a module is for, and ISP applies the same question to the shape of its front door.

### 4.3 What must it do?

For LSP the behavior to protect is the contract of `Rectangle`, written as three properties anyone using one may rely on. After `set_width(5)`, the height has not changed. After that call, the area is 5 times the old height. And any width, however large, is accepted. These are the kind of properties Liskov and Wing mean, things you could prove about every rectangle. Five classes will be tested against them.

```python
# file: c23_s4_rects.py
class Rectangle:
    def __init__(self, w, h):
        self.w, self.h = w, h

    def set_width(self, w):
        self.w = w

    def set_height(self, h):
        self.h = h

    def area(self):
        return self.w * self.h


class Square(Rectangle):          # "a square is a rectangle"
    def __init__(self, side):
        super().__init__(side, side)

    def set_width(self, w):
        self.w = self.h = w

    def set_height(self, h):
        self.w = self.h = h


class BoundedRect(Rectangle):     # refuses very wide values
    def set_width(self, w):
        if w > 100:
            raise ValueError("too wide")
        super().set_width(w)


class CachedRect(Rectangle):      # remembers its area
    def __init__(self, w, h):
        super().__init__(w, h)
        self._area = w * h

    def set_width(self, w):
        super().set_width(w)          # forgets to refresh _area

    def area(self):
        return self._area


class LoggedRect(Rectangle):      # adds a log, keeps promises
    def __init__(self, w, h):
        super().__init__(w, h)
        self.log = []

    def set_width(self, w):
        self.log.append(("w", w))
        super().set_width(w)
```

### 4.4 Experiment: signatures say yes, behavior says no

The script below checks each class two ways. First it compares method signatures with `Rectangle`'s using Python's `inspect` module, which is the strongest check a signature-level tool could do on these methods. The constructors are left out, because `Square(3)` takes one number and any caller already has to know which class it builds. Then it runs the three properties.

```python
# file: c23_s4_props.py
import inspect
from c23_s4_rects import (Rectangle, Square, BoundedRect,
                          CachedRect, LoggedRect)

# Properties that hold for every Rectangle, written once.


def make(cls):
    return cls(3) if cls is Square else cls(3, 4)


def p_width_leaves_height(cls):
    r = make(cls)
    before = r.h
    r.set_width(5)
    return r.h == before


def p_area_after_change(cls):
    r = make(cls)
    before = r.h
    r.set_width(5)
    return r.area() == 5 * before


def p_accepts_any_width(cls):
    try:
        make(cls).set_width(500)
        return True
    except ValueError:
        return False


PROPS = [("height kept", p_width_leaves_height),
         ("area right", p_area_after_change),
         ("any width", p_accepts_any_width)]


def same_signatures(cls):
    return all(
        inspect.signature(getattr(cls, m))
        == inspect.signature(getattr(Rectangle, m))
        for m in ("set_width", "set_height", "area"))


print(f"{'class':<13}{'signatures':<12}"
      + "".join(f"{n:<12}" for n, _ in PROPS))
for cls in (Rectangle, LoggedRect, Square, BoundedRect,
            CachedRect):
    row = f"{cls.__name__:<13}"
    row += f"{'same' if same_signatures(cls) else 'differ':<12}"
    for _, p in PROPS:
        row += f"{'ok' if p(cls) else 'BROKEN':<12}"
    print(row)
```

```text
class        signatures  height kept area right  any width   
Rectangle    same        ok          ok          ok          
LoggedRect   same        ok          ok          ok          
Square       same        BROKEN      BROKEN      ok          
BoundedRect  same        ok          ok          BROKEN      
CachedRect   same        ok          BROKEN      ok          
```

Every class has the same signatures, and every one is accepted by a type checker. `LoggedRect` adds behavior and breaks nothing. `Square` breaks two properties, because setting the width also moves the height. `BoundedRect` refuses a width that `Rectangle` accepts, which is a stronger precondition, and `CachedRect` answers with a stale area, which is a weaker postcondition. These are the three ways the paper's rules say a subtype can fail, and a signature check saw none of them.

Now the cost to a caller. The banner function below was written against `Rectangle`. We feed it 1,000 random shapes, with 30% of them squares (our assumption, not a measurement of any codebase).

```python
# file: c23_s4_client.py
import random
from c23_s4_rects import Rectangle, Square

random.seed(5)


def widen_banner(shape):
    """Client written against Rectangle: make it 10 wide, keep
    the height, report the new area."""
    height = shape.h
    shape.set_width(10)
    return shape.area() == 10 * height


calls, wrong = 1000, 0
for _ in range(calls):
    if random.random() < 0.3:             # 30% squares, ours
        shape = Square(random.randint(2, 9))
    else:
        shape = Rectangle(random.randint(2, 9),
                          random.randint(2, 9))
    if not widen_banner(shape):
        wrong += 1
print(f"{wrong} of {calls} calls returned the wrong answer")
```

```text
303 of 1000 calls returned the wrong answer
```

The wrong answers are almost exactly the squares, and nothing flagged them. One way to repair the design is to stop sharing mutation. Make shapes immutable, so `with_width` returns a new shape, and a widened square simply becomes a rectangle. The same client, adapted to ask for a new object, now has nothing to get wrong.

```python
# file: c23_s4_fixed.py
import random


class Rect:                           # immutable: no setters
    def __init__(self, w, h):
        self.w, self.h = w, h

    def with_width(self, w):
        return Rect(w, self.h)        # a new object

    def area(self):
        return self.w * self.h


class Sq(Rect):
    def __init__(self, side):
        super().__init__(side, side)

    # inherits with_width: widening a square gives a Rect,
    # which keeps the Rect promise: same height, new width


def widen_banner(shape):
    out = shape.with_width(10)
    return out.area() == 10 * shape.h


random.seed(5)
calls, wrong = 1000, 0
for _ in range(calls):
    if random.random() < 0.3:
        shape = Sq(random.randint(2, 9))
    else:
        shape = Rect(random.randint(2, 9), random.randint(2, 9))
    if not widen_banner(shape):
        wrong += 1
print(f"{wrong} of {calls} calls returned the wrong answer")
```

```text
0 of 1000 calls returned the wrong answer
```

The repair did not make squares and rectangles unrelated. It changed the promise so that a square can keep it. The question LSP asks is never whether a square *is* a rectangle in geometry. It is whether the specific promises the supertype makes can be kept by the subtype.

### 4.5 Experiment: the wide door

For ISP we use a version of the door example from Martin's column, in our own Python. In the first design, `Door` has four methods, including `time_out`, which a timer calls when the time is up. Plain doors have no use for it, so a do-nothing version sits in their shared base class. Only two doors, `TimedDoor` and `ShopDoor`, do real work there.

```python
# file: c23_s4_fat.py
class Door:                           # one wide interface
    def lock(self):
        raise NotImplementedError

    def unlock(self):
        raise NotImplementedError

    def is_locked(self):
        raise NotImplementedError

    def time_out(self):               # only timed doors
        raise NotImplementedError


class _Basic(Door):
    def __init__(self):
        self.locked = False

    def lock(self):
        self.locked = True

    def unlock(self):
        self.locked = False

    def is_locked(self):
        return self.locked

    def time_out(self):
        pass                          # forced stub


class HouseDoor(_Basic):
    pass


class GarageDoor(_Basic):
    pass


class VaultDoor(_Basic):
    pass


class TimedDoor(_Basic):
    def time_out(self):
        self.lock()


class ShopDoor(_Basic):
    def time_out(self):
        self.lock()


def lock_after(door, timer):
    timer.append(door.time_out)       # timer will call it later
```

In the second design, `Door` has the three methods every door needs, and `TimerClient` is a separate, one-method interface that only the two timed doors take on. The function that registers a door with the timer checks for it and refuses anything else.

```python
# file: c23_s4_slim.py
class Door:                           # what every door promises
    def lock(self):
        raise NotImplementedError

    def unlock(self):
        raise NotImplementedError

    def is_locked(self):
        raise NotImplementedError


class TimerClient:                    # timed things only
    def time_out(self):
        raise NotImplementedError


class _Basic(Door):
    def __init__(self):
        self.locked = False

    def lock(self):
        self.locked = True

    def unlock(self):
        self.locked = False

    def is_locked(self):
        return self.locked


class HouseDoor(_Basic):
    pass


class GarageDoor(_Basic):
    pass


class VaultDoor(_Basic):
    pass


class TimedDoor(_Basic, TimerClient):
    def time_out(self):
        self.lock()


class ShopDoor(_Basic, TimerClient):
    def time_out(self):
        self.lock()


def lock_after(door, timer):
    if not isinstance(door, TimerClient):
        name = type(door).__name__
        raise TypeError(f"{name} has no time_out")
    timer.append(door.time_out)
```

The test is the headache. Register all five doors for "lock at night", let the timer fire, and see which doors are still open and who was told.

```python
# file: c23_s4_doors.py
import importlib

for name in ("c23_s4_fat", "c23_s4_slim"):
    m = importlib.import_module(name)
    timer, loud, silent = [], 0, 0
    names = ["HouseDoor", "GarageDoor", "VaultDoor",
             "TimedDoor", "ShopDoor"]
    doors = [getattr(m, n)() for n in names]
    for door in doors:         # "lock every door at night"
        try:
            m.lock_after(door, timer)
        except TypeError:
            loud += 1
    for fire in timer:                 # the timer fires
        fire()
    still_open = [type(d).__name__ for d in doors
                  if not d.is_locked()]
    silent = len(still_open) - loud
    print(f"{name}: refused loudly {loud}; "
          f"registered {len(timer)}")
    print(f"   unlocked after the timer: {len(still_open)}")
    print(f"      {', '.join(still_open)}")
    print(f"   of those, never told why: {silent}")
```

```text
c23_s4_fat: refused loudly 0; registered 5
   unlocked after the timer: 3
      HouseDoor, GarageDoor, VaultDoor
   of those, never told why: 3
c23_s4_slim: refused loudly 3; registered 2
   unlocked after the timer: 3
      HouseDoor, GarageDoor, VaultDoor
   of those, never told why: 0
```

Three doors are open in both designs, because three doors cannot be timed. The difference is who found out. With the wide interface, all five registered happily and three did nothing, and nobody was told. With the narrow one, three registrations were refused on the spot with an error that names the door. The principle does not make an untimed door lockable. It moves the failure to the moment someone asks, which is when it is cheap to fix.

The second measurement asks what a change to the timer's interface costs. Suppose `time_out` is to take an argument, the current time. We make that edit in both designs and count the classes whose code changes.

```python
# file: c23_s4_edits.py
import ast

OLD, NEW = "def time_out(self)", "def time_out(self, now)"


def classes(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, ast.ClassDef)}


for name in ("c23_s4_fat", "c23_s4_slim"):
    before = open(f"{name}.py").read()
    after = before.replace(OLD, NEW)
    b, a = classes(before), classes(after)
    hit = [c for c in b if b[c] != a[c]]
    print(f"{name}: {len(hit)} classes edited:")
    print(f"   {', '.join(hit)}")
```

```text
c23_s4_fat: 4 classes edited:
   Door, _Basic, TimedDoor, ShopDoor
c23_s4_slim: 3 classes edited:
   TimerClient, TimedDoor, ShopDoor
```

The wide design edits four classes and the narrow design three. That is a small gap, and the reason is honest: the do-nothing method lives in one shared base class, so the wide design paid for it once and not once per door. With five unrelated door classes and no shared base, each would hold its own stub and the gap would be larger, but we did not build that variant and so we make no claim about its size.

### 4.6 A real story: what the sources say and what they do not

Two sources carry this section. The Liskov and Wing paper appeared in volume 16, number 6 of *ACM Transactions on Programming Languages and Systems*, November 1994, pages 1811 to 1841. It says plainly that the rules on arguments and results are not strong enough to make a program that uses a subtype work correctly, which is why it adds rules about behavior. The page we read does not include a worked proof, and it refers readers to a 1992 technical report for the formal versions.

The ISP column's examples are a security system with a `Door` and a `TimedDoor` that talks to a timer, and an automated teller machine user interface. A story about a printer company and a `Job` class is sometimes told alongside this principle. It is not in the text we read, and we make no claim about it.

### 4.7 What it costs

LSP costs freedom. A subclass may only strengthen what it promises and may only weaken what it requires, so some "is-a" relations that feel natural, like a square in a world of mutable rectangles, have to be given up or redesigned. The repair above also cost a design change: shapes could no longer be edited in place.

ISP costs names and files. Two small interfaces take more words to declare than one large one, and callers must now ask for the right one. In the door test the narrow design needed a runtime check, because Python does not enforce interfaces on its own. A language with static interfaces would reject the bad registration before the program runs, and we have not measured that.

### 4.8 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A subclass needs to refuse inputs its parent accepts | A separate class, not a subclass | A stronger precondition breaks callers |
| A subclass "specializes" by restricting changes | Immutable objects, or composition | Restricting mutation breaks callers who mutate |
| Some implementers must write do-nothing methods | Split the interface by client | Silent stubs hide real gaps |
| Every implementer uses every method | Keep one interface | Splitting adds names for no gain |

### 4.9 Common misconceptions

**"If it type-checks, it is substitutable."** All five rectangle classes had the same signatures and three of them broke the contract.

**"Subclassing models the real world."** A square is a rectangle in geometry, and still the 303 wrong answers came from treating it as one in code.

**"ISP means one method per interface."** It means each client sees only what it uses. The three door methods stayed together because every door client uses all three.

**"Segregation makes bugs impossible."** Three doors stayed open in both designs. What changed was who knew.

### 4.10 What we traded away

We gave up the convenience of an inheritance tree that mirrors how we talk, and took a contract that has to be kept by every subtype, checked by tests written once against the parent. In the experiments, the contract caught three kinds of subtype failure that signature checks missed, 303 of 1,000 banner calls went wrong before the repair and 0 after, and a failure that was silent became a refusal at registration. What we cannot tell you is how many of your own subclasses break their parents' promises, because that takes tests that most code bases do not have.

*A narrow interface only helps if code asks for the narrow one and does not reach for a concrete class, and the next section follows that thought to the question of who should create the pieces: dependency inversion, dependency injection and inversion of control.*

## 5. Dependency Inversion, Dependency Injection and Inversion of Control

### 5.1 The headache

A team writes a test for the checkout code. The test passes, and a week later the finance department asks why a hundred test customers were charged. The checkout class builds its own payment client and its own mail sender in its constructor, so running the class means using the real ones. To test it safely, someone adds patching code that swaps those two names for fakes during the test. It works until the day the mail vendor changes, and then the patching code, the three classes that send mail and the tests all have to change together.

None of this is exotic. It is what happens by default when a class makes its own helpers, and this section is about the three ideas that give the helpers a different owner. They have similar names and are easy to confuse, so we take them in order.

### 5.2 Building the vocabulary

A **dependency** is something a class needs in order to do its job, such as a mail sender or a payment client. A **high-level module** holds the policy, the rules of the business, such as "charge, then send a receipt". A **low-level module** holds a detail, such as how to speak to one particular mail service.

The **dependency inversion principle**, or DIP, is stated in a 1996 column on the principle: "High level modules should not depend upon low level modules. Both should depend upon abstractions," and "Abstractions should not depend upon details. Details should depend upon abstractions." An **abstraction** here is a small description of what is needed, such as "something with a `send` method", with no mention of which service does the sending. The copy of the column we read is the third Engineering Notebook column of *The C++ Report*. It carries no author name and no stated year; it refers to a 1996 citation and to an article dated March 1996, so about 1996 is our inference. Its example is a `Copy` program that reads from a keyboard and writes to a printer. It says that once someone wants to copy to a disk, `Copy` "is dependent upon the 'Write Printer' module, and so cannot be reused in the new context." The fix it gives is an abstract reader and an abstract writer that `Copy` depends on, so `Copy` no longer knows which device it has.

**Dependency injection**, or DI, is a technique: a class does not build its dependencies but receives them from outside. Martin Fowler's article "Inversion of Control Containers and the Dependency Injection pattern," first published 14 January 2004 and revised 23 January 2004, names three ways to deliver them: constructor injection, setter injection and interface injection. In constructor injection the dependencies are parameters of `__init__`. Fowler writes: "Despite the disadvantages my preference is to start with constructor injection."

**Inversion of control**, or IoC, is the broadest of the three and the vaguest. Fowler says as much: "Inversion of Control is too generic a term, and thus people find it confusing." He also notes that "Inversion of control is a common characteristic of frameworks." In the plainest reading, a **library** is code your program calls, and a **framework** is code that calls yours: you hand it your pieces and it decides when to run them.

Here is how they relate. DIP is the goal: policy should not know details. DI is one way to reach it. IoC is the general habit of letting something else take control of the wiring, and DI is one example of it. The nearest confusion is between DIP and DI. A class can follow DIP and still create its own dependency, and a class can receive a dependency by injection that is a concrete detail and not an abstraction.

### 5.3 What must it do?

The behavior to protect is small. `Checkout.place` charges the customer, then sends a receipt. `Refunds.refund` and `Reminders.remind` each send a message. Everything in the outside world is simulated by a record called `WORLD`, which counts real charges and lists real emails, so we can see exactly when a test touches something real.

```python
# file: c23_s5_world.py
WORLD = {"charges": 0, "emails": []}   # the outside world


class SmtpMailer:
    def send(self, to, text):
        WORLD["emails"].append(("smtp", to))


class ApiMailer:
    def send(self, to, text):
        WORLD["emails"].append(("api", to))


class AcmePay:
    def charge(self, amount):
        WORLD["charges"] += 1
        return True


def reset():
    WORLD["charges"] = 0
    WORLD["emails"].clear()
```

First, the hard-wired design. Each class builds what it needs.

```python
# file: c23_s5_hard.py
import c23_s5_world as w


class Checkout:
    def __init__(self):
        self.pay = w.AcmePay()
        self.mailer = w.SmtpMailer()

    def place(self, to, amount):
        self.pay.charge(amount)
        self.mailer.send(to, f"paid {amount}")
        return "ok"


class Refunds:
    def __init__(self):
        self.mailer = w.SmtpMailer()

    def refund(self, to, amount):
        self.mailer.send(to, f"refunded {amount}")
        return "ok"


class Reminders:
    def __init__(self):
        self.mailer = w.SmtpMailer()

    def remind(self, to):
        self.mailer.send(to, "your cart is waiting")
        return "ok"
```

Second, the injected design. The classes name what they need in two small abstractions and receive it as constructor parameters. One function, `build`, is the only place that knows which real classes to use. It is often called the composition root, the one spot where the program is assembled.

```python
# file: c23_s5_di.py
import c23_s5_world as w


class Mailer:                         # the abstraction
    def send(self, to, text):
        raise NotImplementedError


class Payments:                       # the abstraction
    def charge(self, amount):
        raise NotImplementedError


class Checkout:
    def __init__(self, pay, mailer):
        self.pay = pay
        self.mailer = mailer

    def place(self, to, amount):
        self.pay.charge(amount)
        self.mailer.send(to, f"paid {amount}")
        return "ok"


class Refunds:
    def __init__(self, mailer):
        self.mailer = mailer

    def refund(self, to, amount):
        self.mailer.send(to, f"refunded {amount}")
        return "ok"


class Reminders:
    def __init__(self, mailer):
        self.mailer = mailer

    def remind(self, to):
        self.mailer.send(to, "your cart is waiting")
        return "ok"


def build():                          # the one place that knows
    mailer = w.SmtpMailer()
    return {"checkout": Checkout(w.AcmePay(), mailer),
            "refunds": Refunds(mailer),
            "reminders": Reminders(mailer)}
```

```text
 hard-wired                      injected
 Checkout ---> SmtpMailer        Checkout --> Mailer (abstract)
 Refunds  ---> SmtpMailer        Refunds  --> Mailer
 Reminders --> SmtpMailer        Reminders -> Mailer
                                       ^
                                 build() hands in
                                 SmtpMailer or a fake
```

### 5.4 Experiment: a hundred tests

We run 100 test orders three ways: with the hard-wired code, with the hard-wired code and `unittest.mock` patching, and with injected fakes. The fakes record what they were given, and the injected test checks it.

```python
# file: c23_s5_tests.py
from unittest import mock
import c23_s5_world as w
import c23_s5_hard as hard
import c23_s5_di as di


class FakeMailer(di.Mailer):
    def __init__(self):
        self.sent = []

    def send(self, to, text):
        self.sent.append((to, text))


class FakePay(di.Payments):
    def __init__(self):
        self.charged = []

    def charge(self, amount):
        self.charged.append(amount)


def report(label):
    print(f"{label:<28}real charges {w.WORLD['charges']:>3}, "
          f"real emails {len(w.WORLD['emails']):>3}")
    w.reset()


for i in range(100):                  # 100 tests, hard-wired
    hard.Checkout().place(f"u{i}", 10)
report("hard-wired, no patching")

with mock.patch.object(w, "SmtpMailer", FakeMailer), \
        mock.patch.object(w, "AcmePay", FakePay):
    for i in range(100):
        hard.Checkout().place(f"u{i}", 10)
report("hard-wired, with patching")

for i in range(100):                  # 100 tests, injected
    pay, mail = FakePay(), FakeMailer()
    di.Checkout(pay, mail).place(f"u{i}", 10)
    assert pay.charged == [10]
    assert mail.sent == [(f"u{i}", "paid 10")]
report("injected fakes")
```

```text
hard-wired, no patching     real charges 100, real emails 100
hard-wired, with patching   real charges   0, real emails   0
injected fakes              real charges   0, real emails   0
```

The first line is the headache: 100 real charges and 100 real emails. The second shows that patching works in Python, so the hard-wired design is testable. The price is that the test is tied to the names used inside the constructor, and the patched version has no easy way to look at what the fakes were handed. The third line gets the same safety by passing the fakes in, and it can assert on exactly what was sent.

### 5.5 Experiment: change the mail vendor

Now the change that arrives later: send mail through `ApiMailer` instead of `SmtpMailer`. We make the one-line replacement in each design and count the definitions whose code changed, then run the changed program to confirm it uses the new vendor.

```python
# file: c23_s5_swap.py
import ast
import c23_s5_world as w

OLD, NEW = "w.SmtpMailer()", "w.ApiMailer()"


def defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


for name in ("c23_s5_hard", "c23_s5_di"):
    before = open(f"{name}.py").read()
    after = before.replace(OLD, NEW)
    b, a = defs(before), defs(after)
    hit = [n for n in b if b[n] != a[n]]
    print(f"{name}: {len(hit)} definitions edited: "
          f"{', '.join(hit)}")
    # does the swapped program really use the new vendor?
    w.reset()
    space = {}
    exec(after, space)
    if name == "c23_s5_hard":
        space["Checkout"]().place("a", 5)
        space["Refunds"]().refund("a", 5)
        space["Reminders"]().remind("a")
    else:
        s = space["build"]()
        s["checkout"].place("a", 5)
        s["refunds"].refund("a", 5)
        s["reminders"].remind("a")
    print("   vendors used:",
          sorted({v for v, _ in w.WORLD["emails"]}))
```

```text
c23_s5_hard: 3 definitions edited: Checkout, Refunds, Reminders
   vendors used: ['api']
c23_s5_di: 1 definitions edited: build
   vendors used: ['api']
```

The hard-wired design edited three classes and the injected one edited one function. This is the same containment as in the earlier sections, now across the boundary between policy and detail. The saving grows with the number of classes that send mail, and with only one such class the two designs would cost the same.

### 5.6 Experiment: a container, and what inversion of control means

Wiring by hand gets tedious with fifty classes, so tools called containers do it from a table. Fowler's article is about containers of this kind. Ours is a toy of about 20 lines: it looks at each constructor's parameter names and supplies whatever is registered under that name.

```python
# file: c23_s5_container.py
import inspect
import c23_s5_world as w
import c23_s5_di as di


class Container:
    """Builds a class by giving each constructor parameter the
    thing registered under that parameter's name."""

    def __init__(self):
        self.makers, self.cache = {}, {}

    def register(self, name, factory):
        self.makers[name] = factory

    def get(self, name):
        if name not in self.cache:
            self.cache[name] = self.makers[name]()
        return self.cache[name]

    def make(self, cls):
        params = inspect.signature(cls.__init__).parameters
        return cls(**{p: self.get(p) for p in params
                      if p != "self"})


def wire(mailer_class):
    c = Container()
    c.register("pay", w.AcmePay)
    c.register("mailer", mailer_class)       # the one line
    return c


for mailer in (w.SmtpMailer, w.ApiMailer):
    w.reset()
    c = wire(mailer)
    c.make(di.Checkout).place("a", 5)
    c.make(di.Refunds).refund("a", 5)
    c.make(di.Reminders).remind("a")
    vendors = sorted({v for v, _ in w.WORLD["emails"]})
    print(mailer.__name__, "->", vendors)
```

```text
SmtpMailer -> ['smtp']
ApiMailer -> ['api']
```

The vendor swap is now one registration line, and nothing in `Checkout`, `Refunds` or `Reminders` mentions a vendor. Control has been inverted in the plainest sense: the classes no longer decide who their helpers are.

A second, separate sense of the word is the one about frameworks. A short trace shows the difference. In the library style your own loop calls the code you want. In the framework style you register a handler and the framework's loop calls it.

```python
# file: c23_s5_ioc.py
trace = []


def library_style(orders, checkout):
    for o in orders:                  # YOUR loop calls
        trace.append(f"your code calls place({o})")
        checkout.place(o, 10)


class Framework:
    def __init__(self):
        self.handlers = []

    def on_order(self, handler):      # you only register
        self.handlers.append(handler)

    def run(self, orders):
        for o in orders:              # THE FRAMEWORK's loop
            for h in self.handlers:
                trace.append(f"framework calls handler({o})")
                h(o)


class Spy:
    def place(self, to, amount):
        pass


library_style(["a", "b"], Spy())
fw = Framework()
fw.on_order(lambda o: None)
fw.run(["a", "b"])
print("\n".join(trace))
```

```text
your code calls place(a)
your code calls place(b)
framework calls handler(a)
framework calls handler(b)
```

### 5.7 Experiment: ask for it, or be given it

Fowler compares injection with a different way of finding helpers, the **service locator**, a global table that a class asks for things when it needs them. He puts the difference this way: "The key difference is that with a Service Locator every user of a service has a dependency to the locator." With a locator the class asks explicitly, while with injection "there is no explicit request."

There is a second difference you can see by running it. Suppose someone forgets to register the mailer. With a locator the class only discovers that when it asks, in the middle of an order, after it has already charged the card. With injection the missing piece is a missing constructor argument. The scenario below is ours: 100 orders arrive and the mailer was never wired.

```python
# file: c23_s5_locator.py
import c23_s5_world as w
import c23_s5_di as di

LOCATOR = {}                          # a global lookup table


class LocatorCheckout:
    def place(self, to, amount):      # asks for its parts, late
        LOCATOR["pay"].charge(amount)
        LOCATOR["mailer"].send(to, f"paid {amount}")
        return "ok"


def run(label, make_checkout):
    w.reset()
    failed = 0
    try:
        checkout = make_checkout()
    except TypeError as err:
        print(f"{label:<10}refused at startup (TypeError)")
        print(f"{'':<10}{str(err).split(' missing ')[1]}")
        print(f"{'':<10}customers charged: "
              f"{w.WORLD['charges']}")
        return
    for i in range(100):              # 100 incoming orders
        try:
            checkout.place(f"u{i}", 10)
        except KeyError:
            failed += 1
    print(f"{label:<10}orders failed: {failed}, "
          f"customers charged: {w.WORLD['charges']}")


LOCATOR["pay"] = w.AcmePay()      # no "mailer" entry
run("locator", LocatorCheckout)
run("injected", lambda: di.Checkout(w.AcmePay()))  # no mailer
```

```text
locator   orders failed: 100, customers charged: 100
injected  refused at startup (TypeError)
          1 required positional argument: 'mailer'
          customers charged: 0
```

The locator design charged 100 customers and then failed all 100 orders. The injected design refused to start, at a time when nothing had happened to anyone. Neither design is wrong to depend on a mailer. They differ in when the mistake shows up.

### 5.8 A real story: why Fowler's article exists

The article that named dependency injection starts from a practical problem. Its running example is a `MovieLister` class that needs a `MovieFinder`, and the first finder reads movies from a colon-delimited file called `movies1.txt`. That ties the lister to one storage format. Fowler's way out is to let an outside assembler pick the finder, and the article goes on to compare containers and locators. The page does not include the "Hollywood principle" phrase, and we do not attribute it to him. It also gives no numbers, and every figure in this section is from our own runs.

### 5.9 What it costs

The injected design has two more classes, one more function and a rule to remember: no class creates its own collaborators. A reader following an order has to jump from `Checkout` to `build` to find out which mailer runs. A container makes that jump longer, and when wiring goes wrong inside one the error can be far from the line that caused it. The injected design also does nothing for a class with a single dependency that never changes. It is overhead with no payoff.

### 5.10 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A class talks to the outside world (network, disk, clock) | Constructor injection | Tests can hand in a fake |
| Many classes share one vendor | One composition root | A vendor swap becomes one edit |
| Fifty classes to wire | A container, with a short registry | Hand wiring is tedious and error-prone |
| A pure calculation with no outside effects | Nothing, just call it | There is nothing to swap |
| A dependency needed only sometimes | Setter injection or a factory function passed in | Not every collaborator is needed at birth |

### 5.11 Common misconceptions

**"Dependency injection needs a framework."** Our `build` function is dependency injection with no framework. The container only automates the same wiring.

**"DIP and DI are the same thing."** DIP says which direction the dependencies should point, and DI is a way of handing things in. A class can take a concrete `SmtpMailer` as a constructor argument and still be tied to one vendor.

**"Patching means the design is fine."** The hard-wired tests passed with patching, and the cost showed up one change later, in the three edited classes.

**"A service locator is injection under another name."** It was the design that charged 100 cards before it failed.

### 5.12 What we traded away

We gave up the simplicity of a class that builds what it needs, and took on abstractions, constructor parameters and one assembly point. In return, a hundred test orders touched nothing real (0 charges and 0 emails, against 100 and 100), a vendor swap touched one definition and not three, and a missing wire stopped the program at startup before it charged anyone. What we cannot say is how much the added indirection slows down a new reader, and our toy has only three classes.

*A design where each piece is replaceable still has to say which things to keep and which to merge, and the next section takes up the three short rules that argue about that: don't repeat yourself, keep it simple, and you aren't going to need it.*

## 6. DRY, KISS and YAGNI: Principles That Pull Against Each Other

### 6.1 The headache

A code review has three comments on the same forty lines. The first reviewer says the two formatting functions look alike and should be merged: don't repeat yourself. The second says merging them would need three flags to cover the differences, and the simpler code is two plain functions: keep it simple. The third says the author has also added a plug-in system for output formats nobody has requested, and should delete it: you aren't going to need it.

All three reviewers are quoting a respected rule, and the first two ask for opposite things. The author, who has read the same books, cannot tell who is right. This section is about telling, and the short answer is that the rules are not in conflict when you ask what each one is really about. Each is a claim about a different cost.

### 6.2 Building the vocabulary

**DRY**, short for "don't repeat yourself", is the principle the authors of *The Pragmatic Programmer* gave this name. In a 2003 interview on Artima, Dave Thomas states it as "every piece of system knowledge should have one authoritative, unambiguous representation." The word that matters is knowledge. Thomas says "a system's knowledge is far broader than just its code," and that the idea reaches "database schemas, test plans, the build system, even documentation." Andy Hunt puts the payoff in one sentence: "One piece of knowledge in the domain changes, one piece of the system changes." DRY is therefore not a rule against similar-looking lines. It is a rule against holding one fact in two places that can then disagree.

**KISS** stands for "keep it simple" and asks you to choose the design with fewer moving parts that still does the job. We have not traced its origin and make no claim about who first said it. In this section we give it a measurable meaning: simple means fewer branches and fewer states a reader has to hold in their head.

**YAGNI**, "you aren't gonna need it", is defined on Martin Fowler's site, in a post dated 26 May 2015, as "the principle that we should not build presumptive features." A **presumptive feature** is capability added now to support a feature that is not yet needed. Fowler lists four costs of building one early. The cost of build is the work spent on something that may be useless. The cost of delay is the value lost because that effort did not go to something real. The cost of carry is the extra complexity that makes other work harder, and the cost of repair is fixing a feature built the wrong way. He also limits the principle: "Yagni only applies to capabilities built into the software to support a presumptive feature," and not to effort that makes software easier to change, and refactoring is not a violation.

A fourth idea appears when DRY goes wrong. A **wrong abstraction** is a shared piece of code that fits its callers less and less well, so that it keeps growing parameters to cover their differences. Sandi Metz put it in a sentence in 2016: "duplication is far cheaper than the wrong abstraction."

Think of the three rules as answers to three different questions. DRY asks whether two pieces of code hold the same fact. KISS asks how much a reader must understand. YAGNI asks whether the thing has been asked for yet. A principle that sounds like "do less" can still cost you if it answers the wrong question.

### 6.3 What must it do?

Fix three small jobs, each tied to one of the rules. The first is a shipping rule that the cart page, the checkout and the receipt email all apply: orders at or above a limit ship free. The second is a function that formats money for four callers: the web page, the invoice, a CSV export and an email. The third is an export of orders to CSV. For each job we compare two designs and count, and where the count needs a story we tell it.

### 6.4 Experiment: one fact in three places

The free-shipping limit is 50, and the page text, the fee calculation and the email wording each carry their own copy. Product decides to move it to 75. A "cart is consistent" when all three places agree on whether it ships free. We try every combination of which copies get updated, over carts with subtotals from 0 to 150.

```python
# file: c23_s6_threshold.py
from itertools import product


def ui_says_free(subtotal, limit):
    return subtotal >= limit          # "you get free shipping"


def checkout_fee(subtotal, limit):
    return 0 if subtotal >= limit else 5


def email_says_free(subtotal, limit):
    return subtotal >= limit          # receipt wording


def disagreements(limits):
    """Carts (subtotal 0..150) where the places differ."""
    ui_l, chk_l, mail_l = limits
    bad = 0
    for cart in range(151):
        said = {ui_says_free(cart, ui_l),
                checkout_fee(cart, chk_l) == 0,
                email_says_free(cart, mail_l)}
        bad += len(said) > 1
    return bad


OLD, NEW = 50, 75
print("The free-shipping limit moves from 50 to 75.")
print("Copies updated -> carts where the places disagree")
for flags in product((True, False), repeat=3):
    limits = tuple(NEW if f else OLD for f in flags)
    names = ", ".join(n for n, f in zip(("UI", "checkout",
                      "email"), flags) if f) or "none"
    print(f"  {names:<22}{disagreements(limits):>4} of 151")
print(f"  {'one shared constant':<22}"
      f"{disagreements((NEW, NEW, NEW)):>4} of 151")
```

```text
The free-shipping limit moves from 50 to 75.
Copies updated -> carts where the places disagree
  UI, checkout, email      0 of 151
  UI, checkout            25 of 151
  UI, email               25 of 151
  UI                      25 of 151
  checkout, email         25 of 151
  checkout                25 of 151
  email                   25 of 151
  none                     0 of 151
  one shared constant      0 of 151
```

Update any one or two of the three and 25 of the 151 carts, the ones between 50 and 74, get contradictory treatment: the page says free, the checkout charges. The only combinations with no contradictions are all three updated and none updated, and the second is a change that never happened. With a single shared constant there is one thing to update. This is exactly the case Hunt describes, and it is what DRY protects.

That experiment uses our own assumptions: carts are spread evenly and every copy is either updated or not. It does not say how likely a missed copy is in your team, only what each miss costs.

### 6.5 Experiment: the shared helper that grew flags

Here is the opposite case. Four callers format money, and at the start two of them format it identically, so a developer writes one shared `fmt` function. Then each new request is met by adding a parameter. The module below holds the shared helper as it stood after each of four requests, and measures it by counting its parameters and branches. A branch is an `if` or an inline `if`-`else`.

```python
# file: c23_s6_fmt.py
import ast

# The shared helper after each new request (stage 1 to 4).
STAGES = [
'''def fmt(x):
    return f"${x:,.2f}"
''',
'''def fmt(x, symbol=True):
    body = f"{abs(x):,.2f}"
    if symbol:
        body = "$" + body
    return ("-" if x < 0 else "") + body
''',
'''def fmt(x, symbol=True, parens=False):
    body = f"{abs(x):,.2f}"
    if symbol:
        body = "$" + body
    if x < 0:
        return f"({body})" if parens else "-" + body
    return body
''',
'''def fmt(x, symbol=True, parens=False, sep=True, whole=False):
    digits = 0 if whole else 2
    body = f"{abs(x):{',' if sep else ''}.{digits}f}"
    if symbol:
        body = "$" + body
    if x < 0:
        return f"({body})" if parens else "-" + body
    return body
''']

REQUESTS = ["invoice and web page share one formatter",
            "CSV export wants no $ sign",
            "invoice wants negatives in (parentheses)",
            "CSV wants no commas; email wants whole dollars"]


def measure(src):
    tree = ast.parse(src)
    fn = tree.body[0]
    params = len(fn.args.args) - 1          # not counting x
    ifs = sum(isinstance(n, (ast.If, ast.IfExp))
              for n in ast.walk(fn))
    return params, ifs


if __name__ == "__main__":
    print(f"{'stage':<7}{'flags':>6}{'branches':>9}"
          f"{'flag combos':>13}")
    for i, src in enumerate(STAGES, 1):
        flags, ifs = measure(src)
        print(f"{i:<7}{flags:>6}{ifs:>9}{2 ** flags:>13}")
    print()
    for i, text in enumerate(REQUESTS, 1):
        print(f"stage {i}: {text}")
```

```text
stage   flags branches  flag combos
1           0        0            1
2           1        2            2
3           2        3            4
4           4        5           16

stage 1: invoice and web page share one formatter
stage 2: CSV export wants no $ sign
stage 3: invoice wants negatives in (parentheses)
stage 4: CSV wants no commas; email wants whole dollars
```

By stage 4 the helper has four flags, five branches and sixteen possible flag combinations, of which exactly four are used. Each flag was a reasonable response to a real request, which is how Metz describes the path in her article: one programmer extracts the shared code, a requirement arrives that almost fits, the next programmer adds a parameter and a condition, and each further request adds another, until the code is hard to understand. The article's advice is to inline the abstraction back into every caller, keep only what each one needs, and delete the rest: "the fastest way forward is back."

Here is the alternative, a separate small function per caller.

```python
# file: c23_s6_fmt_dup.py
def money_web(x):
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.2f}"


def money_invoice(x):
    body = f"${abs(x):,.2f}"
    return f"({body})" if x < 0 else body


def money_csv(x):
    return f"{x:.2f}"


def money_email(x):
    sign = "-" if x < 0 else ""
    return f"{sign}${abs(x):,.0f}"
```

The check below confirms the two designs agree on seven test values for all four callers, and then counts the size and branches of the copies.

```python
# file: c23_s6_fmt_check.py
import ast
import c23_s6_fmt as shared_stages
import c23_s6_fmt_dup as dup

space = {}
exec(shared_stages.STAGES[3], space)
fmt = space["fmt"]

callers = {                    # (shared call, duplicated copy)
    "web": (lambda x: fmt(x), dup.money_web),
    "invoice": (lambda x: fmt(x, parens=True),
                dup.money_invoice),
    "csv": (lambda x: fmt(x, symbol=False, sep=False),
            dup.money_csv),
    "email": (lambda x: fmt(x, whole=True), dup.money_email),
}
values = [0, 0.4, 7, 1234.5, -1234.5, -0.25, 1234567.891]
same = all(a(v) == b(v) for a, b in callers.values()
           for v in values)
print("shared and copied versions agree on all values:", same)

src = open("c23_s6_fmt_dup.py").read()
tree = ast.parse(src)
lines = [ln for ln in src.split("\n")
         if ln.strip() and not ln.startswith("#")]
shared_lines = [ln for ln in shared_stages.STAGES[3].split("\n")
                if ln.strip()]
print(f"shared: 1 function, {len(shared_lines)} lines")
print(f"copies: {len(tree.body)} functions, {len(lines)} lines")
for fn in tree.body:
    n = sum(isinstance(x, (ast.If, ast.IfExp))
            for x in ast.walk(fn))
    print(f"   {fn.name:<16}branches: {n}")
```

```text
shared and copied versions agree on all values: True
shared: 1 function, 8 lines
copies: 4 functions, 11 lines
   money_web       branches: 1
   money_invoice   branches: 1
   money_csv       branches: 0
   money_email     branches: 1
```

The four copies total 11 lines against the shared helper's 8, and no copy has more than one branch. The copies are longer in total and shorter to read, because each one can be understood alone. They also repeat the idea of a sign and a currency symbol, which is why this trade is a judgment and not a rule. The difference from section 6.4 is the question from 6.2: the free-shipping limit is one fact that must change in all places together, and the number formats are four decisions that change separately.

This is the same test that settled the two caps in section 2. A shared constant is right when a change to one place must always become a change to the other. When two teams will change them independently, the copies are two facts that happen to be equal today.

### 6.6 Experiment: a framework nobody asked for

The third job is to export orders to CSV. The plain version is one function. The speculative version anticipates future needs: an exporter base class, a registry of formats, an options object, and JSON and XML exporters in case someone wants them.

```python
# file: c23_s6_plain.py
def export_csv(rows):
    lines = ["id,total"]
    for r in rows:
        lines.append(f"{r['id']},{r['total']}")
    return "\n".join(lines)
```

```python
# file: c23_s6_framework.py
REGISTRY = {}


def register(name):
    def add(cls):
        REGISTRY[name] = cls
        return cls
    return add


class Options:
    def __init__(self, delimiter=",", quote=False,
                 encoding="utf-8", pretty=False):
        self.delimiter = delimiter
        self.quote = quote
        self.encoding = encoding
        self.pretty = pretty


class Exporter:
    def render(self, rows, opts):
        raise NotImplementedError


@register("csv")
class CsvExporter(Exporter):
    def render(self, rows, opts):
        d = opts.delimiter
        lines = [f"id{d}total"]
        for r in rows:
            cells = [str(r["id"]), str(r["total"])]
            if opts.quote:
                cells = [f'"{c}"' for c in cells]
            lines.append(d.join(cells))
        return "\n".join(lines)


@register("json")
class JsonExporter(Exporter):
    def render(self, rows, opts):
        sep = "\n" if opts.pretty else ""
        items = [f'{{"id": {r["id"]}, "total": {r["total"]}}}'
                 for r in rows]
        return "[" + sep + ("," + sep).join(items) + sep + "]"


@register("xml")
class XmlExporter(Exporter):
    def render(self, rows, opts):
        items = [f'<row id="{r["id"]}" total="{r["total"]}"/>'
                 for r in rows]
        return "<rows>" + "".join(items) + "</rows>"


def export(rows, fmt="csv", opts=None):
    if fmt not in REGISTRY:
        raise ValueError(f"unknown format {fmt}")
    return REGISTRY[fmt]().render(rows, opts or Options())
```

The first measurement runs the real job, a CSV export, and records which statements of each file execute, counting the import itself so that decorators and class definitions are included.

```python
# file: c23_s6_export.py
import ast
import importlib
import sys

ROWS = [{"id": i, "total": i * 10} for i in range(1, 4)]


def statements(path):
    tree = ast.parse(open(path).read())
    return {n.lineno for n in ast.walk(tree)
            if isinstance(n, ast.stmt)}


def run_traced(module, call):
    """Import the module and do the real job, noting every
    line that executes in that file."""
    path = module + ".py"
    seen = set()

    def tracer(frame, event, arg):
        if frame.f_code.co_filename.endswith(path):
            if event == "line":
                seen.add(frame.f_lineno)
            return tracer

    sys.modules.pop(module, None)
    sys.settrace(tracer)
    try:
        out = call(importlib.import_module(module))
    finally:
        sys.settrace(None)
    every = statements(path)
    return out, len(every), len(seen & every)


def show(name, module, call):
    out, total, ran = run_traced(module, call)
    print(f"{name:<10}statements {total:>3}   "
          f"run {ran:>3}   never run {total - ran:>3}")
    return out


a = show("plain", "c23_s6_plain",
         lambda m: m.export_csv(ROWS))
b = show("framework", "c23_s6_framework",
         lambda m: m.export(ROWS, "csv"))
print("same output:", a == b)
```

```text
plain     statements   5   run   5   never run   0
framework statements  38   run  30   never run   8
same output: True
```

The plain version has 5 statements, and the framework 38. For the one real job, 8 of the 38 never run. The unused parts are the other two exporters and the options for pretty-printing and quoting. Those eight statements are the cost of carry Fowler describes: they still have to be read, tested and kept in step with changes.

The second measurement uses what often happens next. The real new requirement was not a new format. It was streaming, so that ten million orders are written one row at a time and never held as one string.

```python
# file: c23_s6_stream.py
import ast

# New requirement: stream rows one at a time, so 10 million
# orders never sit in memory as one string.
PLAIN = [('    return "\\n".join(lines)',
          "    yield from lines")]
FRAME = [
    ('        return "\\n".join(lines)',
     "        yield from lines"),
    ('        return "[" + sep + ("," + sep).join(items)'
     ' + sep + "]"',
     "        yield from items"),
    ('        return "<rows>" + "".join(items) + "</rows>"',
     "        yield from items"),
]
ROWS = [{"id": i, "total": i * 10} for i in range(1, 4)]


def defs(src):
    out = {}
    for n in ast.parse(src).body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out[n.name] = ast.dump(n)
    return out


def apply(path, edits):
    before = open(path).read()
    after = before
    for old, new in edits:
        assert after.count(old) == 1, old
        after = after.replace(old, new)
    b, a = defs(before), defs(after)
    return after, [n for n in b if b[n] != a[n]]


src, hit = apply("c23_s6_plain.py", PLAIN)
space = {}
exec(src, space)
ok1 = "\n".join(space["export_csv"](ROWS)) == (
    "id,total\n1,10\n2,20\n3,30")
print(f"plain:     {len(hit)} edited ({', '.join(hit)}); "
      f"streams correctly: {ok1}")

src, hit = apply("c23_s6_framework.py", FRAME)
space = {}
exec(src, space)
rows = list(space["export"](ROWS, "csv"))
ok2 = "\n".join(rows) == "id,total\n1,10\n2,20\n3,30"
print(f"framework: {len(hit)} edited ({', '.join(hit)});")
print(f"           streams correctly: {ok2}")
```

```text
plain:     1 edited (export_csv); streams correctly: True
framework: 3 edited (CsvExporter, JsonExporter, XmlExporter);
           streams correctly: True
```

The plain function needed one edit. The framework needed three, one per exporter, and the base class's promise that `render` returns a string was quietly changed along the way. The extra machinery was built around a guess about formats, and the real change came from a different direction. That is Fowler's cost of repair in a small case. We cannot say how often a guess is wrong in your product. The experiment only shows what it costs when it is.

### 6.7 KISS, measured

The sections above gave KISS its measure. The shared formatter at stage 4 had 5 branches in one function, and no copy had more than 1. The framework had 38 statements where the plain function had 5. When a design is simpler in this sense, a reader can answer "what does this do" by reading less. KISS does not say to write less code, since 6.5's copies were longer, and it does not say to avoid abstraction, since 6.4's shared constant is one. It says to count what a reader must hold in mind.

### 6.8 A real story: three short articles, three limits

The three sources are short on purpose, and each one is careful about its own edges. The Artima interview, dated 10 March 2003, is Part II of a ten-part series by Bill Venners with Andy Hunt and Dave Thomas. It says DRY concerns knowledge and warns of "more than one way to express the same thing" because the copies can drift apart, and it does not give a method for deciding how much to abstract. Fowler's post separates features from quality: Yagni does not license skipping design care. Metz's article, posted 20 January 2016 and first written for a newsletter, does not include data showing that duplication costs less, and says nothing on how to judge an abstraction wrong beyond the symptoms of parameters and conditionals. Everything numeric in this section is from our runs, not from those sources.

### 6.9 What it costs

DRY costs coupling. Every place that shares a fact or a function now depends on it, so a change made for one caller reaches all of them, which is how stage 4 of the formatter got its flags. YAGNI costs the occasional rework when the feature does arrive, and the rework is real. KISS costs nothing by itself but invites the argument about what counts as simple. And the advice "prefer duplication" has its own cost: the 25 contradictory carts in 6.4 are what duplication of a fact looks like.

### 6.10 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| One fact appears in several places and must change together | One definition (DRY) | A missed copy contradicts the others |
| Similar code whose callers will change independently | Separate small copies | A shared helper grows flags |
| A feature nobody has asked for | Leave it out (YAGNI) | It costs to build, carry and repair |
| A cleanup that makes the next change easier | Do it now | Yagni does not cover making code easier to change |
| A shared helper with many flags | Inline it into callers, then re-extract | The wrong abstraction is costlier than copies |

### 6.11 Common misconceptions

**"DRY means no two lines may look alike."** The formatters repeated the idea of a sign, and the copies were the better design. The rule is about one fact in two places.

**"YAGNI means never plan ahead."** The post excludes work that makes software easier to change, and refactoring is not a violation.

**"Simple means short."** The copies were 11 lines against 8, and easier to read.

**"A shared function is always safer than a copy."** The shared function in 6.5 had sixteen ways to be called and four were ever used.

### 6.12 What we traded away

We chose to ask what each rule protects, and gave up the idea that any of them can be applied by looking at the code alone. In return the three reviewers in 6.1 can all be answered: merge the free-shipping constant, which was one fact; leave the formatters apart, which were four decisions; and delete the framework, whose 8 unused statements and 3-edit streaming change the experiment counted. We cannot supply the judgment about what your team will change next, and that guess decides which rule applies.

*Whether to merge or split is a question about who ought to own a piece of work, and the next section turns to the family of rules that answer exactly that, GRASP, which gives names to the questions we have been asking all along.*

## 7. GRASP: Deciding Who Does the Work

### 7.1 The headache

A new feature arrives: when a customer buys ten or more of something, that line gets ten percent off. The developer opens the code and asks a question the design never answered: where does this go? There are four candidates. The register screen that takes the order, a pricing helper in a utilities file, the sale itself, and the line item. Each could be made to work. Three of them lead somewhere unpleasant a few months later, and nothing in the code says which three.

The earlier sections of this chapter gave rules about shape: one reason to change, new kinds without edits, substitutable subtypes. None of them says, for a given piece of work, which class should do it. This section is about that, and the answer comes in the form of a short list of questions to ask.

### 7.2 Building the vocabulary

A **responsibility** is something a class knows or does, such as knowing a line's subtotal or creating a line item. **GRASP** stands for General Responsibility Assignment Software Patterns. It is a set of nine named principles for deciding which class gets which responsibility, attributed to Craig Larman and his book *Applying UML and Patterns*. The Wikipedia page we read gives the first publication as 1997 but marks that date as needing a citation, and it cites editions from 2001 and 2004, so we say only that the book is where the list comes from. The nine are Controller, Creator, Indirection, Information Expert, Low Coupling, High Cohesion, Polymorphism, Protected Variations and Pure Fabrication.

Four of them do most of the work in everyday design, and we test those. A set of university slides on assigning responsibilities, by Christian Kästner and Charlie Garrod for course 15-214 at Carnegie Mellon's School of Computer Science, states each in a question and an answer.

**Information Expert.** The question is "What is a general principle of assigning responsibilities to objects?" and the answer is to assign a responsibility "to the class that has the information necessary to fulfill the responsibility." The class that holds the data should do the work that needs it.

**Creator.** The question is "Who creates an A?" The answer is to give that job to a class B if, among other conditions the slides list, B contains or aggregates A objects or closely uses them. A sale holds line items, so a sale creates them.

**Controller.** The question is "What first object receives and coordinates a system operation (events)?" The answer is an object that represents the overall system or a use case. A **system event** is an action from outside, such as a cashier pressing "add item." The Wikipedia page adds that the controller "should delegate the work" and not do much itself.

**Pure Fabrication.** When no concept from the problem domain can take a responsibility without hurting cohesion or coupling, the slides say to "create a new abstraction," with persistent storage as the example. A **pure fabrication**, in the Wikipedia page's words, is "a class that does not represent a concept in the problem domain."

The other five are old friends under other names. Low Coupling and High Cohesion are the ideas of section 2. Polymorphism, which assigns type-varying behavior to the types themselves "rather than branching on type," is the move from section 3. Protected Variations wraps a point of instability in a stable interface, which is what section 5's injected `Mailer` did. Indirection puts an intermediate object between two things so they are not directly coupled. Read the nine as questions and not as nine more rules. For any piece of work they ask who has the information, who holds the objects, who should stay thin and where an odd job belongs.

### 7.3 What must it do?

The behavior is a point-of-sale program in the same spirit as the slides' example, written by us in Python. A sale has line items, each line item has a product and a quantity, a line's subtotal is price times quantity, and a sale's total is the sum of the subtotals. A receipt prints every line and the total, and a tax report multiplies the total by a rate.

### 7.4 Experiment: who computes the subtotal?

The slides ask who should know a sale's grand total, and answer that `Sale` "is the information expert for this responsibility," getting subtotals from its line items, which get prices from products. Here is that design, with the work done where the information lives.

```python
# file: c23_s7_expert.py
class Product:
    def __init__(self, name, price):
        self.name = name
        self.price = price


class LineItem:
    def __init__(self, product, qty):
        self.product = product
        self.qty = qty

    def subtotal(self):               # it knows qty and product
        return self.product.price * self.qty


class Sale:
    def __init__(self):
        self.items = []

    def add_item(self, product, qty):
        self.items.append(LineItem(product, qty))

    def total(self):                  # it holds the line items
        return sum(i.subtotal() for i in self.items)


def receipt(sale):
    rows = [f"{i.product.name:<8}{i.subtotal():>8.2f}"
            for i in sale.items]
    return rows + [f"{'TOTAL':<8}{sale.total():>8.2f}"]


def tax(sale, rate):
    return sale.total() * rate
```

And here is the version where the objects are only data and each function that needs a number reaches in and computes it.

```python
# file: c23_s7_reach.py
class Product:
    def __init__(self, name, price):
        self.name = name
        self.price = price


class LineItem:                       # only data
    def __init__(self, product, qty):
        self.product = product
        self.qty = qty


class Sale:                           # only data
    def __init__(self):
        self.items = []

    def add_item(self, product, qty):
        self.items.append(LineItem(product, qty))


def total(sale):
    return sum(i.product.price * i.qty for i in sale.items)


def receipt(sale):
    rows = [f"{i.product.name:<8}"
            f"{i.product.price * i.qty:>8.2f}"
            for i in sale.items]
    return rows + [f"{'TOTAL':<8}{total(sale):>8.2f}"]


def tax(sale, rate):
    return sum(i.product.price * i.qty
               for i in sale.items) * rate
```

Now the feature from 7.1: a line of 10 or more units gets 10% off. We make the change in both designs and count the definitions edited. Then we simulate a realistic slip in the second design: the developer fixes the register total and the receipt, and misses the tax report. The sales are 1,000 random ones with one to five lines and quantities from 1 to 15, an assumption of ours.

```python
# file: c23_s7_bulk.py
import ast
import random

# Change: a line of 10 or more units gets 10% off.
EXPERT = [(
    "        return self.product.price * self.qty",
    "        gross = self.product.price * self.qty\n"
    "        return gross * 0.9 if self.qty >= 10 else gross")]

LINE = "i.product.price * i.qty"
REACH = [
    ("sum(i.product.price * i.qty for i in sale.items)\n\n\n"
     "def receipt",
     "sum(bulk(i) for i in sale.items)\n\n\ndef receipt"),
    ("f\"{i.product.price * i.qty:>8.2f}\"",
     "f\"{bulk(i):>8.2f}\""),
    ("    return sum(i.product.price * i.qty\n"
     "               for i in sale.items) * rate",
     "    return sum(bulk(i)\n"
     "               for i in sale.items) * rate"),
]
HELPER = '''

def bulk(i):
    gross = i.product.price * i.qty
    return gross * 0.9 if i.qty >= 10 else gross
'''


def defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def patch(path, edits, extra="", skip=()):
    before = open(path).read()
    after = before
    for k, (old, new) in enumerate(edits):
        if k in skip:
            continue
        assert after.count(old) == 1, old
        after = after.replace(old, new)
    after += extra
    b, a = defs(before), defs(after)
    return after, [n for n in b if b[n] != a[n]]


def load(src):
    space = {}
    exec(src, space)
    return space


def sales(space, n=1000):
    random.seed(3)
    out = []
    for _ in range(n):
        s = space["Sale"]()
        for k in range(random.randint(1, 5)):
            p = space["Product"](f"p{k}", random.randint(1, 9))
            s.add_item(p, random.randint(1, 15))
        out.append(s)
    return out


src, hit = patch("c23_s7_expert.py", EXPERT)
print(f"expert: {len(hit)} edited: {', '.join(hit)}")
sp = load(src)
bad = sum(abs(sp["tax"](s, 0.1) - s.total() * 0.1) > 1e-9
          for s in sales(sp))
print(f"   sales whose tax and total disagree: {bad}")

src, hit = patch("c23_s7_reach.py", REACH, HELPER)
print(f"reach-in: {len(hit)} edited: {', '.join(hit)}")
sp = load(src)
bad = sum(abs(sp["tax"](s, 0.1) - sp["total"](s) * 0.1) > 1e-9
          for s in sales(sp))
print(f"   sales whose tax and total disagree: {bad}")
src2, hit2 = patch("c23_s7_reach.py", REACH, HELPER, skip=(2,))
print(f"reach-in, tax report missed: {len(hit2)} edited")
sp = load(src2)
bad = sum(abs(sp["tax"](s, 0.1) - sp["total"](s) * 0.1) > 1e-9
          for s in sales(sp))
print(f"   sales whose tax and total disagree: {bad} of 1000")
```

```text
expert: 1 edited: LineItem
   sales whose tax and total disagree: 0
reach-in: 3 edited: total, receipt, tax
   sales whose tax and total disagree: 0
reach-in, tax report missed: 2 edited
   sales whose tax and total disagree: 722 of 1000
```

In the expert design the rule lives in one method of `LineItem` and nothing else changes. In the reach-in design the same arithmetic is written three times, and the change touches three functions. Fix all three and everything agrees. Miss one and 722 of 1,000 sales have a tax figure that disagrees with the total. The expert design cannot have that bug, because there is one place the subtotal is computed. This is also the DRY lesson from section 6 seen from the other side: the fact "a line's subtotal" had no owner, so it was copied.

### 7.5 Experiment: who creates a line item?

The Creator question is easier to see with three entry points. A cashier types items at the keyboard, an importer loads an order from a file, and a reorder copies an old sale. Each has to add a line to a sale. In design A the `Sale` creates the line in `add_item`, and all three paths call it. In design B each path builds a `LineItem` and appends it to the sale's list itself. Note that `keyboard_entry` is the thin kind of controller GRASP recommends: it receives the event and delegates.

```python
# file: c23_s7_creator.py
# Two designs for "who creates a line item?" and the three
# places in the program that add one.
BASE_A = '''
class Product:
    def __init__(self, name):
        self.name = name


class LineItem:
    def __init__(self, product, qty):
        self.product, self.qty = product, qty


class Sale:
    def __init__(self):
        self.items = []

    def add_item(self, product, qty):
        self.items.append(LineItem(product, qty))


def keyboard_entry(sale, product, qty):
    sale.add_item(product, qty)


def import_order(sale, rows):
    for product, qty in rows:
        sale.add_item(product, qty)


def reorder(old, new):
    for i in old.items:
        new.add_item(i.product, i.qty)
'''
BASE_B = '''
class Product:
    def __init__(self, name):
        self.name = name


class LineItem:
    def __init__(self, product, qty):
        self.product, self.qty = product, qty


class Sale:
    def __init__(self):
        self.items = []


def keyboard_entry(sale, product, qty):
    sale.items.append(LineItem(product, qty))


def import_order(sale, rows):
    for product, qty in rows:
        sale.items.append(LineItem(product, qty))


def reorder(old, new):
    for i in old.items:
        new.items.append(LineItem(i.product, i.qty))
'''
```

The change is a new rule: adding a product that is already on the sale raises the existing line's quantity and does not add a second line. A bug report names the keyboard path, so a developer fixes the place the bug report names, with one edit, in each design.

```python
# file: c23_s7_creator_run.py
import ast
from c23_s7_creator import BASE_A, BASE_B

# Change: adding a product that is already on the sale must
# raise that line's quantity, not add a second line.
MERGE_A = (
    "        self.items.append(LineItem(product, qty))",
    "        for i in self.items:\n"
    "            if i.product is product:\n"
    "                i.qty += qty\n"
    "                return\n"
    "        self.items.append(LineItem(product, qty))")
MERGE_B_KEYBOARD = (
    "    sale.items.append(LineItem(product, qty))\n\n\n"
    "def import_order",
    "    for i in sale.items:\n"
    "        if i.product is product:\n"
    "            i.qty += qty\n"
    "            return\n"
    "    sale.items.append(LineItem(product, qty))\n\n\n"
    "def import_order")


def creators(src):
    n = 0
    for node in ast.walk(ast.parse(src)):
        if (isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "LineItem"):
            n += 1
    return n


def lines_after_all_paths(src):
    space = {}
    exec(src, space)
    p = space["Product"]("pen")
    out = {}
    s = space["Sale"]()
    space["keyboard_entry"](s, p, 1)
    space["keyboard_entry"](s, p, 1)
    out["keyboard"] = len(s.items)
    s = space["Sale"]()
    space["import_order"](s, [(p, 1), (p, 1)])
    out["import"] = len(s.items)
    old, new = space["Sale"](), space["Sale"]()
    line = space["LineItem"]
    old.items = [line(p, 1), line(p, 1)]
    space["reorder"](old, new)
    out["reorder"] = len(new.items)
    return out


print(f"places that create a LineItem: A {creators(BASE_A)},"
      f" B {creators(BASE_B)}")
a = BASE_A.replace(*MERGE_A)
b = BASE_B.replace(*MERGE_B_KEYBOARD)
print("lines on a sale after adding the same pen twice,")
print("with one edit, made where the bug report named it:")
for label, src in (("A (Sale.add_item)", a),
                   ("B (keyboard_entry)", b)):
    got = lines_after_all_paths(src)
    print(f"  {label:<20}" + ", ".join(
        f"{k} {v}" for k, v in got.items()))
```

```text
places that create a LineItem: A 1, B 3
lines on a sale after adding the same pen twice,
with one edit, made where the bug report named it:
  A (Sale.add_item)   keyboard 1, import 1, reorder 1
  B (keyboard_entry)  keyboard 1, import 2, reorder 2
```

Design A has one place that creates lines, and design B has three. After one edit, A is right on every path. B is right at the keyboard and wrong for the importer and the reorder, which still produce two lines for the same pen. The rule is about line items, and in B the sale did not guard its own contents, so every path was a place to forget it.

### 7.6 Experiment: when the expert gets too much to do

Information Expert has a failure mode, and it shows up when the rule is followed too literally. The sale holds the items, so it could also save itself to a database. In the first design below, `Sale` does exactly that.

```python
# file: c23_s7_active.py
import sqlite3


# "It knows its own items, so it should save them too."
class Sale:
    def __init__(self):
        self.items = []               # (price, qty) pairs
        self.db = sqlite3.connect(":memory:")
        self.db.execute("create table line(price, qty)")

    def add_item(self, price, qty):
        self.items.append((price, qty))

    def total(self):
        return sum(p * q for p, q in self.items)

    def save(self):
        self.db.executemany("insert into line values (?, ?)",
                            self.items)
        self.db.commit()
```

The second design invents a class that no cashier would recognize, a `SaleRepository`, to hold the storage code. That is a pure fabrication.

```python
# file: c23_s7_fabricated.py
import sqlite3


class Sale:                           # domain only
    def __init__(self):
        self.items = []               # (price, qty) pairs

    def add_item(self, price, qty):
        self.items.append((price, qty))

    def total(self):
        return sum(p * q for p, q in self.items)


# Invented: not a business concept, a convenience.
class SaleRepository:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute("create table line(price, qty)")

    def save(self, sale):
        self.db.executemany("insert into line values (?, ?)",
                            sale.items)
        self.db.commit()
```

We run 1,000 tests of the pricing rule in each design and count how many database connections they open, and we scan each file for the classes that mention the database module.

```python
# file: c23_s7_storage.py
import ast
import sqlite3
import importlib
from unittest import mock

real_connect = sqlite3.connect


def classes_touching_sqlite(path):
    tree = ast.parse(open(path).read())
    hits = []
    for cls in (n for n in tree.body
                if isinstance(n, ast.ClassDef)):
        names = {n.id for n in ast.walk(cls)
                 if isinstance(n, ast.Name)}
        if "sqlite3" in names:
            hits.append(cls.name)
    return hits


for module in ("c23_s7_active", "c23_s7_fabricated"):
    m = importlib.import_module(module)
    opened = []

    def counting(*a, **k):
        opened.append(1)
        return real_connect(*a, **k)

    with mock.patch.object(sqlite3, "connect", counting):
        for _ in range(1000):         # 1,000 tests of the rules
            s = m.Sale()
            s.add_item(4, 3)
            assert s.total() == 12
    print(f"{module}:")
    print(f"   database connections for 1,000 rule tests: "
          f"{len(opened)}")
    hits = classes_touching_sqlite(module + ".py")
    print(f"   classes that mention sqlite3: {', '.join(hits)}")
```

```text
c23_s7_active:
   database connections for 1,000 rule tests: 1000
   classes that mention sqlite3: Sale
c23_s7_fabricated:
   database connections for 1,000 rule tests: 0
   classes that mention sqlite3: SaleRepository
```

The first design opened 1,000 database connections to test arithmetic, and the class that holds the business rules also holds the SQL. In the second, the rule tests open none, and the storage code is in one class that exists only to hold it. A change of database now edits `SaleRepository` and never touches the rules. The invented class was the right place for a responsibility that has no home in the domain.

```text
 Who should do it?               Ask
 -----------------------------   -----------------------------
 compute with the data           Who has the information?
 create a thing                  Who holds or uses it?
 receive an outside event        Which object stays thin?
 an odd job with no domain home  Invent a class for it
```

### 7.7 A real story: the sale that totals itself

The point-of-sale example is the one we borrowed from the slides. The slides credit Klaus Ostermann, cite chapters 16, 17 and 22 of the 2004 edition of *Applying UML and Patterns*, and carry a 2012 to 2014 copyright. Their walk-through is: the sale totals itself by calling `getSubtotal` on each line item, which calls `getPrice` on the product description. Our Python names and our numbers are different, and the 722 and 1,000 above are ours and not from the slides.

The text we read has no code and gives its detailed interaction diagrams as images, so we describe only what its prose says. The Wikipedia page, for its part, gives problem and solution pairs and no code, and gives no comparison with SOLID beyond a reference.

### 7.8 What it costs

Giving work to the expert spreads logic across many small objects, and a newcomer has to follow `Sale.total` into `LineItem.subtotal` to see how a price is made. Creator can make the owning class larger and more important, which is the risk we saw in 7.6. A pure fabrication adds a class that has no meaning to the business, so the diagram stops matching how the domain experts talk. A thin controller moves real work out of the place where you would first look for it.

### 7.9 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A calculation needs data held by one object | Information Expert | One owner, one place to change |
| Several places add the same kind of object | Creator, on the holder | The invariant lives in one creator |
| A screen or API receives a system event | A thin Controller that delegates | A second interface reuses the same work |
| Expertise would drag in SQL, files or the network | Pure Fabrication | Keeps the rules testable without it |
| One type needs its own behavior | Polymorphism | Avoids branching on type |

### 7.10 Common misconceptions

**"GRASP is a set of rules."** It is a set of questions, and two of them can give opposite answers: the expert said `Sale` should save itself, and Pure Fabrication said not to.

**"A pure fabrication means bad design."** It means an honest invented class, and it made the tests open 0 connections.

**"Data objects with logic in services is cleaner."** The reach-in design, with data objects and three computing functions, produced 722 mismatched sales when one was missed.

**"The controller is where the logic goes."** The slides' controller receives the event and coordinates, and the Wikipedia page says it should delegate the work.

### 7.11 What we traded away

We gave up a short rule that could be applied mechanically, and took a set of questions with some judgment in them. In return the bulk-discount change was one edit, not three, the same-pen bug could not occur on any entry path, and rule tests ran with no database. We cannot say how well the answers carry over to a codebase where the "obvious" owner is far from where the data is read, and our point of sale is small enough that every owner was easy to see.

*The questions all lean on one more habit: an object should ask its neighbors for what it needs and not reach through them to their neighbors, and the next section takes up that habit, the Law of Demeter, together with composition over inheritance and modularity.*

## 8. Law of Demeter, Composition Over Inheritance and Modularity

### 8.1 The headache

The shop's tax code reads `order.customer.address.country.tax_rate`. It appears in the tax calculation, the shipping label, the invoice, the sales report and the check that decides whether an item can ship. Then the business announces that customers can have several addresses, one for billing and one for shipping, and that tax follows the shipping one.

The developer's search finds five functions with that long chain and edits all five. Two weeks later a sixth one turns up, in a script someone wrote for the finance team, and it is still reading the old field. Each function was doing something sensible. Each also knew that a customer has an address, that an address has a country, and that a country has a tax rate, and knowledge of four layers of structure is brittle when any layer moves.

### 8.2 Building the vocabulary

The **Law of Demeter** is a rule about how much one piece of code should know about the objects around it. The Demeter project's page at Northeastern University gives the motto "Only talk to your immediate friends," and its general form, "Each unit should have only limited knowledge about other units." The same page says the style rule was "discovered at Northeastern University in the fall of 1987 by Ian Holland." For a method `f`, the page lists what `f` may send messages to: methods of its own object, of the objects passed in as arguments, of its immediate parts, and of the objects `f` creates. Anything further away is a stranger. The page's stated motivation is "to control information overload," and it presents the law as a special case of low coupling, the idea from section 2.

The rule is often shortened to "use only one dot," which is a rough guide and not the law. A chain like `order.customer.address.country.tax_rate` is sometimes called a **train wreck**: the caller is coupled to every car in the chain.

**Composition over inheritance** is a guideline about reuse. **Inheritance** means a new class takes on the whole behavior of an existing one and changes parts of it. **Composition** means a class holds another object and uses it by calling its methods, without taking on its internals. A set of NYU class notes (Thomas Wies, Fall 2013) states it as "Guideline: favor composition over class inheritance," with no source cited, and gives the reasons. Inheritance "breaks encapsulation, since it exposes a subclass to implementation details of its superclass", a form of reuse the notes call "white-box" because the superclass's internals are often visible to subclasses. Composition is "black-box" reuse, because "internal details of contained objects are not visible." The same notes name Joshua Bloch's *Effective Java* as their source for the encapsulation point, and say nothing more about where the guideline comes from, so we do not attribute it here.

**Modularity** is the property that pieces of a program can be changed one at a time. The idea comes back to the paper that opened this chapter: a module's **interface** is what other code may know about it, and a narrow interface hides more. All three ideas are about how much of one thing another thing is allowed to see. The Law of Demeter limits how far a caller reaches, composition over inheritance limits how much a subclass inherits of its parent's insides, and modularity limits how much of a module is visible at all.

### 8.3 What must it do?

The first experiment keeps the shop's behavior fixed: tax is the subtotal times the rate of the shipping country, the label shows the customer's name and country, the invoice prints the rate, the report prints the country name, and an order to a country called "Nowhere" cannot ship. The second is a notification sender, and the third is a billing module whose total must come out the same in every caller.

### 8.4 Experiment: how far does the caller reach?

Here is the shop with five functions that reach through the chain.

```python
# file: c23_s8_chain.py
class Country:
    def __init__(self, name, tax_rate):
        self.name = name
        self.tax_rate = tax_rate


class Address:
    def __init__(self, country):
        self.country = country


class Customer:
    def __init__(self, name, address):
        self.name = name
        self.address = address


class Order:
    def __init__(self, customer, subtotal):
        self.customer = customer
        self.subtotal = subtotal


def tax_for(order):
    rate = order.customer.address.country.tax_rate
    return order.subtotal * rate


def ship_label(order):
    c = order.customer
    return f"{c.name}, {c.address.country.name}"


def invoice_line(order):
    rate = order.customer.address.country.tax_rate
    return f"tax at {rate:.0%}"


def report_row(order):
    return order.customer.address.country.name


def can_ship(order):
    return order.customer.address.country.name != "Nowhere"
```

Here is the same shop with each object offering what its neighbors need and no more. An order reports its tax rate by asking its customer, who asks its address, who asks its country, and each step is one dot.

```python
# file: c23_s8_delegate.py
class Country:
    def __init__(self, name, tax_rate):
        self.name = name
        self.tax_rate = tax_rate


class Address:
    def __init__(self, country):
        self.country = country

    def tax_rate(self):
        return self.country.tax_rate

    def country_name(self):
        return self.country.name


class Customer:
    def __init__(self, name, address):
        self.name = name
        self.address = address

    def tax_rate(self):
        return self.address.tax_rate()

    def country_name(self):
        return self.address.country_name()


class Order:
    def __init__(self, customer, subtotal):
        self.customer = customer
        self.subtotal = subtotal

    def tax_rate(self):
        return self.customer.tax_rate()

    def country_name(self):
        return self.customer.country_name()

    def customer_name(self):
        return self.customer.name


def tax_for(order):
    return order.subtotal * order.tax_rate()


def ship_label(order):
    return f"{order.customer_name()}, {order.country_name()}"


def invoice_line(order):
    return f"tax at {order.tax_rate():.0%}"


def report_row(order):
    return order.country_name()


def can_ship(order):
    return order.country_name() != "Nowhere"
```

Now the change: a customer has several addresses and tax follows the shipping one. We apply it to both and count the definitions edited, then run each changed program to confirm it still gives the right answers.

```python
# file: c23_s8_demeter.py
import ast
import textwrap

# Change: a customer has several addresses, and tax and
# shipping use the "shipping" one.


def edits(design):
    if design == "chain":
        return [("self.address = address",
                 "self.addresses = addresses"),
                ("def __init__(self, name, address):",
                 "def __init__(self, name, addresses):"),
                ("order.customer.address.country",
                 'order.customer.addresses["shipping"]'
                 '.country'),
                ("c.address.country",
                 'c.addresses["shipping"].country')]
    return [("self.address = address",
             "self.addresses = addresses"),
            ("def __init__(self, name, address):",
             "def __init__(self, name, addresses):"),
            ("return self.address.tax_rate()",
             'return self.addresses["shipping"].tax_rate()'),
            ("return self.address.country_name()",
             'return self.addresses["shipping"]'
             '.country_name()')]


def defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def chain_hops(src):
    """Most dots in a row in any one expression."""
    best = 0
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Attribute):
            hops, cur = 0, n
            while isinstance(cur, ast.Attribute):
                hops, cur = hops + 1, cur.value
            best = max(best, hops)
    return best


for design in ("chain", "delegate"):
    path = f"c23_s8_{design}.py"
    before = open(path).read()
    after = before
    for old, new in edits(design):
        assert old in after, old
        after = after.replace(old, new)
    b, a = defs(before), defs(after)
    hit = [n for n in b if b[n] != a[n]]
    space = {}
    exec(after, space)
    home = space["Address"](space["Country"]("France", 0.2))
    c = space["Customer"]("Ana", {"shipping": home,
                                   "billing": home})
    o = space["Order"](c, 100)
    out = (space["tax_for"](o), space["ship_label"](o),
           space["report_row"](o), space["can_ship"](o))
    want = (20.0, "Ana, France", "France", True)
    print(f"{design}: {len(hit)} edited")
    print(textwrap.fill(", ".join(hit), 56,
                        initial_indent="   ",
                        subsequent_indent="   "))
    print(f"   longest dotted chain: {chain_hops(before)} hops")
    print(f"   works after the change: {out == want}")
```

```text
chain: 6 edited
   Customer, tax_for, ship_label, invoice_line,
   report_row, can_ship
   longest dotted chain: 4 hops
   works after the change: True
delegate: 1 edited
   Customer
   longest dotted chain: 2 hops
   works after the change: True
```

The chained design edited six definitions, one for the `Customer` and one for each function that reached through it. The delegating design edited one, `Customer`, which is the only class that knows how its addresses are stored. The longest run of dots was 4 in the first design and 2 in the second.

The delegating design paid for this with seven one-line forwarding methods: two on `Address`, two on `Customer` and three on `Order`. That is the standard complaint about the law, and it is fair. Each new fact a caller wants needs a new forwarder at every layer, and `Order` has gained methods that are really about customers and countries.

### 8.5 Experiment: what a subclass inherits that you did not mean it to

A developer wants a dictionary that counts how many times it is written to. The obvious move is a subclass of `dict` that increments a counter in `__setitem__`. We try that, a subclass of the standard library's `UserDict`, and a class that holds a dictionary inside and exposes the few operations it wants.

```python
# file: c23_s8_inherit.py
from collections import UserDict


class CountingDict(dict):             # inheritance
    def __init__(self):
        super().__init__()
        self.writes = 0

    def __setitem__(self, key, value):
        self.writes += 1
        super().__setitem__(key, value)


class CountingUserDict(UserDict):     # inheritance again
    def __init__(self):
        super().__init__()
        self.writes = 0

    def __setitem__(self, key, value):
        self.writes += 1
        super().__setitem__(key, value)


class CountingStore:                  # composition
    def __init__(self):
        self._data = {}
        self.writes = 0

    def __setitem__(self, key, value):
        self.writes += 1
        self._data[key] = value

    def update(self, other):
        for k, v in other.items():    # our own update
            self[k] = v

    def __getitem__(self, key):
        return self._data[key]


for cls in (CountingDict, CountingUserDict, CountingStore):
    d = cls()
    d["a"] = 1                        # one direct write
    d.update({"b": 2, "c": 3})        # two more, by update
    print(f"{cls.__name__:<18}writes counted: {d.writes}"
          f" (3 happened)")
```

```text
CountingDict      writes counted: 1 (3 happened)
CountingUserDict  writes counted: 3 (3 happened)
CountingStore     writes counted: 3 (3 happened)
```

Each class receives one direct write and then an `update` with two entries, three writes in all. The subclass of `dict` counted 1. On this machine, with Python 3.13, `dict.update` writes to the dictionary without calling the subclass's `__setitem__`, so two writes went uncounted. We observed this and did not read the interpreter's source to explain it. The `UserDict` subclass counted all 3, and so did the composed class, whose `update` we wrote ourselves and so know what it does.

This is the fragility the NYU notes name. A subclass is tied to how its parent is built, including which of its methods call which others, and that is not part of any promise the parent made. The composed class pays in a different way: it had to write `update` and `__getitem__` itself and still does not offer `len`, `items` or the rest of a dictionary's interface. It is safer and it is also less complete.

The second problem with inheritance is arithmetic. Suppose notifications can go by email or text message, in plain or HTML style. With inheritance each combination is a class. With composition a sender holds one channel and one style.

```python
# file: c23_s8_tree.py
class Notifier:
    def send(self, who, text):
        raise NotImplementedError


class EmailNotifier(Notifier):
    def deliver(self, who, body):
        return f"email to {who}: {body}"


class SmsNotifier(Notifier):
    def deliver(self, who, body):
        return f"sms to {who}: {body}"


class PlainEmail(EmailNotifier):
    def send(self, who, text):
        return self.deliver(who, text)


class HtmlEmail(EmailNotifier):
    def send(self, who, text):
        return self.deliver(who, f"<p>{text}</p>")


class PlainSms(SmsNotifier):
    def send(self, who, text):
        return self.deliver(who, text)


class HtmlSms(SmsNotifier):
    def send(self, who, text):
        return self.deliver(who, f"<p>{text}</p>")
```

```python
# file: c23_s8_parts.py
class Email:
    def deliver(self, who, body):
        return f"email to {who}: {body}"


class Sms:
    def deliver(self, who, body):
        return f"sms to {who}: {body}"


class Plain:
    def render(self, text):
        return text


class Html:
    def render(self, text):
        return f"<p>{text}</p>"


class Notifier:
    def __init__(self, channel, style):
        self.channel = channel
        self.style = style

    def send(self, who, text):
        body = self.style.render(text)
        return self.channel.deliver(who, body)
```

```python
# file: c23_s8_explode.py
import ast

PUSH_TREE = '''

class PushNotifier(Notifier):
    def deliver(self, who, body):
        return f"push to {who}: {body}"


class PlainPush(PushNotifier):
    def send(self, who, text):
        return self.deliver(who, text)


class HtmlPush(PushNotifier):
    def send(self, who, text):
        return self.deliver(who, f"<p>{text}</p>")
'''
PUSH_PARTS = '''

class Push:
    def deliver(self, who, body):
        return f"push to {who}: {body}"
'''


def count(src):
    return sum(isinstance(n, ast.ClassDef)
               for n in ast.parse(src).body)


tree = open("c23_s8_tree.py").read()
parts = open("c23_s8_parts.py").read()
print(f"{'':<13}{'classes now':>12}{'with push':>11}"
      f"{'added':>7}")
for name, base, extra in (("inheritance", tree, PUSH_TREE),
                          ("composition", parts, PUSH_PARTS)):
    now, after = count(base), count(base + extra)
    print(f"{name:<13}{now:>12}{after:>11}{after - now:>7}")

# does composition give the same answers?
t, p = {}, {}
exec(tree, t)
exec(parts, p)
mine = p["Notifier"](p["Sms"](), p["Html"]())
theirs = t["HtmlSms"]().send("ana", "hi")
same = theirs == mine.send("ana", "hi")
print("same output for html sms:", same)
```

```text
              classes now  with push  added
inheritance             7         10      3
composition             5          6      1
same output for html sms: True
```

Adding a push channel added 3 classes to the inheritance tree, a channel class and its two style variants, and 1 class to the composed design. The composed `Notifier` produces the same text for an HTML text message as the tree's `HtmlSms`. With channels `k` and styles `m`, the tree needs `k × m` leaf classes and the composition needs `k + m` parts. That is arithmetic and not a measurement, and with two channels and two styles the difference is small.

### 8.6 Experiment: how much of a module is visible

Parnas's lesson at the start of the chapter returns here. Billing offers three small functions: apply a discount, compute tax and round to cents. In the first design they are all public, and three other modules, checkout, invoice and the sales report, import all three and assemble a total themselves. In the second, billing offers one function, `price`, and the three helpers are private by the Python convention of a leading underscore, which is a signal to readers and not a lock.

```python
# file: c23_s8_pkg.py
# A tiny "package" of modules, as strings of source code.
CALLER = '''
from billing import {names}


def {fn}(sub):
    net = apply_discount(sub, 0.1)
    return round_cents(net + tax(net, 0.0725))
'''
CALLERS = (("checkout", "charge"),
           ("invoice", "invoice_total"),
           ("report", "report_total"))
WIDE = {
    "billing": '''
def apply_discount(subtotal, pct):
    return subtotal * (1 - pct)


def tax(amount, rate):
    return amount * rate


def round_cents(x):
    return round(x, 2)
''',
}
for mod, fn in CALLERS:
    WIDE[mod] = CALLER.format(
        names="apply_discount, tax, round_cents", fn=fn)

NARROW = {
    "billing": '''
def _apply_discount(subtotal, pct):
    return subtotal * (1 - pct)


def _tax(amount, rate):
    return amount * rate


def _round_cents(x):
    return round(x, 2)


def price(subtotal):                  # the whole interface
    net = _apply_discount(subtotal, 0.1)
    return _round_cents(net + _tax(net, 0.0725))
''',
}
CALLERS = (("checkout", "charge"),
           ("invoice", "invoice_total"),
           ("report", "report_total"))
for mod, fn in CALLERS:
    NARROW[mod] = f"""
from billing import price


def {fn}(sub):
    return price(sub)
"""
```

The change is a new tax rule: the tax is rounded on its own and then added. The script below applies it to each design and checks that every caller still agrees on the total. It first searches for a subtotal where the rule makes a visible difference, so the test is not accidentally empty.

```python
# file: c23_s8_modules.py
import ast
import sys
import types
from c23_s8_pkg import WIDE, NARROW

NEW_RULE = "round the tax on its own, then add it"
WIDE_EDIT = ("return round_cents(net + tax(net, 0.0725))",
             "return round_cents(net) + "
             "round_cents(tax(net, 0.0725))")
NARROW_EDIT = ("return _round_cents(net + _tax(net, 0.0725))",
               "return _round_cents(net) + "
               "_round_cents(_tax(net, 0.0725))")
FUNCS = {"checkout": "charge", "invoice": "invoice_total",
         "report": "report_total"}


def load(package):
    mods = {}
    for name, src in package.items():
        m = types.ModuleType(name)
        sys.modules[name] = m
        mods[name] = m
    for name, src in package.items():
        exec(src, mods[name].__dict__)
    return mods


def surface(package):
    public, used = 0, set()
    for name, src in package.items():
        tree = ast.parse(src)
        for n in tree.body:
            if (isinstance(n, ast.FunctionDef)
                    and not n.name.startswith("_")
                    and name == "billing"):
                public += 1
            if isinstance(n, ast.ImportFrom):
                used |= {a.name for a in n.names}
    return public, len(used)


def results(package, sub):
    m = load(package)
    return {k: getattr(m[k], f)(sub) for k, f in FUNCS.items()}


def apply(package, old, new):
    out, edited = {}, []
    for name, src in package.items():
        out[name] = src.replace(old, new)
        if out[name] != src:
            edited.append(name)
    return out, edited


# find a subtotal where the new rule gives a different answer
probe = next(s / 100 for s in range(1000, 5000)
             if len({*results(WIDE, s / 100).values()}) == 1
             and results(WIDE, s / 100)["checkout"]
             != results(apply(WIDE, *WIDE_EDIT)[0], s / 100)
             ["checkout"])

changed = apply(WIDE, *WIDE_EDIT)[0]
was = results(WIDE, probe)["checkout"]
now = results(changed, probe)["checkout"]
print(f"probe subtotal {probe}: before {was}, after {now}")
for label, package, edit in (("wide", WIDE, WIDE_EDIT),
                             ("narrow", NARROW, NARROW_EDIT)):
    public, used = surface(package)
    new, edited = apply(package, *edit)
    r = results(new, probe)
    print(f"{label}: public functions in billing: {public}")
    print(f"   names the other modules import: {used}")
    print(f"   new rule edits {len(edited)} module(s):")
    print(f"   {', '.join(edited)}")
    print(f"   all callers agree afterwards: "
          f"{len(set(r.values())) == 1}")
```

```text
probe subtotal 10.04: before 9.69, after 9.7
wide: public functions in billing: 3
   names the other modules import: 3
   new rule edits 3 module(s):
   checkout, invoice, report
   all callers agree afterwards: True
narrow: public functions in billing: 1
   names the other modules import: 1
   new rule edits 1 module(s):
   billing
   all callers agree afterwards: True
```

The wide interface needed three modules edited, since each had assembled its own total, and the narrow one needed one. At subtotal 10.04 the new rule changes the answer from 9.69 to 9.7, so the check had something to detect. The narrow interface also moves the risk of forgetting a caller to zero, since there is nothing to forget. This is the same effect as the single owner of a subtotal in section 7, seen at the scale of a module.

```text
 reach through        vs        ask your neighbor
 order.customer                 order.tax_rate()
   .address.country                 |
   .tax_rate                        v
 (knows 4 layers)               (knows 1 layer)
```

### 8.7 A real story: what the page says and where it stops

The Demeter project's page records that the rule was found by Ian Holland in the fall of 1987. It gives no publication venue or date for his work, and says nothing about maintenance as a benefit. It also says whether a program obeys the object form of the law is undecidable, which is why it suggests catching violations at run time instead. That is a useful warning for this chapter: there is no tool that proves a design follows the law, and our counts of chained dots and edited definitions are a proxy for it.

For inheritance the NYU notes are brief by design. They list the disadvantages we quoted and name one outside source for the encapsulation point. Our dictionary experiment is evidence for one case in one language version. It is not evidence about every subclass.

### 8.8 What it costs

The Law of Demeter costs forwarding code. Our delegating design had seven one-line methods that exist only to pass a question along, and they bloat the classes that carry them. Composition costs completeness: a composed store has to re-offer every operation of the thing it wraps that callers want, one method at a time. A narrow module interface costs flexibility, because a caller that wants the rounded tax alone can no longer get it without a change to billing.

### 8.9 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| Callers reach through three or more objects | Ask the nearest object | The structure behind it can move |
| You want to reuse some of another class's behavior | Hold it and call it | A subclass inherits its parent's quirks |
| A class truly is a specialized kind of its parent and keeps every promise | Inheritance | Section 4's conditions are met |
| Several callers assemble the same result | A narrow module function | One owner of the rule |
| A pure data structure that callers only read | Plain attribute access | Forwarders would add code and no safety |

### 8.10 Common misconceptions

**"The law means one dot per line."** It limits whom you talk to, and a chain of method calls on a fluent builder that returns itself is talking to one friend.

**"Composition is always better."** Our composed store was safer and also lacked `len` and `items`.

**"A private name protects a module."** In Python a leading underscore is a convention. What narrowed the interface was that callers had one function to call.

**"Inheritance is bad."** One level of channel classes would have been fine. The cost came from combining two ways of varying, channel and style, in one hierarchy, which is why a third channel added 3 classes.

### 8.11 What we traded away

We chose to let each piece know little about the pieces around it, and gave up the convenience of reaching directly for what we want. In the experiments that bought a change to addresses that edited 1 definition and not 6, a rounding rule that edited 1 module and not 3, a counter that counted all 3 writes and not 1, and a new channel that added 1 class and not 3. It cost seven forwarding methods and a composed class that is missing most of a dictionary's interface. We cannot tell you how many dots your own code can afford, and no tool will prove it for you.

*Eight sections of principles have each made some change cheaper at some price, which leaves one thing to do in this chapter: say in a few sentences what the principles share and how to choose among them.*

## 9. Takeaway

Every principle in this chapter turned out to be a bet about which change comes next: each one made some changes cheaper, charged for it in extra classes, forwarding methods or indirection, and gave no help to the change nobody had predicted. So before applying a principle, name the change you expect, make it in two designs if you can, and count what each one touched, because the count settles arguments that slogans cannot.

The next chapter turns from principles to patterns, the named, reusable shapes that put several of these bets into code at once.

---

## Sources

- David L. Parnas, "On the Criteria To Be Used in Decomposing Systems into Modules" (Communications of the ACM, volume 15, number 12, December 1972, pages 1053 to 1058), read from a university course copy of the paper, for the two decompositions, the list of changes and the sentence on responsibility assignment. The two implementations, the four changes, the module-counting method and every figure in section 1 are ours, run on Python 3.13 on a program of about fifty lines, and the changes are modelled on Parnas's list and do not reproduce it exactly.
- Robert C. Martin, "The Single Responsibility Principle" (The Clean Code Blog, 8 May 2014), for the quoted statement, the sentence "This principle is about people" and the Employee example with the CFO, COO and CTO. The page has only method names for the example, no implementations, and does not settle whether bug fixes or refactorings count as reasons to change. The Python version, the cohesion ruler, the payroll experiment (1,000 employees with hours spread evenly from 20 to 60, our assumption) and the survey of Python 3.13's standard library are ours.
- Robert C. Martin, "The Open-Closed Principle" (the first Engineering Notebook column in The C++ Report; the page gives no publication date) and "The Open-Closed Principle" (The Clean Code Blog, 12 May 2014), for the definition, the attribution to Bertrand Meyer's 1988 Object Oriented Software Construction, the shapes example, the term shotgun surgery and the point that closure must be chosen strategically. The three designs, the three changes, the edit counts and the 30-request simulation (its mixes are our assumptions) are ours, run on Python 3.13.
- Barbara H. Liskov and Jeannette M. Wing, "A Behavioral Notion of Subtyping" (ACM Transactions on Programming Languages and Systems, volume 16, number 6, November 1994, pages 1811 to 1841), for the substitution requirement and the quoted rules. The text we read was an OCR copy with garbled symbols, so the formal statements are paraphrased.
- Robert C. Martin, "The Interface Segregation Principle" (fourth Engineering Notebook column, The C++ Report, copyright 1996 Object Mentor; no publication date on the copy), for the statement, the fat-interface wording and the Door example. The Python rectangles, doors, tests, the 1,000-call run (30% squares is our assumption) and every count are ours, on Python 3.13.
- "The Dependency Inversion Principle" (third Engineering Notebook column, The C++ Report; the copy we read carries no author name or year, and about 1996 is inferred from the dates it cites), for the two statements of the principle and the Copy example.
- Martin Fowler, "Inversion of Control Containers and the Dependency Injection pattern" (first published 14 January 2004, revised 23 January 2004), for the three injection styles, the service locator comparison, the quoted sentences and the MovieLister example. The hard-wired and injected designs, the 100-order runs, the vendor swap, the toy container and the forgotten-mailer scenario are ours, run on Python 3.13.
- Bill Venners, "Orthogonality and the DRY Principle" (interview with Andy Hunt and Dave Thomas, Part II of a ten-part series, Artima, 10 March 2003), for the quoted statements of DRY. The page gives no formal definition from the book itself and no method for deciding how much to abstract.
- Martin Fowler, "Yagni" (martinfowler.com bliki, 26 May 2015), for the definition, the four costs and the limit on the principle.
- Sandi Metz, "The Wrong Abstraction" (posted 20 January 2016; first written for her newsletter), for the sentence on duplication and the path to a wrong abstraction. The page has no data behind its claim. KISS is defined by us and its origin was not traced. The free-shipping, money-formatter and export experiments, every count and the assumptions in them are ours, run on Python 3.13.
- Christian Kästner and Charlie Garrod, "Object-Oriented Design: Assigning Responsibilities" (slides for course 15-214, School of Computer Science, Carnegie Mellon University, copyright 2012 to 2014, crediting Klaus Ostermann and citing chapters 16, 17 and 22 of Larman's Applying UML and Patterns, 2004), for the questions and answers on Information Expert, Creator, Controller and Pure Fabrication and the Sale, line item and product example. The slides' interaction diagrams are images and were not read.
- "GRASP (object-oriented design)", Wikipedia, for the list of nine patterns, the attribution to Larman and the one-line wording of Controller and Pure Fabrication; its 1997 date is marked there as needing a citation. The point-of-sale code, the bulk-discount change, the 1,000 random sales, the three entry paths and the storage test are ours, run on Python 3.13.
- "Law of Demeter (LoD)", general formulation, Demeter project, Northeastern University, for the motto, the general form, the list of allowed targets, the 1987 discovery by Ian Holland and the stated motivation. The page names no publication venue or date and says that checking the object form of the law is undecidable.
- Thomas Wies, "Object-Oriented Programming", class notes of 3 October 2013 (CSCI-UA.0470, NYU, Fall 2013), for the composition-over-inheritance guideline and the white-box and black-box wording. The page cites no source for the guideline and names Joshua Bloch's Effective Java only for the encapsulation point. The shop, notifier and billing code, the dictionary observation on Python 3.13 and every count are ours.

Verified on: 2026-12-15

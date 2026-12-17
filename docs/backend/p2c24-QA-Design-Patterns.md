# Chapter 24: Design Patterns

## Topics in this chapter

- Creational: Singleton, Factory, Abstract Factory, Builder, Prototype
- Structural: Adapter, Decorator, Proxy, Facade, Composite, Bridge, Flyweight
- Behavioral: Strategy, Observer, Command, State, Template Method, Chain of Responsibility, Iterator, Mediator, Visitor
- Anti-patterns and when not to use patterns

## How the chapter is organized

Chapter 23 gave rules for where to draw lines. This chapter is about the shapes that people draw again and again once those lines are in place. It is written one family at a time, in Python, and each section does the same four things: starts from a problem that hurts, builds the pattern that answers it, measures what it bought, and names what it cost, including the cases where plain Python makes the pattern unnecessary.

Every Python block begins with a comment giving its file name, such as `# file: c24_s1_cls.py`. When a later block says `import c24_s1_changes`, it means the block that carries that name, which is shown in full before it is imported.

1. The Opening Hook and the Method
2. Creational Patterns I: Singleton, Factory Method and Abstract Factory
3. Creational Patterns II: Builder and Prototype
4. Structural Patterns I: Adapter, Facade and Proxy
5. Structural Patterns II: Decorator, Composite, Bridge and Flyweight
6. Behavioral Patterns I: Strategy, State and Template Method
7. Behavioral Patterns II: Observer, Command and Mediator
8. Behavioral Patterns III: Chain of Responsibility, Iterator and Visitor
9. Anti-Patterns and When Not to Use Patterns
10. Takeaway

---

## 1. The Opening Hook and the Method

### 1.1 The headache

Two code reviews, on two teams, in the same week.

On the first team a reviewer writes, "this should be a Factory." The author asks what that means, and the answer takes forty minutes on a whiteboard: there is a place where objects get built, the caller should not know which concrete class it gets, and so on. The conversation is useful and nobody wants to have it again. The next time the same idea comes up, it takes forty minutes again, because the idea has no name that both people share.

On the second team a new hire reads a pull request that adds a class we will call `ShippingCostStrategyFactoryProvider`, a name invented for this example. The name is a chain of four pattern words, the class it provides builds a thing that returns a number, and the number is always 5. Everyone on that team knows the vocabulary perfectly. Nobody can say what problem the class solves.

A design pattern is meant to prevent the first problem. Used carelessly, it causes the second. This chapter is about telling them apart, and the way to do it is to treat every pattern as a bet with a price, the same way Chapter 23 treated the principles.

### 1.2 Building the vocabulary

A **design pattern** is a named solution to a problem that keeps coming back in software design. The idea was borrowed from architecture. A copy of the first chapter of the 1994 book *Design Patterns: Elements of Reusable Object-Oriented Software*, by Gamma, Helm, Johnson and Vlissides, hosted at MIT, quotes the architect Christopher Alexander: "Each pattern describes a problem which occurs over and over again in our environment." The page does not name the book or its authors, and we identify it from outside knowledge. Its own words describe patterns as "descriptions of communicating objects and classes that are customized to solve a general design problem."

The same chapter says a pattern has four essential elements. The **name** is "a handle we can use to describe a design problem, its solutions, and consequences in a word or two." The **problem** "describes when to apply the pattern." The **solution** "describes the elements that make up the design, their relationships, responsibilities, and collaborations." The **consequences** "are the results and trade-offs of applying the pattern." The first team in 1.1 was missing the name. The second team had a name and had forgotten the problem. Nobody discussed the consequences.

A pattern is not the same as a principle. A principle, like those in Chapter 23, says what to aim for: one reason to change, depend on abstractions. A pattern is a particular shape of classes and calls that tends to achieve one of those aims. Principles are the reason, and patterns are one way to get there. A pattern is also not a library. You cannot import it. You write it, in your own classes, each time.

The catalog is usually sorted into three families, which is how the rest of this chapter is organized. **Creational** patterns are about how objects get made. **Structural** patterns are about how objects are assembled into larger ones. **Behavioral** patterns are about how objects divide up a job and talk to each other.

An **anti-pattern** is the reverse of a pattern: a common response to a problem that looks like a solution and causes more trouble. We use the word loosely here and define it ourselves, since the sources we read do not. Section 9 covers them.

One more idea belongs here, because it changes how you read the whole catalog. Peter Norvig, in a talk outline from NASA Ames titled "Lisp: Where Do We Come From? What Are We? Where Are We Going?", has a slide reading "16 of 23 GOF patterns are either invisible or simpler." The slide defines an **invisible** pattern as one "so much a part of language that you don't notice," an **informal** pattern as a "design pattern in prose" that "must be implemented from scratch for each use," and a **formal** one as implemented in the language itself. The point is that what counts as a pattern depends on the language you use. We will find out how much of that is true in Python.

### 1.3 What must it do?

For a pattern to earn a place in your code it has to pass the same tests as a principle, and a few more.

- The problem is real in this code today, and not imagined.
- Its name is known to the people who will read it.
- It makes some specific, expected change cheaper, which we can count.
- Its cost, in extra classes and indirection, is smaller than that saving.
- The language has no simpler way to say the same thing.

The last test is the new one, and the first experiment tries it.

### 1.4 Experiment: Strategy, as classes and as functions

**Strategy** is a pattern for swapping one rule for another. A caller needs something done in one of several ways, such as computing a shipping fee, so it receives an object that knows the rule and calls it, without knowing which rule it has. The book's form uses an interface and one class per rule. We build it for a shipping fee with three rules, a flat fee, a fee that is waived above a limit and otherwise falls back to another rule, and a fee per kilogram.

```python
# file: c24_s1_cls.py
class ShippingStrategy:               # the pattern's interface
    def fee(self, subtotal, kg):
        raise NotImplementedError


class Flat(ShippingStrategy):
    def __init__(self, amount):
        self.amount = amount

    def fee(self, subtotal, kg):
        return self.amount


class FreeOver(ShippingStrategy):
    def __init__(self, limit, otherwise):
        self.limit = limit
        self.otherwise = otherwise

    def fee(self, subtotal, kg):
        if subtotal >= self.limit:
            return 0
        return self.otherwise.fee(subtotal, kg)


class PerKg(ShippingStrategy):
    def __init__(self, rate):
        self.rate = rate

    def fee(self, subtotal, kg):
        return self.rate * kg


class Checkout:                       # the pattern's "context"
    def __init__(self, strategy):
        self.strategy = strategy

    def total(self, subtotal, kg):
        return subtotal + self.strategy.fee(subtotal, kg)
```

Now the same behavior using what Python offers, a function passed as an argument.

```python
# file: c24_s1_fn.py
def flat(amount):
    return lambda subtotal, kg: amount


def free_over(limit, otherwise):
    def fee(subtotal, kg):
        if subtotal >= limit:
            return 0
        return otherwise(subtotal, kg)
    return fee


def per_kg(rate):
    return lambda subtotal, kg: rate * kg


def checkout_total(fee, subtotal, kg):
    return subtotal + fee(subtotal, kg)
```

Two requests come in later. One adds an express rule, a handling charge plus a per-kilogram rate. The other adds a rule that remembers state: every third order ships free. We write each in both forms.

```python
# file: c24_s1_changes.py
# Two later requests, written in each form.
CLS_EXPRESS = '''

class Express(ShippingStrategy):
    def __init__(self, rate, handling):
        self.rate = rate
        self.handling = handling

    def fee(self, subtotal, kg):
        return self.handling + self.rate * kg
'''
FN_EXPRESS = '''

def express(rate, handling):
    return lambda subtotal, kg: handling + rate * kg
'''
CLS_THIRD = '''

class EveryThirdFree(ShippingStrategy):
    def __init__(self, base):
        self.base = base
        self.orders = 0

    def fee(self, subtotal, kg):
        self.orders += 1
        if self.orders % 3 == 0:
            return 0
        return self.base.fee(subtotal, kg)
'''
FN_THIRD = '''

def every_third_free(base):
    orders = 0

    def fee(subtotal, kg):
        nonlocal orders
        orders += 1
        if orders % 3 == 0:
            return 0
        return base(subtotal, kg)
    return fee
'''
```

The measuring script counts classes, functions and statements, where functions include methods and lambdas, and then checks that both forms give identical totals on 1,000 random orders, with the stateful rule included.

```python
# file: c24_s1_measure.py
import ast
import random
from c24_s1_changes import (CLS_EXPRESS, FN_EXPRESS,
                            CLS_THIRD, FN_THIRD)


def size(src):
    tree = ast.parse(src)
    classes = sum(isinstance(n, ast.ClassDef)
                  for n in ast.walk(tree))
    funcs = sum(isinstance(n, (ast.FunctionDef, ast.Lambda))
                for n in ast.walk(tree))
    stmts = sum(isinstance(n, ast.stmt) for n in ast.walk(tree))
    return classes, funcs, stmts


cls = open("c24_s1_cls.py").read()
fn = open("c24_s1_fn.py").read()
print(f"{'':<26}{'classes':>8}{'functions':>10}"
      f"{'statements':>11}")
for label, a, b in (("base: class form", cls, ""),
                    ("base: function form", fn, "")):
    c, f, s = size(a)
    print(f"{label:<26}{c:>8}{f:>10}{s:>11}")
for label, extra in (("+ Express, class form", CLS_EXPRESS),
                     ("+ Express, function", FN_EXPRESS),
                     ("+ every third, class", CLS_THIRD),
                     ("+ every third, function", FN_THIRD)):
    c, f, s = size(extra)
    print(f"{label:<26}{c:>8}{f:>10}{s:>11}")

# do both forms give the same answers?
a, b = {}, {}
exec(cls + CLS_EXPRESS + CLS_THIRD, a)
exec(fn + FN_EXPRESS + FN_THIRD, b)
random.seed(2)
strat = a["EveryThirdFree"](a["FreeOver"](50, a["PerKg"](2)))
func = b["every_third_free"](b["free_over"](50, b["per_kg"](2)))
checkout = a["Checkout"](strat)
same = True
for _ in range(1000):
    sub, kg = random.randint(5, 90), random.randint(1, 9)
    same &= (checkout.total(sub, kg)
             == b["checkout_total"](func, sub, kg))
ex = a["Checkout"](a["Express"](3, 4)).total(20, 2)
ex2 = b["checkout_total"](b["express"](3, 4), 20, 2)
print("same totals on 1,000 orders:", same, "| express:",
      ex == ex2)
```

```text
                           classes functions statements
base: class form                 5         9         26
base: function form              0         7         12
+ Express, class form            1         2          6
+ Express, function              0         2          2
+ every third, class             1         2          9
+ every third, function          0         2          9
same totals on 1,000 orders: True | express: True
```

The base program took 5 classes and 26 statements in the book's form and 12 statements with no classes in the function form. The express rule took 6 statements as a class and 2 as a function. Both forms gave identical totals on all 1,000 orders.

The stateful rule is the interesting one. In the class form it took 9 statements, and in the function form also 9, because a function that remembers something needs an enclosed variable and a `nonlocal` declaration. The function form holds up here, though it stops being simpler. When a rule needs several pieces of state, or its own methods, a class is the right tool and the pattern's name is back in use.

So the test from 1.3 gave a mixed answer, which is the usual one. Strategy as a pattern is still the idea: a rule that can be swapped by the caller. Strategy as a class hierarchy is one way to write it, and in Python it is often the longest way.

### 1.5 The map of the chapter

```text
 Section  Family      Patterns
 -------  ----------  -------------------------------------
   2      Creational  Singleton, Factory, Abstract Factory
   3      Creational  Builder, Prototype
   4      Structural  Adapter, Facade, Proxy
   5      Structural  Decorator, Composite, Bridge, Flyweight
   6      Behavioral  Strategy, State, Template Method
   7      Behavioral  Observer, Command, Mediator
   8      Behavioral  Chain of Responsibility, Iterator, Visitor
   9      Both        Anti-patterns, and when not to use any
```

Each pattern gets the same test: a problem that hurts, the pattern in plain Python, a count of what a real change costs with and without it, and a note on whether the language already gives you a simpler version.

### 1.6 A real story: what Norvig's slide says and does not say

The slide groups the patterns that Lisp makes invisible or simpler by the language feature responsible. Six are credited to first-class types: Abstract Factory, Flyweight, Factory Method, State, Proxy and Chain of Responsibility. Four and a half are credited to first-class functions: Command, Strategy, Template Method, Visitor and Iterator. The rest go to macros, method combination, multimethods and modules, and Iterator appears under two headings and counts half in each. Strategy is on the slide's first-class-functions list, which is what our experiment found in Python.

The page has limits worth stating. It refers only to Lisp and never says "dynamic languages." It shows no date or event for the talk. It does not name the seven patterns that stayed unchanged or say what "simpler" means beyond the group labels. Our Python experiment is a check on one pattern in one language, and it is not a check on his count.

### 1.7 What it costs

Patterns cost vocabulary and indirection. A team that learns the names can talk about design in a word, as the first team in 1.1 wanted. A team that learns the names without the problems writes code like the second team's. Every pattern also adds classes, calls through an interface, or both, and in Python many of those additions are unnecessary.

### 1.8 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A rule must be swapped by the caller | A function argument first | Shortest form that works |
| The rule needs several fields and methods | A Strategy class | State and behavior travel together |
| Two people keep explaining the same shape | Use the pattern's name | A shared handle saves the forty minutes |
| The pattern name is the only reason for a class | Delete the class | Naming a shape is not solving a problem |

### 1.9 Common misconceptions

**"Patterns are code to copy."** The book's chapter calls them descriptions to be customized. The same Strategy came out as 26 statements and as 12.

**"More patterns means better design."** The second team in 1.1 used four pattern names to return the number 5.

**"Python makes patterns obsolete."** The stateful strategy cost 9 statements in both forms, and Norvig's slide counts 16 of the 23, so seven are not on its list.

**"A pattern is the same as a principle."** A principle is a reason, and a pattern is one shape that can honor it.

### 1.10 What we traded away

We chose to judge each pattern by what a change costs and whether the language already says it more simply, and gave up the catalog's tidy promise that each pattern is the answer to its problem. In return, one pattern already came out as a function with a third of the statements. We accepted that a toy of three shipping rules says little about a large system, and that whether your team shares the vocabulary is a fact about people, not code.

*The first family is about how objects get made, and it starts with the pattern that is both the most famous and the most argued over: the singleton.*

## 2. Creational Patterns I: Singleton, Factory Method and Abstract Factory

### 2.1 The headache

A test suite passes on a developer's laptop and fails in the build server. Run alone, each test passes. Run in the server's order, the third test fails, expecting an order number of 1 and getting 6. The server runs tests in a different order from the laptop, and nothing in the failing test mentions order numbers having a history.

The code under test asks a class for "the" order counter, and the class hands out the one instance that exists in the whole program. Whoever used it before left it where they stopped. The creator of that class did what a well-known pattern told them to do: make sure there is only one, and let everyone reach it. The pattern worked, and the tests paid for it.

This section is about the patterns that control how objects get made, starting with that one.

### 2.2 Building the vocabulary

A **creational pattern** is one about the act of creating objects: who does it, when, and how much the caller knows about the result. We take three. A catalog page that lists the book's patterns by family, hosted at MIT, gives each pattern a one-sentence intent, and we quote it for each one. The page does not name its source book, and it gives no code or consequences.

**Singleton.** The intent is "Ensure a class only has one instance, and provide a global point of access to it." It has two parts that are easy to merge in your head: *one instance*, and *global access to it*. Miško Hevery's post "Root Cause of Singletons" on the Google Testing Blog, dated 27 August 2008, separates them by capitalization. A lowercase "singleton" is "one of something," and an application can have one of anything without any trouble. The capital-S Singleton he objects to has "(1) private constructor and (2) global instance variable which refers to the singleton." His diagnosis is blunt: "So the root cause is 'GLOBAL STATE!'" and "It is not possible to have a Singleton and not have a global state." His reason is that the global is *transitive*, since anything reachable from it is also global, and that "the moment you traverse a global variable your API lies about its true dependencies." The post does not give concrete steps for removing Singletons and leaves a commenter's request for them unanswered.

**Factory Method.** The intent is "Define an interface for creating an object, but let subclasses decide which class to instantiate." A **factory method** is a method whose only job is to make an object. A base class calls it, and subclasses override it to say what gets made, so the base class never names a concrete class.

**Abstract Factory.** The intent is "Provide an interface for creating families of related or dependent objects without specifying their concrete classes." A **family** here means a set of objects that only make sense together, such as a real database, a real mail sender and a real clock, or their fake versions for tests.

You will also meet the **simple factory**, a function that returns one of several classes depending on an argument. It is not one of the catalog's patterns, and we use the name for a plain function that chooses. The nearest confusion is between Factory Method, which is about *who* creates by way of inheritance, and the simple factory, which is about *which* class gets chosen.

### 2.3 What must it do?

For Singleton the promise is "there is exactly one." The test of that promise is whether code that relies on it stays testable. For Factory Method it is that the code that uses an object never names the object's class. For Abstract Factory it is that a family stays together: no real database paired with a fake mailer. Each experiment below checks the promise and then counts the cost.

### 2.4 Experiment: the order counter

We build the counter three ways. The first is the classic Singleton, where every call to `OrderNumbers()` returns the same object. The second is a plain `Counter` class and a module-level instance named `shared`. A module-level instance is the usual Python substitute for a Singleton, and the Python reference explains why it works: "the module name is looked up in sys.modules and if present, the associated value is the module satisfying the import," so the module is loaded once and its objects live on. The page does not say outright that this makes a module load only once per name, which is our inference from what it says about the cache. The third is a fresh `Counter` for every test.

```python
# file: c24_s2_single.py
class OrderNumbers:                   # the classic Singleton
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.n = 0
        return cls._instance

    def next(self):
        self.n += 1
        return self.n


class Counter:                        # nothing special
    def __init__(self):
        self.n = 0

    def next(self):
        self.n += 1
        return self.n


shared = Counter()                    # a module-level instance
```

Three tests use the counter. One asks for two numbers and expects 1 and 2, one asks for a single number and expects 1, and one asks for three and expects 1, 2, 3. We run all six possible orders of the three tests, each in a freshly started program, which is 18 test runs per design. We also try the common repair, a line in the test setup that resets the Singleton.

```python
# file: c24_s2_tests.py
from itertools import permutations
import c24_s2_single as m


def t_two(get):
    c = get()
    return [c.next(), c.next()] == [1, 2]


def t_one(get):
    return [get().next()] == [1]


def t_three(get):
    c = get()
    return [c.next(), c.next(), c.next()] == [1, 2, 3]


TESTS = [t_two, t_one, t_three]


def fresh_process():
    """Put the globals back as a new program has them."""
    m.OrderNumbers._instance = None
    m.shared.n = 0


designs = {
    "classic Singleton": (lambda: m.OrderNumbers(), False),
    "module-level instance": (lambda: m.shared, False),
    "Singleton + reset in setup":
        (lambda: m.OrderNumbers(), True),
    "a new Counter per test": (lambda: m.Counter(), False),
}

print(f"{'design':<28}{'failures':>9}  of 18 test runs")
for name, (get, reset_each) in designs.items():
    failed = 0
    for order in permutations(TESTS):
        fresh_process()               # a new test process
        for test in order:
            if reset_each:
                fresh_process()
            failed += not test(get)
    print(f"{name:<28}{failed:>9}")
```

```text
design                       failures  of 18 test runs
classic Singleton                  12
module-level instance              12
Singleton + reset in setup          0
a new Counter per test              0
```

The classic Singleton failed 12 of 18 runs, and so did the module-level instance. In every order, only the first test to run saw a fresh counter. Resetting inside the test setup fixed it, and so did a new counter per test, but the reset is a line every test author has to know about and put in, and it reaches into a private detail of the class. A fresh counter per test needed nothing from the test author.

Notice that the module-level instance, which is what most Python code reaches for, is the same pattern with the same cost. It is not safer than the classic form, only shorter to write. Both are the capital-S kind in Hevery's sense, because the instance is reachable by a global name.

### 2.5 Experiment: two instances of the one instance

A Singleton also has a second problem when more than one thread asks for it at the same moment. The classic form checks whether the instance exists and creates it if not, and between the check and the creation another thread can do the same. We test eight threads released together by a barrier, repeated 100 times, on a version without a lock and a version with one. To make the race visible we put a one-millisecond sleep between the check and the creation. That widens a window that is tiny in real code, so the count shows that the race exists, and says nothing about how often it happens in production.

```python
# file: c24_s2_race.py
import threading
import time


class Naive:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            time.sleep(0.001)         # widens a tiny window
            cls._instance = super().__new__(cls)
        return cls._instance


class Locked:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                time.sleep(0.001)
                cls._instance = super().__new__(cls)
        return cls._instance


def trial(cls, threads=8):
    cls._instance = None
    seen, gate = [], threading.Barrier(threads)

    def worker():
        gate.wait()                   # everyone starts together
        seen.append(id(cls()))

    pool = [threading.Thread(target=worker)
            for _ in range(threads)]
    for t in pool:
        t.start()
    for t in pool:
        t.join()
    return len(set(seen))


for cls in (Naive, Locked):
    bad = sum(trial(cls) > 1 for _ in range(100))
    print(f"{cls.__name__:<8}more than one instance in "
          f"{bad} of 100 trials")
```

```text
Naive   more than one instance in 100 of 100 trials
Locked  more than one instance in 0 of 100 trials
```

Without the lock, every trial ended with more than one "single" instance. With the lock, none did. The fix is simple and it is one more thing the pattern needs that its name does not mention.

### 2.6 Experiment: Factory Method

An importer reads text in one of several formats. The base class `Importer` runs the import and calls `make_reader`, a factory method. The subclasses decide which reader to make, so the base class never mentions `CsvReader` or `PipeReader`. Next to it is the Python form of the same idea, where the caller passes the reader class itself.

```python
# file: c24_s2_method.py
import ast


class CsvReader:
    def read(self, text):
        return [line.split(",") for line in text.split("\n")]


class PipeReader:
    def read(self, text):
        return [line.split("|") for line in text.split("\n")]


class Importer:                       # the "creator"
    def make_reader(self):            # the factory method
        raise NotImplementedError

    def run(self, text):              # knows no concrete reader
        rows = self.make_reader().read(text)
        return len(rows)


class CsvImporter(Importer):
    def make_reader(self):
        return CsvReader()


class PipeImporter(Importer):
    def make_reader(self):
        return PipeReader()


class FnImporter:                     # no subclasses
    def __init__(self, reader_class):
        self.reader_class = reader_class

    def run(self, text):
        return len(self.reader_class().read(text))


text = "a,b\nc,d\ne,f"
print("factory method:", CsvImporter().run(text),
      " function form:", FnImporter(CsvReader).run(text))


src = open("c24_s2_method.py").read()
tree = ast.parse(src)


def stmts(*names):
    total = 0
    for n in tree.body:
        if isinstance(n, ast.ClassDef) and n.name in names:
            total += sum(isinstance(x, ast.stmt)
                         for x in ast.walk(n)) - 1
    return total


print("statements, factory-method form:",
      stmts("Importer", "CsvImporter", "PipeImporter"))
print("statements, function form:      ", stmts("FnImporter"))
```

```text
factory method: 3  function form: 3
statements, factory-method form: 9
statements, function form:       4
```

Both forms imported the same three rows. The inheritance form took 9 statements across three classes and the function form took 4. Passing a class works in Python because a class is an ordinary value that you can call. When the creation step needs several pieces of shared logic around it, or when a whole family of related steps has to vary together, subclassing earns its keep.

### 2.7 Experiment: keeping a family together

An application needs a store, a mailer and a clock. In production all three are real, and in tests all three are fakes. The failure to prevent is a mixture, such as a real database paired with a fake mailer, which can drop real customer emails without a sound. The first design reads three separate switches from a configuration file. The second asks one factory for all three.

```python
# file: c24_s2_family.py
import itertools
import random


class RealStore:
    real = True


class FakeStore:
    real = False


class RealMailer:
    real = True


class FakeMailer:
    real = False


class RealClock:
    real = True


class FakeClock:
    real = False


class ProdFactory:                    # one choice, whole family
    def store(self):
        return RealStore()

    def mailer(self):
        return RealMailer()

    def clock(self):
        return RealClock()


class TestFactory:
    def store(self):
        return FakeStore()

    def mailer(self):
        return FakeMailer()

    def clock(self):
        return FakeClock()


def build_by_flags(store, mailer, clock):
    def pick(real, fake, flag):
        return real() if flag else fake()
    return (pick(RealStore, FakeStore, store),
            pick(RealMailer, FakeMailer, mailer),
            pick(RealClock, FakeClock, clock))


def mixed(parts):
    return len({p.real for p in parts}) > 1


# Design 1: three separate switches in the config file.
combos = list(itertools.product([True, False], repeat=3))
print(f"separate flags: {len(combos)} combinations, "
      f"{sum(mixed(build_by_flags(*c)) for c in combos)} mixed")
random.seed(4)
slips = 0
for _ in range(1000):                 # a typo 1 time in 10
    want = random.choice([True, False])
    flags = [want if random.random() > 0.1 else not want
             for _ in range(3)]
    slips += mixed(build_by_flags(*flags))
print("  1,000 deploys, each flag wrong 1 time in 10:")
print(f"  {slips} had a mixed setup")

# Design 2: the family comes from one factory.
for env in (ProdFactory(), TestFactory()):
    parts = (env.store(), env.mailer(), env.clock())
    print(f"{type(env).__name__:<12}mixed: {mixed(parts)}")
print("  environments the factory design can express: 2")
```

```text
separate flags: 8 combinations, 6 mixed
  1,000 deploys, each flag wrong 1 time in 10:
  261 had a mixed setup
ProdFactory mixed: False
TestFactory mixed: False
  environments the factory design can express: 2
```

Three switches give 8 combinations, and 6 of them are mixed. If each switch is mistyped one time in ten, which is our assumption, 261 of 1,000 deploys came up mixed. With the abstract factory there are only two environments to express, production and test, and neither can be mixed. The price is that every new member of the family, say a payment client, must be added to every factory, and that a third environment means a third factory class.

### 2.8 A real story: one instance, many readings

The two quoted sources show the pattern from opposite sides. The catalog's intent line for Singleton asks for both properties at once, one instance and global access. Hevery's post argues that the second property is the source of the trouble, and it hands the first property back as innocent. That is why the fix keeps the single counter if you want one. What goes is the global name: the counter can be created once at startup and passed to whoever needs it.

The post has limits worth knowing. It describes the problem by argument and gives no worked failures of its own, and a commenter asks for removal steps that it does not provide. The experiments in this section are our own attempt to supply the failure the post leaves abstract.

### 2.9 What it costs

Singleton costs testability and honesty: tests share state, and a function's signature stops telling you what it depends on. The lock that makes it safe costs a little on every access. Factory Method costs a subclass per variation, and it spreads one decision across a base class and its descendants. Abstract Factory costs a method per product and a class per family, and adding a product touches every factory.

### 2.10 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| You need exactly one of something | Create it once at startup and pass it in | One instance with no global name |
| A pure value with no state | Neither, just a module-level constant | Nothing to share or leak |
| Code must not name a concrete class | Pass the class or a function | Shortest form of Factory Method |
| Creation needs shared logic around it | Factory Method with subclasses | The base class owns the shared steps |
| Objects must be swapped as a set | Abstract Factory | The family cannot be mixed |
| Which class depends on a string or a file name | A simple factory function | One place that chooses |

### 2.11 Common misconceptions

**"Singleton is the way to have one instance."** A single instance created at startup and passed in satisfies the first half of the intent without a global name. In the experiment, giving each test its own counter had 0 failures in 18 runs.

**"A module-level object isn't a Singleton."** It failed 12 of 18 runs, exactly as the classic form did.

**"Factory Method means a class named Factory."** It means a method that creates, overridden by subclasses. A class named `Factory` that only returns objects is the simple factory.

**"An abstract factory is for big systems."** The three-object family above is enough to show the benefit, and the benefit is the missing mixed state.

### 2.12 What we traded away

We gave up the idea that a program needs a global way to reach its shared objects, and took on the chore of passing them in. In return, 12 failing test runs became 0, and a deploy could no longer pair real and fake parts. With the instance created once at startup there is also no lazy creation left to race on, though we did not run that case. The cost is a longer argument list, a constructor that now says what it needs, and one place near startup that builds everything. We can't tell you from toys how much that costs in a program with hundreds of shared objects.

*Making one object is the easy case, and the next section takes up the creational patterns for objects that are hard to make or expensive to make again: Builder and Prototype.*

## 3. Creational Patterns II: Builder and Prototype

### 3.1 The headache

A background job needs eight settings: a name, a retry count, a timeout in seconds, a backoff in seconds, a priority, a queue, an owner and an address to notify. The constructor takes them in that order. Someone writes the call, swaps the timeout and the backoff by accident, and the job runs with a two-second timeout and a thirty-second pause between retries. Both numbers are legal. Nothing complains.

Elsewhere in the same codebase a different object takes forty seconds to build, because it reads and parses a file. The tests need two hundred slightly different versions of it, and the suite now takes an extra hour.

Two problems, then, both about making objects: one with too many parts to name safely, one too slow to make more than a few times. The first is what Builder is for, and the second is what Prototype is for.

### 3.2 Building the vocabulary

A page from a pattern reference hosted at MIT states the **Builder** intent as "Separate the construction of a complex object from its representation," so that the same construction process can create different representations. It says to use it when "the algorithm for creating a complex object should be independent of the parts that make up the object." The same page lists the consequences it expects: that Builder "lets you vary a product's internal representation," "isolates code for construction and representation" and "gives you finer control over the construction process." The page is a write-up of one of the book's patterns, whose diagrams are images and so were not read.

In plain terms, a **builder** is a helper object that collects the parts of another object one at a time, by name, and produces the finished object only when asked, after checking that the parts fit together. The caller says `.timeout(60)` and not "the third number." The neighbor it gets confused with is the **constructor**, the method that makes an object in one call. A constructor demands everything at once, in order. A builder takes things in any order and hands the finished object over at the end.

**Prototype** has the intent, from the catalog page we used in the last section, "Specify the kinds of objects to create using a prototypical instance, and create new objects by copying this prototype." You make one, and then every other one is a copy with changes. Two words matter in the Python version, and the Python documentation defines them. A **shallow copy** "constructs a new compound object and then (to the extent possible) inserts *references* into it to the objects found in the original." A **deep copy** "constructs a new compound object and then, recursively, inserts *copies* into it of the objects found in the original." A *compound object* is one that contains other objects, such as a list or an instance of a class. The same page warns that deep copy "may copy too much, such as data which is intended to be shared between copies," and that user-defined classes can override how they are copied.

### 3.3 What must it do?

For Builder the promise is that a caller can assemble an object without remembering the order of its parts, and cannot finish an incomplete one. For Prototype it is that each copy is independent of the others where it should be and shares only what was meant to be shared. We test both promises, and in each case against what Python already offers.

### 3.4 Experiment: swapped arguments

We write the job three ways. The first has a positional constructor. The second is a Python dataclass that accepts only keyword arguments. The Python reference describes `kw_only` as marking "all fields" as keyword-only, and `frozen=True` as making assignment to fields raise an exception, so the object cannot change after it is made. The third is the classic Builder, which collects parts and checks them when asked to build.

```python
# file: c24_s3_forms.py
from dataclasses import dataclass


def check(name, retries, timeout, backoff, priority,
          queue, owner, notify):
    ok = (isinstance(name, str) and name
          and isinstance(retries, int) and 0 <= retries <= 10
          and isinstance(timeout, int) and 1 <= timeout <= 300
          and isinstance(backoff, int) and 1 <= backoff <= 60
          and isinstance(priority, int) and 0 <= priority <= 9
          and isinstance(queue, str) and queue
          and isinstance(owner, str) and owner
          and isinstance(notify, str) and notify)
    if not ok:
        raise ValueError("bad job settings")


class Job:                            # form 1: positional
    def __init__(self, name, retries, timeout, backoff,
                 priority, queue, owner, notify):
        check(name, retries, timeout, backoff, priority,
              queue, owner, notify)
        self.name, self.retries = name, retries
        self.timeout, self.backoff = timeout, backoff
        self.priority, self.queue = priority, queue
        self.owner, self.notify = owner, notify


@dataclass(frozen=True, kw_only=True)
class JobKw:                          # form 2: keyword-only
    name: str
    retries: int = 3
    timeout: int = 30
    backoff: int = 2
    priority: int = 5
    queue: str = "default"
    owner: str
    notify: str = "ops"

    def __post_init__(self):
        check(self.name, self.retries, self.timeout,
              self.backoff, self.priority, self.queue,
              self.owner, self.notify)


class JobBuilder:                     # form 3: Builder
    def __init__(self):
        self.f = {"retries": 3, "timeout": 30, "backoff": 2,
                  "priority": 5, "queue": "default",
                  "notify": "ops"}

    def name(self, v):
        self.f["name"] = v
        return self

    def owner(self, v):
        self.f["owner"] = v
        return self

    def retries(self, v):
        self.f["retries"] = v
        return self

    def timeout(self, v):
        self.f["timeout"] = v
        return self

    def queue(self, v):
        self.f["queue"] = v
        return self

    def build(self):
        return JobKw(**self.f)
```

The test takes a correct set of eight settings and tries every one of the 28 ways to swap two of them in a positional call, as a tired developer might. It records which swaps the constructor refuses, which it accepts without complaint, and how the keyword-only form handles the same calls.

```python
# file: c24_s3_swaps.py
import ast
import textwrap
from itertools import combinations
from c24_s3_forms import Job, JobKw, JobBuilder

ORDER = ["name", "retries", "timeout", "backoff", "priority",
         "queue", "owner", "notify"]
GOOD = dict(name="nightly", retries=3, timeout=30,
            backoff=2, priority=5, queue="batch",
            owner="ana", notify="ops")

silent = refused = 0
examples = []
for a, b in combinations(range(8), 2):     # all 28 pairs
    args = [GOOD[k] for k in ORDER]
    args[a], args[b] = args[b], args[a]    # a slip: two swapped
    try:
        Job(*args)
        silent += 1
        examples.append(f"{ORDER[a]}<->{ORDER[b]}")
    except ValueError:
        refused += 1
print("positional, 28 swapped pairs:")
print(f"  {silent} accepted silently, {refused} refused")
print(textwrap.fill(", ".join(examples), 58,
                    initial_indent="  accepted: ",
                    subsequent_indent="            "))

positional_refused = 0
for a, b in combinations(range(8), 2):
    args = [GOOD[k] for k in ORDER]
    args[a], args[b] = args[b], args[a]
    try:
        JobKw(*args)
    except TypeError:
        positional_refused += 1
print(f"keyword-only: {positional_refused} of 28 positional"
      " calls refused")

built = (JobBuilder().name("nightly").owner("ana")
         .timeout(60).build())
print("builder result:", built.name, built.timeout,
      built.retries)


def stmts(src, name):
    for n in ast.parse(src).body:
        if getattr(n, "name", "") == name:
            return sum(isinstance(x, ast.stmt)
                       for x in ast.walk(n)) - 1


src = open("c24_s3_forms.py").read()
print("statements, positional class:", stmts(src, "Job"))
print("statements, keyword-only class:", stmts(src, "JobKw"))
print("statements, builder class:", stmts(src, "JobBuilder"))
```

```text
positional, 28 swapped pairs:
  10 accepted silently, 18 refused
  accepted: name<->queue, name<->owner, name<->notify,
            retries<->backoff, retries<->priority,
            timeout<->backoff, backoff<->priority,
            queue<->owner, queue<->notify, owner<->notify
keyword-only: 28 of 28 positional calls refused
builder result: nightly 60 3
statements, positional class: 6
statements, keyword-only class: 10
statements, builder class: 19
```

The positional constructor, even with range checks on every field, silently accepted 10 of the 28 swaps. They are the ones where both values have the same type and both fit the other's range, such as the owner and the notify address, or the retries and the priority. The other 18 were caught, mostly by the types and ranges that differ. The keyword-only form refused all 28 positional calls, since it does not allow positional arguments. A slip in the keyword form is of a different kind, writing the wrong value next to the right name, and that slip shows in the line where it was made.

The three forms differ in size. The positional class has 6 statements, the keyword-only dataclass has 10, and the Builder has 19 on top of the dataclass it builds. Python's own features gave nearly all the benefit of the pattern for a fraction of the code. The Builder adds a chained, readable call, `JobBuilder().name("nightly").owner("ana").timeout(60).build()`, and one place that checks the whole object before it exists.

### 3.5 Experiment: the half-built object

The second thing a builder does is refuse to hand over an unfinished object. The alternative is an object created empty and filled in by setter calls, which can be used before it is complete. We simulate 1,000 mail requests, and in about one in ten, which is our assumption, one required field is forgotten. The mail object does its real work first, opening a connection, and then reads its fields. The builder version checks for missing fields in `build()` before any work happens.

```python
# file: c24_s3_partial.py
import random

connections = {"opened": 0}


class Mail:                           # built by setters
    def send(self):
        connections["opened"] += 1    # real work comes first
        return f"to {self.to}: {self.subject} / {self.body}"


class MailBuilder:                    # checked in one place
    def __init__(self):
        self.parts = {}

    def set(self, key, value):
        self.parts[key] = value
        return self

    def build(self):
        missing = {"to", "subject", "body"} - set(self.parts)
        if missing:
            raise ValueError(f"missing {sorted(missing)}")
        mail = Mail()
        mail.__dict__.update(self.parts)
        return mail


def request(forget_one):
    parts = {"to": "a@x", "subject": "hi", "body": "text"}
    if forget_one:
        parts.pop(random.choice(sorted(parts)))
    return parts


def run(design, n=1000):
    random.seed(8)
    connections["opened"] = 0
    failed = 0
    for _ in range(n):
        parts = request(random.random() < 0.1)   # ours: 1 in 10
        try:
            if design == "setters":
                m = Mail()
                for k, v in parts.items():
                    setattr(m, k, v)
                m.send()
            else:
                b = MailBuilder()
                for k, v in parts.items():
                    b.set(k, v)
                b.build().send()
        except (AttributeError, ValueError):
            failed += 1
    return failed, connections["opened"]


for design in ("setters", "builder"):
    failed, opened = run(design)
    in_vain = opened - (1000 - failed)    # opened, then crashed
    print(f"{design:<8}failed {failed:>3}, connections opened "
          f"{opened:>4}, opened in vain {in_vain:>3}")
```

```text
setters failed 104, connections opened 1000, opened in vain 104
builder failed 104, connections opened  896, opened in vain   0
```

Both designs failed the same 104 requests. The setter design opened a connection for each of them first, 104 connections opened in vain. The builder design failed before touching the network. Same errors, but one of them was free. The cost of the builder is the extra class and the habit of always going through it.

### 3.6 Experiment: copying a slow object

A `Rules` object takes a noticeable time to load. To keep the experiment honest we make the slowness explicit: its constructor sleeps for 10 milliseconds, standing in for reading a file, and then builds a 20,000-entry table. We need 100 variants that differ only in a small `overrides` dictionary. We try rebuilding each one, deep-copying a prototype, and deep-copying a prototype that shares its table through a custom `__deepcopy__`.

```python
# file: c24_s3_proto.py
import copy
import time
import tracemalloc

parses = {"count": 0}


class Rules:
    """Slow to build: reads and parses a big table."""

    def __init__(self, table_size=20000):
        parses["count"] += 1
        time.sleep(0.01)              # pretend file read
        self.table = {i: str(i) for i in range(table_size)}
        self.overrides = {}           # per-variant settings

    def variant(self, **changes):
        v = copy.deepcopy(self)       # copy, don't rebuild
        v.overrides.update(changes)
        return v


# 1. rebuild every variant vs copy one prototype


def timed(make):
    parses["count"] = 0
    start = time.perf_counter()
    for i in range(100):
        make(i)
    return parses["count"], time.perf_counter() - start


def rebuild_one(i):
    r = Rules()
    r.overrides["region"] = i


proto = Rules()
for label, make in (("rebuild each", rebuild_one),
                    ("deep copy", lambda i: proto.variant(
                        region=i))):
    n, secs = timed(make)
    print(f"{label:<14}{n:>3} loads, {secs:.2f} s for 100")

# 2. the shallow-copy trap: the settings dict is shared
a = copy.copy(proto)
b = copy.copy(proto)
a.overrides["region"] = "north"
print("shallow copies: b sees a's change:",
      b.overrides.get("region") == "north")
proto.overrides.clear()
c = copy.deepcopy(proto)
d = copy.deepcopy(proto)
c.overrides["region"] = "north"
print("deep copies:    d sees c's change:",
      d.overrides.get("region") == "north")

# 3. deep copy copies too much: the big table every time
tracemalloc.start()
variants = [copy.deepcopy(proto) for _ in range(5)]
deep_mb = tracemalloc.get_traced_memory()[0] / 1e6
tracemalloc.stop()


class Shared(Rules):
    def __deepcopy__(self, memo):     # share the table
        new = Shared.__new__(Shared)
        new.table = self.table
        new.overrides = copy.deepcopy(self.overrides, memo)
        return new


proto2 = Shared()
n, secs = timed(lambda i: copy.deepcopy(proto2))
print(f"{'shared table':<14}{n:>3} loads, {secs:.2f} s for 100")
tracemalloc.start()
variants = [copy.deepcopy(proto2) for _ in range(5)]
shared_mb = tracemalloc.get_traced_memory()[0] / 1e6
tracemalloc.stop()
print(f"5 deep copies hold {deep_mb:.1f} MB; "
      f"with a shared table, {shared_mb:.3f} MB")
```

```text
rebuild each  100 loads, 1.17 s for 100
deep copy       0 loads, 0.55 s for 100
shallow copies: b sees a's change: True
deep copies:    d sees c's change: False
shared table    0 loads, 0.00 s for 100
5 deep copies hold 3.0 MB; with a shared table, 0.001 MB
```

The timings are from one run on this machine and will vary on yours. Rebuilding took 100 loads. Deep copying needed none and took about half the time, because copying the 20,000-entry table in Python costs real time too. Sharing the table made 100 copies nearly free. It also changed the memory picture: five plain deep copies held 3.0 MB, and five with a shared table held 0.001 MB.

Two honest limits sit on this result. In an earlier run, before we added the sleep, rebuilding 100 times took 0.12 seconds and deep copying took 0.55 on this machine. Copying a big object is not free, and a Prototype pays off only when making one is slower than copying one. And the table is shared here because we chose to override `__deepcopy__` and say so, which the Python page lists as the supported way to control copying.

The second result is the trap. Two *shallow* copies of the prototype shared the same `overrides` dictionary, so a change made to one showed up in the other. Two deep copies did not. A shallow copy of an object that contains a mutable object is a pair of aliases.

```text
 shallow copy              deep copy
 a --> [ table ]           a --> [ table' ]  (own copy)
 b --> [ table ]           b --> [ table'' ] (own copy)
 (a and b share it)        (nothing shared)
```

### 3.7 A real story: the two docs

The Python reference pages are the clearest account of both ideas as they work in a real language. The `copy` page says that the difference between shallow and deep copying "is only relevant for compound objects." It also notes that recursive objects "may cause a recursive loop," a problem deep copy handles with a table of what it has already copied. It gives no code or measurements and says nothing about the cost of copying.

The `dataclasses` page says `replace` "creates a new object of the same type as obj, replacing fields with values from changes," and that it calls the class's own `__init__`, so validation in `__post_init__` runs again. It does not say whether `replace` works on a `frozen=True` instance, and we did not test it, so we make no claim about that combination. For Python code, `replace` is the idiomatic cousin of Prototype for small immutable settings objects, since each variant is a new validated object and not a mutated copy.

### 3.8 What it costs

A classic Builder costs a second class that mirrors the first, with one method for each field, and the risk that the two drift apart. A keyword-only dataclass costs nothing beyond the dataclass and forbids positional calls on purpose. Prototype costs the discipline of deciding, for every attribute, whether a copy should share it or own it. A shallow copy that should have been deep corrupts quietly, and a deep copy that should have been shallow duplicates data you meant to share.

### 3.9 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| Many parameters of the same type | Keyword-only arguments | Names remove the swap |
| Settings must never change after creation | A frozen dataclass | Assignment raises an error |
| Parts arrive over time, and the object must be complete before use | A builder with a checking `build()` | Incomplete objects never get used |
| Many near-identical variants of a cheap object | A plain constructor call | Copying is not cheaper |
| Many variants of a slow-to-load object | Prototype, copying with a deliberate share | Pays the load once |
| Small immutable settings with a few changed fields | `dataclasses.replace` | New validated object per variant |

### 3.10 Common misconceptions

**"Builder means a class named SomethingBuilder."** The keyword-only dataclass solved the swap problem with no builder at all, in 10 statements against the builder's 19.

**"A builder makes bad objects impossible."** It stops incomplete ones. The values still have to be right, which is why `build()` checks the combination.

**"Copying is always cheaper than building."** Only when building is slower. The deep copy took about half the time of the slow rebuild and would lose to a fast one.

**"A copy is independent of its original."** A shallow copy shared its dictionary with its twin, and a change in one showed in the other.

### 3.11 What we traded away

We chose to name the parts and to check the whole before it exists, and gave up the one-line constructor call. In return, 28 swappable positions became 0 positional calls, 104 wasted connections became 0, and a slow load happened once. What we cannot tell you from toys is how many of your objects have eight parts or take a long time to build. Most do not, and for those the plain constructor is the right tool.

*Creating objects is half of design, and the other half is joining them: the next section starts the structural patterns with three that sit between pieces that were not built to fit, Adapter, Facade and Proxy.*

## 4. Structural Patterns I: Adapter, Facade and Proxy

### 4.1 The headache

The company pays its customers' invoices through an outside payment service. Four places in the code charge a card: the checkout page, the subscription renewal, the retry job for failed payments and the late-fee job. The service wants the amount in dollars as a decimal number, so each of the four places divides the cents by a hundred, and each does it in its own way. One writes `cents / 100`, one rounds first, one multiplies by `0.01`.

Months later a customer complains about a charge one cent short. Then another. Nobody can find the bug, because there is no single place to look. There are four, and they disagree.

Then the vendor is replaced. Its interface wants whole cents and returns an object where the old one returned a dictionary. All four places change at once, and each has to be checked all over again.

This is the first of three headaches in this section. The second is a checkout flow that needs five calls in the right order, repeated by three different programs. The third is an object that is slow to fetch, or expensive to build, or not for every caller to see. The three patterns that fix them look alike from the outside, since each puts a small object in front of another one, and the differences between them are the whole lesson.

### 4.2 Building the vocabulary

All three are **structural** patterns, the family from the last section's list that is about how objects are assembled into larger ones. The structural-patterns chapter intro on the MIT-hosted pattern reference sums them up in a line each, and we use its words. "An adapter makes one interface (the adaptee's) conform to another." A facade will "make a single object represent an entire subsystem." And "a proxy acts as a convenient surrogate or placeholder for another object." That page has no formal intents, so for the details we turn to the individual pages.

An **interface** is the set of calls an object accepts: their names, their arguments and what they return. The **Adapter** page gives the intent as "Convert the interface of a class into another interface clients expect" and says it "lets classes work together that couldn't otherwise because of incompatible interfaces." The thing being adapted is the *adaptee*. The page distinguishes a class adapter, which uses inheritance, from an object adapter, which holds the adaptee inside it. It says the object form "lets a single Adapter work with many Adaptees" and makes it "harder to override Adaptee behavior." We use the object form throughout, since it is also the one Python programs usually write.

The **Facade** page gives the intent as "Provide a unified interface to a set of interfaces in a subsystem," and adds that a facade "defines a higher-level interface that makes the subsystem easier to use." A *subsystem* is a group of objects that work together to do one job. Among its listed consequences, it "shields clients from subsystem components, thereby reducing the number of objects that clients deal with," it "promotes weak coupling between the subsystem and its clients," and it "doesn't prevent applications from using subsystem classes if they need to." The last of these is easy to overlook and we come back to it.

The **Proxy** page gives the intent as "Provide a surrogate or placeholder for another object to control access to it." It names four situations. A remote proxy "provides a local representative for an object in a different address space." A virtual proxy "creates expensive objects on demand." A protection proxy "controls access to the original object." A smart reference "is a replacement for a bare pointer that performs additional actions when an object is accessed." The consequence it opens with is "a level of indirection when accessing an object." All of these pages are write-ups with images for diagrams and C++ for code, and we have not read the diagrams.

The three are easy to mix up, and one question separates them: what happens to the interface?

| Pattern | Interface seen by the client | Number of objects behind it | Its job |
|---|---|---|---|
| Adapter | Different from the one behind it | One | Translate |
| Facade | New and simpler | Many | Simplify |
| Proxy | Identical to the one behind it | One | Control access |

### 4.3 What must it do?

An adapter must make the foreign interface look like ours and must get the details right, such as units, names and error cases, in one place. A facade must shrink what clients need to know, and must leave the rules of the job in one place too. A proxy must be invisible to the client in the one way that matters, so a caller cannot tell it from the real thing without asking, and it must do its extra work without changing the answers. We test each promise with a pretend system, and say so each time.

### 4.4 Experiment: one conversion, four versions

The two pretend vendors come first. Vendor A takes dollars as a decimal number and cuts the result to whole cents. That truncation is our design, standing in for a well-known property of decimal numbers in most languages: many cent amounts, such as 0.29, cannot be stored exactly, and cutting instead of rounding exposes the error. Vendor B takes whole cents and returns an object.

```python
# file: c24_s4_vendors.py
# Two pretend payment services with different interfaces.
from dataclasses import dataclass


def a_make_payment(amount, currency, source):
    """Vendor A: dollars as a float, cut to whole cents."""
    return {"ok": True, "charged_cents": int(amount * 100),
            "id": "A-1"}


@dataclass
class BCharge:
    status: str
    charge_id: str
    amount_minor: int


class BClient:
    """Vendor B: whole minor units (cents), an object result."""

    def create_charge(self, amount_minor, currency_code, card):
        return BCharge("succeeded", "B-1", amount_minor)
```

The direct design is four functions, each calling vendor A with its own conversion.

```python
# file: c24_s4_direct.py
import c24_s4_vendors as v


def checkout(cents, token):
    res = v.a_make_payment(cents / 100, "USD", token)
    return res["charged_cents"]


def renew_subscription(cents, token):
    res = v.a_make_payment(round(cents / 100, 2), "USD", token)
    return res["charged_cents"]


def retry_failed(cents, token):
    res = v.a_make_payment(cents * 0.01, "USD", token)
    return res["charged_cents"]


def charge_late_fee(cents, token):
    res = v.a_make_payment(cents / 100.0, "USD", token)
    return res["charged_cents"]
```

The adapter design speaks only in cents. `AdapterA` is where the conversion lives, written once, with a half-cent nudge so the vendor's truncation lands on the right cent. The four callers take the adapter as an argument.

```python
# file: c24_s4_adapter.py
from dataclasses import dataclass
import c24_s4_vendors as v


@dataclass
class Receipt:
    ok: bool
    cents: int
    ref: str


class AdapterA:                       # speaks our language
    def charge(self, cents, token):
        dollars = (cents + 0.5) / 100     # vendor truncates
        res = v.a_make_payment(dollars, "USD", token)
        return Receipt(res["ok"], res["charged_cents"],
                       res["id"])


def build():
    return AdapterA()


def checkout(gw, cents, token):
    return gw.charge(cents, token).cents


def renew_subscription(gw, cents, token):
    return gw.charge(cents, token).cents


def retry_failed(gw, cents, token):
    return gw.charge(cents, token).cents


def charge_late_fee(gw, cents, token):
    return gw.charge(cents, token).cents
```

The test charges every amount from 1 cent to $1,000.00 through each of the four direct call sites and through the adapter, and counts the amounts where what the vendor charged differs from what was asked.

```python
# file: c24_s4_convert.py
import c24_s4_vendors as v
import c24_s4_direct as d
import c24_s4_adapter as a

N = 100000                  # every amount up to $1,000
gw = a.build()
sites = {"checkout (c / 100)": d.checkout,
         "renew (round(c / 100, 2))": d.renew_subscription,
         "retry (c * 0.01)": d.retry_failed,
         "late fee (c / 100.0)": d.charge_late_fee}
print(f"{'call site':<28}wrong amount charged (of {N:,})")
for name, fn in sites.items():
    bad = sum(fn(c, "tok") != c for c in range(1, N + 1))
    print(f"{name:<28}{bad:>9,}")
bad = sum(a.checkout(gw, c, "tok") != c
          for c in range(1, N + 1))
print(f"{'through the adapter':<28}{bad:>9,}")
```

```text
call site                   wrong amount charged (of 100,000)
checkout (c / 100)              4,586
renew (round(c / 100, 2))       4,586
retry (c * 0.01)                1,418
late fee (c / 100.0)            4,586
through the adapter                 0
```

Three of the four direct call sites were wrong for 4,586 of the 100,000 amounts, and the one that multiplied by `0.01` was wrong for 1,418. Those are cases of one cent short, and a customer notices one of them. Through the adapter, every amount was charged correctly. The adapter did not remove the vendor's quirk. It moved the quirk into one function, where one test of 100,000 amounts could find it and one fix could cure it.

### 4.5 Experiment: replacing the vendor

The second test swaps vendor A for vendor B in both designs and counts how many definitions had to be edited, using Python's own syntax tree to compare the code before and after. For the adapter design, the new `AdapterB` is new code, which we do not count as an edit.

```python
# file: c24_s4_swap.py
import ast
import re
import types
import c24_s4_vendors as v


def defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def edited(before, after):
    b, a = defs(before), defs(after)
    return [n for n in b if b[n] != a[n]]


# Swap to vendor B in the direct design: new call, new result.
direct = open("c24_s4_direct.py").read()
new = re.sub(r'v\.a_make_payment\([^\n]*?, "USD", token\)',
             'v.BClient().create_charge(cents, "USD", token)',
             direct)
new = new.replace('res["charged_cents"]', "res.amount_minor")
hit = edited(direct, new)
mod = types.ModuleType("direct_b")
exec(new, mod.__dict__)
ok = all(getattr(mod, f)(1999, "t") == 1999 for f in hit)
print(f"direct design: {len(hit)} definitions edited")
print(f"   all still charge the right amount: {ok}")

# Swap to vendor B in the adapter design.
adapter = open("c24_s4_adapter.py").read()
ADAPTER_B = '''

class AdapterB:
    def charge(self, cents, token):
        res = v.BClient().create_charge(cents, "USD", token)
        return Receipt(res.status == "succeeded",
                       res.amount_minor, res.charge_id)
'''
new = adapter.replace("return AdapterA()", "return AdapterB()")
new += ADAPTER_B
hit = edited(adapter, new)
mod = types.ModuleType("adapter_b")
exec(new, mod.__dict__)
gw = mod.build()
ok = mod.checkout(gw, 1999, "t") == 1999
print(f"adapter design: {len(hit)} definition edited "
      f"({', '.join(hit)})")
print(f"   still charges the right amount: {ok}")
```

```text
direct design: 4 definitions edited
   all still charge the right amount: True
adapter design: 1 definition edited (build)
   still charges the right amount: True
```

The direct design needed 4 definitions edited, and all four still charged correctly afterwards. The adapter design needed 1, the `build` function that chooses the adapter, plus the new `AdapterB` class with the new conversion. Both swaps worked. With four call sites the difference is 4 against 1. With forty it would be 40 against 1, and the forty would be forty chances to get the conversion wrong again.

```text
 direct                         with an adapter
 checkout ----+                 checkout ----+
 renew -------+--> Vendor A     renew -------+--> Adapter --> A
 retry -------+                 retry -------+
 late fee ----+                 late fee ----+
```

### 4.6 Experiment: five calls in the right order

A checkout is more than a charge. The order has to reserve stock, charge the card, schedule shipping and send the confirmation, in that order. Our pretend subsystem has one small class for each of those, and each class writes to a shared log, so we can see what happened.

```python
# file: c24_s4_system.py
LOG = []                              # what happened, in order


class Inventory:
    def reserve(self, order):
        LOG.append(("reserve", order))


class Fraud:
    def check(self, order):
        LOG.append(("fraud", order))


class Payments:
    def charge(self, order):
        LOG.append(("charge", order))


class Shipping:
    def schedule(self, order):
        LOG.append(("ship", order))


class Mailer:
    def confirm(self, order):
        LOG.append(("mail", order))
```

Three programs place orders: the web checkout, the mobile API and an admin tool. In the direct design each repeats the four calls.

```python
# file: c24_s4_clients.py
from c24_s4_system import (Inventory, Payments, Shipping,
                           Mailer)

inv, pay = Inventory(), Payments()
ship, mail = Shipping(), Mailer()


def web_checkout(order):
    inv.reserve(order)
    pay.charge(order)
    ship.schedule(order)
    mail.confirm(order)


def mobile_api(order):
    inv.reserve(order)
    pay.charge(order)
    ship.schedule(order)
    mail.confirm(order)


def admin_tool(order):
    inv.reserve(order)
    pay.charge(order)
    ship.schedule(order)
    mail.confirm(order)
```

In the facade design a class called `OrderDesk` makes the calls in order, and each program makes one call to it.

```python
# file: c24_s4_facade.py
from c24_s4_system import (Inventory, Payments, Shipping,
                           Mailer)


class OrderDesk:                      # the facade
    def __init__(self):
        self.inv, self.pay = Inventory(), Payments()
        self.ship, self.mail = Shipping(), Mailer()

    def place(self, order):
        self.inv.reserve(order)
        self.pay.charge(order)
        self.ship.schedule(order)
        self.mail.confirm(order)


desk = OrderDesk()


def web_checkout(order):
    desk.place(order)


def mobile_api(order):
    desk.place(order)


def admin_tool(order):
    desk.place(order)
```

Now a new rule arrives: every order must pass a fraud check right after the stock is reserved. The ticket, which is our device here, names only the web checkout, as real tickets often do. The test applies the smallest edit that satisfies the ticket to each design, then places 1,000 orders spread randomly across the three programs, and counts orders that were charged without a fraud check.

```python
# file: c24_s4_fraud.py
import ast
import random
import types
import c24_s4_system as sysmod

# New rule: every order must pass the fraud check before the
# charge. The ticket names only the web checkout.
NEW = "    fraud.check(order)\n"
IMP = "Inventory, Payments"
IMP2 = "Fraud, Inventory,\n                           Payments"


def edit_clients(src):
    src = src.replace(IMP, IMP2)
    src = src.replace("inv, pay = ",
                      "fraud = Fraud()\ninv, pay = ")
    parts = src.split("def ")
    for i, part in enumerate(parts):
        if part.startswith("web_checkout"):
            parts[i] = part.replace(
                "    inv.reserve(order)\n",
                "    inv.reserve(order)\n" + NEW)
    return "def ".join(parts)


def edit_facade(src):
    src = src.replace(IMP, IMP2)
    src = src.replace("        self.inv, self.pay =",
                      "        self.fraud = Fraud()\n"
                      "        self.inv, self.pay =")
    return src.replace("        self.inv.reserve(order)\n",
                       "        self.inv.reserve(order)\n"
                       "        self.fraud.check(order)\n")


def edited(before, after):
    def defs(s):
        kinds = (ast.FunctionDef, ast.ClassDef)
        return {n.name: ast.dump(n) for n in ast.parse(s).body
                if isinstance(n, kinds)}
    b, a = defs(before), defs(after)
    return [n for n in b if b[n] != a.get(n)]


random.seed(6)
CASES = (("direct", "c24_s4_clients.py", edit_clients),
         ("facade", "c24_s4_facade.py", edit_facade))
for label, path, edit in CASES:
    before = open(path).read()
    after = edit(before)
    mod = types.ModuleType(label)
    exec(after, mod.__dict__)
    sysmod.LOG.clear()
    clients = [mod.web_checkout, mod.mobile_api, mod.admin_tool]
    for n in range(1000):
        random.choice(clients)(n)
    charged = {o for what, o in sysmod.LOG if what == "charge"}
    checked = {o for what, o in sysmod.LOG if what == "fraud"}
    print(f"{label}: edited {edited(before, after)}")
    print(f"   charged without the fraud check: "
          f"{len(charged - checked)} of 1000")
```

```text
direct: edited ['web_checkout']
   charged without the fraud check: 672 of 1000
facade: edited ['OrderDesk']
   charged without the fraud check: 0 of 1000
```

In the direct design, the web checkout was fixed and the other two were not, so 672 of the 1,000 orders went through without a fraud check. In the facade design the one edit was in `OrderDesk`, and the number was 0. Counting calls into the subsystem, the direct design had 12 in the clients, 4 in each of 3 programs, and the facade design had 3, each of them `desk.place(order)`.

The facade held the rule only because every program went through it. The page's third consequence applies here: a facade does not prevent anyone from using the subsystem classes directly, and a program that imports `Payments` and calls `charge` itself skips the check as before. The pattern simplifies the usual path. It does not enforce it.

### 4.7 Experiment: a proxy that remembers

A proxy has the same interface as the real object, so we start with the real object, a `Store` that counts how often it is asked.

```python
# file: c24_s4_store.py
class Store:
    """The real object. It counts how often it is asked."""

    def __init__(self, n):
        self.data = {i: f"v0-{i}" for i in range(n)}
        self.calls = 0

    def fetch(self, key):
        self.calls += 1
        return self.data[key]

    def update(self, key, value):
        self.data[key] = value
```

A caching proxy stands in front of it with the same `fetch` and `update`, and keeps the answers it has seen. The test makes 1,000 steps over 50 keys, a few of them hot, and about 1 in 10 steps is a write, which is our assumption. It counts calls that reached the real store and reads that returned an out-of-date value. We run it with no proxy, a plain caching proxy, a proxy that drops its copy when a write passes through it, two proxies whose copies expire after a number of calls (20 and 5, where one call is one tick of the proxy's own counter), and Python's `functools.lru_cache` wrapped around the store's `fetch`.

```python
# file: c24_s4_cache.py
import functools
import random
from c24_s4_store import Store


class CachingProxy:
    """Same fetch/update as Store; remembers answers."""

    def __init__(self, real, ttl=None):
        self.real, self.ttl = real, ttl
        self.seen = {}                # key -> (value, tick)
        self.tick = 0

    def fetch(self, key):
        self.tick += 1
        hit = self.seen.get(key)
        fresh = hit and (self.ttl is None
                         or self.tick - hit[1] <= self.ttl)
        if fresh:
            return hit[0]
        value = self.real.fetch(key)
        self.seen[key] = (value, self.tick)
        return value

    def update(self, key, value):
        self.real.update(key, value)  # note: cache not told


class ForgetfulProxy(CachingProxy):
    """Drops its copy when a write passes through it."""

    def update(self, key, value):
        self.seen.pop(key, None)
        self.real.update(key, value)


def workload(seed=11):
    """1,000 steps over 50 keys, about 1 in 10 is a write."""
    rng = random.Random(seed)
    keys = list(range(50))
    weights = [1 / (k + 1) for k in keys]     # a few hot keys
    steps = []
    for n in range(1000):
        key = rng.choices(keys, weights)[0]
        kind = "w" if rng.random() < 0.1 else "r"
        steps.append((kind, key, n))
    return steps


def run(make):
    store = Store(50)
    front = make(store)
    stale = reads = 0
    for kind, key, n in workload():
        if kind == "w":
            front.update(key, f"v{n}-{key}")
        else:
            reads += 1
            stale += front.fetch(key) != store.data[key]
    return store.calls, reads, stale


def lru(store):
    class Front:
        update = staticmethod(store.update)

    cached = functools.lru_cache(maxsize=128)(store.fetch)
    Front.fetch = staticmethod(cached)
    return Front


for label, make in (
        ("no proxy", lambda s: s),
        ("caching proxy", CachingProxy),
        ("proxy, drops on write", ForgetfulProxy),
        ("proxy, ttl=20", lambda s: CachingProxy(s, ttl=20)),
        ("proxy, ttl=5", lambda s: CachingProxy(s, ttl=5)),
        ("functools.lru_cache", lru)):
    calls, reads, stale = run(make)
    print(f"{label:21} backend calls {calls:4}"
          f"  reads {reads}  stale {stale}")
```

```text
no proxy              backend calls  901  reads 901  stale 0
caching proxy         backend calls   50  reads 901  stale 613
proxy, drops on write backend calls  131  reads 901  stale 0
proxy, ttl=20         backend calls  475  reads 901  stale 54
proxy, ttl=5          backend calls  679  reads 901  stale 10
functools.lru_cache   backend calls   50  reads 901  stale 613
```

Without a proxy the store was asked 901 times, once per read. The plain caching proxy asked it 50 times, once per key, and in return 613 of the 901 reads returned a stale value: the proxy kept giving out the old answer after the store had changed. That is two out of three reads wrong, bought with 851 saved calls. Dropping the copy on each write brought stale reads to 0 and the store calls to 131, since each write forces one fresh read. The expiring copies sat in between: 475 calls and 54 stale reads for the 20-tick limit, 679 calls and 10 stale for the 5-tick limit. Less staleness always cost more calls.

`functools.lru_cache` produced exactly the numbers of the plain caching proxy, 50 calls and 613 stale reads. That is no coincidence. It is the same pattern written as a decorator, and the same weakness. The Python documentation describes it as a "memoizing callable that saves up to the maxsize most recent calls," useful "when an expensive or I/O-bound function is periodically called with the same arguments," and warns that "it doesn't make sense to cache functions with side-effects." Its `cache_clear()` is described as "clearing or invalidating the cache," but it clears everything. The proxy that drops a single key on a write could do something the decorator cannot do alone, because it sees the writes.

### 4.8 Experiment: the other two proxies

The page names a virtual proxy that "creates expensive objects on demand." We test it on a list screen. A `Document` reads its body from storage in its constructor. A `LazyDocument` has the same attributes and reads the body only when someone first asks for it. The screen builds 200 documents, shows their titles, and then the user opens 7 of them, three of them twice. The numbers 200 and 7 are ours.

```python
# file: c24_s4_lazy.py
import random

LOADS = []                    # every body load, in order


def load_body(doc_id):
    LOADS.append(doc_id)      # stands in for a slow read
    return f"body of document {doc_id}"


class Document:
    def __init__(self, doc_id):
        self.doc_id = doc_id
        self.title = f"Document {doc_id}"
        self.body = load_body(doc_id)         # eager


class LazyDocument:
    def __init__(self, doc_id):
        self.doc_id = doc_id
        self.title = f"Document {doc_id}"
        self._body = None

    @property
    def body(self):
        if self._body is None:
            self._body = load_body(self.doc_id)
        return self._body


def session(make, seed=4):
    LOADS.clear()
    docs = [make(i) for i in range(200)]
    titles = [d.title for d in docs]   # list screen: titles
    rng = random.Random(seed)
    opened = rng.sample(docs, 7)          # user opens 7 (ours)
    for d in opened + opened[:3]:         # three opened twice
        d.body
    return len(titles), len(LOADS)


for label, make in (("eager", Document),
                    ("lazy proxy", LazyDocument)):
    shown, loads = session(make)
    print(f"{label:11} titles shown {shown}"
          f"  body loads {loads}")
```

```text
eager       titles shown 200  body loads 200
lazy proxy  titles shown 200  body loads 7
```

The eager version loaded 200 bodies to show 200 titles. The lazy proxy loaded 7, and the three repeat visits cost nothing, because the body is remembered once loaded.

The protection proxy checks who is asking before passing the call along. The role is fixed when the proxy is made, so its `fetch(key)` keeps the real interface and the client cannot tell the difference. The test makes 1,000 requests, and about 1 in 5 comes from a guest, which is our assumption.

```python
# file: c24_s4_guard.py
import random
from c24_s4_store import Store


class Denied(Exception):
    pass


class GuardProxy:
    """Same fetch(key) as Store. The caller's role is fixed
    when the proxy is made, so the interface does not change."""

    def __init__(self, real, role, allowed, tally):
        self.real, self.role = real, role
        self.allowed, self.tally = allowed, tally

    def fetch(self, key):
        if self.role not in self.allowed:
            self.tally["blocked"] += 1
            raise Denied(self.role)
        return self.real.fetch(key)


rng = random.Random(8)
store = Store(50)
tally = {"blocked": 0}
ALLOWED = {"staff", "admin"}
served = 0
for n in range(1000):
    role = rng.choice(["staff", "admin", "staff", "admin",
                       "guest"])
    front = GuardProxy(store, role, ALLOWED, tally)
    try:
        front.fetch(rng.randrange(50))
        served += 1
    except Denied:
        pass
print(f"requests 1000  served {served}  "
      f"blocked {tally['blocked']}  "
      f"backend calls {store.calls}")
```

```text
requests 1000  served 813  blocked 187  backend calls 813
```

Of 1,000 requests, 813 were served and 187 were stopped, and the store was called exactly 813 times. The refused requests never touched the real object. That is the whole value of the proxy: the check sits in front of the object, not inside it.

### 4.9 A real story: the standard library

Two Python library pages show these ideas at work, and we give our reading of them, since neither page uses the pattern names. The `shutil` page says the module "offers a number of high-level operations on files and collections of files," in particular "functions are provided which support file copying and removal," and for "operations on individual files" it points to the `os` module. We read that as facade-like, a short call for a job that would otherwise take several. The page does not say that `shutil` is built on `os`, and we do not claim it.

The `io` page describes `TextIOWrapper` as "a buffered text stream providing higher-level access to a BufferedIOBase buffered binary stream." Text I/O "expects and produces `str` objects," while for binary I/O "No encoding, decoding, or newline translation is performed." That reads like an adapter in the pattern's sense: one side speaks bytes, the other speaks strings, and the wrapper translates between them. The conversion lives in one class, and every caller that wants text benefits. We make no claim about how it is built inside, which the page does not say.

### 4.10 What it costs

Every one of the three adds a layer, and a layer is one more place to look when something goes wrong, one more call in a stack trace and one more class to keep in step with the thing behind it. An adapter must grow when the vendor adds a feature the rest of the code wants, or the vendor's features stay out of reach. A facade that collects every use case becomes a large class that knows everything, which is the opposite of what we wanted. A proxy has the cost our cache run showed: it holds a copy, and the copy goes out of date. In our run, 613 stale reads was the price of 851 saved calls.

### 4.11 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A foreign interface, used in several places | Adapter | One conversion, one place to test |
| A job that takes several calls in a fixed order | Facade | One call, one place for the rule |
| Same interface, extra work before or after the call | Proxy | Callers do not change |
| A function result that is safe to reuse | `functools.lru_cache` | The proxy idea in one line |
| An expensive part that is rarely needed | Lazy proxy | Pay for the 7, not the 200 |
| Callers who must not reach the object | Protection proxy | Refused before the real call |
| Callers who must not skip a rule | Move the rule into the object itself | A facade can be bypassed |

### 4.12 Common misconceptions

**"An adapter and a facade are the same thing."** An adapter converts one interface into the one a client expects and has one object behind it. A facade offers a simpler interface to many objects.

**"A facade hides the subsystem."** It shortens the usual path. In the run above, nothing prevented a caller from skipping it, and the page itself says it "doesn't prevent applications from using subsystem classes."

**"A proxy is just a cache."** A cache was one of our three proxies. The lazy one saved 193 loads and the guard stopped 187 requests, and neither remembers answers for reuse.

**"A cache is free speed."** It was fast and 613 reads in 901 were wrong, until we made it forget on writes.

### 4.13 What we traded away

We chose to put a small object between the code and what it depends on, and gave up the directness of calling it straight. In return, 4 scattered conversions became 1, a vendor swap went from 4 edits to 1, 672 unchecked orders became 0, and 200 loads became 7. What toys cannot tell you is how many of your call sites really repeat the same sequence, and how fast your data changes. Those two numbers decide whether a facade or a cache earns its keep.

*All three of these put one object in front of another and left the front object's job simple; the next section adds the structural patterns that stack, nest and share objects, starting with Decorator, which wraps an object to add behavior while keeping its interface.*

## 5. Structural Patterns II: Decorator, Composite, Bridge and Flyweight

### 5.1 The headache

A notification sender starts as one class with one method, `send`. Then the requests come in. Someone wants every message logged. Someone else wants a retry when the network drops. A third team wants a timestamp on the front. Marketing wants logging and a timestamp but no retries, because a retry would send a promotion twice.

Each request is reasonable. The trouble is the combinations. Three features can be switched on or off independently, which makes eight senders, and somebody has to write the seven that are not the plain one.

The other three patterns in this section start from similar small headaches. A folder contains files and other folders, and every operation on it, such as total size or file count, needs a branch for each kind of thing it might meet. Messages come in three kinds and go out over three channels, and the classes for the pairs multiply. A text editor holds a hundred thousand character objects and runs out of memory long before it runs out of text.

### 5.2 Building the vocabulary

All four are structural patterns again, and the Decorator page's intent is where we begin: "Attach additional responsibilities to an object dynamically." It adds that "Decorators provide a flexible alternative to subclassing for extending functionality." A **decorator** in this sense is an object that wraps another object with the *same* interface, does some extra work before or after passing each call along, and so can be stacked. The page says to use it "to add responsibilities to individual objects dynamically and transparently, that is, without affecting other objects," and "for responsibilities that can be withdrawn." Its listed benefits are that "responsibilities can be added and removed at run-time simply by attaching and detaching them," and that it avoids feature-laden classes high up in the hierarchy, a "pay-as-you-go approach." It lists two liabilities as well. "A decorator and its component aren't identical," so "you shouldn't rely on object identity when you use decorators." And a system built this way has "lots of little objects" and "can be hard to learn and debug."

Python borrowed the name for a language feature. Its glossary defines a **decorator** as "a function returning another function, usually applied as a function transformation using the `@wrapper` syntax," and says the syntax "is merely syntactic sugar": the two definitions it shows, one with `@staticmethod` above the function and one ending in `f = staticmethod(f)`, "are semantically equivalent." The pattern and the syntax are cousins. The pattern wraps an object, and the syntax wraps a function or a class. Applied to a function, the syntax is the pattern's idea in its shortest form, which is our reading, since the glossary does not mention the pattern.

The Composite page gives the intent as "Compose objects into tree structures to represent part-whole hierarchies," and adds that "Composite lets clients treat individual objects and compositions of objects uniformly." A **tree** here means things that can contain other things, which can contain further things, as folders contain files and folders. A **leaf** is a thing that contains nothing, such as a file. A **composite** is a thing that contains others, such as a folder. The pattern's whole point is that both answer to the same calls. The page says to use it when you "want clients to be able to ignore the difference between compositions of objects and individual objects." Among the consequences it lists is that the design "can be overly general," so that limiting which components a composite may hold takes run-time checks. That sentence paraphrases the page's list, and it is not a quotation.

The Bridge page gives the intent as "Decouple an abstraction from its implementation so that the two can vary independently." We use it for a **bridge** between two families of classes that change for different reasons. One side is the *abstraction*, the thing callers talk to, such as a message. The other is the *implementation*, the thing that does the low-level work, such as a delivery channel. The abstraction holds a reference to an implementation and passes the work across it, and that reference is the bridge. The page lists as consequences that "an implementation is not bound permanently to an interface," that it can be chosen at run time, and that the two hierarchies can be extended on their own. The neighbor it gets confused with is Adapter, and the difference is mostly timing, which is our wording and not the page's: an adapter reconciles two interfaces that already exist and do not match, and a bridge is a design choice made early so that two hierarchies need never match.

The Flyweight page gives the intent as "Use sharing to support large numbers of fine-grained objects efficiently." Its central idea is a split of each object's data into two kinds. "Intrinsic state is stored in the flyweight; it consists of information that's independent of the flyweight's context," so it can be shared. "Extrinsic state depends on and varies with the flyweight's context and therefore can't be shared," and clients supply it when needed. A **flyweight** is the shared object that holds only the intrinsic part. In a document, the font and glyph of a letter are intrinsic, and its position on the page is extrinsic. The page's conditions include "the application doesn't depend on object identity," because shared objects make identity tests come out true for things that are conceptually distinct.

The four pages are write-ups of the book's patterns, with GIF diagrams that we have not read and C++ code. A short table separates the neighbors that are easiest to confuse.

| Pattern | Same interface as what it holds? | How many things behind it | Its job |
|---|---|---|---|
| Decorator | Yes | One | Add behavior |
| Composite | Yes | Many, in a tree | Treat one and many alike |
| Bridge | No, two hierarchies | One chosen implementation | Let two families vary apart |
| Flyweight | Not the point | Shared by many users | Save memory |

The Proxy from the last section also has the same interface as the thing it holds. We rely on the pages' own intents to tell them apart: a proxy controls access to the object, and a decorator adds responsibilities to it.

### 5.3 What must it do?

A decorator must be stackable in any order we choose and must not change what the wrapped object returns, apart from its extra work. A composite must make the tree uniform, so that a new kind of node costs one new class and not a visit to every operation. A bridge must let a new abstraction or a new implementation be added without writing a class for every pairing. A flyweight must cut memory while every object still behaves as if it owned its data. Each experiment checks the promise and then looks for the price.

### 5.4 Experiment: eight senders or three wrappers

We write the sender with the three features as subclasses first. There are seven classes beyond the plain `Sender`, each one a combination, and the combinations that include retries repeat the retry loop. The `Sender` can be told to fail its first few calls, which gives retries something to do. In every version the order is fixed: log outermost, then retry, then stamp.

```python
# file: c24_s5_sub.py
LOG = []                              # what the features did


class Sender:
    def __init__(self, fail_first=0):
        self.left = fail_first        # fail this many calls
        self.calls = 0

    def send(self, msg):
        self.calls += 1
        if self.left > 0:
            self.left -= 1
            raise IOError("down")
        return "sent:" + msg


class Log(Sender):
    def send(self, msg):
        LOG.append("log:" + msg)
        return super().send(msg)


class Retry(Sender):
    def send(self, msg):
        for attempt in range(3):
            try:
                return super().send(msg)
            except IOError:
                if attempt == 2:
                    raise


class Stamp(Sender):
    def send(self, msg):
        return super().send("[t]" + msg)


class LogRetry(Retry):
    def send(self, msg):
        LOG.append("log:" + msg)
        return super().send(msg)


class LogStamp(Stamp):
    def send(self, msg):
        LOG.append("log:" + msg)
        return super().send(msg)


class RetryStamp(Stamp):
    def send(self, msg):
        for attempt in range(3):
            try:
                return super().send(msg)
            except IOError:
                if attempt == 2:
                    raise


class LogRetryStamp(RetryStamp):
    def send(self, msg):
        LOG.append("log:" + msg)
        return super().send(msg)
```

Now the same features as three decorators. They are ordinary Python functions, each taking a `send` function and returning another one. We also include a fourth, `logged_no_wraps`, that forgets one standard line, for a reason that shows up soon.

```python
# file: c24_s5_deco.py
import functools
import c24_s5_sub as base

LOG = base.LOG


def logged(send):
    @functools.wraps(send)
    def wrapper(msg):
        LOG.append("log:" + msg)
        return send(msg)
    return wrapper


def retried(send):
    @functools.wraps(send)
    def wrapper(msg):
        for attempt in range(3):
            try:
                return send(msg)
            except IOError:
                if attempt == 2:
                    raise
    return wrapper


def stamped(send):
    @functools.wraps(send)
    def wrapper(msg):
        return send("[t]" + msg)
    return wrapper


def logged_no_wraps(send):            # forgets functools.wraps
    def wrapper(msg):
        LOG.append("log:" + msg)
        return send(msg)
    return wrapper
```

The test builds all 8 combinations both ways, runs each against a sender that fails its first call, and compares the result and the log of each pair. Then it prints how many subclasses the hand-written approach would need for more features. For 4 to 6 features that column is the formula 2^n - 1, which counts the combinations, and we did not write those classes.

```python
# file: c24_s5_deco_test.py
import ast
from itertools import product
import c24_s5_sub as s
import c24_s5_deco as d

LOG = s.LOG
SUB = {(0, 0, 0): s.Sender, (1, 0, 0): s.Log,
       (0, 1, 0): s.Retry, (0, 0, 1): s.Stamp,
       (1, 1, 0): s.LogRetry, (1, 0, 1): s.LogStamp,
       (0, 1, 1): s.RetryStamp, (1, 1, 1): s.LogRetryStamp}


def stack(obj, log, retry, stamp):
    send = obj.send
    if stamp:
        send = d.stamped(send)        # innermost
    if retry:
        send = d.retried(send)
    if log:
        send = d.logged(send)         # outermost
    return send


def outcome(send):
    LOG.clear()
    try:
        res = send("hi")
    except IOError:
        res = "error"
    return res, tuple(LOG)


same = 0
for combo in product((0, 1), repeat=3):
    a = outcome(SUB[combo](fail_first=1).send)
    b = outcome(stack(s.Sender(fail_first=1), *combo))
    same += a == b
print(f"3 features: {same} of 8 combinations behave the same")

tree = ast.parse(open("c24_s5_sub.py").read())
n_cls = sum(isinstance(n, ast.ClassDef) for n in tree.body) - 1
tree2 = ast.parse(open("c24_s5_deco.py").read())
n_dec = sum(getattr(n, "name", "") in
            ("logged", "retried", "stamped")
            for n in tree2.body)
print(f"classes beyond Sender: {n_cls}; decorators: {n_dec}")
print("features   subclass classes   decorators")
for n in range(1, 7):
    print(f"{n:^8}{2 ** n - 1:>13}{n:>14}")

# Order matters: where does the log sit relative to retry?
for label, order in (("log outside retry", (True, False)),
                     ("retry outside log", (False, True))):
    base_send = s.Sender(fail_first=2)
    LOG.clear()
    if order[0]:
        send = d.logged(d.retried(base_send.send))
    else:
        send = d.retried(d.logged(base_send.send))
    res = send("hi")
    print(f"{label}: {len(LOG)} log lines, "
          f"{base_send.calls} real calls, result {res}")

# Identity and names
obj = s.Sender()
w1 = d.logged(obj.send)
w2 = d.logged_no_wraps(obj.send)
print("wrapper is original:", w1 is obj.send)
print("name with wraps:   ", w1.__name__)
print("name without wraps:", w2.__name__)
print("isinstance(class wrapper, Sender): ", end="")


class Wrap:                           # a class-form decorator
    def __init__(self, inner):
        self.inner = inner

    def send(self, msg):
        return self.inner.send(msg)


print(isinstance(Wrap(obj), s.Sender))
```

```text
3 features: 8 of 8 combinations behave the same
classes beyond Sender: 7; decorators: 3
features   subclass classes   decorators
   1                1             1
   2                3             2
   3                7             3
   4               15             4
   5               31             5
   6               63             6
log outside retry: 1 log lines, 3 real calls, result sent:hi
retry outside log: 3 log lines, 3 real calls, result sent:hi
wrapper is original: False
name with wraps:    send
name without wraps: wrapper
isinstance(class wrapper, Sender): False
```

All 8 combinations behaved the same in both designs. The subclass design took 7 classes and the decorator design took 3 functions. The table's growth is the real point. At six features the combination count is 63 classes against 6 decorators, and each new feature doubles the first number and adds one to the second.

The page's "pay-as-you-go" phrase shows up here in a small way. A caller who wants only logging pays for logging.

### 5.5 Experiment: order, and what a wrapper is not

Stacking has one more question the subclass design had already answered in its names: in which order? We run the same pair of wrappers both ways round, against a sender that fails twice before it works. In the first stack the log sits outside the retry, and in the second the retry sits outside the log.

Both stacks made 3 real calls to the sender and both returned `sent:hi`. The first wrote 1 log line, and the second wrote 3. Neither is wrong. The first answers "how many messages did we try to send" and the second answers "how many attempts did the network see." The order is a decision, and in a subclass design it is buried in a class name. In a decorator stack it is visible in the line that builds the stack, and easy to get backwards.

The last lines of the output are the page's two liabilities, observed. The wrapper is not the original object: `wrapper is original` printed `False`. And the name changed unless we asked for it not to: with `functools.wraps` the wrapped function still reported its name as `send`, and without it, `wrapper`. That is an observation from this run, and we did not read the `functools` page for it. A debugger or a log line that prints names would show `wrapper` all the way down. A class-form decorator was also not an instance of the class it wrapped, so a check such as `isinstance(x, Sender)` would fail on it, which is the identity warning in a form you may actually meet.

### 5.6 Experiment: one tree, three operations

A folder tree has three operations: total size in bytes, number of files and the list of names that end in a given extension. In the composite design, files and folders are both classes with the same three methods, so a folder asks its children and adds up the answers.

```python
# file: c24_s5_tree.py
class File:
    def __init__(self, name, size):
        self.name, self.bytes = name, size

    def size(self):
        return self.bytes

    def count(self):
        return 1

    def find(self, ext):
        return [self.name] if self.name.endswith(ext) else []


class Folder:
    def __init__(self, name, kids=()):
        self.name, self.kids = name, list(kids)

    def size(self):
        return sum(k.size() for k in self.kids)

    def count(self):
        return sum(k.count() for k in self.kids)

    def find(self, ext):
        return [n for k in self.kids for n in k.find(ext)]
```

The branching design has plain data and three functions, each of which checks whether it has a file or a folder.

```python
# file: c24_s5_branch.py
class File:
    def __init__(self, name, size):
        self.name, self.bytes = name, size


class Folder:
    def __init__(self, name, kids=()):
        self.name, self.kids = name, list(kids)


def size(n):
    if isinstance(n, File):
        return n.bytes
    return sum(size(k) for k in n.kids)


def count(n):
    if isinstance(n, File):
        return 1
    return sum(count(k) for k in n.kids)


def find(n, ext):
    if isinstance(n, File):
        return [n.name] if n.name.endswith(ext) else []
    return [x for k in n.kids for x in find(k, ext)]
```

The test builds the same random tree in both designs and compares the answers. Then a new kind of node arrives, a link that counts for nothing and holds nothing. In the branching design each function needs a new branch, and we apply those edits automatically and count them. We also try the case where the author updates two functions and forgets the third. In the composite design the link is one new class, written out in full in the test, with the same three methods.

```python
# file: c24_s5_comp.py
import ast
import random
import sys
import types
import c24_s5_tree as t
import c24_s5_branch as b


def make(mod, rng, depth=0):
    """Same random tree in either design."""
    kids = []
    for i in range(rng.randint(2, 5)):
        if depth < 4 and rng.random() < 0.5:
            kids.append(make(mod, rng, depth + 1))
        else:
            ext = rng.choice([".py", ".md", ".txt"])
            kids.append(mod.File(f"f{depth}{i}{ext}",
                                 rng.randint(1, 900)))
    return mod.Folder(f"d{depth}", kids)


ta = make(t, random.Random(5))
tb = make(b, random.Random(5))
print("files:", ta.count(), b.count(tb), "| bytes:",
      ta.size(), b.size(tb), "| .py:",
      len(ta.find(".py")), len(b.find(tb, ".py")))

# A new kind of node: a link counts for nothing.
LINK_CLASS = '''

class Link:
    def __init__(self, name):
        self.name = name
'''
HEAD = "    if isinstance(n, File):\n"
ZERO = {"size": "0", "count": "0", "find": "[]"}


def patch(src, ops):
    for op in ops:
        i = src.index(f"def {op}(")
        j = src.index(HEAD, i)
        src = (src[:j] + "    if isinstance(n, Link):\n"
               f"        return {ZERO[op]}\n" + src[j:])
    return src + LINK_CLASS


def defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


old = open("c24_s5_branch.py").read()
new = patch(old, ["size", "count", "find"])
before, after = defs(old), defs(new)
edited = [n for n in before if before[n] != after[n]]
print("branching design, new node kind:")
print(f"  {len(edited)} functions edited: {', '.join(edited)}")

part = patch(old, ["size", "count"])      # one op forgotten
mod = types.ModuleType("part")
exec(part, mod.__dict__)
tree = mod.Folder("top", [mod.File("a.py", 5), mod.Link("l")])
for name, call in (("size", lambda: mod.size(tree)),
                   ("count", lambda: mod.count(tree)),
                   ("find", lambda: mod.find(tree, ".py"))):
    try:
        print(f"  {name}: {call()}")
    except AttributeError as e:
        print(f"  {name}: crashes ({e})")

# Composite design: a new class, no existing code touched.
LINK_NODE = '''
class Link:
    def __init__(self, name):
        self.name = name

    def size(self):
        return 0

    def count(self):
        return 0

    def find(self, ext):
        return []
'''
src = open("c24_s5_tree.py").read()
mod = types.ModuleType("comp")
exec(src + LINK_NODE, mod.__dict__)
same = defs(src)
now = defs(src + LINK_NODE)
print("composite design, new node kind:")
print(f"  {sum(same[n] != now[n] for n in same)} existing "
      "definitions edited, 1 class added")
tree = mod.Folder("top", [mod.File("a.py", 5), mod.Link("l")])
print("  size, count, find:", tree.size(), tree.count(),
      tree.find(".py"))

# The cost: a recursive structure can be too deep to walk.
deep = t.File("end", 1)
for i in range(2000):
    deep = t.Folder(f"d{i}", [deep])
try:
    deep.size()
    print("depth 2000: ok")
except RecursionError:
    print("depth 2000: RecursionError (limit",
          sys.getrecursionlimit(), ")")
```

```text
files: 33 33 | bytes: 13847 13847 | .py: 13 13
branching design, new node kind:
  3 functions edited: size, count, find
  size: 5
  count: 1
  find: crashes ('Link' object has no attribute 'kids')
composite design, new node kind:
  0 existing definitions edited, 1 class added
  size, count, find: 5 1 ['a.py']
depth 2000: RecursionError (limit 1000 )
```

Both designs agreed on a tree of 33 files: the same sizes, counts and matches. When the link arrived, the branching design needed 3 existing functions edited, and the forgotten one, `find`, crashed on the first link it met, because a link has no `kids`. The composite design needed 0 existing definitions edited and 1 class added, and it answered correctly the first time.

The last test is the cost. A folder nested 2,000 deep raised `RecursionError`, because Python's default limit on nested calls was 1,000. Real directory trees are rarely that deep, but a structure built from user input can be, and a composite's operations are recursive unless you write them otherwise.

```text
 Folder "top"
 |-- File "a.py"        size()  --> 5
 |-- Folder "src"       size()  --> sum of its children
 |   |-- File "b.py"    size()  --> 7
 |   `-- Link "l"       size()  --> 0
 caller: top.size()  -- the same call on a leaf or a folder
```

### 5.7 Experiment: nine classes or six

A message has a kind and a channel. We have three kinds, urgent, receipt and digest, and three channels, email, SMS and Slack. The subclass design writes one class for every pair, nine in all.

```python
# file: c24_s5_msg_sub.py
class UrgentEmail:
    def send(self, text):
        return "email|URGENT: " + text


class UrgentSms:
    def send(self, text):
        return "sms|URGENT: " + text


class UrgentSlack:
    def send(self, text):
        return "slack|URGENT: " + text


class ReceiptEmail:
    def send(self, text):
        return "email|Receipt: " + text


class ReceiptSms:
    def send(self, text):
        return "sms|Receipt: " + text


class ReceiptSlack:
    def send(self, text):
        return "slack|Receipt: " + text


class DigestEmail:
    def send(self, text):
        return "email|Digest: " + text


class DigestSms:
    def send(self, text):
        return "sms|Digest: " + text


class DigestSlack:
    def send(self, text):
        return "slack|Digest: " + text
```

In the bridge design the channels are one family and the kinds another. A message holds a channel and passes its text across.

```python
# file: c24_s5_msg_bridge.py
class Email:                    # the "implementation" side
    def deliver(self, body):
        return "email|" + body


class Sms:
    def deliver(self, body):
        return "sms|" + body


class Slack:
    def deliver(self, body):
        return "slack|" + body


class Message:                  # the "abstraction" side
    def __init__(self, channel):
        self.channel = channel  # the bridge

    def send(self, text):
        return self.channel.deliver(self.prefix + text)


class Urgent(Message):
    prefix = "URGENT: "


class Receipt(Message):
    prefix = "Receipt: "


class Digest(Message):
    prefix = "Digest: "
```

Two later requests are written out in full as the next file. First a push channel, then a promotional message kind. For the subclass design, a new channel needs one class per kind and a new kind needs one class per channel. For the bridge design each needs one class.

```python
# file: c24_s5_msg_changes.py
# Two later requests: a Push channel, then a Promo message.
SUB_PUSH = '''

class UrgentPush:
    def send(self, text):
        return "push|URGENT: " + text


class ReceiptPush:
    def send(self, text):
        return "push|Receipt: " + text


class DigestPush:
    def send(self, text):
        return "push|Digest: " + text
'''
SUB_PROMO = '''

class PromoEmail:
    def send(self, text):
        return "email|Promo: " + text


class PromoSms:
    def send(self, text):
        return "sms|Promo: " + text


class PromoSlack:
    def send(self, text):
        return "slack|Promo: " + text


class PromoPush:
    def send(self, text):
        return "push|Promo: " + text
'''
BRIDGE_PUSH = '''

class Push:
    def deliver(self, body):
        return "push|" + body
'''
BRIDGE_PROMO = '''

class Promo(Message):
    prefix = "Promo: "
'''
```

The test counts classes in each design after each change, with the bridge design's shared `Message` base counted, and checks that every kind and channel pairing produces the same text in both designs.

```python
# file: c24_s5_msg_test.py
import ast
import c24_s5_msg_changes as c

sub = open("c24_s5_msg_sub.py").read()
bri = open("c24_s5_msg_bridge.py").read()
KINDS = ["Urgent", "Receipt", "Digest"]
CHANS = ["Email", "Sms", "Slack"]


def classes(src):
    return sum(isinstance(n, ast.ClassDef)
               for n in ast.parse(src).body)


def agree(sub_src, bri_src, kinds, chans):
    a, b = {}, {}
    exec(sub_src, a)
    exec(bri_src, b)
    ok = 0
    for k in kinds:
        for ch in chans:
            old = a[k + ch]().send("hi")
            new = b[k](b[ch]()).send("hi")
            ok += old == new
    return ok, len(kinds) * len(chans)


def row(label, s, b, kinds, chans):
    ok, n = agree(s, b, kinds, chans)
    print(f"{label:<22}{classes(s):>8}{classes(b):>8}"
          f"   {ok} of {n} agree")


print(f"{'':<22}{'subclass':>8}{'bridge':>8}")
row("3 kinds x 3 channels", sub, bri, KINDS, CHANS)
sub2, bri2 = sub + c.SUB_PUSH, bri + c.BRIDGE_PUSH
CHANS2 = CHANS + ["Push"]
row("+ Push channel", sub2, bri2, KINDS, CHANS2)
sub3, bri3 = sub2 + c.SUB_PROMO, bri2 + c.BRIDGE_PROMO
row("+ Promo message", sub3, bri3, KINDS + ["Promo"], CHANS2)
```

```text
                      subclass  bridge
3 kinds x 3 channels         9       7   9 of 9 agree
+ Push channel              12       8   12 of 12 agree
+ Promo message             16       9   16 of 16 agree
```

Every pairing agreed. At 3 kinds and 3 channels the subclass design had 9 classes and the bridge design 7, which is only a small win. After the push channel it was 12 against 8, and after the promo kind it was 16 against 9. Each step added 3 or 4 classes to the first design and 1 to the second. The break-even point depends on how many pairings you really have: with two kinds and two channels there is nothing to bridge.

```text
 subclasses: kinds x channels      bridge: kinds + channels
 Urgent  Receipt  Digest  Promo      Urgent -+      +- Email
   x                                 Receipt-+-----+- Sms
 Email Sms Slack Push                Digest -+      +- Slack
 = 16 classes                        Promo --+      +- Push
                                     = 9 classes
```

### 5.8 Experiment: a hundred thousand characters

A document holds 100,000 characters, each with a position, a glyph, a font name, a size and a bold flag. There are 29 glyphs and about one character in ten is bold, which are our choices. The font name comes from a function that builds a fresh string each time, as if it had been read from a file, so that equal names are not already shared by accident.

The test builds the same text four ways. The first keeps everything in each object, in an ordinary Python class. The second uses `__slots__`, a declaration the Python glossary describes as one "that saves memory by pre-declaring space for instance attributes and eliminating instance dictionaries." The third adds `sys.intern` for the font name, so equal names share one string. The fourth is the Flyweight: a `Style` object holds the glyph, font, size and bold flag, a factory hands out one `Style` for each combination of glyph and bold, and each character keeps only its position and a reference to its style. Memory is measured with Python's `tracemalloc` on this machine, and the numbers will differ on yours.

```python
# file: c24_s5_fly.py
import random
import sys
import tracemalloc

N = 100000
GLYPHS = "abcdefghijklmnopqrstuvwxyz .,"        # 29 glyphs


def font_name():
    """A font name as if read from a file: a new str each."""
    return "".join(["Liberation", " ", "Serif"])


class Char:                      # each object owns its style
    def __init__(self, x, y, glyph, bold):
        self.x, self.y, self.glyph = x, y, glyph
        self.font, self.size, self.bold = font_name(), 11, bold


class SlotChar:                       # same, without a __dict__
    __slots__ = ("x", "y", "glyph", "font", "size", "bold")

    def __init__(self, x, y, glyph, bold):
        self.x, self.y, self.glyph = x, y, glyph
        self.font, self.size, self.bold = font_name(), 11, bold


class Style:                          # the shared part
    __slots__ = ("glyph", "font", "size", "bold")

    def __init__(self, glyph, bold):
        self.glyph, self.bold = glyph, bold
        self.font, self.size = sys.intern(font_name()), 11


class InternedChar(SlotChar):         # slots + one shared name
    def __init__(self, x, y, glyph, bold):
        super().__init__(x, y, glyph, bold)
        self.font = sys.intern(self.font)


class StyleFactory:                   # hands out shared styles
    def __init__(self):
        self.pool = {}

    def get(self, glyph, bold):
        key = (glyph, bold)
        if key not in self.pool:
            self.pool[key] = Style(glyph, bold)
        return self.pool[key]


class FlyChar:                        # only what varies
    __slots__ = ("x", "y", "style")

    def __init__(self, x, y, style):
        self.x, self.y, self.style = x, y, style


def text(seed=3):
    rng = random.Random(seed)
    return [(i % 80, i // 80, rng.choice(GLYPHS),
             rng.random() < 0.1) for i in range(N)]


def measure(build):
    data = text()
    tracemalloc.start()
    objs = build(data)
    mb = tracemalloc.get_traced_memory()[0] / 1e6
    tracemalloc.stop()
    return mb, objs


fac = StyleFactory()


def fly(data):
    return [FlyChar(x, y, fac.get(g, b)) for x, y, g, b in data]


designs = (
    ("one dict object each", lambda d: [Char(*r) for r in d]),
    ("with __slots__", lambda d: [SlotChar(*r) for r in d]),
    ("slots + shared name", lambda d: [InternedChar(*r)
                                       for r in d]),
    ("flyweight styles", fly))
for label, build in designs:
    mb, objs = measure(build)
    print(f"{label:<22}{mb:>6.1f} MB for {N:,} characters")
print("shared styles in the pool:", len(fac.pool))

a, b = objs[0], objs[1]
c = next(o for o in objs[1:] if o.style is a.style)
print("two characters, same style object:",
      a.style is c.style, "| same position:",
      (a.x, a.y) == (c.x, c.y))

# The trap: change one character's style, change them all.
a.style.size = 20
changed = sum(o.style.size == 20 for o in objs)
print(f"set size 20 on one character: {changed:,} characters"
      " now have size 20")
```

```text
one dict object each    18.5 MB for 100,000 characters
with __slots__          14.5 MB for 100,000 characters
slots + shared name     10.4 MB for 100,000 characters
flyweight styles         6.4 MB for 100,000 characters
shared styles in the pool: 58
two characters, same style object: True | same position: False
set size 20 on one character: 3,147 characters now have size 20
```

The plain objects took 18.5 MB. `__slots__` brought that to 14.5 MB, sharing the font name to 10.4 MB, and the flyweight to 6.4 MB. The pool held 58 styles, which is 29 glyphs times two for bold. The flyweight design kept about a third of the original memory, and each of the three steps gave up roughly 4 MB.

The last two lines of the output are the trap, and the Flyweight page names it in its remark on identity. Two characters that shared a style held the same `Style` object, so `a.style is c.style` was `True` for characters that are plainly different. And when we set the size to 20 on one character's style, 3,147 characters changed with it. The shared object is shared by every one of them, so a flyweight has to be treated as unchangeable. Changing it is a bug.

### 5.9 A real story: three corners of the standard library

The Python documentation shows these ideas in several places, and none of its pages use the pattern names, so what follows is our reading. The glossary entry for decorators says the `@` syntax is "merely syntactic sugar" for assigning `f = staticmethod(f)`. That is the Decorator in its shortest form, a function that takes a function and returns one with the same calling convention. It does not remove the page's "lots of little objects" worry, since our run showed the wrapper keeps its own name unless `functools.wraps` is used.

The same glossary entry for `__slots__` says the technique is "somewhat tricky to get right and is best reserved for rare cases where there are large numbers of instances in a memory-critical application." That is the case our experiment built, and its saving was real, 4 MB of 18.5.

The `sys.intern` entry is closest to Flyweight in spirit. It describes entering a string "in the table of 'interned' strings" and returning "the interned string – which is *string* itself or a copy," useful because dictionary lookups "can be done by a pointer compare instead of a string compare." It notes that "the names used in Python programs are automatically interned," and also that "interned strings are not immortal; you must keep a reference to the return value of `intern()` around to benefit from it." So the language shares small strings for you, and when you need it for strings you built yourself, you have to ask, and keep a reference. The pages say nothing about how much memory interning saves, and ours is one measurement on one machine.

### 5.10 What it costs

A decorator costs identity and a clear stack trace, and every wrapper adds a call. Order becomes a choice that can be wrong, and our run showed 1 log line against 3 from the same two wrappers. A composite costs a uniform interface that may be too wide, since a file now has to answer `find` even though it can hold nothing, and recursion that can run out of stack. A bridge costs a second hierarchy and an indirection for every call, and it only pays when both sides really do vary. A flyweight costs the discipline of passing extrinsic state in from outside and never changing shared state, and the memory it saves is only the memory that was duplicated.

### 5.11 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| Optional features that combine freely | Decorators, or function decorators in Python | n wrappers, not 2^n - 1 classes |
| A feature that must run in a known order | A decorator stack, with the order written down | The order is visible at the line that builds it |
| A tree where leaves and branches answer the same calls | Composite | A new node type is one new class |
| Very deep or user-built trees | Composite with an explicit loop | Recursion has a depth limit |
| Two families that both keep growing | Bridge | m + n classes, not m x n |
| One family with two members | Plain classes | There is no multiplication to avoid |
| Huge numbers of objects with repeated data | Flyweight, after `__slots__` | Shared state is paid for once |
| Repeated strings you built yourself | `sys.intern` | The standard library already offers it |

### 5.12 Common misconceptions

**"Python's `@decorator` is the Decorator pattern."** They are related. The syntax wraps a function, and the pattern wraps an object of some class. The glossary calls the syntax sugar for reassigning a name.

**"The order of decorators doesn't matter."** The same two wrappers wrote 1 log line one way and 3 the other.

**"Composite is only for file systems."** It is for anything shaped like a tree whose parts answer to the same calls. The folder example is the easiest one to read.

**"A bridge is an adapter drawn differently."** An adapter reconciles two interfaces that already exist. A bridge is chosen on purpose so two families never have to match. This is our wording.

**"Flyweight is a cache."** A cache remembers answers to save work. A flyweight shares objects to save space, and it only works if they are never changed. In our run, one change to a shared style reached 3,147 characters.

### 5.13 What we traded away

We chose to build behavior from small parts that wrap, nest, pair up and share, and gave up the plain directness of one class that does its whole job. In return, 7 combination classes became 3 wrappers, a new node type needed 0 edits instead of 3, a new channel or kind cost 1 class instead of 3 or 4, and 18.5 MB became 6.4 MB. What we cannot say from toys is how many of your classes really come in combinations, how deep your trees go, or whether your objects repeat their data. If they do not, the plain class is better than any of these.

*These four shape objects after they exist, and the third family is about what they do together at run time: the next section starts the behavioral patterns with three that choose or change behavior, Strategy, State and Template Method.*

## 6. Behavioral Patterns I: Strategy, State and Template Method

### 6.1 The headache

A support script removes duplicate customer ids from a list. It works on a list of two hundred and then someone feeds it a list of six thousand and it takes a noticeable moment. A colleague replaces the loop with a faster one, and the next night a job that passed lists of lists, which the faster version cannot handle, fails.

On another screen an order object has a field called `status`, and four operations check it before they act: pay, ship, deliver and cancel. Each one begins with the same question, "what status am I in?", and each answers it in its own `if`.

In a third corner three people write three importers for three file formats. All three must open the source, validate the rows, store them and close the source whatever happens. Each wrote that flow by hand.

Behavior that varies is the common thread. In the first it varies by the caller's choice, in the second by the object's own history, and in the third it varies in the middle of a flow that has to stay the same at both ends. Behavioral patterns are about exactly this: who decides what happens, and when. The three here are the three answers.

### 6.2 Building the vocabulary

A **behavioral pattern** is one about how objects divide a job between them and how behavior gets chosen or changed. The MIT-hosted pattern pages give each of ours an intent line, and we use their words. The diagrams on those pages are images that we have not read, and their code is C++.

**Strategy.** The intent is "Define a family of algorithms, encapsulate each one, and make them interchangeable," so that the algorithm can "vary independently from clients that use it." A **strategy** is one such interchangeable algorithm, and the object that uses it is the **context**. The page lists among its benefits "a choice of implementations," which includes "different time and space trade-offs," and "strategies eliminate conditional statements." Among the drawbacks it lists "clients must be aware of different Strategies," "communication overhead between Strategy and Context" and an "increased number of objects." We met Strategy in the first section as a function passed in. Here we test the page's claim about trade-offs.

**State.** The intent is "Allow an object to alter its behavior when its internal state changes. The object will appear to change its class." A **state object** is an object that represents one situation the main object can be in, such as "paid," and holds the behavior for that situation. The page gives two reasons to use it: behavior that "depends on its state, and it must change its behavior at run-time," and operations that contain "large multipart conditionals" keyed on state, which "often repeat across several operations." It lists three consequences. State "localizes state-specific behavior and partitions behavior for different states," so adding states means adding subclasses and not editing scattered conditionals. It "makes transitions explicit." And state objects "can be shared" when they hold no data of their own.

**Template Method.** The intent is "Define the skeleton of an algorithm in an operation, deferring some steps to subclasses." The page says to use it "to implement the invariant parts of an algorithm once and leave it up to subclasses" to supply the rest. It names three kinds of step: *primitive operations*, which are "abstract operations" that subclasses must override; *hook operations*, which "provide default behavior that subclasses can extend if necessary" and often do nothing by default; and the idea it calls the Hollywood principle, "Don't call us, we'll call you," meaning the base class calls the subclass and never the other way round.

Strategy and State have almost the same shape, a context that hands work to a replaceable object, and the difference lies in who does the replacing. A strategy is chosen from outside and stays put, and a state replaces itself as things happen. That is our wording, but it follows from the two intents. Template Method looks different, since it uses inheritance and puts the fixed part in the parent, where Strategy puts it in the context and varies by composition.

```text
 Strategy             State              Template Method
 caller picks         object moves       parent fixes the
                      itself             order
 ctx --> [ algo A ]   ctx --> [ Paid ]   run():
 ctx --> [ algo B ]   ctx --> [ Sent ]     step1()  sub fills
 (caller swaps)       (state swaps)        step2()  sub fills
                                           cleanup() fixed
```

### 6.3 What must it do?

A strategy must be interchangeable, so any strategy can stand where another stood. We test whether that is true. A state design must keep every legal transition and refuse every illegal one, and make the next change cheaper, which we count. A template must guarantee the part that has to be the same everywhere, here the cleanup, and still leave room to vary the rest.

### 6.4 Experiment: three ways to drop duplicates

Dropping duplicates from a list can be done by scanning the output list for each item, by remembering what has been seen in a set, or by sorting and keeping one of each run of equal items. The three have the same signature. We pick one at run time with a dictionary of functions, which is the Strategy in Python's short form.

```python
# file: c24_s6_dedupe.py
# Three ways to drop duplicates. Same job, same signature.


def by_scan(items):
    out = []
    for x in items:
        if x not in out:              # looks through the list
            out.append(x)
    return out


def by_set(items):
    seen, out = set(), []
    for x in items:
        if x not in seen:             # one hash lookup
            seen.add(x)
            out.append(x)
    return out


def by_sort(items):
    out = []
    for x in sorted(items):           # equal items sit together
        if not out or out[-1] != x:
            out.append(x)
    return out


STRATEGIES = {"scan": by_scan, "set": by_set, "sort": by_sort}


def dedupe(items, strategy):          # the context
    return STRATEGIES[strategy](items)
```

The test checks that the three agree, measures time and peak memory at three sizes with `tracemalloc`, and feeds each strategy three kinds of input.

```python
# file: c24_s6_dedupe_test.py
import random
import time
import tracemalloc
from c24_s6_dedupe import dedupe, STRATEGIES

rng = random.Random(9)
sample = [rng.randrange(50) for _ in range(300)]
res = {s: dedupe(sample, s) for s in STRATEGIES}
print("same items:", all(sorted(r) == sorted(res["set"])
                         for r in res.values()))
print("same order as scan:",
      {s: r == res["scan"] for s, r in res.items()})


def cost(strategy, n):
    data = [rng.randrange(n // 2) for _ in range(n)]
    tracemalloc.start()
    t0 = time.perf_counter()
    dedupe(data, strategy)
    secs = time.perf_counter() - t0
    peak = tracemalloc.get_traced_memory()[1] / 1e3
    tracemalloc.stop()
    return secs * 1000, peak


print(f"{'n':>8}  {'strategy':<9}{'ms':>9}{'peak KB':>10}")
for n in (200, 2000, 6000):
    for s in ("scan", "set", "sort"):
        ms, kb = cost(s, n)
        print(f"{n:>8}  {s:<9}{ms:>9.2f}{kb:>10.1f}")

# The strategies do not accept the same inputs.
CASES = {"numbers": [3, 1, 3, 2],
         "lists (unhashable)": [[1], [2], [1]],
         "mixed types": [1, "a", 1]}
print()
print(f"{'input':<22}" + "".join(f"{s:<8}" for s in STRATEGIES))
for name, data in CASES.items():
    row = []
    for s in STRATEGIES:
        try:
            dedupe(data, s)
            row.append("ok")
        except TypeError:
            row.append("error")
    print(f"{name:<22}" + "".join(f"{r:<8}" for r in row))
```

```text
same items: True
same order as scan: {'scan': True, 'set': True, 'sort': False}
       n  strategy        ms   peak KB
     200  scan          0.07       0.8
     200  set           0.02      11.1
     200  sort          0.03       2.4
    2000  scan          4.21       6.9
    2000  set           0.34      43.7
    2000  sort          0.32      24.0
    6000  scan         40.11      23.1
    6000  set           0.37     174.1
    6000  sort          1.05      72.0

input                 scan    set     sort    
numbers               ok      ok      ok      
lists (unhashable)    ok      error   ok      
mixed types           ok      ok      error   
```

The timings are one run on this machine and will differ on yours. The three strategies found the same items in the sample, but the sorting one returned them in a different order from the other two, so they are interchangeable for a set of ids and not for a list that keeps first-seen order. The measured trade-off is the page's "different time and space trade-offs" in numbers. At 6,000 items the scan took 40.11 ms and the set 0.37 ms, about a hundred times faster, and the scan peaked at 23.1 KB of memory against the set's 174.1 KB, about seven and a half times less. At 200 items, memory was the only thing the scan had going for it.

The last table is the drawback the page lists as "clients must be aware of different Strategies." The set strategy raised an error on lists, which cannot be hashed, and the sorting strategy raised one on a mixed list of a number and a string, which cannot be ordered. The scan took everything. Three functions with one signature were not three functions with one contract, and the person choosing needs to know the difference. Passing the choice around as a function does not remove that knowledge. It only moves it into the line that picks one.

### 6.5 Experiment: an order that knows where it is

The order has five statuses and four operations. The rules are a small table: `pay` moves new to paid, `ship` moves paid to shipped, `deliver` moves shipped to delivered, and `cancel` moves new or paid to cancelled. Everything else is refused with an error. We write it two ways. The if form is four functions, each testing the status.

```python
# file: c24_s6_order_if.py
class Illegal(Exception):
    pass


class Order:
    def __init__(self):
        self.status = "new"


def pay(o):
    if o.status == "new":
        o.status = "paid"
    else:
        raise Illegal(f"pay when {o.status}")


def ship(o):
    if o.status == "paid":
        o.status = "shipped"
    else:
        raise Illegal(f"ship when {o.status}")


def deliver(o):
    if o.status == "shipped":
        o.status = "delivered"
    else:
        raise Illegal(f"deliver when {o.status}")


def cancel(o):
    if o.status in ("new", "paid"):
        o.status = "cancelled"
    else:
        raise Illegal(f"cancel when {o.status}")
```

The state form has one class per status, a base class that refuses everything, and an `Order` that hands each call to its current state.

```python
# file: c24_s6_order_state.py
class Illegal(Exception):
    pass


class State:
    name = "?"

    def pay(self, o):
        raise Illegal(f"pay when {self.name}")

    def ship(self, o):
        raise Illegal(f"ship when {self.name}")

    def deliver(self, o):
        raise Illegal(f"deliver when {self.name}")

    def cancel(self, o):
        raise Illegal(f"cancel when {self.name}")


class New(State):
    name = "new"

    def pay(self, o):
        o.state = Paid()

    def cancel(self, o):
        o.state = Cancelled()


class Paid(State):
    name = "paid"

    def ship(self, o):
        o.state = Shipped()

    def cancel(self, o):
        o.state = Cancelled()


class Shipped(State):
    name = "shipped"

    def deliver(self, o):
        o.state = Delivered()


class Delivered(State):
    name = "delivered"


class Cancelled(State):
    name = "cancelled"


class Order:
    def __init__(self):
        self.state = New()

    @property
    def status(self):
        return self.state.name

    def pay(self):
        self.state.pay(self)

    def ship(self):
        self.state.ship(self)

    def deliver(self):
        self.state.deliver(self)

    def cancel(self):
        self.state.cancel(self)
```

The test runs 1,000 random sequences of 10 operations through both designs and an independent version of the rules table, and compares what status each one ends each step in. Then it applies two changes to each design. Change A adds a state: cancelling a paid order now lands in a new `refunded` status that allows nothing. Change B adds an operation: a delivered order can be given back. It counts the existing definitions that had to be edited, using Python's syntax tree, and checks the changed versions still run.

```python
# file: c24_s6_order_test.py
import ast
import random
import types
import c24_s6_order_if as a
import c24_s6_order_state as b

OPS = ["pay", "ship", "deliver", "cancel"]
RULES = {("new", "pay"): "paid", ("paid", "ship"): "shipped",
         ("shipped", "deliver"): "delivered",
         ("new", "cancel"): "cancelled",
         ("paid", "cancel"): "cancelled"}      # the spec table


def run_if(ops):
    o, seen = a.Order(), []
    for op in ops:
        try:
            getattr(a, op)(o)
        except a.Illegal:
            pass
        seen.append(o.status)
    return seen


def run_state(ops):
    o, seen = b.Order(), []
    for op in ops:
        try:
            getattr(o, op)()
        except b.Illegal:
            pass
        seen.append(o.status)
    return seen


def oracle(ops):
    status, seen = "new", []
    for op in ops:
        status = RULES.get((status, op), status)
        seen.append(status)
    return seen


rng = random.Random(1)
agree = 0
for _ in range(1000):
    ops = [rng.choice(OPS) for _ in range(10)]
    agree += run_if(ops) == run_state(ops) == oracle(ops)
print(f"1,000 random sequences: {agree} agree with the table")


def stmts(path):
    tree = ast.parse(open(path).read())
    return sum(isinstance(n, ast.stmt) for n in ast.walk(tree))


print("statements, if form:   ", stmts("c24_s6_order_if.py"))
print("statements, state form:", stmts("c24_s6_order_state.py"))


def defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))}


def edits(old, new):
    d0, d1 = defs(old), defs(new)
    return [n for n in d0 if d0[n] != d1[n]]


if_src = open("c24_s6_order_if.py").read()
st_src = open("c24_s6_order_state.py").read()

# Change A: a new state. Cancelling a paid order now lands
# in "refunded", which allows nothing further.
if_a = if_src.replace('''    if o.status in ("new", "paid"):
        o.status = "cancelled"''', '''    if o.status == "new":
        o.status = "cancelled"
    elif o.status == "paid":
        o.status = "refunded"''')
st_a = st_src.replace('''    def ship(self, o):
        o.state = Shipped()

    def cancel(self, o):
        o.state = Cancelled()''', '''    def ship(self, o):
        o.state = Shipped()

    def cancel(self, o):
        o.state = Refunded()''') + '''

class Refunded(State):
    name = "refunded"
'''
print("change A, a new state 'refunded':")
print("  if form edits:", edits(if_src, if_a))
print("  state form edits:", edits(st_src, st_a),
      "+ 1 class")

# Change B: a new operation. Returns are allowed once delivered.
if_b = if_src + '''

def give_back(o):
    if o.status == "delivered":
        o.status = "returned"
    else:
        raise Illegal(f"give_back when {o.status}")
'''
st_b = st_src.replace('''    def cancel(self, o):
        raise Illegal(f"cancel when {self.name}")
''', '''    def cancel(self, o):
        raise Illegal(f"cancel when {self.name}")

    def give_back(self, o):
        raise Illegal(f"give_back when {self.name}")
''', 1).replace('''class Delivered(State):
    name = "delivered"
''', '''class Delivered(State):
    name = "delivered"

    def give_back(self, o):
        o.state = Returned()


class Returned(State):
    name = "returned"
''').replace('''    def cancel(self):
        self.state.cancel(self)''', '''    def cancel(self):
        self.state.cancel(self)

    def give_back(self):
        self.state.give_back(self)''')
print("change B, a new operation 'give_back':")
print("  if form edits:", edits(if_src, if_b),
      "+ 1 function")
print("  state form edits:", edits(st_src, st_b),
      "+ 1 class")

# Do the changed versions still work?
ns = {}
exec(if_a, ns)
o = ns["Order"]()
ns["pay"](o)
ns["cancel"](o)
ns2 = {}
exec(st_a, ns2)
o2 = ns2["Order"]()
o2.pay()
o2.cancel()
print("A works:", o.status, o2.status)
ns, ns2 = {}, {}
exec(if_b, ns)
exec(st_b, ns2)
o, o2 = ns["Order"](), ns2["Order"]()
for f in (ns["pay"], ns["ship"], ns["deliver"],
          ns["give_back"]):
    f(o)
for name in ("pay", "ship", "deliver", "give_back"):
    getattr(o2, name)()
print("B works:", o.status, o2.status)
```

```text
1,000 random sequences: 1000 agree with the table
statements, if form:    21
statements, state form: 45
change A, a new state 'refunded':
  if form edits: ['cancel']
  state form edits: ['Paid'] + 1 class
change B, a new operation 'give_back':
  if form edits: [] + 1 function
  state form edits: ['State', 'Delivered', 'Order'] + 1 class
A works: refunded refunded
B works: returned returned
```

All 1,000 sequences agreed with the table in both designs. The size gap is the first result, and it is the opposite of what the pattern's reputation suggests: the if form has 21 statements and the state form 45. At five statuses and four operations the pattern costs more than twice the code.

Then the two changes cut in opposite directions. For the new state, the if form edited one function, `cancel`, and the state form edited one class, `Paid`, and added one. That is a tie. For the new operation the if form edited nothing and added one function, while the state form edited three existing definitions, the `State` base class, `Delivered` and `Order`, and added one class. The state form is organized by status, so a new status is local and a new operation touches everything. The if form is organized by operation, so it is the other way round.

That is the trade the page describes with its first consequence, "localizes state-specific behavior," with the cost that it spreads each operation across every state. The page says the pattern pays off when conditionals "often repeat across several operations." In our toy each operation tests status once and does almost nothing, so there was little to localize. A state with a dozen behaviors of its own, such as what the screen shows, which buttons are enabled and what a timer does, would shift the result. We did not build that, and the result above does not predict it.

### 6.6 Experiment: three importers and one skeleton

Every import must open its source, check the rows, store them and close the source, even when a row is bad. Our pretend source counts how many are open at a moment, so a missed close shows up as a count that does not return to zero. We planted two defects of our own in the hand-written versions, since real teams write these by hand. The csv importer forgets to close when validation fails, and the api importer closes only on failure, which means every successful run leaks. The json importer is correct.

```python
# file: c24_s6_pipes.py
OPEN = {"files": 0}                   # resources open right now


def open_source():
    OPEN["files"] += 1


def close_source():
    OPEN["files"] -= 1


class Bad(Exception):
    pass


# Three importers by three people, each with its own flow.
# Planted by us: csv never closes on failure, api only does.
def import_csv(rows):
    open_source()
    for r in rows:
        if r < 0:
            raise Bad(r)              # forgot to close
    close_source()
    return len(rows)


def import_json(rows):
    open_source()
    try:
        for r in rows:
            if r < 0:
                raise Bad(r)
        return len(rows)
    finally:
        close_source()


def import_api(rows):
    open_source()
    try:
        for r in rows:
            if r < 0:
                raise Bad(r)
        return len(rows)
    except Bad:
        close_source()
        raise
```

The Template Method version puts the flow in a base class. `run` opens the source, validates, stores and closes in a `finally` block. `validate` is a hook with a default, and `store` is the step each subclass fills in. The same file has the function form, where the changing step is passed in as an argument.

```python
# file: c24_s6_tmplmeth.py
from c24_s6_pipes import open_source, close_source, Bad


class Importer:
    def run(self, rows):          # the template: keep it
        open_source()
        try:
            self.validate(rows)
            return self.store(rows)
        finally:
            close_source()        # the skeleton owns cleanup

    def validate(self, rows):     # a hook, with a default
        for r in rows:
            if r < 0:
                raise Bad(r)

    def store(self, rows):        # a primitive: fill it in
        raise NotImplementedError


class CsvImporter(Importer):
    def store(self, rows):
        return len(rows)


class JsonImporter(Importer):
    def store(self, rows):
        return len(rows)


class ApiImporter(Importer):
    def store(self, rows):
        return len(rows)


def run_pipeline(store, rows):        # the function form
    open_source()
    try:
        for r in rows:
            if r < 0:
                raise Bad(r)
        return store(rows)
    finally:
        close_source()
```

The test runs each importer on 1,000 batches, in which about one in ten, our assumption, contains a bad row, and prints how many sources were left open at the end. It also tries a subclass that overrides `run` itself and forgets the `finally`.

```python
# file: c24_s6_pipes_test.py
import random
import c24_s6_pipes as p
import c24_s6_tmplmeth as t


def leaks(call, n=1000):
    p.OPEN["files"] = 0
    rng = random.Random(2)
    for _ in range(n):
        rows = [1, 2, 3]
        if rng.random() < 0.1:    # ours: 1 batch in 10 fails
            rows.append(-1)
        try:
            call(rows)
        except p.Bad:
            pass
    return p.OPEN["files"]


for name, fn in (("csv", p.import_csv), ("json", p.import_json),
                 ("api", p.import_api)):
    print(f"hand-written {name:<5} left open: {leaks(fn):>3}")
for cls in (t.CsvImporter, t.JsonImporter, t.ApiImporter):
    print(f"template {cls.__name__:<13} left open: "
          f"{leaks(cls().run):>3}")
print("function form      left open:",
      leaks(lambda r: t.run_pipeline(len, r)))


class Broken(t.CsvImporter):          # overrides the template
    def run(self, rows):
        t.open_source()
        self.validate(rows)       # a failure skips the close
        out = self.store(rows)
        t.close_source()
        return out


print("subclass that overrides run left open:",
      leaks(Broken().run))
```

```text
hand-written csv   left open:  90
hand-written json  left open:   0
hand-written api   left open: 910
template CsvImporter   left open:   0
template JsonImporter  left open:   0
template ApiImporter   left open:   0
function form      left open: 0
subclass that overrides run left open: 90
```

The hand-written csv importer left 90 sources open and the api importer 910, and the json importer, written correctly, left none. All three template subclasses left none and so did the function form, because the one `finally` lives in the one place. The last line is the price. A subclass that overrides `run` takes the guarantee with it, and the 90 leaks came back. The pattern's promise depends on subclasses leaving the template alone, which Python does not enforce at run time. The page's phrase for the aim is "to control subclasses extensions", and in Python that is held by convention and code review.

### 6.7 A real run: unittest

The standard library's test framework is a Template Method that most Python programmers use without a pattern name. Its documentation says `setUp` is "Method called to prepare the test fixture" and that "the default implementation does nothing," which is a hook in the page's sense. For `tearDown`, it says the method "is called even if the test method raised an exception" and "will only be called if the `setUp()` succeeds, regardless of the outcome of the test method." The framework owns the order, and the test author fills in the steps.

We checked that claim by running it. The file has three tests. One passes, one fails on purpose, and in the third `setUp` itself raises an error.

```python
# file: c24_s6_unit.py
import unittest

CALLS = {"setUp": 0, "tearDown": 0}


class Demo(unittest.TestCase):
    def setUp(self):
        CALLS["setUp"] += 1
        if self._testMethodName == "test_c_setup_breaks":
            raise RuntimeError("setUp failed")

    def tearDown(self):
        CALLS["tearDown"] += 1

    def test_a_passes(self):
        pass

    def test_b_fails(self):
        self.fail("on purpose")

    def test_c_setup_breaks(self):
        pass


suite = unittest.defaultTestLoader.loadTestsFromTestCase(Demo)
result = unittest.TestResult()
suite.run(result)
print("tests run:", result.testsRun,
      "| failures:", len(result.failures),
      "| errors:", len(result.errors))
print("setUp calls:", CALLS["setUp"],
      "| tearDown calls:", CALLS["tearDown"])
```

```text
tests run: 3 | failures: 1 | errors: 1
setUp calls: 3 | tearDown calls: 2
```

Three tests ran, with one failure and one error. `setUp` ran 3 times and `tearDown` ran 2 times, because it was skipped for the test whose `setUp` failed, as the documentation says. This is the importer's guarantee in a framework: cleanup happens, and the framework decides when.

### 6.8 A real story: a key function and a skeleton

Two Python pages show the patterns in the language itself, and neither uses the pattern names, so what follows is our reading. The documentation for `sorted` says that `key` "specifies a function of one argument that is used to extract a comparison key from each element." The sorting algorithm stays fixed, and the part that varies is a function handed in by the caller. That is a Strategy with no class in sight, and it matches what the first section found. The same entry says the built-in is "guaranteed to be stable," which is a contract that every caller can rely on without knowing the algorithm. Our dedupe experiment showed what happens when strategies do not share that kind of contract.

The `unittest` pages, quoted above, are the Template Method case. They document the skeleton through its steps, and the guarantee about `tearDown` is the invariant the pattern exists to protect. The pages do not say the pattern's name, and the base-class code was not read.

### 6.9 What it costs

Strategy costs knowledge on the caller's side: in our run, three functions looked the same and accepted different inputs, and the caller had to know. State costs code, which here was 45 statements against 21, and it moves cost from adding states to adding operations. Template Method costs the freedom of subclasses and depends on their goodwill, which the overriding subclass showed in 90 leaks. All three cost indirection, since the behavior you want to read is in another object.

### 6.10 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| One step varies and the caller knows which | A function argument | The shortest Strategy |
| Variants differ in what they accept | A strategy table plus a note on each contract | Callers need to know the difference |
| Several states, each with a lot of its own behavior | State objects | Each status is read in one place |
| Few states, little behavior | An if or a transition table | State cost 2x the code here |
| New operations arrive more often than new states | The if form | New operations touched nothing |
| New states arrive more often than new operations | State objects | New states stayed local |
| A flow must always end the same way | Template Method, or a function with `finally` | The guarantee lives in one place |
| Subclasses cannot be trusted to leave the order alone | The function form | There is no `run` to override |

### 6.11 Common misconceptions

**"Strategy and State are the same pattern."** They share a shape. A strategy is picked from outside and stays, and a state moves itself.

**"Strategies are interchangeable by definition."** The sorting strategy changed the order and the set strategy refused lists, so they were interchangeable only for some inputs.

**"State removes conditionals, so it is always simpler."** In our toy it doubled the statements, and a new operation touched three definitions.

**"Template Method guarantees the flow."** Only until a subclass overrides the template, which left 90 sources open in our run.

**"These are class patterns."** In Python the strategy was a dictionary of functions and one template was a function that takes the varying step as an argument, and the guarantee held in both.

### 6.12 What we traded away

We chose to pull varying behavior out of the middle of one big function and gave up the plain, readable `if`. In return the varying part could be swapped, localized or guarded: a hundredfold difference in speed on one input size, a new state that cost one class, and 910 leaked sources turned into none. What toys cannot tell you is how many states and steps your real objects have. If you have two statuses and one operation, the `if` is the right design, and the second half of this section's table says when that changes.

*Those three decide which behavior runs and where its edges are; the next section is about objects that have to tell each other what happened, and covers Observer, Command and Mediator.*

## 7. Behavioral Patterns II: Observer, Command and Mediator

### 7.1 The headache

A price feed updates a dashboard, and one day someone adds an alert, and later an audit log, and later a mobile push. Each time, the person edits the feed class, which now knows four other classes by name and calls them in turn. The feed has nothing to do with phones.

A text editor needs an undo key. The first version copies the whole document before every edit. It works until someone opens a long file, and the memory climbs with every keystroke.

A chat room has ten participants, and each one holds a list of the other nine. Then the product team wants a rule that applies to the room as a whole, such as a limit on how many messages go out in a minute, and no participant has any way of knowing what the others have sent.

These are three different headaches, and all three are about objects that need to tell each other things. In the first, one object must announce changes to others it should not know. In the second, a request must become something that can be stored, reversed and replayed. In the third, a group of equals needs someone to coordinate them. The patterns are Observer, Command and Mediator.

### 7.2 Building the vocabulary

All three are behavioral patterns again, and we use the MIT-hosted pattern pages' own words. The diagrams there are images that we have not read, and the code is C++.

**Observer.** The intent is "Define a one-to-many dependency between objects so that when one object changes state, all its dependents are notified." The object that changes is the **subject**, and each dependent is an **observer**. An observer **subscribes** to the subject, which means it asks to be told, and the subject **notifies** all its observers when something changes. The page says to use it "when an object should be able to notify other objects without making assumptions about who these objects are." Among its consequences it lists, in the page's own order, *notification* (the subject need not know who its observers are), *unexpected updates* (observers cannot see what a change will cost, and one innocuous operation can cascade into many updates) and the choice between *push*, where the subject sends the details, and *pull*, where it sends a bare notice and observers ask for the details. These are summarized from the page's list and are not quotations.

**Command.** The intent is "Encapsulate a request as an object, thereby letting you parameterize clients with different requests." A **command** is an object that holds everything needed to carry out one action: what to do and to what. Because it is an object, it can be put in a list, sent elsewhere, kept and run again. The page says to use it to "specify, queue, and execute requests at different times," to "support undo," where "the Command's Execute operation can store state for reversing its effects," and to "support logging changes so that they can be reapplied in case of a system crash." Its first consequence is that "Command decouples the object that invokes the operation from the one that knows how to perform it," and it adds that "it's easy to add new Commands, because you don't have to change existing classes."

**Mediator.** The intent is "Define an object that encapsulates how a set of objects interact." The objects being coordinated are the **colleagues**, and the object in the middle is the **mediator**. The page applies it when a set of objects "communicate in well-defined but complex ways," so that the interdependencies are "unstructured and difficult to understand." It is also honest about the price: "The Mediator pattern trades complexity of interaction for complexity in the mediator," and since "a mediator encapsulates protocols, it can become more complex than any individual colleague," which can "make the mediator itself a monolith that's hard to maintain."

Observer and Mediator are the easiest pair to confuse, since both put something between objects. In an observer relationship the subject does not care who listens and the traffic goes one way. A mediator knows all its colleagues, decides who hears what, and the traffic goes both ways. That is our wording and follows from the two intents.

```text
 Observer          Command              Mediator
 Feed              caller --> [cmd]     A <-> Room <-> B
  |-> dash                    |         C <->      <-> D
  |-> alert        run it now, log it,  all talk through
  `-> audit        undo it, run later   one object
```

### 7.3 What must it do?

An observer design must let a new listener arrive without editing the subject, and must not let one listener break the others or live forever after it was meant to stop. A command design must make undo, redo and replay exact, and must be cheaper than the obvious alternative. A mediator must cut the connections between colleagues and be the one place a rule about the group can live. We test each promise and then look for the price.

### 7.4 Experiment: the feed that knows everyone

The direct design has a `Feed` that is built with three listeners and calls each one by name.

```python
# file: c24_s7_feed_direct.py
EVENTS = []                           # what each listener saw


class Dashboard:
    def show(self, price):
        EVENTS.append(("dash", price))


class Alerts:
    def check(self, price):
        EVENTS.append(("alert", price))


class Audit:
    def record(self, price):
        EVENTS.append(("audit", price))


class Feed:
    def __init__(self, dash, alerts, audit):
        self.dash, self.alerts, self.audit = dash, alerts, audit
        self.price = 0

    def set_price(self, price):
        self.price = price
        self.dash.show(price)
        self.alerts.check(price)
        self.audit.record(price)
```

The observer design has a `Feed` with a list of functions. The listeners are separate functions that the feed has never heard of.

```python
# file: c24_s7_feed_obs.py
EVENTS = []                           # what each listener saw


class Feed:
    def __init__(self):
        self.price = 0
        self.observers = []

    def subscribe(self, fn):
        self.observers.append(fn)

    def set_price(self, price):
        self.price = price
        for fn in self.observers:     # knows no one by name
            fn(price)


def dash(price):
    EVENTS.append(("dash", price))


def alert(price):
    EVENTS.append(("alert", price))


def audit(price):
    EVENTS.append(("audit", price))
```

The test first sends three prices through both and checks that they produce the same events. Then a fourth listener, a mobile push, arrives, and we apply the change that each design needs and count which existing definitions were edited, using Python's syntax tree.

```python
# file: c24_s7_feed_test.py
import ast
import c24_s7_feed_direct as d
import c24_s7_feed_obs as o


def methods(src):
    out = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.ClassDef):
            for m in n.body:
                if isinstance(m, ast.FunctionDef):
                    out[f"{n.name}.{m.name}"] = ast.dump(m)
        elif isinstance(n, ast.FunctionDef):
            out[n.name] = ast.dump(n)
    return out


def edited(before, after):
    b, a = methods(before), methods(after)
    return [k for k in b if b[k] != a.get(k)]


# Same behavior first.
feed = d.Feed(d.Dashboard(), d.Alerts(), d.Audit())
for p in (10, 11, 12):
    feed.set_price(p)
f2 = o.Feed()
for fn in (o.dash, o.alert, o.audit):
    f2.subscribe(fn)
for p in (10, 11, 12):
    f2.set_price(p)
print("same events:", d.EVENTS == o.EVENTS)

# A fourth listener, a mobile push, arrives.
src_d = open("c24_s7_feed_direct.py").read()
THREE = "dash, alerts, audit"
new_d = src_d.replace(f"def __init__(self, {THREE}):",
                      f"def __init__(self, {THREE}, push):")
new_d = new_d.replace(
    f"        self.dash, self.alerts, self.audit = {THREE}",
    f"        self.dash, self.alerts, self.audit = {THREE}\n"
    "        self.push = push")
new_d = new_d.replace(
    "        self.audit.record(price)",
    "        self.audit.record(price)\n"
    "        self.push.send(price)")
new_d += '''

class Push:
    def send(self, price):
        EVENTS.append(("push", price))
'''
print("direct design, a 4th listener:")
print("  edited:", edited(src_d, new_d))
src_o = open("c24_s7_feed_obs.py").read()
new_o = src_o + '''

def push(price):
    EVENTS.append(("push", price))
'''
print("observer design, a 4th listener:")
print("  edited:", edited(src_o, new_o),
      "+ 1 function, 1 subscribe line")
```

```text
same events: True
direct design, a 4th listener:
  edited: ['Feed.__init__', 'Feed.set_price']
observer design, a 4th listener:
  edited: [] + 1 function, 1 subscribe line
```

Both produced the same events. When the fourth listener arrived, the direct design edited two existing definitions, `Feed.__init__` and `Feed.set_price`. The observer design edited none. It added one function, plus a line at startup that subscribes it. That is the page's claim that the subject need not know its observers, with a count behind it.

### 7.5 Experiment: what the pattern lets go wrong

The page lists unexpected updates as a consequence, and a failing listener is a natural neighbor. We build a feed whose listeners can change the feed in turn, and run two tests. In the first, a volume tracker reacts to a price by setting the volume, and a risk guard reacts to a high price by setting a halted flag. Each of those changes notifies everyone again. In the second, three listeners subscribe, and the middle one fails on about 1 call in 10, which is our assumption. We run 1,000 notifications with a plain loop and then with a loop that catches each listener's failure and goes on.

```python
# file: c24_s7_bus.py
import random


class Feed:
    def __init__(self, safe):
        self.safe, self.observers = safe, []
        self.price, self.volume, self.halted = 0, 0, False
        self.calls = 0

    def subscribe(self, fn):
        self.observers.append(fn)

    def notify(self):
        for fn in list(self.observers):
            self.calls += 1
            if not self.safe:
                fn(self)
                continue
            try:
                fn(self)
            except RuntimeError:
                pass                  # one bad listener, go on

    def set(self, **changes):
        for k, v in changes.items():
            setattr(self, k, v)
        self.notify()


# A cascade: listeners that change the feed in turn.
def log(feed):
    pass


def volume_tracker(feed):
    if feed.price and feed.volume == 0:
        feed.set(volume=1)            # changes the feed again


def risk_guard(feed):
    if feed.price > 100 and not feed.halted:
        feed.set(halted=True)         # and again


f = Feed(safe=True)
for fn in (log, volume_tracker, risk_guard, log):
    f.subscribe(fn)
f.set(price=150)
print(f"one price change, 4 listeners: "
      f"{f.calls} listener calls")

# One failing listener.
rng = random.Random(6)
for safe in (False, True):
    got = {"a": 0, "c": 0}
    feed = Feed(safe)

    def a(_):
        got["a"] += 1

    def flaky(_):
        if rng.random() < 0.1:        # ours: fails 1 call in 10
            raise RuntimeError("boom")

    def c(_):
        got["c"] += 1

    for fn in (a, flaky, c):
        feed.subscribe(fn)
    for _ in range(1000):
        try:
            feed.notify()
        except RuntimeError:
            pass
    label = "isolated" if safe else "plain loop"
    print(f"{label:<11} listener c heard {got['c']} of 1000")
```

```text
one price change, 4 listeners: 12 listener calls
plain loop  listener c heard 886 of 1000
isolated    listener c heard 1000 of 1000
```

One price change with four listeners produced 12 listener calls, three rounds of four, because each reaction notified everyone again. Nobody wrote "call the log listener three times." It followed from letting listeners change the subject. With a loop that has no protection, the third listener heard 886 of 1,000 notifications, since each failure of the middle one stopped the loop before it got there. With each call guarded, it heard all 1,000. The guard costs a `try` block and a decision about what to do with the failure, and here we threw it away, which a real system would not do.

### 7.6 Experiment: the listener that never goes away

A feed holds its observers in a list, and that list holds references to them. An observer that stays on the list is never freed, even if everything else has let go of it. We test it with 10,000 screen widgets. Each one subscribes its `on_price` method and is then deleted, standing in for a closed screen. The strong feed keeps the method in a list. The weak feed keeps a `weakref.WeakMethod`, and drops it from its list once the widget has gone. The Python documentation says that "a weak reference to an object is not enough to keep the object alive: when the only remaining references to a referent are weak references, garbage collection is free to destroy the referent." It describes `WeakMethod` as "a custom `ref` subclass which simulates a weak reference to a bound method," and explains that "since a bound method is ephemeral, a standard weak reference cannot keep hold of it."

```python
# file: c24_s7_leak.py
import gc
import weakref

N = 10000
STATS = {"alive": 0, "heard": 0}


class Widget:
    def __init__(self):
        STATS["alive"] += 1

    def __del__(self):
        STATS["alive"] -= 1

    def on_price(self, price):
        STATS["heard"] += 1


class StrongFeed:
    def __init__(self):
        self.observers = []

    def subscribe(self, fn):
        self.observers.append(fn)     # keeps the widget alive

    def set_price(self, price):
        for fn in self.observers:
            fn(price)


class WeakFeed:
    def __init__(self):
        self.observers = []

    def subscribe(self, method):
        self.observers.append(weakref.WeakMethod(method))

    def set_price(self, price):
        live = []
        for ref in self.observers:
            fn = ref()            # None once it is gone
            if fn is not None:
                fn(price)
                live.append(ref)
        self.observers = live         # forget the dead ones


def trial(feed_cls):
    STATS["alive"] = STATS["heard"] = 0
    feed = feed_cls()
    for _ in range(N):
        w = Widget()
        feed.subscribe(w.on_price)
        del w                         # the screen is closed
    gc.collect()
    alive = STATS["alive"]
    feed.set_price(1)
    return alive, STATS["heard"]


for cls in (StrongFeed, WeakFeed):
    alive, heard = trial(cls)
    print(f"{cls.__name__:<11} widgets alive {alive:>6,}"
          f"  heard the price {heard:>6,}")

try:
    WeakFeed().subscribe(lambda price: None)
except TypeError:
    print("weak subscribe of a lambda: TypeError")
```

```text
StrongFeed  widgets alive 10,000  heard the price 10,000
WeakFeed    widgets alive      0  heard the price      0
weak subscribe of a lambda: TypeError
```

With the strong feed, all 10,000 closed widgets were still alive, and all 10,000 still received the next price. With the weak feed none were alive and none were called. The price was a limit: the weak feed cannot take a lambda, since a lambda is not a bound method, and subscribing one raised a `TypeError`. A weak feed needs observers that are methods on objects that someone else keeps alive. The leak is not an exotic bug. It is what the plain list does, quietly, for as long as the program runs.

### 7.7 Experiment: undo without copying

An editor holds a text. We build undo two ways. The command design has an `Insert` and a `Delete`, each with `do` and `undo`, and a `History` that keeps the done commands on one stack and the undone ones on another. A `Delete` has to remember what it removed when it runs, which is the page's "store state for reversing its effects." Each command can also write itself out as a record and be rebuilt from one.

```python
# file: c24_s7_editor.py
class Doc:
    def __init__(self, text=""):
        self.text = text


class Insert:
    def __init__(self, pos, s):
        self.pos, self.s = pos, s

    def do(self, doc):
        t = doc.text
        doc.text = t[:self.pos] + self.s + t[self.pos:]

    def undo(self, doc):
        end = self.pos + len(self.s)
        doc.text = doc.text[:self.pos] + doc.text[end:]

    def record(self):
        return ("insert", self.pos, self.s)


class Delete:
    def __init__(self, pos, n):
        self.pos, self.n, self.gone = pos, n, None

    def do(self, doc):
        self.gone = doc.text[self.pos:self.pos + self.n]
        doc.text = (doc.text[:self.pos]
                    + doc.text[self.pos + self.n:])

    def undo(self, doc):
        doc.text = (doc.text[:self.pos] + self.gone
                    + doc.text[self.pos:])

    def record(self):
        return ("delete", self.pos, self.n)


class History:
    def __init__(self, doc):
        self.doc, self.done, self.undone = doc, [], []

    def run(self, cmd):
        cmd.do(self.doc)
        self.done.append(cmd)
        self.undone.clear()

    def undo(self):
        if self.done:
            cmd = self.done.pop()
            cmd.undo(self.doc)
            self.undone.append(cmd)

    def redo(self):
        if self.undone:
            cmd = self.undone.pop()
            cmd.do(self.doc)
            self.done.append(cmd)


def from_record(rec):
    kind, pos, arg = rec
    if kind == "insert":
        return Insert(pos, arg)
    return Delete(pos, arg)
```

The snapshot design copies the whole text before every edit and undoes by putting the copy back.

```python
# file: c24_s7_snap.py
class SnapDoc:
    """Undo by keeping a full copy before each edit."""

    def __init__(self, text=""):
        self.text, self.stack = text, []

    def insert(self, pos, s):
        self.stack.append(self.text)
        self.text = self.text[:pos] + s + self.text[pos:]

    def delete(self, pos, n):
        self.stack.append(self.text)
        self.text = self.text[:pos] + self.text[pos + n:]

    def undo(self):
        if self.stack:
            self.text = self.stack.pop()
```

The test starts with a random text of 100,000 characters and makes 1,000 random inserts and deletes through the command design. It undoes all of them and checks that the text is the original, redoes all of them and checks that it is the final text, and replays the saved records onto a fresh document, which is the logging use the page describes. Then it measures what each design holds in memory after the 1,000 edits, using `tracemalloc`.

```python
# file: c24_s7_editor_test.py
import random
import tracemalloc
import c24_s7_editor as e
import c24_s7_snap as sn

rng = random.Random(7)
BASE = "".join(rng.choice("abcdefgh ") for _ in range(100000))


def plan(n=1000):
    """Random edits, as (kind, pos, arg), valid in order."""
    length, out = len(BASE), []
    for _ in range(n):
        if rng.random() < 0.5:
            s = "xyz" * rng.randint(1, 3)
            out.append(("insert", rng.randrange(length + 1), s))
            length += len(s)
        else:
            k = rng.randint(1, 20)
            out.append(("delete", rng.randrange(length - k), k))
            length -= k
    return out


EDITS = plan()

# 1. undo everything, then redo everything
doc = e.Doc(BASE)
hist = e.History(doc)
for rec in EDITS:
    hist.run(e.from_record(rec))
final = doc.text
for _ in EDITS:
    hist.undo()
print("undo all 1,000 edits restores the original:",
      doc.text == BASE)
for _ in EDITS:
    hist.redo()
print("redo all 1,000 edits restores the final text:",
      doc.text == final)

# 2. replay the log on a fresh document
log = [c.record() for c in hist.done]
fresh = e.Doc(BASE)
h2 = e.History(fresh)
for rec in log:
    h2.run(e.from_record(rec))
print("replaying the saved log gives the same text:",
      fresh.text == final)


# 3. what each approach keeps in memory for the history
def kept(build):
    tracemalloc.start()
    keep = build()
    mb = tracemalloc.get_traced_memory()[0] / 1e6
    tracemalloc.stop()
    return mb, keep


def by_commands():
    h = e.History(e.Doc(BASE))
    for rec in EDITS:
        h.run(e.from_record(rec))
    return h


def by_snapshots():
    d = sn.SnapDoc(BASE)
    for kind, pos, arg in EDITS:
        getattr(d, kind)(pos, arg)
    return d


mb_c, _c = kept(by_commands)
mb_s, _s = kept(by_snapshots)
print("history held after 1,000 edits of 100,000 chars:")
print(f"  commands:  {mb_c:8.2f} MB")
print(f"  snapshots: {mb_s:8.2f} MB")
```

```text
undo all 1,000 edits restores the original: True
redo all 1,000 edits restores the final text: True
replaying the saved log gives the same text: True
history held after 1,000 edits of 100,000 chars:
  commands:      0.22 MB
  snapshots:    98.84 MB
```

Undo and redo were exact over all 1,000 edits, and replaying the log on a fresh document gave the same final text. In memory, the command history held 0.22 MB, and that figure includes the document itself. The snapshot approach held 98.84 MB. Each command stored its own small change, and each snapshot stored the whole text again. The numbers are from this machine, but the ratio comes from the design: 1,000 copies of 100,000 characters against 1,000 small records.

The price of the commands is that every kind of edit must know how to reverse itself and what to remember, and an edit that forgets to save what it deleted cannot be undone. The snapshot design reverses anything for free.

### 7.8 Experiment: ten people in a room

In the direct design each peer holds a list of the other peers and a limit on how many messages it may send, which is its own count. In the mediator design the peers know only the room, and the room holds the rules, a limit for the whole room and a list of muted names.

```python
# file: c24_s7_room_direct.py
class Peer:
    def __init__(self, name, limit=5):
        self.name, self.peers = name, []
        self.limit, self.sent = limit, 0     # our own limit
        self.inbox = []

    def join(self, other):
        self.peers.append(other)
        other.peers.append(self)

    def say(self, text):
        if self.sent >= self.limit:
            return False
        self.sent += 1
        for p in self.peers:
            p.inbox.append((self.name, text))
        return True
```

```python
# file: c24_s7_room_mediator.py
class Peer:
    def __init__(self, name, room):
        self.name, self.room, self.inbox = name, room, []
        room.add(self)

    def say(self, text):
        return self.room.broadcast(self, text)


class Room:                           # the mediator
    def __init__(self, limit=20, muted=()):
        self.peers, self.limit, self.count = [], limit, 0
        self.muted = set(muted)

    def add(self, peer):
        self.peers.append(peer)

    def broadcast(self, sender, text):
        if self.count >= self.limit:      # room-wide rule
            return False
        if sender.name in self.muted:     # moderation rule
            return False
        self.count += 1
        for p in self.peers:
            if p is not sender and p.name not in self.muted:
                p.inbox.append((sender.name, text))
        return True
```

The test counts the references held once ten peers have joined, runs the rule "at most 20 messages for the whole room" in both designs with each of the ten peers trying to send 5 messages, and mutes a participant in the mediator design. It also counts the statements in the `Room` and in the `Peer`.

```python
# file: c24_s7_room_test.py
import ast
import c24_s7_room_direct as d
import c24_s7_room_mediator as m

N = 10

# 1. links between objects once ten peers have joined
peers = [d.Peer(f"p{i}") for i in range(N)]
for i in range(N):
    for j in range(i + 1, N):
        peers[i].join(peers[j])
links = sum(len(p.peers) for p in peers)
room = m.Room()
people = [m.Peer(f"p{i}", room) for i in range(N)]
links2 = len(room.peers) + sum(1 for p in people if p.room)
print(f"{N} peers, direct: {links} references held")
print(f"{N} peers, mediator: {links2} references held")

# 2. a rule about the whole room: 20 messages at most
for p in peers:                       # a limit of 5 for each
    for _ in range(5):
        p.say("hi")
sent = sum(p.sent for p in peers)
print(f"room limit 20, direct design: {sent} messages sent")
sent2 = sum(p.say("hi") for p in people for _ in range(5))
print(f"room limit 20, mediator:      {sent2} messages sent")

# 3. a muted speaker, and a muted listener
room = m.Room(muted={"p3"})
people = [m.Peer(f"p{i}", room) for i in range(N)]
people[3].say("can anyone hear me")
people[0].say("hello")
heard = [p.name for p in people if p.inbox]
print("who has mail after p3 and p0 speak (p3 muted):")
print(" ", heard)


def stmts(path, cls):
    for n in ast.parse(open(path).read()).body:
        if isinstance(n, ast.ClassDef) and n.name == cls:
            return sum(isinstance(x, ast.stmt)
                       for x in ast.walk(n)) - 1


SRC = "c24_s7_room_mediator.py"
print("statements: Room", stmts(SRC, "Room"),
      "| Peer", stmts(SRC, "Peer"))
```

```text
10 peers, direct: 90 references held
10 peers, mediator: 20 references held
room limit 20, direct design: 50 messages sent
room limit 20, mediator:      20 messages sent
who has mail after p3 and p0 speak (p3 muted):
  ['p1', 'p2', 'p4', 'p5', 'p6', 'p7', 'p8', 'p9']
statements: Room 15 | Peer 5
```

Ten directly connected peers held 90 references among them, and the mediated ones held 20. The room-wide limit shows the more important difference. Each direct peer knew only its own count, so the room sent 50 messages in total, and nothing in the design could have said 20. The mediator sent exactly 20. The muted participant's message reached nobody, and the muted one heard nobody, which took one set of names in one class.

The `Room` has 15 statements and a `Peer` has 5. That is the page's warning in numbers: the complexity of the interaction did not go away, it moved into the mediator, and with each new rule it is the mediator that grows.

```text
 direct                          mediated
 A-B A-C A-D  ...  (n x (n-1))   A-+   +-B
 B-C B-D C-D                     C-+ R +-D     (2 x n)
 = 90 for ten peers              = 20 for ten peers
```

### 7.9 A real story: the weak-reference pages

The Python documentation shows one corner of these patterns, the listener lifetime problem, with its own words, and it does not use the pattern names. Its description of `WeakSet` is a "set class that keeps weak references to its elements," where "an element will be discarded when no strong reference to it exists any more." That reads as a ready-made container for an observer list, although the page does not say so, and we did not use it in our experiment. We used `WeakMethod`, because observers are usually bound methods and the page explains why a plain weak reference fails for those. The page also notes that "until the object is actually destroyed the weak reference may return the object even if there are no strong references to it." In our test we forced a collection before the check, and a program that relies on a listener disappearing at a particular moment would be wrong to.

The pattern pages' account of Command gives the reasons we tested: undo, queueing and replaying after a crash. They give no measurements, and nothing in them says what a history costs, which is what the snapshot test measured.

### 7.10 What it costs

Observer costs control over order and consequences. We saw one change become 12 calls, one failing listener starve its neighbors, and a list that kept 10,000 dead widgets alive and talking. Command costs a class for every kind of action, and each class must know how to reverse itself, which is real work and a source of bugs. Mediator costs a central object that grows with every rule, 15 statements against a colleague's 5, and everything depends on it.

### 7.11 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| New listeners arrive often, the subject should not change | Observer | 0 edits to add the fourth |
| Listeners come and go with screens or sessions | Observer with weak references | The plain list kept 10,000 dead widgets |
| One listener must not starve the rest | A guarded notify loop | 886 of 1,000 against 1,000 |
| Undo, redo or an audit trail | Commands | 0.22 MB against 98.84 MB |
| Work that runs later or elsewhere | Commands, as records | The log replayed to the same text |
| Peers that must follow a rule about the whole group | Mediator | The direct design allowed 50 against a limit of 20 |
| Two objects that talk to each other | A direct call | Nothing to mediate |
| One value that others read | A plain attribute or a property | Pattern not needed |

### 7.12 Common misconceptions

**"Observer decouples everything."** The feed no longer knew its listeners, and the listeners could still change the feed, which gave 12 calls for one change.

**"Garbage collection cleans up observers."** The strong feed kept all 10,000 closed widgets alive and calling.

**"Command is just a callback."** A callback runs once. A command can be stored, reversed and replayed, and its history cost 0.22 MB where snapshots cost 98.84 MB.

**"A mediator reduces complexity."** It moved it, from 90 references to 20 and from ten peers into one `Room` with three times the statements.

**"Observer and Mediator are the same."** An observer is told and does not answer for the group. A mediator knows the colleagues and decides who hears what.

### 7.13 What we traded away

We chose to put a layer between objects that talk to each other: a list of listeners, a record of each action, a room in the middle. We gave up the plain call and the easy reading of who calls whom. In return a fourth listener cost 0 edits, undo cost 0.22 MB and a room-wide rule held at exactly 20 messages. What toys cannot tell you is how many listeners, how many kinds of edit and how many rules your real objects have. Two objects with one call between them need none of this.

*These three decide how objects tell each other things; the last behavioral section is about objects that are visited in turn or passed along a line, with Chain of Responsibility, Iterator and Visitor.*

## 8. Behavioral Patterns III: Chain of Responsibility, Iterator and Visitor

### 8.1 The headache

An expense request arrives and nobody knows in advance who should approve it. A team lead can sign off on small amounts, a manager on larger ones, a director on the largest. The rule lives in one long function of `if` statements, and when the company adds a new approver the function grows, and when two departments want different orders, it forks.

A report needs to walk through a collection of ten million records. The first version loads all of them into a list, and the machine starts swapping before the first line is printed.

A compiler keeps its program as a tree of expressions: numbers, sums, products. It needs to print the tree, evaluate it, measure its depth, and soon check its types. Each new job means opening every node class and adding a method to it.

Three problems, three different shapes of "who does what with this structure?" The first passes a request along a line until someone takes it. The second walks a structure one element at a time without exposing how it is stored. The third adds new operations to a structure of many kinds without editing the kinds. The patterns are Chain of Responsibility, Iterator and Visitor.

### 8.2 Building the vocabulary

We use the MIT-hosted pattern pages' own words again. Their diagrams are images that we have not read, and their code is C++.

**Chain of Responsibility.** The intent is "Avoid coupling the sender of a request to its receiver by giving more than one object a chance to handle the request." A **handler** is an object that either deals with a request or passes it to the next handler, and the handlers linked together make a **chain**. The page says to use it when "more than one object may handle a request, and the handler isn't known *a priori*," and when "the set of objects that can handle a request should be specified dynamically." Among its consequences are "the pattern frees an object from knowing which other object handles a request," and a warning in one line: "since a request has no explicit receiver, there's no *guarantee* it'll be handled."

**Iterator.** The intent is "Provide a way to access the elements of an aggregate object sequentially without exposing its underlying representation." An **aggregate** is any object that holds a collection of elements, such as a list, a tree or a file of records. An **iterator** is a separate object that remembers a position in the aggregate and hands out the next element. The page lists as consequences that "it supports variations in the traversal of an aggregate," that "iterators simplify the Aggregate interface," and that "more than one traversal can be pending on an aggregate," since each iterator keeps its own position. It also separates *external* iterators, where the client asks for each next element, from *internal* ones, where the client hands over an operation and the iterator applies it to every element, and it describes a *robust* iterator as one that keeps insertions and removals from disrupting a traversal.

Python builds this pattern into the language. Its documentation calls it the *iterator protocol*: an iterator's `__iter__()` must "return the iterator object itself," and `__next__()` must "return the next item from the iterator" and, "if there are no further items, raise the `StopIteration` exception." It adds that "once an iterator's `__next__()` method raises `StopIteration`, it must continue to do so on subsequent calls," and that implementations that do not are "deemed broken." And it says that "generators – or more precisely, generator functions and generator iterators – provide a convenient way to implement the iterator protocol." A **generator** is a function that contains `yield`, and calling it gives back an iterator that runs the function a piece at a time.

**Visitor.** The intent is "Represent an operation to be performed on the elements of an object structure." A **visitor** is an object that carries one operation, with a separate method for each kind of element it may meet. The structure's elements have an `accept` method that hands themselves to the visitor, and the visitor's method for that kind of element then runs. The page calls this *double dispatch*, and says that "double-dispatching lets visitors request different operations on each class of element." Two consequences are quoted from it: "Visitors make it easy to add operations that depend on the components of complex objects," and "the Visitor pattern makes it hard to add new subclasses of Element." The conditions for using it are summarized from the page and not quoted: a structure of many classes with different interfaces, many unrelated operations over it, and element classes that rarely change.

```text
 Chain            Iterator          Visitor
 req -> [A]->[B]  list tree file    node.accept(v)
         |    |     \ | /             |
       takes takes  it.next()      v.visit_add(node)
       it    it     one by one     (picked twice)
```

### 8.3 What must it do?

A chain must find a handler for every request that has one, and say so when none does. An iterator must let the caller loop without knowing the storage, cost little when the data is large and not surprise the caller with skipped elements. A visitor must make the next operation cheap to add, and we count what it makes expensive. Each experiment checks the promise and then looks for the price.

### 8.4 Experiment: the approval chain

A request has an amount. The lead approves up to 500, the manager up to 5,000 and the director up to 50,000, and anything above that has nobody. The file below has the chain of linked handlers, the same rule as a plain function of `if` statements, and a third form, a list of handlers walked by a small runner, in which the runner and not the handler does the forwarding.

```python
# file: c24_s8_chain.py
class Request:
    def __init__(self, amount):
        self.amount = amount


class Handler:
    """One link. It handles a request or passes it on."""

    def __init__(self, name, limit, nxt=None):
        self.name, self.limit, self.nxt = name, limit, nxt

    def handle(self, req):
        if req.amount <= self.limit:
            return (self.name, "approved")
        if self.nxt:
            return self.nxt.handle(req)
        return None                   # nobody took it


class ForgetfulManager(Handler):
    """Our planted bug: forgets to pass the request on."""

    def handle(self, req):
        if req.amount <= self.limit:
            return (self.name, "approved")
        return None


def build_chain(cls=Handler):
    director = Handler("director", 50000)
    manager = cls("manager", 5000, director)
    return Handler("lead", 500, manager)


def approve_ifs(amount):          # the same rule in one place
    if amount <= 500:
        return ("lead", "approved")
    if amount <= 5000:
        return ("manager", "approved")
    if amount <= 50000:
        return ("director", "approved")
    return None


def build_list():                     # a runner, not links
    return [Handler("lead", 500), Handler("manager", 5000),
            Handler("director", 50000)]


def approve_list(handlers, amount):
    for h in handlers:                # the runner forwards
        if amount <= h.limit:
            return (h.name, "approved")
    return ("nobody", "rejected")     # an explicit last step
```

The test generates 10,000 amounts with a long tail, our choice, and runs them through the chain and through the `if` form. It counts the requests that no handler took, and what the runner does with the same amounts. It then plants a bug of our own, a manager who forgets to pass a request on, and finally builds the chain in all six orders of the three handlers.

```python
# file: c24_s8_chain_test.py
import random
from itertools import permutations
import c24_s8_chain as c

rng = random.Random(3)
AMOUNTS = [int(rng.expovariate(1 / 12000)) + 1
           for _ in range(10000)]     # ours: mostly modest
chain = c.build_chain()
same = sum(chain.handle(c.Request(a)) == c.approve_ifs(a)
           for a in AMOUNTS)
print(f"chain agrees with the if form: {same:,} of 10,000")

big = sum(a > 50000 for a in AMOUNTS)
dropped = sum(chain.handle(c.Request(a)) is None
              for a in AMOUNTS)
print(f"above every limit: {big}; "
      f"silently dropped by the chain: {dropped}")

handlers = c.build_list()
rejected = sum(c.approve_list(handlers, a)[1] == "rejected"
               for a in AMOUNTS)
print(f"runner with an explicit last step: {rejected} "
      "rejected, 0 silent")

bad = c.build_chain(c.ForgetfulManager)
lost = sum(bad.handle(c.Request(a)) is None
           and 5000 < a <= 50000 for a in AMOUNTS)
print("planted bug in the manager link:")
print(f"  director-sized requests lost: {lost} of "
      f"{sum(5000 < a <= 50000 for a in AMOUNTS)}")

# Order is data: all six orders of three links
outs = set()
for order in permutations(c.build_list()):
    h = None
    for link in reversed(order):
        link.nxt, h = h, link
    outs.add(tuple(h.handle(c.Request(a)) for a in (100, 3000)))
print("orders tried: 6 | different results on two requests:",
      len(outs))
```

```text
chain agrees with the if form: 10,000 of 10,000
above every limit: 161; silently dropped by the chain: 161
runner with an explicit last step: 161 rejected, 0 silent
planted bug in the manager link:
  director-sized requests lost: 6445 of 6445
orders tried: 6 | different results on two requests: 4
```

The chain and the `if` function agreed on all 10,000 requests. The page's warning showed up at once: 161 requests were above every limit, and the chain handled all 161 by returning nothing, silently. The runner design ends with an explicit step that rejects them, so those same 161 were rejected out loud. The planted bug cost more: with the manager link not passing requests on, all 6,445 director-sized requests were lost. In the runner design the handlers cannot make that mistake, since they do not forward anything. The six orders of the same three handlers gave 4 different results on two sample requests, which is the page's "specified dynamically" in practice, since the order was data and no code changed.

The pattern's price is in those two results. Each link takes on the job of passing the request along, and each can forget it. In Python, a list of handlers and a loop gives the same flexibility with the forwarding in one place.

### 8.5 Experiment: writing an iterator

The protocol can be written by hand, as a class with `__iter__` and `__next__`, or as a generator. The file has both forms of a countdown, and two small containers. The first, `Shelf`, returns a fresh iterator on each loop. The second, `OneShot`, is its own iterator and keeps its position in itself.

```python
# file: c24_s8_iter.py
class CountdownIter:                  # the protocol, by hand
    def __init__(self, start):
        self.n = start

    def __iter__(self):
        return self

    def __next__(self):
        if self.n <= 0:
            raise StopIteration
        self.n -= 1
        return self.n + 1


def countdown_gen(start):             # the same, as a generator
    n = start
    while n > 0:
        yield n
        n -= 1


class Shelf:
    """A container: each loop gets its own fresh iterator."""

    def __init__(self, items):
        self.items = list(items)

    def __iter__(self):
        return iter(self.items)


class OneShot:
    """A container that is its own iterator: one pass only."""

    def __init__(self, items):
        self.items = list(items)
        self.i = 0

    def __iter__(self):
        return self

    def __next__(self):
        if self.i >= len(self.items):
            raise StopIteration
        self.i += 1
        return self.items[self.i - 1]
```

The test counts statements, runs two passes over each container, compares a list with a generator for a million squares, and then changes collections while looping over them.

```python
# file: c24_s8_iter_test.py
import ast
import time
import tracemalloc
import c24_s8_iter as it

# 1. the same sequence, written two ways
print("same values:", list(it.CountdownIter(5)) ==
      list(it.countdown_gen(5)))
tree = ast.parse(open("c24_s8_iter.py").read())
for n in tree.body:
    if getattr(n, "name", "") in ("CountdownIter",
                                  "countdown_gen"):
        k = sum(isinstance(x, ast.stmt)
                for x in ast.walk(n)) - 1
        print(f"  statements in {n.name}: {k}")

# 2. two passes over the same container
for cls in (it.Shelf, it.OneShot):
    box = cls([1, 2, 3])
    first, second = list(box), list(box)
    print(f"{cls.__name__:<8} first pass {len(first)} items, "
          f"second pass {len(second)}")

# 3. a list against a generator for a million values
N = 1000000


def measure(make):
    tracemalloc.start()
    t0 = time.perf_counter()
    first = next(iter(make()))
    t_first = (time.perf_counter() - t0) * 1000
    tracemalloc.stop()
    tracemalloc.start()
    total = sum(make())
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    return first, t_first, total, peak


def as_list():
    return [i * i for i in range(N)]


def as_gen():
    return (i * i for i in range(N))


print(f"{'':<10}{'first item':>12}{'peak memory':>14}")
for label, make in (("list", as_list), ("generator", as_gen)):
    first, ms, total, peak = measure(make)
    print(f"{label:<10}{ms:>9.2f} ms{peak:>11.2f} MB")
print("same total:", measure(as_list)[2] == measure(as_gen)[2])

# 4. changing a list while looping over it
nums = list(range(10))
for x in nums:
    if x < 5:
        nums.remove(x)
print("remove everything below 5 while looping:")
print(" ", nums)
d = {1: "a", 2: "b"}
try:
    for k in d:
        d[k + 10] = "new"
except RuntimeError as err:
    print("dict changed while looping:")
    print(" ", err)
```

```text
same values: True
  statements in CountdownIter: 9
  statements in countdown_gen: 4
Shelf    first pass 3 items, second pass 3
OneShot  first pass 3 items, second pass 0
            first item   peak memory
list         627.40 ms      40.45 MB
generator      0.02 ms       0.00 MB
same total: True
remove everything below 5 while looping:
  [1, 3, 5, 6, 7, 8, 9]
dict changed while looping:
  dictionary changed size during iteration
```

Both countdowns gave the same values. The class took 9 statements and the generator 4, and the generator keeps the position in an ordinary local variable. The containers differ in the second pass. `Shelf` gave 3 items again, and `OneShot` gave 0, because its single iterator was used up in the first pass. The page's phrase "more than one traversal can be pending on an aggregate" needs the first design: the container hands out iterators and is not one itself.

### 8.6 Experiment: size and surprises

The timings below are one run on this machine and will differ on yours. For a million squares, the list took 627.40 ms before its first item could be read, because the whole list had to be built, and it peaked at 40.45 MB. The generator produced its first item in 0.02 ms and peaked at 0.00 MB, which only says it rounds to zero at two decimals. Both gave the same total. The generator never held the million values at once. The price is that it can be read once and cannot be indexed or measured for length.

The last two lines show what the page's "robust" iterator is for. Removing everything below 5 from a list while looping over it left `[1, 3, 5, 6, 7, 8, 9]`, since the loop's position moved on after each removal and skipped the element that slid into its place. Adding to a dictionary while looping over it raised a `RuntimeError` with the message "dictionary changed size during iteration." Python raised an error for the dictionary and said nothing for the list. Both are behaviors we observed here, and we did not read the documentation for either.

### 8.7 Experiment: new operation or new node

A small expression language has numbers, sums and products. We build the same language three ways and give each the same two jobs, evaluating and printing. The first design puts a method on each node class.

```python
# file: c24_s8_expr_methods.py
class Num:
    def __init__(self, v):
        self.v = v

    def eval(self):
        return self.v

    def show(self):
        return str(self.v)


class Add:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def eval(self):
        return self.a.eval() + self.b.eval()

    def show(self):
        return f"({self.a.show()} + {self.b.show()})"


class Mul:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def eval(self):
        return self.a.eval() * self.b.eval()

    def show(self):
        return f"({self.a.show()} * {self.b.show()})"
```

The second is the classic Visitor. Nodes only have `accept`, and each operation is a visitor class with one method per node kind, with a base class that lists them all.

```python
# file: c24_s8_expr_visitor.py
class Num:
    def __init__(self, v):
        self.v = v

    def accept(self, vis):
        return vis.visit_num(self)


class Add:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def accept(self, vis):
        return vis.visit_add(self)


class Mul:
    def __init__(self, a, b):
        self.a, self.b = a, b

    def accept(self, vis):
        return vis.visit_mul(self)


class Visitor:                  # one method per node class
    def visit_num(self, n):
        raise NotImplementedError

    def visit_add(self, n):
        raise NotImplementedError

    def visit_mul(self, n):
        raise NotImplementedError


class Evaluate(Visitor):
    def visit_num(self, n):
        return n.v

    def visit_add(self, n):
        return n.a.accept(self) + n.b.accept(self)

    def visit_mul(self, n):
        return n.a.accept(self) * n.b.accept(self)


class Show(Visitor):
    def visit_num(self, n):
        return str(n.v)

    def visit_add(self, n):
        return f"({n.a.accept(self)} + {n.b.accept(self)})"

    def visit_mul(self, n):
        return f"({n.a.accept(self)} * {n.b.accept(self)})"
```

The third is Python's own way: frozen dataclasses for the nodes, and a function for each operation that uses a `match` statement to choose by node kind.

```python
# file: c24_s8_expr_match.py
from dataclasses import dataclass


@dataclass(frozen=True)
class Num:
    v: int


@dataclass(frozen=True)
class Add:
    a: object
    b: object


@dataclass(frozen=True)
class Mul:
    a: object
    b: object


def evaluate(e):
    match e:
        case Num(v):
            return v
        case Add(a, b):
            return evaluate(a) + evaluate(b)
        case Mul(a, b):
            return evaluate(a) * evaluate(b)


def show(e):
    match e:
        case Num(v):
            return str(v)
        case Add(a, b):
            return f"({show(a)} + {show(b)})"
        case Mul(a, b):
            return f"({show(a)} * {show(b)})"
```

Two later requests are written out as text to add to each design. The first adds an operation, the depth of a tree. The second adds a node, negation.

```python
# file: c24_s8_expr_changes.py
# Two later requests, as text to add to each design.
# Change 1: a new operation, the depth of a tree.
DEPTH_LEAF = '''
    def depth(self):
        return 1'''
DEPTH_NODE = '''
    def depth(self):
        d = max(self.a.depth(), self.b.depth())
        return 1 + d'''
VISIT_DEPTH = '''

class Depth(Visitor):
    def visit_num(self, n):
        return 1

    def visit_add(self, n):
        a, b = n.a.accept(self), n.b.accept(self)
        return 1 + max(a, b)

    def visit_mul(self, n):
        a, b = n.a.accept(self), n.b.accept(self)
        return 1 + max(a, b)
'''
MATCH_DEPTH = '''

def depth(e):
    match e:
        case Num(_):
            return 1
        case Add(a, b) | Mul(a, b):
            return 1 + max(depth(a), depth(b))
'''
# Change 2: a new node class, negation.
NEG_METHODS = '''

class Neg:
    def __init__(self, a):
        self.a = a

    def eval(self):
        return -self.a.eval()

    def show(self):
        return "-" + self.a.show()
'''
NEG_VISITOR = '''

class Neg:
    def __init__(self, a):
        self.a = a

    def accept(self, vis):
        return vis.visit_neg(self)
'''
V_BASE = '''
    def visit_neg(self, n):
        raise NotImplementedError'''
V_EVAL = '''
    def visit_neg(self, n):
        return -n.a.accept(self)'''
V_SHOW = '''
    def visit_neg(self, n):
        return "-" + n.a.accept(self)'''
NEG_MATCH = '''@dataclass(frozen=True)
class Neg:
    a: object


'''
M_EVAL = '''
        case Neg(a):
            return -evaluate(a)'''
M_SHOW = '''
        case Neg(a):
            return "-" + show(a)'''
```

The test builds the same 1,000 random expressions in all three designs and checks that every design evaluates and prints them identically. It counts statements, applies each change to each design, counts the existing definitions that had to be edited and checks that the changed code gives the right answers.

```python
# file: c24_s8_expr_test.py
import ast
import random
import re
import c24_s8_expr_methods as m
import c24_s8_expr_visitor as v
import c24_s8_expr_match as x
import c24_s8_expr_changes as c

rng = random.Random(4)


def make(kind, depth=0):
    """The same random expression in each design."""
    if depth > 3 or rng.random() < 0.3:
        n = rng.randint(1, 9)
        return (m.Num(n), v.Num(n), x.Num(n))
    op = rng.choice(["Add", "Mul"])
    left, right = make(kind, depth + 1), make(kind, depth + 1)
    return tuple(getattr(mod, op)(a, b) for mod, a, b
                 in zip((m, v, x), left, right))


ok = 0
for _ in range(1000):
    em, ev, ex = make(0)
    ev_ok = (em.eval() == ev.accept(v.Evaluate())
             == x.evaluate(ex))
    sh_ok = (em.show() == ev.accept(v.Show())
             == x.show(ex))
    ok += ev_ok and sh_ok
print(f"1,000 random expressions: {ok} agree in all 3 designs")


def stmts(path):
    t = ast.parse(open(path).read())
    return sum(isinstance(n, ast.stmt) for n in ast.walk(t))


FILES = (("methods on nodes", "c24_s8_expr_methods.py"),
         ("visitor classes", "c24_s8_expr_visitor.py"),
         ("dataclasses + match", "c24_s8_expr_match.py"))
for label, p in FILES:
    print(f"  statements, {label}: {stmts(p)}")


def defs(src):
    return {n.name: ast.dump(n) for n in ast.parse(src).body
            if isinstance(n, (ast.ClassDef, ast.FunctionDef))}


def edited(before, after):
    b, a = defs(before), defs(after)
    return sorted(k for k in b if b[k] != a.get(k))


def append_to(src, extra):
    """Add text at the end of the named class or function."""
    for name, text in extra.items():
        pat = rf"((?:class|def) {name}\b.*?)(\n\n\n|\Z)"
        def put(m, text=text):
            return m.group(1).rstrip("\n") + text + m.group(2)
        src = re.sub(pat, put, src, count=1, flags=re.S)
    return src


SRC = {k: open(f).read() for k, f in
       (("methods", FILES[0][1]), ("visitor", FILES[1][1]),
        ("match", FILES[2][1]))}

# Change 1: a new operation, the depth of a tree.
AFTER1 = {
    "methods": append_to(SRC["methods"], {
        "Num": c.DEPTH_LEAF, "Add": c.DEPTH_NODE,
        "Mul": c.DEPTH_NODE}),
    "visitor": SRC["visitor"] + c.VISIT_DEPTH,
    "match": SRC["match"] + c.MATCH_DEPTH}
# Change 2: a new node class, negation.
AFTER2 = {
    "methods": SRC["methods"] + c.NEG_METHODS,
    "visitor": append_to(SRC["visitor"] + c.NEG_VISITOR, {
        "Visitor": c.V_BASE, "Evaluate": c.V_EVAL,
        "Show": c.V_SHOW}),
    "match": append_to(
        SRC["match"].replace("def evaluate", c.NEG_MATCH
                             + "def evaluate"), {
            "evaluate": c.M_EVAL, "show": c.M_SHOW})}

TITLES = (("change 1, a new operation 'depth'", AFTER1),
          ("change 2, a new node class 'Neg'", AFTER2))
for title, after in TITLES:
    print(title + ":")
    for label in ("methods", "visitor", "match"):
        ns = {}
        exec(after[label], ns)                  # still valid
        k = edited(SRC[label], after[label])
        names = ", ".join(k) or "-"
        print(f"  {label:<8} {len(k)} edited: {names}")


# The changed versions do what they should.
ns = {n: {} for n in ("m", "v", "x")}
exec(AFTER1["methods"], ns["m"])
exec(AFTER1["visitor"], ns["v"])
exec(AFTER1["match"], ns["x"])
M, V, X = ns["m"], ns["v"], ns["x"]
tm = M["Add"](M["Num"](1), M["Mul"](M["Num"](2), M["Num"](3)))
tv = V["Add"](V["Num"](1), V["Mul"](V["Num"](2), V["Num"](3)))
tx = X["Add"](X["Num"](1), X["Mul"](X["Num"](2), X["Num"](3)))
print("depth of 1 + 2 * 3:", tm.depth(),
      tv.accept(V["Depth"]()), X["depth"](tx))
exec(AFTER2["methods"], ns["m"])
exec(AFTER2["visitor"], ns["v"])
exec(AFTER2["match"], ns["x"])
nm = ns["m"]["Neg"](ns["m"]["Num"](5))
nv = ns["v"]["Neg"](ns["v"]["Num"](5))
nx = ns["x"]["Neg"](ns["x"]["Num"](5))
print("value of -5:", nm.eval(),
      nv.accept(ns["v"]["Evaluate"]()), ns["x"]["evaluate"](nx))
```

```text
1,000 random expressions: 1000 agree in all 3 designs
  statements, methods on nodes: 21
  statements, visitor classes: 36
  statements, dataclasses + match: 19
change 1, a new operation 'depth':
  methods  3 edited: Add, Mul, Num
  visitor  0 edited: -
  match    0 edited: -
change 2, a new node class 'Neg':
  methods  0 edited: -
  visitor  3 edited: Evaluate, Show, Visitor
  match    2 edited: evaluate, show
depth of 1 + 2 * 3: 3 3 3
value of -5: -5 -5 -5
```

All 1,000 expressions agreed in all three designs. The sizes were 21 statements for methods, 36 for the visitor, and 19 for dataclasses with `match`. The visitor was the largest by a wide margin, because every node needs an `accept` and the base class lists every visit.

The two changes pulled in opposite directions, which is the whole story of the pattern. Adding the depth operation edited 3 existing classes in the methods design, `Add`, `Mul` and `Num`, and nothing in the visitor or `match` designs, which just gained a class or a function. Adding the negation node edited nothing in the methods design, which just gained a class, 3 definitions in the visitor design, `Visitor`, `Evaluate` and `Show`, and 2 in the `match` design, `evaluate` and `show`. This is the page's pair of sentences measured. Visitors "make it easy to add operations," and it is "hard to add new subclasses of Element," and the cost grows with each operation already written.

The `match` design had the visitor's strength and a smaller cost than the visitor, 2 edits against 3 and half the statements, because Python can choose by the node's class and does not need `accept` to do it. It has no base class to keep in step. In languages without that, `accept` is how double dispatch gets done.

### 8.8 Experiment: the standard library's visitor

Python ships a Visitor for its own syntax trees. The documentation describes `ast.NodeVisitor` as "a node visitor base class that walks the abstract syntax tree and calls a visitor function for every node found." Its `visit` "calls the method called `self.visit_classname`... or `generic_visit()` if that method doesn't exist," and the documentation warns that "child nodes of nodes that have a custom visitor method won't be visited unless the visitor calls `generic_visit()` or visits them itself." We try the warning on the source `total = 1 + 2 * 3`, which contains three numbers. The first visitor counts numbers, the second adds a `visit_BinOp` that does nothing, and the third adds one that calls `generic_visit`.

```python
# file: c24_s8_nodevis.py
import ast

SRC = "total = 1 + 2 * 3"


class CountNums(ast.NodeVisitor):
    def __init__(self):
        self.nums = 0

    def visit_Constant(self, node):
        self.nums += 1


class StopAtBinOp(CountNums):
    def visit_BinOp(self, node):  # a custom visit method...
        pass                      # ...that skips the children


class KeepGoing(CountNums):
    def visit_BinOp(self, node):
        self.generic_visit(node)  # asks for the children


tree = ast.parse(SRC)
for cls in (CountNums, StopAtBinOp, KeepGoing):
    v = cls()
    v.visit(tree)
    print(f"{cls.__name__:<11} numbers found: {v.nums}")
```

```text
CountNums   numbers found: 3
StopAtBinOp numbers found: 0
KeepGoing   numbers found: 3
```

The plain counter found all 3 numbers. The version with an empty `visit_BinOp` found 0, since the numbers sit inside the operations and the visitor never went in. Calling `generic_visit` brought back all 3. There is no `accept` anywhere: the base class picks the method by building a name from the node's class, so the double dispatch is done by a lookup by name, which is also how Python's flexibility replaces the pattern's boilerplate. The pattern is intact, and the price is a trap, easy to fall into, that the page warns about.

### 8.9 A real story: three language features

Each of the three patterns is partly built into Python, and the documentation shows how, without using the pattern names. The documentation says the protocol is what lets containers and iterators "be used with the `for` and `in` statements," so the `for` loop is, in our reading, the external iterator in everyday use, and generators are the documented convenient way to write one. The `ast` module is a Visitor that gets its double dispatch from a method name. And the chain has no standard-library counterpart that we read, so we make no claim about one. The chain is the pattern that the language gives you the least help with, and our experiment suggests the reason: the list-and-loop version was both simpler and safer.

The pages also leave things unsaid. The iterator pages do not describe what a list does when it is changed during a loop, which we observed and did not look up. The `ast` page says nothing about performance or the cost of `generic_visit`, and our experiment counted only numbers found.

### 8.10 What it costs

A chain costs the guarantee that anyone answers: 161 requests fell off the end in silence, and a forgetful link lost 6,445. An iterator costs the ability to look back or ask how long it is, and a generator can be read only once. It also puts the caller at the mercy of changes made during the loop. A visitor costs the ability to add node kinds cheaply, since 3 definitions had to change for one new node, and the classic form is the largest design by far, 36 statements against 19.

### 8.11 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A request that one of several handlers should take | A list of handlers and a loop | The runner forwards, links cannot forget |
| Requests that may have no handler | An explicit last handler | 161 were dropped silently without one |
| Order that changes by case | Handlers as data | Six orders, no code change |
| Looping over a big or unbounded source | A generator | 0.02 ms to the first item, not 627.40 ms |
| Looping more than once | A container that returns a new iterator | `OneShot` gave 0 on the second pass |
| Removing while looping | Build a new list, or loop over a copy | The in-place loop skipped elements |
| Operations are added often, node kinds rarely | Visitor, or `match` in Python | 0 edits for a new operation |
| Node kinds are added often, operations rarely | Methods on the nodes | 0 edits for a new node |
| Walking Python source | `ast.NodeVisitor` | It is in the standard library |

### 8.12 Common misconceptions

**"The chain guarantees someone handles the request."** The page says the opposite, and 161 requests proved it.

**"An iterator is the same as a collection."** A collection that is its own iterator gave 0 items on the second pass.

**"A generator is a faster list."** It is a way to avoid holding the list. It took 0.02 ms to the first item and could be read once.

**"Visitor makes a design easier to extend."** It makes one kind of extension easy and the other hard, and the visitor design was the largest of the three.

**"A custom visit method visits the children too."** The empty `visit_BinOp` found 0 of 3 numbers.

### 8.13 What we traded away

We chose to separate what is done to a structure from the structure itself: a request from its handler, a loop from its container, an operation from its nodes. We gave up the plain method call on the object in front of us. In return, handlers could be reordered without code changes, a million values did not have to exist at once, and a new operation cost 0 edits. What toys cannot tell you is how many node kinds your real structures have and how often each kind of change arrives, and that ratio, and not the pattern, decides whether the Visitor or the plain methods are the cheaper design.

*That finishes the catalog, and the next section turns it around: it looks at what goes wrong when patterns are applied by habit, the anti-patterns, and at when the best use of a pattern is none at all.*

## 9. Anti-Patterns and When Not to Use Patterns

### 9.1 The headache

Go back to the second team from the first section, the one whose class had a name made of four pattern words and returned the number 5. Nobody on that team thought they were doing anything wrong. Each class had a pattern's name on it, and each pattern was in the book.

Meanwhile a developer on that team is tracing why an order did not reach the warehouse. The code says `emit("order_placed", order)`. A search for the warehouse function finds the function and its definition, and no place that calls it. The call is somewhere else, in a registration line, behind a dictionary.

Neither team made a mistake that the catalog warns about. They made a different one: they used a pattern without a problem, or a pattern whose cost they had not counted. This section is about recognizing that, and it ends the tour of the catalog by putting its price tags in one place.

### 9.2 Building the vocabulary

An **anti-pattern**, in the words of its Wikipedia entry, is "any common but counterproductive solution to some class of problem." The page says the term was coined by Andrew Koenig in 1995, and gives it two traits: it is a commonly used way of working that seems appropriate and effective at first but has more drawbacks than benefits, and a different, documented, repeatable and effective way to solve the same problem exists. We used the word loosely in the first section, and this is the definition we now mean. The page names several in software, among them the **god object**, where one class handles all control; the **magic number**, an unexplained literal value; the **poltergeist**, a short-lived controller class that exists only to call methods on other classes; and the **big ball of mud**, a system with no discernible architecture. Those descriptions are summaries of the page and not quotations.

A related idea comes from outside the pattern world. **YAGNI** stands for "You Aren't Gonna Need It," and Martin Fowler describes it as "a statement that some capability we presume our software needs in the future should not be built now." His article counts what a presumptive feature costs, and the four costs are worth naming. The *cost of build* is "all the effort spent on analyzing, programming, and testing this now useless feature." The *cost of delay* is what the team could have shipped instead. The *cost of carry* is that "the code for the presumptive feature adds some complexity to the software," which "makes it harder to modify and debug that software." And the *cost of repair* is what it takes to fix the feature when the guess was wrong. He adds a condition: "Yagni is only a viable strategy if the code is easy to change."

Python's own guidelines, written as aphorisms in PEP 20, point the same way: "Simple is better than complex," "Complex is better than complicated," "Flat is better than nested," and "If the implementation is hard to explain, it's a bad idea."

The difference between a pattern and an anti-pattern is therefore not in the shape of the code. A Strategy class that swaps three live shipping rules is the first, and a Strategy class that returns a constant is the second. The shape is the same, and what differs is whether a problem exists and whether its price was counted.

### 9.3 What must it do?

An answer to the question "should I use a pattern here?" has to rest on something countable, or it is a matter of taste, and taste is how the second team in 9.1 got where it was. We test two forms of misuse against the cost-of-carry and cost-of-repair ideas from the YAGNI article, and then lay out everything the chapter measured in one table.

### 9.4 Experiment: the pattern with no problem

The plain design is one function that adds 5 to the subtotal, because the shipping fee is always 5. The heavy design is the second team's class, written out: a strategy interface, a strategy that returns 5, a factory that creates it from a string, a provider that gives out the factory, and a `Checkout` that puts them together.

```python
# file: c24_s9_plain.py
def total(subtotal, kg):
    return subtotal + 5
```

```python
# file: c24_s9_heavy.py
class ShippingCostStrategy:
    def fee(self, subtotal, kg):
        raise NotImplementedError


class FlatFiveStrategy(ShippingCostStrategy):
    def fee(self, subtotal, kg):
        return 5


class ShippingCostStrategyFactory:
    def create(self, kind):
        if kind == "flat5":
            return FlatFiveStrategy()
        raise ValueError(kind)


class ShippingCostStrategyFactoryProvider:
    def get_factory(self):
        return ShippingCostStrategyFactory()


class Checkout:
    def __init__(self, provider):
        factory = provider.get_factory()
        self.strategy = factory.create("flat5")

    def total(self, subtotal, kg):
        return subtotal + self.strategy.fee(subtotal, kg)
```

The test checks that the two give the same answer, counts classes and statements, and counts the different functions that run to start up and price one order, using Python's profiling hook, which stands in for how much a reader must open. Then the change that really arrives is applied to both. The fee now depends on the destination country, which is not a new kind of strategy but a new input. We count the existing definitions that had to be edited, using Python's syntax tree. Callers need updating in both designs equally and are not counted.

```python
# file: c24_s9_heavy_test.py
import ast
import sys
import c24_s9_plain as plain
import c24_s9_heavy as heavy


def stmts(path):
    t = ast.parse(open(path).read())
    return sum(isinstance(n, ast.stmt) for n in ast.walk(t))


def classes(path):
    t = ast.parse(open(path).read())
    return sum(isinstance(n, ast.ClassDef) for n in ast.walk(t))


PROVIDER = heavy.ShippingCostStrategyFactoryProvider


def heavy_total():
    return heavy.Checkout(PROVIDER()).total(20, 2)


print("same answers:", plain.total(20, 2) == heavy_total())
print(f"plain: {classes('c24_s9_plain.py')} classes, "
      f"{stmts('c24_s9_plain.py')} statements")
print(f"heavy: {classes('c24_s9_heavy.py')} classes, "
      f"{stmts('c24_s9_heavy.py')} statements")


def distinct_functions(run):
    """Count the different functions of ours that run."""
    seen = set()

    def prof(frame, event, arg):
        name = frame.f_code.co_filename
        if event == "call" and "c24_s9_" in name \
                and "test" not in name:
            seen.add((frame.f_code.co_name, name))
    sys.setprofile(prof)
    run()
    sys.setprofile(None)
    return len(seen)


print("functions run to start up and price one order:")
print("  plain:", distinct_functions(
    lambda: plain.total(20, 2)))
print("  heavy:", distinct_functions(heavy_total))


# The change that arrives: the fee depends on the country.
def defs(src):
    out = {}
    for n in ast.parse(src).body:
        if isinstance(n, ast.FunctionDef):
            out[n.name] = ast.dump(n)
        elif isinstance(n, ast.ClassDef):
            for m in n.body:
                if isinstance(m, ast.FunctionDef):
                    out[f"{n.name}.{m.name}"] = ast.dump(m)
    return out


def edited(before, after):
    b, a = defs(before), defs(after)
    return sorted(k for k in b if b[k] != a.get(k))


src_p = open("c24_s9_plain.py").read()
new_p = src_p.replace("def total(subtotal, kg):",
                      "def total(subtotal, kg, country):")
HOME = '5 if country == "home" else 15'
new_p = new_p.replace("    return subtotal + 5",
                      f"    return subtotal + ({HOME})")
src_h = open("c24_s9_heavy.py").read()
new_h = src_h.replace("def fee(self, subtotal, kg):",
                      "def fee(self, subtotal, kg, country):")
new_h = new_h.replace("        return 5\n",
                      f"        return {HOME}\n")
SIG = "(self, subtotal, kg"
new_h = new_h.replace(f"def total{SIG}):",
                      f"def total{SIG}, country):")
new_h = new_h.replace("fee(subtotal, kg)",
                      "fee(subtotal, kg, country)")
ns_p, ns_h = {}, {}
exec(new_p, ns_p)
exec(new_h, ns_h)
co = ns_h["Checkout"](ns_h[PROVIDER.__name__]())
print("after 'fee depends on country':",
      ns_p["total"](20, 2, "abroad"), co.total(20, 2, "abroad"))
for label, a, b in (("plain", src_p, new_p),
                    ("heavy", src_h, new_h)):
    k = edited(a, b)
    print(f"  {label}: {len(k)} definitions edited")
    for name in k:
        print("    ", name)
```

```text
same answers: True
plain: 0 classes, 2 statements
heavy: 5 classes, 20 statements
functions run to start up and price one order:
  plain: 1
  heavy: 5
after 'fee depends on country': 35 35
  plain: 1 definitions edited
     total
  heavy: 3 definitions edited
     Checkout.total
     FlatFiveStrategy.fee
     ShippingCostStrategy.fee
```

Both designs gave the same answer. The plain one had 2 statements and no classes, and the heavy one had 20 statements in 5 classes. To price one order the plain design ran 1 function, and the heavy design ran 5, which is what someone has to read to answer "what is the fee?" This is the cost of carry from the YAGNI article, in a form we could count.

The change then shows why the machinery did not help. The heavy design was built to vary *which* algorithm is used. The change that arrived was a new *input* to the algorithm, and it cut straight through the structure: 3 definitions had to be edited, the interface, the one strategy and `Checkout.total`, against 1 in the plain design. The speculation guessed the wrong axis of change. The provider class, which only hands over the factory, is close to what the page's entry on the poltergeist describes, in our reading, since the entry talks about short-lived controllers and ours lives as long as the checkout.

### 9.5 Experiment: the pattern that hides the call

The second misuse comes from a good pattern. Observer, in the last section, let a feed announce changes without knowing its listeners. Used for a flow that always runs the same four steps, the same indirection costs something. We write an order flow two ways. The direct design calls the four steps in order.

```python
# file: c24_s9_bus_direct.py
LOG = []


def reserve_stock(order):
    LOG.append(("stock", order))


def send_receipt(order):
    LOG.append(("receipt", order))


def notify_warehouse(order):
    LOG.append(("warehouse", order))


def update_ledger(order):
    LOG.append(("ledger", order))


def place_order(order):
    reserve_stock(order)
    send_receipt(order)
    notify_warehouse(order)
    update_ledger(order)
```

The event design registers the same four functions for an event name, and `place_order` only announces the event.

```python
# file: c24_s9_bus_events.py
LOG = []
HANDLERS = {}


def on(event, fn):
    HANDLERS.setdefault(event, []).append(fn)


def emit(event, payload):
    for fn in HANDLERS.get(event, []):
        fn(payload)


def reserve_stock(order):
    LOG.append(("stock", order))


def send_receipt(order):
    LOG.append(("receipt", order))


def notify_warehouse(order):
    LOG.append(("warehouse", order))


def update_ledger(order):
    LOG.append(("ledger", order))


on("order_placed", reserve_stock)
on("order_placed", send_receipt)
on("order_placed", notify_warehouse)
on("order_placed", update_ledger)


def place_order(order, event="order_placed"):
    emit(event, order)
```

The test checks that both produce the same effects. Then it uses Python's syntax tree to count the places where one of the four functions is called by name, which is what a text search for a function's uses would find. Finally it runs 1,000 orders in which about 1 in 50 has a mistyped event name, which is our assumption, and in the direct design makes the same kind of slip in a call, a mistyped function name.

```python
# file: c24_s9_bus_test.py
import ast
import random
import c24_s9_bus_direct as d
import c24_s9_bus_events as b

NAMES = ["reserve_stock", "send_receipt", "notify_warehouse",
         "update_ledger"]


def call_sites(path):
    """Calls written out by name, which a search can find."""
    tree = ast.parse(open(path).read())
    hits = 0
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in NAMES):
            hits += 1
    return hits


d.place_order(1)
b.place_order(1)
print("same effects:", d.LOG == b.LOG)
print("calls of the four handlers visible to a code search:")
print("  direct design:", call_sites("c24_s9_bus_direct.py"))
print("  event design: ", call_sites("c24_s9_bus_events.py"))

# A mistyped event name: 1 order in 50 (our assumption).
rng = random.Random(5)
d.LOG.clear()
b.LOG.clear()
errors = 0
for n in range(1000):
    typo = rng.random() < 0.02
    b.place_order(n, "order_placd" if typo else "order_placed")
    try:
        if typo:
            d.reserve_stocks(n)       # the same slip, direct
        else:
            d.place_order(n)
    except AttributeError:
        errors += 1
        d.place_order(n)          # fixed at once
missed = 1000 - len({o for _, o in b.LOG})
print("1,000 orders, about 1 in 50 mistyped:")
print(f"  event design: {missed} orders did nothing, no error")
print(f"  direct design: {errors} errors raised on the spot")
```

```text
same effects: True
calls of the four handlers visible to a code search:
  direct design: 4
  event design:  0
1,000 orders, about 1 in 50 mistyped:
  event design: 21 orders did nothing, no error
  direct design: 21 errors raised on the spot
```

The effects were the same. The direct design had 4 call sites for the four handlers, visible to anyone who searches, and the event design had 0, since the handlers appear only as arguments to `on`. That is the developer's search in 9.1. And the mistyped name did different harm in each. In the event design, 21 orders did nothing and produced no error, since an event nobody listens to is not a mistake as far as `emit` can tell. In the direct design the same slip raised an error on the spot, 21 times.

None of this makes Observer wrong. The earlier section found that a fourth listener cost 0 edits in the observer design against 2 in the direct one. The point is that the benefit is real only when listeners come and go, and a flow that always runs the same four steps has no listeners coming and going. The same ideas showed in the Mediator section: its `Room` held 15 statements to a peer's 5, and the page for the pattern calls this risk a "monolith that's hard to maintain," which is the god object by another route.

### 9.6 The ledger

Every section of this chapter ended with a count. Here are all of them side by side, from our toy runs, with the price beside each benefit. They are measurements of small examples on one machine, run on Python 3.13, and they are not forecasts for your system.

| Pattern | What it bought | What it cost |
|---|---|---|
| Strategy | 40.11 ms down to 0.37 ms for the set-based choice at 6,000 items | The strategies accepted different inputs; as a class it took 26 statements against 12 as a function |
| Singleton | One instance | 12 of 18 test runs failed, and 100 of 100 thread trials made two instances without a lock |
| Factory Method | The caller never names the class | 9 statements against 4 for passing the class |
| Abstract Factory | 261 of 1,000 mixed deploys down to 0 | A class per family, a method per product |
| Builder | A checked, complete object | 10 of 28 swapped pairs slipped through positional calls, and the builder took 19 statements |
| Prototype | 100 slow loads down to 0 | Shallow copies shared state, and deep copies copied too much |
| Adapter | 4,586 wrong charges of 100,000 down to 0, and a vendor swap in 1 edit instead of 4 | One more layer |
| Facade | 672 of 1,000 orders without the fraud check down to 0 | It can be bypassed |
| Proxy | 901 store calls down to 50, and 200 loads down to 7 | 613 stale reads in the plain cache |
| Decorator | 3 wrappers instead of 7 classes | Order mattered: 1 log line against 3 |
| Composite | A new node kind with 0 edits instead of 3 | Depth 2,000 raised `RecursionError` |
| Bridge | 9 classes instead of 16 | A second hierarchy, and only worth it as both sides grow |
| Flyweight | 18.5 MB down to 6.4 MB | One change to a shared style reached 3,147 characters |
| State | Each status in one class | 45 statements against 21, and a new operation edited 3 definitions |
| Template Method | 910 and 90 leaked sources down to 0 | A subclass that overrode the template brought back 90 |
| Observer | A fourth listener with 0 edits instead of 2 | One change became 12 calls, and 10,000 closed widgets stayed alive |
| Command | 98.84 MB of snapshots down to 0.22 MB | Each action must know how to reverse itself |
| Mediator | 90 references down to 20, and a room-wide limit held at 20 against 50 | The `Room` held 15 statements against a peer's 5 |
| Chain of Responsibility | Order as data, with 4 results from 6 orders | 161 requests dropped silently, and 6,445 lost to one forgetful link |
| Iterator | 627.40 ms to first item down to 0.02 ms | A one-shot container gave 0 items on the second pass |
| Visitor | A new operation with 0 edits instead of 3 | A new node kind edited 3 definitions, and the classic form took 36 statements against 19 |

Read the table by rows to see what one pattern does. Read it by column to see the larger pattern of the chapter: nearly every benefit is a count of something that got cheaper, nearly every cost is a count of something that got harder to see, and the Python-specific entries often show a version with no classes that took most of the benefit.

### 9.7 A real story: three sources, one question

The sources for this section do not agree on a rule, which is useful. The Wikipedia entry's second trait, that "a different, documented, repeatable, and effective way to solve the same problem exists," is what turns a bad idea into an anti-pattern, and for most of our cases that way was a plain function or a plain call. Fowler's article says the strategy of not building speculative features only works "if the code is easy to change," so the advice is not "never prepare" but "keep the code malleable." And PEP 20 says "simple is better than complex," immediately followed by "complex is better than complicated." That sequence leaves room for a Visitor in a compiler, where the complexity answers a need, and none for a provider class that returns a factory.

The pages have limits. The Wikipedia entry does not mention the golden hammer or spaghetti code, so we did not use those terms. The YAGNI article describes the costs in prose and gives no measurements, and our counts are small substitutes. PEP 20 says nothing about patterns at all, and reading it as advice about them is ours.

### 9.8 What it costs

Avoiding patterns has a price as well. A team that never uses the vocabulary has the forty-minute whiteboard conversations from the first section, and a team that avoids all structure ends up with one long function whose conditionals repeat in every operation, which is where the State page says the pattern begins to pay. The measured cost of misuse, in this section, was 18 more statements and 4 more functions to read for a constant, 3 edits for a change that needed 1, and 21 orders that did nothing without an error. The measured cost of avoiding a pattern at the right moment is in the ledger: 672 orders without the check, 910 leaked sources, 4,586 wrong charges.

### 9.9 Which tool for which job?

| Situation | Reach for | Why |
|---|---|---|
| A problem you can point at today, with a count | The pattern, or the plain Python form of it | Ledger rows show the benefit when the problem is real |
| A change you expect someday | Wait, and keep the code easy to change | The heavy design guessed the wrong axis |
| A flow that always runs the same steps | Direct calls | 4 call sites a search can find, against 0 |
| A pattern's name is the only reason for a class | Delete the class | 20 statements against 2 for the same answer |
| Listeners that come and go | Observer, with guarded calls and weak references | 0 edits for a new listener |
| A rule about a whole group | A mediator, and a watch on its size | 15 statements against 5 |
| A shape you already use | Its name, in a comment or a review | The shared handle is the cheap part of a pattern |
| Two people explaining the same shape twice | The pattern's name, and its entry | The forty minutes come back |

### 9.10 Common misconceptions

**"Using patterns means the design is good."** The heavy checkout used five classes and answered the same question as a function of two statements.

**"An anti-pattern is a pattern that is always wrong."** A pattern and an anti-pattern can share a shape. What differs is whether a problem exists and whether the cost was counted.

**"Not using a pattern is the safe choice."** Without the facade, 672 of 1,000 orders went without the fraud check.

**"Indirection is free."** The event design hid all 4 call sites from a search and let 21 orders do nothing without an error.

**"Prepare for change by adding structure."** The structure was built for the wrong change, and the real one edited 3 definitions against 1.

### 9.11 What we traded away

We chose to treat every pattern as a bet with a counted price and to put those prices in one table, and gave up the comfort of the catalog's promise that each pattern is the answer to its problem. In return we can say which of a pattern's costs we saw and where the plain form was enough. What we cannot give you is the price in your own code, since the numbers here come from toys of our own making. The rule that survives is short: name the problem first, count the change you expect, and take the simplest form that handles it.

*That closes the tour, and the last section is only a few sentences: what to carry away from the chapter.*

## 10. Takeaway

A design pattern is a name for a shape that keeps turning up, and every shape in this chapter came with a price we could count: a number of classes, edits, megabytes or silent failures. Name the problem first, count the change you expect, and take the simplest form that handles it, which in Python is often a function, a generator or a plain call. Keep the pattern's name for the day two people need to explain the same shape twice.

---

## Sources

- Chapter 1 of Erich Gamma, Richard Helm, Ralph Johnson and John Vlissides, Design Patterns: Elements of Reusable Object-Oriented Software (1994), as hosted at people.csail.mit.edu (the copy does not name the book; we identify it from outside knowledge), for the four essential elements, the quotation from Christopher Alexander and the description of a pattern.
- Peter Norvig, "Lisp: Where Do We Come From? What Are We? Where Are We Going?" (talk outline, NASA Ames Research Center; no date shown), for the slide on 16 of 23 patterns being invisible or simpler and the definitions of invisible, informal and formal patterns. The page refers only to Lisp. The Strategy experiment, every count and the shipping example are ours, run on Python 3.13, and "anti-pattern" is defined by us.
- "Pattern Catalog" (index of patterns by family, hosted at people.csail.mit.edu; it names no source book), for the one-sentence intents of Singleton, Factory Method and Abstract Factory. It gives no code or consequences.
- Miško Hevery, "Root Cause of Singletons" (Google Testing Blog, 27 August 2008), for the lowercase and capital-S distinction and the global-state argument. The post gives no worked failures and no removal steps.
- "The import system", The Python Language Reference (Python 3.13), for the sys.modules cache quotations; the page does not say in so many words that a module loads once per name. The counter tests, the thread race (with a one-millisecond sleep that widens the window, our device), the importer comparison and the environment-mixing run are ours, on Python 3.13.
- The Builder page of the same MIT-hosted pattern reference (pat3b; its diagrams are images and were not read), for the intent, the applicability line and the three consequences, and the Prototype intent from the catalog page cited above.
- "copy: Shallow and deep copy operations" and "dataclasses: Data Classes", The Python Standard Library documentation (Python 3), for the definitions of shallow and deep copy, the warnings about recursive objects and copying too much, and the descriptions of kw_only, frozen=True and replace. The pages do not say whether replace works on a frozen instance, and we did not test it. The job settings, the swap test, the mail simulation (1 in 10 requests missing a field is our assumption) and the copy timings, which vary by machine, are ours, run on Python 3.13.

- The Adapter page (pat4a), the Facade page (pat4e) and the Proxy page (pat4g) of the same MIT-hosted pattern reference, and its structural-patterns chapter introduction (chap4-0), for the intents, the applicability lines, the consequences quoted and the one-line summaries. The diagrams are images and were not read, the code is C++, and the introduction gives no formal intents. The payment vendors (including vendor A's truncation, a pretend device of ours standing in for decimal-number rounding), the order subsystem, the fraud-check ticket, the cache, lazy and guard runs (the 1-in-10 writes, 7 of 200 documents opened and 1-in-5 guest requests are our assumptions) are ours, run on Python 3.13.
- "functools: Higher-order functions and operations on callable objects", "shutil: High-level file operations" and "io: Core tools for working with streams", The Python Standard Library documentation (Python 3), for the lru_cache, cache_clear, shutil and TextIOWrapper quotations. None of the pages uses a pattern name, so calling shutil facade-like and TextIOWrapper adapter-like is our reading; the shutil page does not say it is built on os.

- The Decorator (pat4d), Composite (pat4c), Bridge (pat4b) and Flyweight (pat4f) pages of the same MIT-hosted pattern reference, for the intents, applicability lines, quoted consequences and the intrinsic and extrinsic state definitions. The diagrams are images and were not read, the code is C++, and the Composite consequences are paraphrased from the page's list and are not quoted. The senders, the file tree, the message channels and the character document (29 glyphs, 1 in 10 bold, a font name rebuilt each time, all ours), their counts and the memory figures from tracemalloc, which vary by machine, are ours, run on Python 3.13.
- "Glossary" (the decorator and __slots__ entries) and "sys: System-specific parameters and functions" (sys.intern), The Python Standard Library and Language documentation (Python 3), for the quotations. Neither page uses a pattern name, so reading them as Decorator and Flyweight is ours. The pages do not say how much memory interning or slots saves. The wraps and recursion-limit observations come from our runs, and we did not read the functools page for them.

- The Strategy (pat5i), State (pat5h) and Template Method (pat5j) pages of the same MIT-hosted pattern reference, for the intents, applicability lines and the quoted consequences, hooks and primitive operations. The diagrams are images and were not read, and the code is C++. The statement that a strategy is chosen from outside and a state replaces itself is our wording. The dedupe timings and memory figures (one run, vary by machine), the order machine and its two changes, the three importers (the csv and api defects are planted by us, and 1 failing batch in 10 is our assumption) and the unittest run are ours, on Python 3.13.
- "Built-in Functions" (the sorted entry) and "unittest: Unit testing framework" (setUp, tearDown and the test fixture definition), The Python Standard Library documentation (Python 3), for the quotations. Neither page uses a pattern name, so reading sorted(key=...) as a Strategy and unittest as a Template Method is ours. The pages say nothing about how the framework is built inside, and we did not read its code.

- The Observer (pat5g), Command (pat5b) and Mediator (pat5e) pages of the same MIT-hosted pattern reference, for the intents, applicability lines and the quoted Command and Mediator consequences. The Observer consequences (notification, unexpected updates, push and pull) are summarized from the page's list and not quoted. The diagrams are images and were not read, and the code is C++. The distinction between Observer and Mediator is our wording. The price feed, the cascade, the failing listener (1 call in 10 is our assumption), the widget leak, the editor (100,000 random characters and 1,000 random edits, with memory from tracemalloc, which varies by machine) and the chat room are ours, run on Python 3.13.
- "weakref: Weak references", The Python Standard Library documentation (Python 3), for the quotations on weak references, WeakMethod and WeakSet. The page does not mention observers, so reading WeakSet as a container for them is ours, and we did not run it. The collection before the leak check is a forced gc.collect(), our device.

- The Chain of Responsibility (pat5a), Iterator (pat5d) and Visitor (pat5k) pages of the same MIT-hosted pattern reference, for the intents and the quoted consequences. The Visitor applicability conditions are summarized from the page and not quoted. The diagrams are images and were not read, and the code is C++. The approval chain (amounts with a long tail, the forgetful manager and the 6,445 lost requests are ours), the countdown and container experiments, the million-square timings and memory (one run, vary by machine), the three expression designs and their two changes are ours, run on Python 3.13.
- "Built-in Types" (the iterator and generator sections) and "ast: Abstract syntax trees" (NodeVisitor, visit and generic_visit), The Python Standard Library documentation (Python 3), for the quotations. Neither page uses a pattern name, so reading the iterator protocol and NodeVisitor as Iterator and Visitor is ours. We did not read the documentation on what happens when a list or a dictionary is changed during a loop, and the page says nothing about the cost of generic_visit.

- "Anti-pattern", Wikipedia, for the opening definition, the attribution to Andrew Koenig in 1995 and the two traits; the descriptions of the god object, magic number, poltergeist and big ball of mud are summarized from the page and not quoted. The page does not mention the golden hammer or spaghetti code.
- Martin Fowler, "Yagni" (martinfowler.com), for the definition, the four costs of a presumptive feature and the condition that the strategy needs code that is easy to change; and "PEP 20 - The Zen of Python" (peps.python.org), for the four aphorisms quoted. PEP 20 does not mention patterns, and applying it to them is ours. The shipping examples, the event-bus runs (1 order in 50 mistyped is our assumption), the profiling count of functions and the ledger of figures from this chapter's own runs are ours, on Python 3.13.

Verified on: 2026-12-17

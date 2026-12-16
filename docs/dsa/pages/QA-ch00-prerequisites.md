# Chapter 0: Prerequisites

*Before the first algorithm comes a short toolbox. This chapter gathers the habits and background that everything later leans on, one topic at a time.*

---

## How the chapter is organized

Chapter 0 is the ground floor: the habits, code basics and arithmetic that every later chapter assumes. It runs on two tracks, a machine track (0.1 to 0.5: how to plan, and how programs store things) and a math track (0.6 to 0.10: the reasoning and counting tools we use to judge algorithms). It is written one section at a time, and each section does the same four things: opens on a real puzzle or engineering headache, builds the vocabulary it needs, works through examples at the whiteboard (including one real-world story), and closes with a bridge to the next section.

Every Python block begins with a comment giving its file name, such as `# File: ch00/s0_1_computational_thinking/decomposition.py`. All the files run from the `code/ch00` folder with `python run_all.py`.

1. Computational Thinking (written)
2. Pseudocode and Flowcharts (written)
3. Variables, Data Types, Operators, Control Flow, Functions and Scope (written)
4. How Memory Works (written)
5. Number Representation (two parts; part a written)
6. Discrete Math: Sets, Functions, Relations, Logic and Proofs (two parts)
7. Counting
8. Logarithms, Exponents, Floor and Ceiling, Modular Arithmetic
9. Summations and Series
10. Probability and Expected Value

---

## 0.1 Computational Thinking

Somebody hands you a text file with four thousand lines of exam results and asks a single question: which class is struggling?

Most lines look like `Ana, 82`. Some have stray spaces, like `Ben,  91 `. One reads `Chloe,seventy`. A few are blank. One student apparently scored 105 out of 100. You scroll for ten seconds and your brain fogs over.

The tempting move is to start typing code right now and patch problems as they show up. That road ends in a 300-line tangle where fixing how names are read breaks how averages are computed, and nobody, including you next Tuesday, can say what the code is doing. Experienced programmers do something that looks dull and is actually the most powerful step: they think before they type. They use three habits so automatically that they rarely notice them. This section names those habits, shows each one earning its keep, and gives you code to run so you can watch it happen.

A note on the code. Every example in this book is written in Python 3 so you can run it, but the ideas are language-agnostic; swap in any language you like. The scripts use variables, loops and functions, which Section 0.3 covers properly. If something looks unfamiliar, the comments should carry you through.

### Building the vocabulary

**Computational thinking** is the habit of reshaping a problem until a machine, or a very literal-minded person, could solve it. Nobody has to write any code to do it. It is the thinking that makes the code easy to write. The goal is always to end up with an *algorithm*: a step-by-step recipe that can be followed without any guesswork. Chapter 1 makes that word precise; for now, "recipe" is enough.

Three habits make up computational thinking.

**Decomposition** means breaking a big problem into smaller pieces, where each piece can be solved and checked on its own. The gradebook above is not one problem. It is reading lines, rejecting nonsense, summarising, and printing, all tangled together until you pull them apart.

**Pattern recognition** is noticing that today's problem has the same shape as one you have already solved, so the solution can be reused instead of reinvented. You will see this one pay off in the middle of the section.

**Abstraction** is choosing which details matter for the question being asked and deliberately ignoring the rest. A map that shows every pebble is not a better map; it is an unreadable one.

Decomposition and abstraction are the pair people mix up, because both "make things simpler". They simplify in different directions.

| | Decomposition | Abstraction |
|---|---|---|
| The question it asks | What are the parts? | What can I ignore? |
| What it does | Splits the problem into pieces | Hides detail so the essentials stand out |
| Everyday example | A wedding split into food, venue, music, guests | A subway diagram that drops street geography |

One more word before we start, because the first example needs it. An **interface** is the agreement between two pieces of a solution about what gets handed across and in what form: "you give me a text line, I give you a name and a whole-number score." Hold onto that word; one very expensive story depends on it.

### At the whiteboard

#### Decomposition: the gradebook

Here is the plan for the messy file, drawn before a single line of code exists. Each box is a stage. A chain like this, where one stage's output feeds the next, is often called a *pipeline*.

```text
  raw text lines
        |
        v
  +-----------+   "Ana, 82"  ->  ("Ana", 82)
  |   parse   |   unreadable rows set aside, with a reason
  +-----------+
        |
        v
  +-----------+   scores outside 0-100 set aside, with a reason
  | validate  |
  +-----------+
        |
        v
  +-----------+   count, average, lowest score
  | summarise |
  +-----------+
        |
        v
  +-----------+   turn numbers into a printed report
  |  render   |
  +-----------+
```

Look at what the diagram bought us. "Chloe wrote 'seventy'" is now a parse-stage problem and nothing else. "Esha scored 105" is a validate-stage problem. If the averages look wrong, you know which box to open. Each box also gets a one-line interface: what goes in, what comes out. Read the comment above each function in the code and you will find exactly that.

```python
# File: ch00/s0_1_computational_thinking/decomposition.py
# Run:  python decomposition.py
#
# Problem: turn messy exam-result lines into a short class report.
# Decomposition: four small stages, each doing exactly one job.
# The comment above each function states its "interface": what goes in
# and what comes out. Agree on that first, and every stage can be
# written and tested alone.

RAW_LINES = [
    "Ana, 82",
    "Ben,  91 ",
    "Chloe,seventy",
    "Dev, 47",
    "",
    "Esha, 105",
    "Farid, 68",
]


# Stage 1 (parse), helper.
# IN: one raw text line.   OUT: (name, score) where score is an int.
# Raises ValueError with a readable reason if the line is unusable.
def parse_line(line):
    parts = line.split(",")
    if len(parts) != 2 or not parts[0].strip():
        raise ValueError("row is empty or not in 'name, score' form")
    try:
        score = int(parts[1].strip())
    except ValueError:
        raise ValueError("score is not a whole number")
    return parts[0].strip(), score


# Stage 1 (parse).
# IN: a list of raw lines.   OUT: (records, problems)
def parse_all(lines):
    records, problems = [], []
    for line in lines:
        try:
            records.append(parse_line(line))
        except ValueError as reason:
            problems.append((line, str(reason)))
    return records, problems


# Stage 2 (validate).
# IN: records.   OUT: (valid_records, problems)
def validate(records):
    valid, problems = [], []
    for name, score in records:
        if 0 <= score <= 100:
            valid.append((name, score))
        else:
            problems.append((f"{name}, {score}", f"score {score} is outside 0-100"))
    return valid, problems


# Stage 3 (summarise).
# IN: a NON-EMPTY list of valid records.   OUT: a dict of three facts.
def summarise(records):
    total = 0
    lowest = records[0]
    for name, score in records:
        total += score
        if score < lowest[1]:
            lowest = (name, score)
    return {"count": len(records), "average": total / len(records), "lowest": lowest}


# Stage 4 (render).
# IN: a summary dict and a list of problems.   OUT: one string to print.
def render(summary, problems):
    name, score = summary["lowest"]
    out = [
        "Class report",
        "------------",
        f"Students counted : {summary['count']}",
        f"Average          : {summary['average']:.1f}",
        f"Lowest           : {name} ({score})",
        "",
        f"Skipped rows ({len(problems)}):",
    ]
    for line, reason in problems:
        out.append(f"  - {line!r:16} {reason}")
    return "\n".join(out)


# Because each stage has a clear interface, we can test it by itself.
def self_check():
    assert parse_line("Ana, 82") == ("Ana", 82)
    assert parse_line("Ben,  91 ") == ("Ben", 91)
    assert validate([("Esha", 105)]) == ([], [("Esha, 105", "score 105 is outside 0-100")])
    assert summarise([("A", 50), ("B", 70)])["average"] == 60.0


# This block runs only when the file is executed directly.
if __name__ == "__main__":
    self_check()
    records, problems = parse_all(RAW_LINES)
    valid, more_problems = validate(records)
    if not valid:
        print("Nothing usable in the file.")
    else:
        print(render(summarise(valid), problems + more_problems))
```

Running it:

```text
Class report
------------
Students counted : 4
Average          : 72.0
Lowest           : Dev (47)

Skipped rows (3):
  - 'Chloe,seventy'  score is not a whole number
  - ''               row is empty or not in 'name, score' form
  - 'Esha, 105'      score 105 is outside 0-100
```

Notice `self_check()` near the bottom. We can test `parse_line` against a single line without building the whole report, which would be impossible if everything lived in one lump. Testing small pieces in isolation is a payoff of decomposition that people often undersell.

**A common misconception:** that decomposed pieces are independent. They are not. They are separate, but they still have to agree with each other, and the agreement is the interface. That is where the real damage happens, as the next story shows.

#### Industry story: the Mars Climate Orbiter

In December 1998, NASA launched the Mars Climate Orbiter, a spacecraft costing about $125 million. The mission was split, sensibly, among teams. Some software ran on the spacecraft. Other software ran on the ground and calculated, from the spacecraft's thruster firings, where the craft actually was.

That ground software reported the thrusters' *impulse*, the total push delivered, which is force multiplied by the time the force acts. The agreed interface said impulse would arrive in newton-seconds, the metric unit. The ground software, written by the contractor Lockheed Martin, produced it in pound-force seconds, the US customary unit. One pound-force is about 4.45 newtons, so every number was off by that factor, and the navigation software believed what it was handed.

Each small error was tiny. Over a nine-month flight they added up. On 23 September 1999 the orbiter began the engine burn meant to slow it enough for Mars's gravity to capture it (this step is called orbit insertion). It was too low on approach, and contact was lost. NASA's investigation board named the root cause: a piece of ground software that did not use the metric units the interface required.

Nobody's piece was badly decomposed. The pieces simply did not honour the handshake between them. Look back at our gradebook: every interface comment says what type of thing crosses the boundary. In real systems, the unit belongs in that sentence too.

#### Pattern recognition: three loops that are one loop

Here are three problems that sound unrelated: find the hottest day in a week, the longest word in a list, the cheapest flight in a set of offers. Write each the straightforward way, and the loops come out nearly identical. The file below does exactly that first, then pulls the shared shape out into a single function.

```python
# File: ch00/s0_1_computational_thinking/pattern_recognition.py
# Run:  python pattern_recognition.py
#
# Three problems that sound different. Written out the long way, their
# loops are the same loop wearing different clothes.

temps = {"Mon": 31, "Tue": 36, "Wed": 33}
words = ["tree", "orchard", "fig"]
flights = [
    {"name": "Dawn Air", "price": 212},
    {"name": "Skyline", "price": 189},
    {"name": "Nimbus", "price": 240},
]


# --- The long way: three separate loops -------------------------------
def hottest_day_v1(temps):
    best = None
    for day, t in temps.items():
        if best is None or t > temps[best]:
            best = day
    return best


def longest_word_v1(words):
    best = None
    for w in words:
        if best is None or len(w) > len(best):
            best = w
    return best


def cheapest_flight_v1(flights):
    best = None
    for f in flights:
        if best is None or f["price"] < best["price"]:
            best = f
    return best


# --- The pattern, pulled out ------------------------------------------
# What changed between the three loops? Only two things:
#   1. how to score an item (temperature, length, price)
#   2. whether bigger or smaller is better
# Those become slots you fill in when you call the function.
def best_by(items, score, highest=True):
    best = None
    best_score = None
    for item in items:
        s = score(item)
        if best is None:
            best, best_score = item, s      # first item wins by default
        elif (s > best_score) if highest else (s < best_score):
            best, best_score = item, s
    return best


if __name__ == "__main__":
    # 'lambda' just writes a tiny one-use function inline.
    hot = best_by(temps, score=lambda day: temps[day])
    long_word = best_by(words, score=len)
    cheap = best_by(flights, score=lambda f: f["price"], highest=False)

    print("Hottest day    :", hot)
    print("Longest word   :", long_word)
    print("Cheapest flight:", cheap["name"], cheap["price"])

    # Same answers as the three long-way loops...
    assert hot == hottest_day_v1(temps)
    assert long_word == longest_word_v1(words)
    assert cheap == cheapest_flight_v1(flights)
    # ...and as the language's own built-in version of this very pattern.
    assert long_word == max(words, key=len)
    assert cheap == min(flights, key=lambda f: f["price"])
    print("All five checks passed.")
```

```text
Hottest day    : Tue
Longest word   : orchard
Cheapest flight: Skyline 189
All five checks passed.
```

The skill here is not copy-and-paste. It is asking *what actually changed between the loops?* Only two things did: how to score an item, and whether bigger or smaller wins. Those two differences became slots you fill in when you call `best_by`. The function body, the part that never changes, now exists once, so a bug fixed there is fixed everywhere.

Programmers noticed this pattern so often that most languages ship their own version. The last two checks in the file compare our function with Python's built-in `max` and `min`. Whoever wrote those was doing pattern recognition too.

**A common misconception:** that pattern recognition means "this looks like something I have seen, so I will paste the old solution." The real move is spotting which part is fixed and which part varies, then giving the varying part a slot.

#### Abstraction: the map that lies on purpose

In 1931, an out-of-work draughtsman named Harry Beck, who had worked for the London Underground, produced a new kind of map of its railways. The existing maps laid the lines over the streets of London. Beck's diagram threw geography away: straight lines, even spacing, and only two facts that a rider needs, which stations exist and which are connected. The Underground's publicity office turned it down at first, partly because it did not show relative distances. It went on to become one of the most famous pieces of design of the twentieth century, and every Tube map today still carries a credit acknowledging his original.

The map is "wrong" about distance, and that is the whole point. A rider planning a journey is not asking how many kilometres separate two stations. They are asking where to change trains.

We can do the same with a made-up metro. The real network has distances, curves and street names. We keep one fact: who is next to whom.

```text
  Ash --- Birch --- Cedar --- Dune
            |         |
            |         |
          Fern ----- Elm
```

In code, that diagram is a lookup table listing, for each station, the stations next to it. The function below finds a route with the fewest stops by exploring in ripples: everything one stop away, then everything two stops away, and so on. (Chapter 29 gives this technique its proper name, breadth-first search.)

```python
# File: ch00/s0_1_computational_thinking/abstraction.py
# Run:  python abstraction.py
#
# A metro reduced to the one thing a rider's question needs:
# "which stations are directly next to which?" No distances, no curves,
# no street names. (Chapter 28 gives this structure its formal name: a graph.)

METRO = {
    "Ash":   ["Birch"],
    "Birch": ["Ash", "Cedar", "Fern"],
    "Cedar": ["Birch", "Dune", "Elm"],
    "Dune":  ["Cedar"],
    "Elm":   ["Cedar", "Fern"],
    "Fern":  ["Birch", "Elm"],
}


# Finds a route with the fewest stops, exploring outward in ripples:
# every station one stop away, then every station two stops away, and so on.
# IN: the metro table, a start, a goal.   OUT: a list of stations, or None.
def fewest_stops(metro, start, goal):
    from collections import deque  # a line where first in is first out

    waiting = deque([[start]])     # routes still to extend
    seen = {start}                 # stations we have already reached
    while waiting:
        route = waiting.popleft()
        here = route[-1]
        if here == goal:
            return route
        for neighbour in sorted(metro[here]):
            if neighbour not in seen:
                seen.add(neighbour)
                waiting.append(route + [neighbour])
    return None


if __name__ == "__main__":
    for start, goal in [("Ash", "Elm"), ("Dune", "Ash"), ("Fern", "Fern")]:
        route = fewest_stops(METRO, start, goal)
        print(f"{start} -> {goal}: {' > '.join(route)}   ({len(route) - 1} stops)")

    # Notice what this function never asked for: how far apart two
    # stations are. That omission is the abstraction doing its job.
    # It is also its limit: fewest stops is not the same as fastest trip.
```

```text
Ash -> Elm: Ash > Birch > Cedar > Elm   (3 stops)
Dune -> Ash: Dune > Cedar > Birch > Ash   (3 stops)
Fern -> Fern: Fern   (0 stops)
```

The function never mentions a distance, a street, or a colour. If the real network adds a station, you add one line to the table and nothing else changes.

**A common misconception:** that abstraction means being vague or fibbing. It means being exact about the things that matter to *this* question and silent about everything else. It also has a price, as the final comment in the file admits. Our table can tell you the fewest stops, but not the fastest trip, because two stops through a slow, long tunnel may take longer than three through a quick one. If the question changes, the abstraction may have to change with it.

#### Running everything

From the folder that holds `run_all.py`:

```text
cd code/ch00
python run_all.py
```

Or run any one file directly, for example `python s0_1_computational_thinking/abstraction.py`. Each later section in this chapter will drop its scripts into a new folder beside this one, and `run_all.py` will pick them up automatically.

You now have the three habits: split the problem, spot the repeat, hide what does not matter. Next, in 0.2, we will learn to write those plans down in a form that is neither vague English nor tied to any one programming language.

---

### Sources for 0.1

- Mars Climate Orbiter Mishap Investigation Board, *Phase I Report* (NASA, 10 November 1999)
- Transport for London, "Harry Beck's Tube map" (TfL heritage and design pages)
- London Transport Museum, Collections Online: entry on Harry Beck's diagrammatic Underground map
- Google Arts & Culture with TfL Corporate Archives, "Harry Beck: More than a Map"

Verified on: 2026-12-15

---

## 0.2 Pseudocode and Flowcharts

The ticket reads, in full: *Remove duplicates from the list.*

Three developers pick it up the same afternoon. All three finish fast, all three pass their own tests, and when the pieces are combined the app turns the list `[3, 1, 3, 2, 1]` into `[3, 1, 2]` on Monday, `[1, 2, 3]` on Tuesday, and `[3, 2, 1]` after Wednesday's release. Nobody wrote a bug. The sentence was the bug.

English works between people who share context and can ask follow-up questions. A machine can't ask, and neither can the teammate who has already gone home. The ticket left open whether the first copy or the last copy of a value survives, whether order matters, and whether the original list gets changed or a new one comes back. You need a way to write a method down so tightly that those questions have no room to exist, without tying yourself to the punctuation of one programming language. That is the job of pseudocode, and its picture-drawing cousin, the flowchart.

### Building the vocabulary

**Pseudocode** is a structured, plain-language description of an algorithm's steps. It looks like code with the fussy parts removed: no semicolons, no brackets to balance, no library names. A computer never runs it. A person reads it, and any programmer can translate it into whatever language the job needs.

**A flowchart** draws the same plan as a diagram. Boxes are actions, questions branch the path, and arrows show what happens next. Where pseudocode says things in words, a flowchart lets you trace a finger along the route.

Both describe **control flow**, the order in which steps run, and nearly everything in this book is built from three kinds of step:

- **Sequence:** do this, then that.
- **Selection:** ask a yes/no question and take one path or the other.
- **Iteration:** repeat some steps until a condition says stop.

The three notations people confuse most are these, so here they are side by side. Real code belongs in the table because the other two exist to serve it.

| | Pseudocode | Flowchart | Real code |
|---|---|---|---|
| Written for | People, in any language | People, at a glance | A machine, and people |
| Its strength | Compact and exact about steps | Branches and loops are visible | Can be run and tested |
| Its weakness | Vague lines can hide unfinished thinking | Sprawls quickly past a dozen boxes | Syntax can bury the idea |

Pseudocode has no official standard, so every textbook invents its own dialect. This book uses the following conventions, and you are welcome to borrow them.

```text
FUNCTION name(a, b)            // comments start with //
    x <- 5                     // <- assigns a value
    IF x = 5 AND b > 2         // = compares; <- assigns
        ...                    // indentation shows what belongs
    ELSE IF ...                //   to the line above it
        ...
    ELSE
        ...
    WHILE condition            // repeat while it stays true
        ...
    FOR EACH item IN items     // visit every item once
        ...
    RETURN value               // hand an answer back

items[0]        first element (counting starts at 0)
length(items)   how many elements
NONE            "no value here"
REQUIRE ...     a promise about the input; if it is broken,
                the function owes the caller nothing
```

### At the whiteboard

#### Pinning down the vague ticket

Go back to *Remove duplicates from the list.* Here is the same sentence after one careful person has written it as pseudocode. Notice how many decisions the comments have to make, because the lines cannot be written without making them.

```text
FUNCTION dedupe_keep_first(items)
    // Returns a NEW list; items itself is not modified.
    // Each value appears once, at the position of its first
    // appearance. Original order is preserved.
    seen   <- empty set
    result <- empty list
    FOR EACH x IN items
        IF x is not in seen
            add x to seen
            append x to result
    RETURN result
```

A *set* here is a collection that remembers which values it has met and can answer "have I seen this one?" almost instantly. Chapters 11 and 12 build one from scratch. The script below runs all three of Monday-to-Wednesday's readings, then the pinned-down version.

```python
# File: ch00/s0_2_pseudocode_and_flowcharts/ambiguity.py
# Run:  python ambiguity.py
#
# The spec, in full: "Remove duplicates from the list."
# Three programmers, one sentence, three honest readings.

items = [3, 1, 3, 2, 1]


# Reading A: keep each value's FIRST appearance, in original order.
def reading_a(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


# Reading B: "tidy" means sorted, one of each.
def reading_b(xs):
    return sorted(set(xs))


# Reading C: keep each value's LAST appearance, in original order.
def reading_c(xs):
    seen, out = set(), []
    for x in reversed(xs):
        if x not in seen:
            seen.add(x)
            out.append(x)
    out.reverse()
    return out


# The pinned-down version, matching the pseudocode in the chapter:
# first appearance wins, original order kept, a NEW list is returned,
# and the input list is left untouched.
def dedupe_keep_first(items):
    seen = set()
    result = []
    for x in items:
        if x not in seen:
            seen.add(x)
            result.append(x)
    return result


if __name__ == "__main__":
    print("input    :", items)
    print("reading A:", reading_a(items))
    print("reading B:", reading_b(items))
    print("reading C:", reading_c(items))
    print()

    before = list(items)
    print("pinned   :", dedupe_keep_first(items))
    assert items == before, "the function must not modify its input"
    assert dedupe_keep_first([]) == []
    assert dedupe_keep_first([7, 7, 7]) == [7]
    print("input after the call:", items, "(unchanged)")
```

```text
input    : [3, 1, 3, 2, 1]
reading A: [3, 1, 2]
reading B: [1, 2, 3]
reading C: [3, 2, 1]

pinned   : [3, 1, 2]
input after the call: [3, 1, 3, 2, 1] (unchanged)
```

Three readings, three answers, one pinned version. Look at the last two lines: the function leaves its input alone, a promise that existed only in a comment until we wrote it down.

**A common misconception:** that pseudocode is code written with a lazier attitude. It is the opposite. Every line must still be a step that a stranger could carry out mechanically. "Sort out the duplicates somehow" is not a step; it is a sticky note over a hole. A quick test is to ask of each line, "could someone who has never seen this problem do this without a single question?" If not, the line is hiding work.

#### A flowchart for a loop

Flowcharts did not begin with computers. In December 1921 Frank and Lillian Gilbreth presented a paper called "Process Charts" to the American Society of Mechanical Engineers, proposing a way to draw how work moves through a process so that it can be seen and improved. In the mid-1940s Herman Goldstine and John von Neumann adapted the same idea to plan programs for the earliest electronic computers, and their 1947 report on planning and coding problems carries the original programming flowcharts.

Here is a flowchart for a task you have done in your head many times: finding the largest number in a list. Real flowcharts draw a question as a diamond; plain text cannot draw one cleanly, so round brackets mark each question here, and `n` means the number of items.

```text
           +------------------+
           |      START       |
           +--------+---------+
                    |
                    v
           +------------------+
           | best <- items[0] |
           | i <- 1           |
           +--------+---------+
                    |
                    v
     +-------> ( i < n ? ) ---- no -----+
     |              |                   |
     |              | yes               |
     |              v                   |
     |    ( items[i] > best ? )         |
     |       |              |           |
     |       | yes          | no        |
     |       v              v           |
     | +------------------+ |           |
     | | best <- items[i] | |           |
     | +-----+------------+ |           |
     |       |              |           |
     |       v              v           |
     |   +----------------------+       |
     +---| i <- i + 1           |       |
         +----------------------+       |
                                        |
                                        v
                                 +-------------+
                                 | RETURN best |
                                 +-------------+
```

Follow the spine down the middle. The loop is the arrow that leaves the bottom box and returns to the first question: each trip around handles one item. When `i < n` finally fails, the path on the right escapes the loop and returns the answer. The same plan as pseudocode:

```text
FUNCTION find_max(items)
    REQUIRE items has at least one element
    best <- items[0]
    i <- 1
    WHILE i < length(items)
        IF items[i] > best
            best <- items[i]
        i <- i + 1
    RETURN best
```

The way to check a plan like this before trusting it is to *trace* it: follow the steps by hand on a small input and write down every variable after every step. The finished record is a *trace table*. The script prints one for the list `[4, 9, 2, 9, 7]`.

```python
# File: ch00/s0_2_pseudocode_and_flowcharts/find_max_trace.py
# Run:  python find_max_trace.py
#
# The flowchart in the chapter, as code, plus a "trace table": a record
# of every variable after every step, the way you would do it by hand.

def find_max(items):
    best = items[0]
    i = 1
    while i < len(items):
        if items[i] > best:
            best = items[i]
        i = i + 1
    return best


def find_max_traced(items):
    best = items[0]
    i = 1
    print(f"{'i':>2} | {'items[i]':>8} | {'best before':>11} | "
          f"{'items[i] > best?':<16} | best after")
    print("-" * 59)
    while i < len(items):
        before = best
        x = items[i]
        bigger = x > best
        if bigger:
            best = x
        print(f"{i:>2} | {x:>8} | {before:>11} | {str(bigger):<16} | {best:>10}")
        i = i + 1
    return best


if __name__ == "__main__":
    data = [4, 9, 2, 9, 7]
    print("items:", data, "  (best starts as items[0] =", data[0], ")\n")
    result = find_max_traced(data)
    print("\nreturned:", result)
    assert result == find_max(data) == max(data)

    # The pseudocode quietly assumed a non-empty list. Real inputs don't care.
    print()
    try:
        find_max([])
    except IndexError as err:
        print("find_max([]) ->", type(err).__name__ + ":", err)
```

```text
items: [4, 9, 2, 9, 7]   (best starts as items[0] = 4 )

 i | items[i] | best before | items[i] > best? | best after
-----------------------------------------------------------
 1 |        9 |           4 | True             |          9
 2 |        2 |           9 | False            |          9
 3 |        9 |           9 | False            |          9
 4 |        7 |           9 | False            |          9

returned: 9

find_max([]) -> IndexError: list index out of range
```

The trace shows `best` jumping to 9 once and holding there, which is exactly right, including when the second 9 arrives and does not replace the first. It also explains why `i` starts at 1: `best` already holds `items[0]`, so comparing it with itself would be wasted work. Starting the counter or stopping the loop one step off is called an *off-by-one error*, among the most common bugs in programming, and a trace table is the cheapest way to catch it.

The last line of the output is the REQUIRE line in the pseudocode earning its place. The plan quietly assumed at least one item, and an empty list crashes it. An input at the boundary of what a plan was designed for, such as an empty list, a single item, or every item identical, is an *edge case*. Writing REQUIRE (or handling the edge case) in the plan is far cheaper than discovering it in production.

**A common misconception:** that a flowchart is the "serious" version and pseudocode the casual one. Flowcharts are excellent for a loop with a couple of branches and miserable for anything longer, because the diagram sprawls across the page and the eye loses the thread. Most working programmers reach for pseudocode and save flowcharts for the moments when a picture of the branching really would help.

#### From pseudocode to working code, edge cases first

Now a plan with enough traps to be interesting: find the *second-largest distinct value* in a list. The word "distinct" matters. In `[9, 9, 5]` the answer is 5, not 9, because the two 9s are the same value. If there is no such value (fewer than two different values), the answer is `NONE`.

The habit that makes this easy is to write down the awkward inputs before writing any logic. The code file lists them as `CASES`, with the pseudocode sitting at the top as the plan the code translates.

```python
# File: ch00/s0_2_pseudocode_and_flowcharts/second_largest.py
# Run:  python second_largest.py
#
# Pseudocode first. The code below is a translation of this plan.
#
# FUNCTION second_largest_distinct(items)
#     largest <- NONE
#     second  <- NONE
#     FOR EACH x IN items
#         IF largest = NONE OR x > largest
#             second  <- largest
#             largest <- x
#         ELSE IF x < largest AND (second = NONE OR x > second)
#             second <- x
#     RETURN second            // NONE if fewer than two distinct values


def second_largest_distinct(items):
    largest = None
    second = None
    for x in items:
        if largest is None or x > largest:
            second = largest
            largest = x
        elif x < largest and (second is None or x > second):
            second = x
    return second


# A tempting shortcut that looks equivalent: "if not largest" instead of
# "if largest is None". It breaks, because 0 counts as "not" in Python.
def buggy_second_largest(items):
    largest = None
    second = None
    for x in items:
        if not largest or x > largest:
            second = largest
            largest = x
        elif x < largest and (not second or x > second):
            second = x
    return second


# (input, expected answer). Every row is an edge case worth naming.
CASES = [
    ([4, 9, 2, 7], 7),       # ordinary
    ([9, 9, 5], 5),          # the maximum appears twice
    ([5], None),             # a single value
    ([], None),              # nothing at all
    ([3, 3, 3], None),       # only one distinct value
    ([0, -1], -1),           # zero is a real value, not "missing"
    ([-5, -2, -9], -5),      # all negative
    ([1, 2], 1),             # smallest legal size
]


if __name__ == "__main__":
    failures = 0
    for items, expected in CASES:
        got = second_largest_distinct(items)
        ok = got == expected
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {str(items):<14} -> {got!s:<5} (expected {expected})")
    print()

    bug = buggy_second_largest([0, -1])
    print(f"buggy version on [0, -1]: {bug}   (expected -1)")
    assert failures == 0
    assert bug != -1
    print("\nAll cases passed; the shortcut really is broken.")
```

```text
PASS  [4, 9, 2, 7]   -> 7     (expected 7)
PASS  [9, 9, 5]      -> 5     (expected 5)
PASS  [5]            -> None  (expected None)
PASS  []             -> None  (expected None)
PASS  [3, 3, 3]      -> None  (expected None)
PASS  [0, -1]        -> -1    (expected -1)
PASS  [-5, -2, -9]   -> -5    (expected -5)
PASS  [1, 2]         -> 1     (expected 1)

buggy version on [0, -1]: 0   (expected -1)

All cases passed; the shortcut really is broken.
```

The most instructive part is the broken shortcut at the bottom. Writing `if not largest` instead of `if largest is None` reads naturally and works for almost every list, but in Python the number 0 counts as "not", so a perfectly real zero gets mistaken for "nothing yet". The pseudocode says `largest = NONE`, which means exactly one thing; the shortcut said something subtly different, and only the edge case `[0, -1]` exposed it.

**A common misconception:** that a good plan lets you skip testing. A plan is something you test by tracing. Code is something you test by running cases. You want both, because a plan can be right and its translation wrong, as the shortcut just showed.

#### Industry story: when the plan itself is what breaks

Writing the plan down precisely is not a beginner's exercise that professionals outgrow. Since 2011, engineers at Amazon Web Services have written their most critical designs in a specification language called TLA+. A *formal specification* is a description exact enough that a tool can check it mechanically, and the tool in question is a *model checker*, a program that explores every situation a design can get into and hunts for one that breaks a rule. Their companion language, PlusCal, was intended in the authors' words as a direct replacement for pseudocode.

One of their first big wins was DynamoDB, Amazon's database service. The part that decides how copies of data stay in step and how servers join and leave the group was specified in about 939 lines of TLA+. Checking it found three bugs, some that only appeared after a specific sequence of 35 events. The designer had already tested extensively and written careful informal arguments for why it was correct.

No tester types a 35-step sequence by accident. The lesson is not "everyone should use TLA+". It is that being precise about the plan, before any code exists, finds a different family of bugs than testing the code ever will. The same instinct, at a far smaller scale, is why our little `dedupe_keep_first` comments settled three questions before a single line ran.

#### Running everything

From the `code/ch00` folder, `python run_all.py` runs every script in the chapter, including the ones from 0.1. To run just this section's scripts, give the path directly, for example `python s0_2_pseudocode_and_flowcharts/second_largest.py`.

Pseudocode leans on a small stock of ideas (variables, choices, loops, functions) that we have been using freely without stopping to name them, and Section 0.3 slows down and gives each one its proper definition.

---

### Sources for 0.2

- Frank B. Gilbreth and Lillian M. Gilbreth, "Process Charts: First Steps in Finding the One Best Way to Do Work" (presented to the American Society of Mechanical Engineers, 1921)
- Herman H. Goldstine and John von Neumann, *Planning and Coding of Problems for an Electronic Computing Instrument*, Part II, Volume 1 (Institute for Advanced Study, 1947)
- Chris Newcombe, Tim Rath, Fan Zhang, Bogdan Munteanu, Marc Brooker and Michael Deardeuff, "How Amazon Web Services Uses Formal Methods," *Communications of the ACM*, April 2015
- IEEE Technology Navigator, "Flowcharts" (overview of the history and the standardised symbol set)

Verified on: 2026-12-15

---

## 0.3a Variables, Data Types and Operators

A shop's product page shows an average star rating. A new item has exactly two reviews, a 4 and a 3, and the page proudly displays **3 stars**. Any customer doing the sum in their head gets 3.5.

The developer swears the code is right: it added the two ratings and divided by 2. And in C, Java and quite a few other languages, the developer is right *for that language*. Divide one whole number by another and you get a whole number back; the `.5` is quietly thrown away. The machine did precisely what was written. What was written just wasn't what the author meant.

A huge share of beginner bugs live in that gap. Closing it takes three things, in order: a way to name values, a precise idea of what *kind* of value each one is, and a clear picture of what each symbol does to those values. That is this section.

A note on tools: the examples run in Python 3, but every idea carries over to any language. Where languages disagree, the text says so.

### Building the vocabulary

A **variable** is a name attached to a value so that later steps can refer to it. The step that attaches a name, or moves it to a different value, is called **assignment**. In this book's pseudocode it is written `x <- 5`.

A **data type**, or just *type*, is the kind of value something is, and it decides which operations make sense on it. Four types do most of the work:

- an **integer**: a whole number such as `7` or `-3`
- a **float** (short for floating-point number): a number with a decimal point such as `7.0` or `3.14`, stored approximately (Section 0.5 shows what "approximately" means)
- a **string**: text, such as `"7"` or `"Ana"`
- a **boolean**: exactly one of `true` or `false`

Section 0.2 also introduced `NONE`, a marker meaning "no value here". Python spells it `None`.

An **operator** is a symbol that combines or compares values, and the values it works on are its **operands**. In `7 + 2`, the `+` is the operator and 7 and 2 are the operands. There are three families: *arithmetic* (`+ - * /` and friends), *comparison* (`== < >` and friends, which answer yes or no), and *logical* (`AND`, `OR`, `NOT`, which combine yes/no answers).

Two pairs of ideas are easy to confuse, so it is worth separating them now.

**Static versus dynamic typing.** In statically typed languages such as C and Java you declare each variable's type up front, and the language checks the types *before* the program runs. In dynamically typed languages such as Python and JavaScript, the type belongs to the *value*, and checks happen *while* the program runs. The book's pseudocode doesn't declare types; the type is whatever the value is.

**Four look-alikes.** These four values print almost identically and behave very differently:

| Written as | Type | What `value + value` gives |
|---|---|---|
| `7` | integer | `14` (addition) |
| `7.0` | float | `14.0` (addition) |
| `"7"` | string | `"77"` (the two pieces of text are glued together) |
| `true` | boolean | not meaningful in most languages (Python allows it and counts `true` as 1) |

The pseudocode dialect from 0.2 gets four more operators and a few symbols, because "divide" is not one operation:

```text
a <- b / c       // true division:  7 / 2   = 3.5
a <- b DIV c     // whole-number division, rounding DOWN:
                 //                 7 DIV 2 = 3
a <- b MOD c     // remainder left over after DIV:
                 //                 7 MOD 2 = 1
=  !=  <  <=  >  >=          // comparisons
a AND b    a OR b    NOT a   // logical
```

### At the whiteboard

#### Names and values

Start with the smallest possible program and watch what the names do.

```text
  x <- 5          x ---> [ 5 ]

  y <- x          x ---> [ 5 ] <--- y

  x <- 9          x ---> [ 9 ]        y ---> [ 5 ]
```

After `y <- x`, both names point at the value 5. When `x` is later reassigned to 9, only `x` moves; `y` stays where it was. For whole numbers this picture is exactly right. Section 0.4 reveals what changes when the value is bigger and more interesting than a number, and why that matters a great deal.

The script below runs this, and then shows types and conversions on the look-alike values.

```python
# File: ch00/s0_3a_variables_types_operators/variables_and_types.py
# Run:  python variables_and_types.py

# --- Assignment: attach a name to a value ---------------------------
x = 5
y = x            # y names the value x names right now
x = 9            # x moves to a new value; y does not follow
print("x =", x, "  y =", y)

count = 3
count = count + 1    # as maths this is nonsense; as an instruction it is fine
print("count =", count)

# --- Every value has a type -----------------------------------------
print()
for v in [7, 7.0, "7", True, None]:
    print(f"{v!r:>6}  has type {type(v).__name__}")

# In Python the type belongs to the VALUE, not the name.
thing = 10
print("\nthing holds", type(thing).__name__, end="")
thing = "ten"
print(", then", type(thing).__name__)

# --- The same symbol means different things for different types -----
print("\n7 + 7     =", 7 + 7)
print("7.0 + 7.0 =", 7.0 + 7.0)
print("'7' + '7' =", repr("7" + "7"))
print("True + True =", True + True, "  (a Python quirk: True counts as 1)")

# --- Converting between types ---------------------------------------
print("\n7 + 0.5          =", 7 + 0.5, "   (int mixed with float: result is float)")
print("int('42') + 1    =", int("42") + 1, "   (text to number, on purpose)")
print("int(3.9), int(-3.9) =", int(3.9), int(-3.9), "  (chops the decimals; no rounding)")
print("round(3.9)       =", round(3.9))

# Python refuses to guess when a mix makes no sense.
try:
    "7" + 7
except TypeError as err:
    print("\n'7' + 7 -> TypeError:", err)

# Remember Chloe, "seventy", from section 0.1?
print()
for text in ["82", " 91 ", "seventy"]:
    try:
        print(f"int({text!r}) -> {int(text)}")
    except ValueError:
        print(f"int({text!r}) -> ValueError (not a whole number)")
```

```text
x = 9   y = 5
count = 4

     7  has type int
   7.0  has type float
   '7'  has type str
  True  has type bool
  None  has type NoneType

thing holds int, then str

7 + 7     = 14
7.0 + 7.0 = 14.0
'7' + '7' = '77'
True + True = 2   (a Python quirk: True counts as 1)

7 + 0.5          = 7.5    (int mixed with float: result is float)
int('42') + 1    = 43    (text to number, on purpose)
int(3.9), int(-3.9) = 3 -3   (chops the decimals; no rounding)
round(3.9)       = 4

'7' + 7 -> TypeError: can only concatenate str (not "int") to str

int('82') -> 82
int(' 91 ') -> 91
int('seventy') -> ValueError (not a whole number)
```

Three things in that output deserve a second look.

`count = count + 1` is nonsense as mathematics and perfectly fine as an instruction: *take the current value of `count`, add 1, and attach the name `count` to the result.* **A common misconception** is reading `=` as "equals". In most languages a single `=` (or `<-` in pseudocode) is a command to do something, and the symbol for asking "are these equal?" is a different one, usually `==`. Mixing them up is among the oldest bugs in the trade.

Next, `int(3.9)` gave 3, and `int(-3.9)` gave -3. Converting a float to an integer *chops off* the decimals; it does not round. If you wanted rounding, `round(3.9)` is the tool.

Finally, the last three lines are a callback. Chloe's score of "seventy" from the gradebook in 0.1 is exactly the kind of value that cannot become an integer, and `int()` says so loudly with an error. Remember that: *a loud failure is a gift*. The alternative is software that quietly guesses.

#### Industry story: when the software guesses the type for you

Genetics papers often come with spreadsheets listing gene symbols, short codes such as `MARCH1` (the symbol for a gene called "Membrane Associated Ring-CH-Type Finger 1") or `SEPT1`. Type those into Excel's default settings and the program decides, helpfully, that you must have meant a date. `MARCH1` becomes `1-Mar`. `SEPT1` becomes the first of September. The text you typed is gone; what the cell now holds is a date. Some symbols, like `2310009E13`, get read as a number in scientific notation and turn into `2.31E+13`.

This turned out to be everywhere. A 2016 study of about 3,597 published genetics papers found that roughly a fifth had gene lists corrupted this way. The damage is also *permanent*: once `1-Mar` replaces the text, you cannot tell whether it began life as `MARCH1` or as another gene whose symbol also looks like a date. Researchers later built tools to repair such lists and had to flag exactly those dates as ambiguous.

In 2020 the committee that standardises human gene names changed its guidelines and renamed about 27 genes so they could no longer be mistaken for dates: `MARCH1` became `MARCHF1`, and `SEPT1` became `SEPTIN1`. According to press reports, the committee's coordinator noted that it was easier to rename human genes than to change how the software behaves.

Programmers call this silent change of a value's type *implicit conversion*. It is convenient right up to the moment it destroys information. Python's behaviour in the script above is the opposite policy: ask it to add `"7" + 7` and it refuses with a `TypeError` instead of guessing. Either text or number, never a silent blend.

#### Operators, and the star-rating fix

Now we can go back to the shop. The script below starts with the two ratings, then walks through each family of operators, then uses DIV and MOD for a job they are perfect at: splitting a count of seconds into hours, minutes and seconds.

```python
# File: ch00/s0_3a_variables_types_operators/operators.py
# Run:  python operators.py

# --- The star-rating headache from the chapter opening ---------------
r1, r2 = 4, 3
total = r1 + r2
print("average with // (whole-number division):", total // 2)
print("average with /  (true division)         :", total / 2)

# --- Arithmetic operators -------------------------------------------
a, b = 7, 2
print()
print("7 + 2  =", a + b)
print("7 - 2  =", a - b)
print("7 * 2  =", a * b)
print("7 / 2  =", a / b, "   true division: always a decimal in Python 3")
print("7 // 2 =", a // b, "     whole-number division, rounds DOWN")
print("7 % 2  =", a % b, "     remainder left after //")
print("7 ** 2 =", a ** b, "    power")

# Rounding DOWN matters for negatives. C and Java round toward zero instead.
print("\n-7 // 2 =", -7 // 2, "  (C and Java would give -3)")
print("-7 % 2  =", -7 % 2, "   (C and Java would give -1)")
for p, q in [(7, 2), (-7, 2), (7, -2), (-7, -2), (12, 5)]:
    assert p == (p // q) * q + p % q   # // and % always fit back together


# --- DIV and MOD at work: seconds -> hours, minutes, seconds ----------
def split_seconds(total_seconds):
    hours = total_seconds // 3600
    rest = total_seconds % 3600
    minutes = rest // 60
    seconds = rest % 60
    return hours, minutes, seconds


print("\n3725 seconds ->", split_seconds(3725), "(hours, minutes, seconds)")
assert split_seconds(3725) == (1, 2, 5)
assert split_seconds(59) == (0, 0, 59)
assert split_seconds(3600) == (1, 0, 0)

# --- Precedence: which operator goes first ----------------------------
print("\n2 + 3 * 4   =", 2 + 3 * 4, "  (multiplication first)")
print("(2 + 3) * 4 =", (2 + 3) * 4, "  (parentheses override)")

# --- Comparison and logical operators ---------------------------------
print("\n5 == 5.0 :", 5 == 5.0, "  (equal value, different type: still equal)")
print("5 == '5' :", 5 == "5", " (a number is never equal to text)")
print("5 != 6   :", 5 != 6)
print("not (3 > 2 and 2 > 5) :", not (3 > 2 and 2 > 5))


# --- Short-circuiting: stop as soon as the answer is settled ----------
def loud(label, value):
    print(f"   evaluating {label}")
    return value


print("\nA and B, where A is False:")
print("   result:", loud("A", False) and loud("B", True))
print("C or D, where C is True:")
print("   result:", loud("C", True) or loud("D", False))
print("E and F, where E is True:")
print("   result:", loud("E", True) and loud("F", True))


# The practical use: guard a risky step with a safe test placed first.
def average_above(total, count, limit):
    return count != 0 and total / count > limit   # no division when count is 0


print("\naverage_above(10, 0, 2) =", average_above(10, 0, 2), "  (no crash)")
print("average_above(10, 4, 2) =", average_above(10, 4, 2))
```

```text
average with // (whole-number division): 3
average with /  (true division)         : 3.5

7 + 2  = 9
7 - 2  = 5
7 * 2  = 14
7 / 2  = 3.5    true division: always a decimal in Python 3
7 // 2 = 3      whole-number division, rounds DOWN
7 % 2  = 1      remainder left after //
7 ** 2 = 49     power

-7 // 2 = -4   (C and Java would give -3)
-7 % 2  = 1    (C and Java would give -1)

3725 seconds -> (1, 2, 5) (hours, minutes, seconds)

2 + 3 * 4   = 14   (multiplication first)
(2 + 3) * 4 = 20   (parentheses override)

5 == 5.0 : True   (equal value, different type: still equal)
5 == '5' : False  (a number is never equal to text)
5 != 6   : True
not (3 > 2 and 2 > 5) : True

A and B, where A is False:
   evaluating A
   result: False
C or D, where C is True:
   evaluating C
   result: True
E and F, where E is True:
   evaluating E
   evaluating F
   result: True

average_above(10, 0, 2) = False   (no crash)
average_above(10, 4, 2) = True
```

The first two lines of output are the opening headache, solved: `total // 2` gives the shop's 3, while `total / 2` gives the 3.5 the customers expected. In Python 3 the two kinds of division have two different symbols, which removes the ambiguity; in C and Java a single `/` does both jobs and picks by looking at the types of its operands. **A common misconception:** that `7 / 2` means the same thing in every language. It doesn't.

Here is how DIV and MOD peel the seconds apart:

```text
  3725 seconds
     |  DIV 3600 -> 1 hour       MOD 3600 -> 125 left over
     v
  125 seconds
     |  DIV 60   -> 2 minutes    MOD 60   -> 5 left over
     v
  5 seconds             answer: 1 h  2 min  5 s
```

Two details trip people up. The first is negative numbers. Python's `//` rounds *down*, so `-7 // 2` is `-4`, and `%` is arranged so that `(p // q) * q + p % q` always gives back `p`, which the script asserts for several sign combinations. C and Java chop toward zero instead and give `-3` and `-1`. The same symbols, different answers. When code crosses languages, test the negatives.

The second is the **short-circuit**. In `A AND B`, if `A` is false the answer is already settled, so most languages never look at `B`. Likewise, `A OR B` stops once `A` is true. The `loud` function makes this visible: only the lines that actually ran announce themselves. **A common misconception** is that both sides always get evaluated. They don't, and good programmers lean on that. `count != 0 and total / count > limit` is safe even when `count` is zero, because the division is never reached. Put the safe test first.

#### Money: a realistic case where the type is the decision

The last example is an invoice, and it is where choosing a type stops being academic. Money must add up exactly, and floats can't promise that. The script adds ten items of $0.10 both ways, then builds a small invoice with discount and tax entirely in whole cents.

```python
# File: ch00/s0_3a_variables_types_operators/money_in_cents.py
# Run:  python money_in_cents.py
from decimal import Decimal   # a type for exact decimal arithmetic

# Ten items at $0.10 each, added with decimals (floats).
float_total = 0
for _ in range(10):
    float_total = float_total + 0.10
print("float total   :", float_total, "  equals 1.0?", float_total == 1.0)
print("0.1 + 0.2 == 0.3?", 0.1 + 0.2 == 0.3, "  (section 0.5 explains why)")


# The same job with whole numbers of cents.
def format_money(cents):
    assert cents >= 0
    return f"${cents // 100}.{cents % 100:02d}"


total_cents = 0
for _ in range(10):
    total_cents = total_cents + 10
print("cents total   :", total_cents, "->", format_money(total_cents))

# --- A small invoice, all in cents ------------------------------------
items = [1999, 549, 1250]          # $19.99, $5.49, $12.50
subtotal = 0
for price in items:
    subtotal = subtotal + price

discount = subtotal * 15 // 100    # 15% off, rounded DOWN (a policy choice)
after_discount = subtotal - discount
tax = after_discount * 8 // 100    # 8% tax, rounded down
total = after_discount + tax

print()
print("subtotal      :", format_money(subtotal))
print("discount (15%):", format_money(discount))
print("tax (8%)      :", format_money(tax))
print("total         :", format_money(total))
assert (subtotal, discount, tax, total) == (3798, 569, 258, 3487)

# Decimal also works, if you need real decimal fractions.
print()
print("Decimal('0.10') * 10 == Decimal('1.00')?",
      Decimal("0.10") * 10 == Decimal("1.00"))
```

```text
float total   : 0.9999999999999999   equals 1.0? False
0.1 + 0.2 == 0.3? False   (section 0.5 explains why)
cents total   : 100 -> $1.00

subtotal      : $37.98
discount (15%): $5.69
tax (8%)      : $2.58
total         : $34.87

Decimal('0.10') * 10 == Decimal('1.00')? True
```

Ten dimes in floating point do not add up to exactly 1.0, and `0.1 + 0.2` does not equal `0.3`. Section 0.5 shows why, and the short version is that most decimal fractions cannot be stored exactly in binary. Counting in whole cents sidesteps the whole problem, because integers are exact.

Notice also what the integer version forced us to decide: `// 100` rounds *down*, so the 15% discount on $37.98 became $5.69 rather than $5.697. That is a business rule hiding inside an operator, and a float calculation would have buried the question under a long decimal tail. The last lines show `Decimal`, a type that does exact decimal arithmetic and is the usual tool when whole cents are not enough.

You now have names, types and operators, and with them the means to say precisely what a single step does; the next part, 0.3b, adds the ways to choose between steps, repeat them, and package them under a name.

---

### Sources for 0.3a

- HUGO Gene Nomenclature Committee, *Guidelines for human gene nomenclature* (2020), including the renaming of date-like gene symbols
- Mark Ziemann, Yotam Eren and Assam El-Osta, "Gene name errors are widespread in the scientific literature," *Genome Biology*, 2016
- *The Verge*, August 2020, report on the HGNC naming guidelines and the 27 renamed genes
- Python Software Foundation, *The Python Standard Library: Numeric Types* (integer and float division, `//` and `%`)

Verified on: 2026-12-16

---

## 0.3b Control Flow, Functions and Scope

The rule is simple: after three failed logins, lock the account. A developer writes a small helper that runs on every failed attempt, adds one to a counter, and checks whether the counter has reached three. It is tested by hand: fail once, fail twice, fail three times. The account locks. Everyone is happy.

In production, attackers guess passwords all night and the account never locks. The counter always says 1.

Nothing is wrong with the arithmetic, and nothing is wrong with the check. The counter was created *inside* the helper, so every call to the helper built a brand-new counter, started it at zero, bumped it to one, and then threw it away. The developer needed three things working together: a way to *decide* (is the count at least three?), a way to *package* the rule under a name so it could run on every failure, and a clear idea of *where* the counter lives so it survives from one call to the next. Those three ideas are this section: control flow, functions and scope.

### Building the vocabulary

Section 0.2 introduced control flow, the order in which steps run, and its three building blocks of sequence, selection and iteration. Real code gives each a precise shape.

A **condition** is any expression that works out to true or false, such as `score >= 90`. A **block** is a group of lines that belong together under one decision or one loop. Python marks a block by *indentation* (how far the line is pushed to the right); C and Java mark it with curly braces.

*Selection* is written `if`, `elif` (short for "else if") and `else`: the computer tests the conditions from top to bottom and runs the block under the first one that is true. *Iteration* comes in two forms. A **while loop** repeats its block for as long as a condition stays true. A **for loop** visits a sequence of values one at a time. A loop whose condition can never become false never stops, and is called an **infinite loop**. Two commands, `break` and `continue`, let you steer from inside a loop; the table below explains them.

**A function** is a named, reusable group of steps. To *call* a function is to run it by name. The names listed in the function's definition are its **parameters**; the actual values you hand over when calling it are the **arguments**. The value the function hands back is its **return value**. In pseudocode:

```text
FUNCTION apply_discount(price_cents, percent)   // 2 parameters
    RETURN price_cents - price_cents * percent DIV 100
...
new_price <- apply_discount(3798, 15)           // 2 arguments
```

Two more words are worth having ready. A **side effect** is anything a function does besides returning a value: printing a line, changing a variable outside itself, writing to a file. A **pure function** has no side effects, and its answer depends only on its arguments, so the same inputs always give the same output.

**Scope** is the part of a program where a name can be seen. A name created inside a function is **local**: it exists only while that one call is running. A name created outside every function is **global**: any part of the program can read it. When a local name matches an outer name, the local one **shadows** the outer one, hiding it inside that function without changing it.

The commands for leaving a loop or a function get confused a lot, so here they are side by side:

| Command | What it does | Where it applies |
|---|---|---|
| `break` | Leaves the loop entirely and carries on after it | Inside a loop |
| `continue` | Skips the rest of this round and begins the next one | Inside a loop |
| `return` | Leaves the whole function and hands back a value | Inside a function |

The pseudocode dialect picks up a few more words:

```text
FOR i <- 1 TO 3        // both ends included: 1, 2, 3
    ...
    BREAK              // leave the loop now
    CONTINUE           // jump to the next round
FUNCTION name(a, b)    // define
    RETURN value
x <- name(4, 5)        // call
```

### At the whiteboard

#### Control flow: the ladder and the loop

An `if / elif / else` chain is a ladder. The computer climbs from the top, and the first rung whose condition holds is the one it takes.

```text
  score
    |
    v
  >= 90 ? --yes--> "A"
    | no
    v
  >= 80 ? --yes--> "B"
    | no
    v
  >= 70 ? --yes--> "C"
    | no
    v
  "below C"
```

Order is part of the meaning. Put the `>= 70` test first and it will catch every 95 and 85 before they can reach their own rungs. The script below shows the ladder in the right and wrong order, then a while loop, a for loop with `continue` and `break`, and a loop that never ends.

```python
# File: ch00/s0_3b_control_functions_scope/control_flow.py
# Run:  python control_flow.py

# --- Selection: the if / elif / else ladder --------------------------
# The first test that passes wins; the rest are never looked at.
def letter_grade(score):
    if score >= 90:
        return "A"
    elif score >= 80:
        return "B"
    elif score >= 70:
        return "C"
    else:
        return "below C"


# The same ladder with the tests in the wrong order.
def letter_grade_wrong_order(score):
    if score >= 70:
        return "C"          # catches 95 and 85 before they get a chance
    elif score >= 80:
        return "B"
    elif score >= 90:
        return "A"
    else:
        return "below C"


for s in [95, 85, 72, 40]:
    right = letter_grade(s)
    wrong = letter_grade_wrong_order(s)
    print(f"score {s}: right order -> {right:<7}  wrong order -> {wrong}")
assert letter_grade(90) == "A" and letter_grade(89) == "B"   # boundaries

# --- Iteration: while ------------------------------------------------
value, halvings = 1000, 0
while value >= 1:
    value = value / 2
    halvings = halvings + 1
print("\n1000 can be halved", halvings, "times before it drops below 1")

# --- Iteration: for, with continue and break --------------------------
numbers = [4, -2, 9, 12, -7, 15, 8]

total_positive = 0
for n in numbers:
    if n < 0:
        continue                  # skip this one, go straight to the next
    total_positive = total_positive + n
print("sum of the positives:", total_positive)

for n in numbers:
    if n > 10:
        print("first value above 10:", n)
        break                     # leave the loop entirely

# range(1, 4) stops BEFORE 4. The pseudocode FOR i <- 1 TO 3 includes 3.
print("range(1, 4) gives:", list(range(1, 4)))

# --- A loop that never ends ------------------------------------------
x, steps = 10, 0
while x != 1:                     # waits for EXACTLY 1...
    x = x - 2                     # ...but this goes 10, 8, 6, 4, 2, 0, -2, ...
    steps = steps + 1
    if steps > 20:                # safety cap so this demo can finish
        break
print(f"\nwhile x != 1 : gave up after {steps} steps (x is now {x})")

x, steps = 10, 0
while x > 1:                      # a test that CAN become false
    x = x - 2
    steps = steps + 1
print(f"while x >  1 : stopped by itself after {steps} steps (x is {x})")
```

```text
score 95: right order -> A        wrong order -> C
score 85: right order -> B        wrong order -> C
score 72: right order -> C        wrong order -> C
score 40: right order -> below C  wrong order -> below C

1000 can be halved 10 times before it drops below 1
sum of the positives: 48
first value above 10: 12
range(1, 4) gives: [1, 2, 3]

while x != 1 : gave up after 21 steps (x is now -32)
while x >  1 : stopped by itself after 5 steps (x is 0)
```

Four details in that output reward a second look.

The wrong-order ladder gives a 95 a "C" and doesn't crash, complain, or hint at a problem. **A common misconception** is that wrong code announces itself. Most of the time it just produces plausible, wrong answers.

The halving loop reports 10. That is not an accident: it's the count of times you can cut 1000 in half before it drops below 1, and Section 0.8 gives that count a name (the logarithm).

`range(1, 4)` gave `[1, 2, 3]`: Python's `range` stops *before* its end value, while the pseudocode `FOR i <- 1 TO 3` includes 3. Mixing the two conventions is one more source of off-by-one errors.

And the two last loops show the cheapest infinite-loop cure. The condition `x != 1` waits for exactly 1, which a countdown in steps of two never hits, so the loop would run forever; the demo stops it with a safety cap. The condition `x > 1` asks a question that *can* turn false, and the loop ends by itself. When you write a loop, ask: what makes this condition false, and does every round get closer to that?

#### Industry story: the one line that looked like it belonged

In February 2014 Apple released iOS 7.0.6, and its release note was strangely short: it fixed a flaw in which an attacker positioned on the network could capture or change data in sessions that were supposed to be protected by SSL/TLS, the technology that puts the padlock beside a web address. The flaw, catalogued as CVE-2014-1266 (CVE is the public numbering system for known security flaws), turned out to be one duplicated line in the function that verifies the signature a server sends, during the opening handshake where two computers agree on keys, to prove its identity.

The function runs a series of checks in order, and each check has the same shape in the source code: test a step, and if it failed, jump (`goto`, which means *go directly to a labelled line*) to a label named `fail` near the bottom, which cleans up and returns the current status. In C, an `if` with no curly braces guards only the single line right after it. Here is the shape of the mistake, in pseudocode:

```text
IF hash step 1 failed        GO TO fail
IF hash step 2 failed        GO TO fail
IF hash step 3 failed        GO TO fail
    GO TO fail               // duplicated line, indented as if
                             // it belonged to the IF above it
IF final hash step failed    GO TO fail
IF signature check failed    GO TO fail     // never reached

fail: clean up; RETURN status   // status still says "success"
```

The second `GO TO fail` is indented like the line before it, so a human reader's eye slides over it. But the indentation in C is decoration; the compiler ignores it. That extra jump was *not* part of any condition. It ran every single time, leapt past the final checks including the one that verifies the server's signature, and landed at `fail:` with a status left over from the previous successful step. The function reported success. Reports at the time said the flaw had been present since iOS 6.0 in September 2012 and OS X 10.9 in October 2013.

Python cannot make this exact mistake, because there indentation *is* the structure; there are no braces for the indentation to disagree with. The script below models the failure in Python to show what the extra jump does. It is a model, not Apple's code.

```python
# File: ch00/s0_3b_control_functions_scope/skipped_check.py
# Run:  python skipped_check.py
#
# A MODEL of the failure in this section's industry story, not Apple's code.
# Three checks run in order; any failure should reject the connection.

def verify_correct(hash1_ok, hash2_ok, signature_ok):
    if not hash1_ok:
        return "REJECT"
    if not hash2_ok:
        return "REJECT"
    if not signature_ok:
        return "REJECT"
    return "ACCEPT"


# The same function with one extra, unconditional jump to the exit.
# In the original C code the extra line LOOKED like part of the check
# above it. Here it is spelled out so you can see what it does.
def verify_with_stray_jump(hash1_ok, hash2_ok, signature_ok):
    status = "ACCEPT"                 # nothing has gone wrong so far
    if not hash1_ok:
        return "REJECT"
    if not hash2_ok:
        return "REJECT"
    return status                     # <- the stray jump: always leaves here
    if not signature_ok:              # this test can never run again
        return "REJECT"


cases = [
    (True, True, True),
    (False, True, True),
    (True, False, True),
    (True, True, False),              # a forged signature
]

print(f"{'hash1':<6} {'hash2':<6} {'sig':<6} {'correct':<8} {'stray jump':<10}")
for h1, h2, sig in cases:
    good = verify_correct(h1, h2, sig)
    bad = verify_with_stray_jump(h1, h2, sig)
    note = " <-- forged sig passes" if good != bad else ""
    print(f"{h1!s:<6} {h2!s:<6} {sig!s:<6} {good:<8} {bad:<10}{note}")

assert verify_with_stray_jump(True, True, False) == "ACCEPT"
assert verify_correct(True, True, False) == "REJECT"
```

```text
hash1  hash2  sig    correct  stray jump
True   True   True   ACCEPT   ACCEPT    
False  True   True   REJECT   REJECT    
True   False  True   REJECT   REJECT    
True   True   False  REJECT   ACCEPT     <-- forged sig passes
```

Every row but the last behaves identically in both versions, which is exactly why this kind of bug survives for months: all the ordinary cases pass. Only the row with a forged signature separates them. It is the edge-case habit from 0.2 in action: list the awkward inputs first, including the one an attacker would send, and make sure each is rejected.

**A common misconception** is that the bug was caused by `goto`. A commenter on one security blog pointed out that replacing it with `return` would have produced the same hole, and he was right. The root cause was an unconditional line that *looked* conditional.

#### Functions: packaging a step under a name

The star-rating shop, the invoice, the lockout rule: all of them want the same thing, a step you can name once and use anywhere. The picture of a call is a matching game: arguments flow into parameters, and a value flows out.

```text
  call:  apply_discount(3798, 15)
                          |     |
                          v     v
  def apply_discount(price_cents, percent):
        return price_cents - price_cents * percent // 100
                          |
                          v
                        3229
```

The script builds the invoice from 0.3a as three small functions that call each other, then probes the ways functions go quietly wrong.

```python
# File: ch00/s0_3b_control_functions_scope/functions.py
# Run:  python functions.py


# IN: a price in cents and a percentage off (0 to 100).
# OUT: the new price in cents. The discount is rounded DOWN.
# Pure: the answer depends only on the inputs, and nothing else changes.
def apply_discount(price_cents, percent):
    return price_cents - price_cents * percent // 100


# IN: a price in cents and a tax percentage.   OUT: price including tax.
def add_tax(price_cents, percent):
    return price_cents + price_cents * percent // 100


# A function built from other functions (decomposition, from 0.1).
def final_price(subtotal_cents):
    return add_tax(apply_discount(subtotal_cents, 15), 8)


print("apply_discount(3798, 15)             =", apply_discount(3798, 15))
print("by name (any order)                =",
      apply_discount(percent=15, price_cents=3798))
print("final_price(3798)                    =", final_price(3798))
assert final_price(3798) == 3487            # matches money_in_cents.py
assert apply_discount(3798, 15) == apply_discount(3798, 15)   # same in, same out


# --- A function that returns nothing returns NONE ---------------------
def shout(message):
    print("   ", message.upper())


print("\ncalling shout:")
result = shout("hello")
print("what shout returned:", result)


# --- Falling off the end: a missing case quietly returns NONE ---------
def sign_word(n):
    if n > 0:
        return "positive"
    elif n < 0:
        return "negative"
    # forgot the n == 0 case: nothing is returned


print("\nsign_word(5) =", sign_word(5))
print("sign_word(0) =", sign_word(0), "  <- the edge case from section 0.2")

# --- Side effects: changing the world outside the function -------------
discount_calls = 0


def apply_discount_noisy(price_cents, percent):
    global discount_calls            # reach outside and change it
    discount_calls = discount_calls + 1
    print("    (side effect: printed this line, changed discount_calls)")
    return price_cents - price_cents * percent // 100


print("\nnoisy version, called twice:")
apply_discount_noisy(3798, 15)
apply_discount_noisy(3798, 15)
print("discount_calls is now", discount_calls)
```

```text
apply_discount(3798, 15)             = 3229
by name (any order)                = 3229
final_price(3798)                    = 3487

calling shout:
    HELLO
what shout returned: None

sign_word(5) = positive
sign_word(0) = None   <- the edge case from section 0.2

noisy version, called twice:
    (side effect: printed this line, changed discount_calls)
    (side effect: printed this line, changed discount_calls)
discount_calls is now 2
```

The comment above each function is its *interface* in the sense of 0.1: what goes in, what comes out, and whether it touches anything else. Writing that down is what lets `final_price` combine `apply_discount` and `add_tax` without peeking inside either one.

Notice `shout`. It *printed* HELLO, but what it *returned* was `None`. **A common misconception** is that printing and returning are the same thing. Printing shows a value to a human. Returning hands it back to the program, where the next step can use it. A function that only prints can't be built into anything bigger.

And notice `sign_word(0)`. The function never said what to do for zero, so it fell off the end and returned nothing, and no error told us so. That is the empty-list crash of 0.2 in a quieter form: a missing case that fails silently.

The noisy discount function shows a side effect: it prints and changes an outside variable on every call. Two identical calls now leave different traces in the world. A pure function can be called, tested and reasoned about alone, which is why most of the functions in this book will be pure.

#### Scope: back to the lockout

Now the headache that opened this section has an explanation. Each call of a function gets its own private workspace. Names created inside are local to it, and the workspace is thrown away the moment the function returns. Here is how a local name can hide a global one:

```text
  +------------- program (global names) ---------------+
  |  total = 100                                        |
  |                                                     |
  |    +--------- shadow_demo() ---------+              |
  |    |  total = 5   (a different total) |             |
  |    +----------------------------------+             |
  |                                                     |
  |  print(total)  ->  100, unchanged                   |
  +-----------------------------------------------------+
```

The script reproduces the broken lockout, fixes it two ways, and then shows shadowing, a Python quirk, and the loop variable that outlives its loop.

```python
# File: ch00/s0_3b_control_functions_scope/scope_and_lockout.py
# Run:  python scope_and_lockout.py

# The headache: lock an account after 3 failed logins.

# --- Broken: the counter is born anew on every call ---------------------
def record_failure_broken():
    attempts = 0                    # a NEW local variable each call
    attempts = attempts + 1
    return attempts >= 3            # is the account locked?


for _ in range(5):
    locked = record_failure_broken()
print("broken: after 5 failures, locked =", locked)


# --- Fix 1: pass the state in, hand the new state back ------------------
def record_failure(attempts):
    attempts = attempts + 1
    return attempts, attempts >= 3


attempts = 0
print("\nfix 1 (state passed in and out):")
for n in range(1, 6):
    attempts, locked = record_failure(attempts)
    print(f"   failure {n}: attempts={attempts}  locked={locked}")

# --- Fix 2: a global variable (works, but anyone can touch it) ----------
failed = 0


def record_failure_global():
    global failed
    failed = failed + 1
    return failed >= 3


print("\nfix 2 (global variable):")
for n in range(1, 5):
    print(f"   failure {n}: locked={record_failure_global()}")

# --- Shadowing: two different variables with the same name ----------------
total = 100


def shadow_demo():
    total = 5                       # a different, local 'total'
    return total


print("\ninside the function total is", shadow_demo(), "; outside it is", total)

# --- Python's quirk: assigning inside a function makes the name local ----
count = 10


def broken_increment():
    count = count + 1               # reads 'count' before it has a value


try:
    broken_increment()
except UnboundLocalError:
    print("UnboundLocalError: count is local here, read before assigned")

# --- Scope is not the same in every language -----------------------------
for i in range(3):
    pass
print("\nafter the loop, i is still", i, "(C and Java would say: no such i)")
```

```text
broken: after 5 failures, locked = False

fix 1 (state passed in and out):
   failure 1: attempts=1  locked=False
   failure 2: attempts=2  locked=False
   failure 3: attempts=3  locked=True
   failure 4: attempts=4  locked=True
   failure 5: attempts=5  locked=True

fix 2 (global variable):
   failure 1: locked=False
   failure 2: locked=False
   failure 3: locked=True
   failure 4: locked=True

inside the function total is 5 ; outside it is 100
UnboundLocalError: count is local here, read before assigned

after the loop, i is still 2 (C and Java would say: no such i)
```

The broken version never locks because `attempts` is reborn at 0 on every call. The first fix passes the old count *in* and hands the new count back *out*, so the function stays pure and every piece of state is visible at the call site. The second fix uses a global variable. It works, but now *any* line of the program can change `failed`, and when the number goes wrong, the search for the culprit covers the whole program. Prefer passing state in and out unless there is a good reason not to.

Two cross-language warnings sit at the end of that output. In Python, assigning to a name anywhere inside a function makes the name local for the *whole* function, which is why `count = count + 1` fails before it even reads the outer `count`. And the loop variable `i` is still alive after its loop finishes, while in C and Java it would have vanished with the loop's block. **A common misconception** is that scope rules are universal. They are close cousins, not twins, so check the rules of whichever language you are writing in.

You can now steer a program with choices and loops, package steps under names, and say exactly where each name lives. But a function's private workspace has to physically exist somewhere while the function runs, and handing a function something larger than a number raises a question this section carefully avoided: what is actually being passed? That is the memory story, in 0.4.

---

### Sources for 0.3b

- Apple, "About the security content of iOS 7.0.6" (21 February 2014), and the CVE-2014-1266 entry in the Common Vulnerabilities and Exposures database
- Communications of the ACM, 2014 article analysing the Apple SSL vulnerability CVE-2014-1266
- Jake Edge, "'goto fail;' considered harmful," LWN.net, 26 February 2014
- Python Software Foundation, *The Python Language Reference: Execution model* (naming, binding and scope)

Verified on: 2026-12-16

---

## 0.4 How Memory Works

A notes app has an undo feature. Before every edit, the app saves a snapshot of the document into a history list. The developer types "B", then "C", then "D", and presses undo three times to check it.

Undo shows `ABCD`. Then `ABCD` again. Then `ABCD` once more. The history list has three entries and every one of them is the finished document.

No step was skipped and no line looks wrong: *save the document, then change the document*. The trouble is that "save the document" never saved anything. It stored a second name for the one and only document, so when the document changed, every "snapshot" changed with it. To see why, we need to look under the floorboards at where a program's data physically lives, and what a name is really attached to.

### Building the vocabulary

A computer's **memory** is a very long row of numbered storage cells. Each cell is a **byte**, a small unit that holds a number from 0 to 255 (Section 0.5 explains where that limit comes from). Everything your program knows while it runs, from a score to a sentence to a whole database, is stored as bytes in this row.

The number that labels a cell is its **address**, the same way a house number labels a house. A **pointer** is a value whose job is to hold an address, so it says *where* something is instead of *what* it is. A **reference** is the tamer cousin: the language keeps the address for you, lets you follow it to the object, but won't let you do arithmetic on it or aim it at an arbitrary spot. Names in Python, Java and JavaScript are references. C and C++ hand you raw pointers, with all the power and danger that implies. Chapter 8 builds linked lists out of exactly this idea.

A running program keeps its data in two main regions, and the difference between them matters a lot.

The **stack** holds a small workspace, called a **frame**, for every function call that is currently active. When a function is called, its frame is added on top; when it returns, its frame is removed. The most recently added frame is always the first to go, a last-in, first-out arrangement. That is the "private workspace" that Section 0.3b described: the stack is where it lives.

The **heap** holds objects that need to outlive a single call, or whose size isn't known in advance, such as a list that keeps growing. Objects on the heap stay until nothing refers to them any more.

| | Stack | Heap |
|---|---|---|
| Holds | One frame per active function call | Objects that must outlive a call or change size |
| Lifetime | Ends the moment the function returns | Until nothing refers to the object |
| Cleaned up by | Automatically, on return | A garbage collector (below), or by hand in C |
| What goes wrong | Running out of room: a **stack overflow** | Leaks (objects never freed), reading where you shouldn't |

*Garbage collection* is the automatic cleanup that finds heap objects nobody refers to any more and frees their space. Python, Java and JavaScript do it for you; in C you do it yourself.

One caveat, since languages differ: in Python, every object lives on the heap, and the stack frames hold only the names, which are references to those objects. In C and Java, small values like numbers can sit directly inside a frame. The two-region picture is the same in all of them; what lives where varies.

Now to the idea that the opening bug turns on. When you assign one name to another, or hand a value to a function, either of two things can be copied:

- **Value semantics:** the thing itself is copied, so each name has its own independent copy.
- **Reference semantics:** only the note saying *where* the thing is gets copied, so both names lead to the same thing.

Whether sharing is dangerous depends on whether the object can change. A **mutable** object can be modified in place; a list is mutable. An **immutable** object cannot; numbers and strings are immutable, which means sharing them is harmless, because the only way to "change" one is to create a new one. When two names refer to the same object, they are **aliases** of each other, and a change made through one is visible through the other.

Finally, copying. A **shallow copy** makes a new outer container but keeps the same inner objects. A **deep copy** duplicates everything all the way down, so the result shares nothing with the original.

The book's pseudocode gets two more rules, because the difference matters:

```text
b <- a              // for lists and other objects: b is another
                    // name for the same object (an alias)
b <- COPY(a)        // a new outer list; inner objects shared
b <- DEEPCOPY(a)    // a fully independent duplicate
a IS b              // are these the very same object?
a = b               // do they hold equal contents?
```

### At the whiteboard

#### Names, objects and the vanishing undo

In 0.3a we drew a name pointing at a number. For numbers that picture was exact, because numbers can't change in place. For a list, the picture has one extra fact: the name points at an object on the heap, and a second name may point at the very same one.

```text
  a <- [1, 2, 3]       a ----> [1, 2, 3]

  b <- a               a ----> [1, 2, 3] <---- b
                              (one list, two names)

  b.append(4)          a ----> [1, 2, 3, 4] <---- b
                              a "changed" too: same object
```

The script below walks through it. It starts with strings, where sharing is safe, then lists, where it isn't, then reproduces the undo bug and fixes it, and ends with what a function really receives when you pass it something.

```python
# File: ch00/s0_4_how_memory_works/aliasing.py
# Run:  python aliasing.py
import gc
import weakref

# --- Numbers and text can't change in place, so sharing is harmless ----
s = "abc"
t = s
t = t + "d"              # builds a NEW string; s is untouched
print("s =", s, "  t =", t)

# --- A list CAN change in place, so sharing is not harmless ------------
a = [1, 2, 3]
b = a                    # NOT a copy: a second name for the same list
b.append(4)
print("\na =", a, "  b =", b)

c = [1, 2, 3, 4]
print("a is b :", a is b, "   (the very same object)")
print("a == c :", a == c, "   (equal contents)")
print("a is c :", a is c, "  (but two separate objects)")


# --- The undo bug from the chapter opening -----------------------------
def edit_with_history(copy_the_state):
    state = ["A"]                         # the document
    history = []
    for letter in ["B", "C", "D"]:
        if copy_the_state:
            history.append(list(state))   # a snapshot: an independent copy
        else:
            history.append(state)         # another name for the one document
        state.append(letter)
    return history


print("\nhistory when we save the document itself:")
for snapshot in edit_with_history(False):
    print("   ", snapshot)
print("history when we save a copy:")
for snapshot in edit_with_history(True):
    print("   ", snapshot)


# --- What a function receives: a copy of the REFERENCE -----------------
def add_bonus_in_place(scores):
    for i in range(len(scores)):
        scores[i] = scores[i] + 5        # changes the caller's list


def with_bonus(scores):
    result = []
    for score in scores:
        result.append(score + 5)         # builds a new list
    return result


def bump(n):
    n = n + 1                            # rebinds the local name only
    return n


marks = [70, 80]
x = 10
print("\nwith_bonus(marks) ->", with_bonus(marks), "  marks still", marks)
add_bonus_in_place(marks)
print("add_bonus_in_place  ->  marks is now", marks)
bump(x)
print("bump(x) returned", bump(x), "  x is still", x)


# --- Cleaning up: an object lives while any name refers to it ----------
class Note:                              # a tiny custom type; classes come later
    pass


note = Note()
watcher = weakref.ref(note)              # watches without keeping it alive
print("\nalive while a name refers to it :", watcher() is not None)
del note
gc.collect()
print("alive after the last name is gone:", watcher() is not None)
```

```text
s = abc   t = abcd

a = [1, 2, 3, 4]   b = [1, 2, 3, 4]
a is b : True    (the very same object)
a == c : True    (equal contents)
a is c : False   (but two separate objects)

history when we save the document itself:
    ['A', 'B', 'C', 'D']
    ['A', 'B', 'C', 'D']
    ['A', 'B', 'C', 'D']
history when we save a copy:
    ['A']
    ['A', 'B']
    ['A', 'B', 'C']

with_bonus(marks) -> [75, 85]   marks still [70, 80]
add_bonus_in_place  ->  marks is now [75, 85]
bump(x) returned 11   x is still 10

alive while a name refers to it : True
alive after the last name is gone: False
```

The undo bug is exactly the three identical `['A', 'B', 'C', 'D']` lines. Saving `state` stored an alias; saving `list(state)` stored a snapshot, an independent copy. One small function call is the difference between an undo that works and one that does nothing.

**A common misconception** is that `b = a` copies the list. For anything mutable, it just adds a second name. The two operators in the output make the distinction precise: `is` asks "are these the very same object?", while `==` asks "do they hold equal contents?" `a` and `c` are equal but not the same object.

The same idea answers the question 0.3b left hanging: *what exactly does a function receive?* In Python, Java and JavaScript, it receives a copy of the *reference*. So `add_bonus_in_place` changed the caller's list, because both names led to it, while `bump` could not change `x`, because rebinding the parameter `n` only moves the function's own name. Calling this "pass by value" or "pass by reference" starts arguments among programmers; what matters is the mechanism you can see in the output. This is also why the pure functions of 0.3b are so useful: `with_bonus` builds a new list and leaves the caller's alone.

The last lines show garbage collection at work: the object stays alive while any name refers to it and is cleaned up when the last name goes.

#### Copies that only go halfway

Aliasing hides one level deeper when a list holds other lists, like the rows of a game board. This is the single most common way beginners get bitten.

```text
  grid <- [[0,0,0]] * 3         grid[0] ---+
                                grid[1] ---+--> [0, 0, 0]
                                grid[2] ---+    (1 row, 3 names)
```

The `* 3` shortcut doesn't make three rows. It makes three references to one row. Change a cell in "row 0" and every row changes. The script shows the trap, the loop that avoids it, and then the difference between shallow and deep copies.

```python
# File: ch00/s0_4_how_memory_works/copy_depth.py
# Run:  python copy_depth.py
import copy

# --- The classic trap: multiplying a list of lists ---------------------
grid = [[0, 0, 0]] * 3          # three names for ONE row
grid[0][0] = 9
print("grid made with * 3 :", grid)
print("rows are one object:", grid[0] is grid[1] is grid[2])

grid2 = []
for _ in range(3):
    grid2.append([0, 0, 0])     # a fresh row each time
grid2[0][0] = 9
print("grid built by loop :", grid2)

# --- Shallow copy versus deep copy ---------------------------------------
board = [[1, 2], [3, 4]]
shallow = board.copy()          # new OUTER list, same inner rows
deep = copy.deepcopy(board)     # new outer list AND new inner rows

board[0][0] = 99                # change something inside a row
print("\nafter board[0][0] = 99:")
print("   board  :", board)
print("   shallow:", shallow, "  <- the row is shared")
print("   deep   :", deep, "  <- fully independent")

board.append([5, 6])            # change the outer list instead
print("\nafter board.append([5, 6]):")
print("   board  :", board)
print("   shallow:", shallow, "  <- outer list was copied")

print("\nshallow is board       :", shallow is board)
print("shallow[0] is board[0] :", shallow[0] is board[0])
print("deep[0] is board[0]    :", deep[0] is board[0])
```

```text
grid made with * 3 : [[9, 0, 0], [9, 0, 0], [9, 0, 0]]
rows are one object: True
grid built by loop : [[9, 0, 0], [0, 0, 0], [0, 0, 0]]

after board[0][0] = 99:
   board  : [[99, 2], [3, 4]]
   shallow: [[99, 2], [3, 4]]   <- the row is shared
   deep   : [[1, 2], [3, 4]]   <- fully independent

after board.append([5, 6]):
   board  : [[99, 2], [3, 4], [5, 6]]
   shallow: [[99, 2], [3, 4]]   <- outer list was copied

shallow is board       : False
shallow[0] is board[0] : True
deep[0] is board[0]    : False
```

Look at the shallow copy twice. When we changed a cell *inside* a row, the shallow copy saw the change, because it shared the row. When we appended a *new row* to the outer list, the shallow copy didn't see it, because the outer list really was copied. Both are true at once, which is exactly what "new container, same contents" means. The deep copy is unaffected by either.

**A common misconception** is that `.copy()` gives you something fully independent. It does only for flat lists of immutable items. Whenever a container holds other mutable containers, reach for a deep copy, or better, build the structure with a loop so the question never comes up.

#### The stack, frame by frame

Now to the part of memory that has been quietly at work all through 0.3b. Each call to a function gets its own frame, and frames pile up like plates.

```text
  STACK (one frame per call)      HEAP (objects)
  +---------------------+
  | countdown(0): n = 0 |  <- newest frame, leaves first
  +---------------------+
  | countdown(1): n = 1 |
  +---------------------+
  | countdown(2): n = 2 |
  +---------------------+         +-------------------+
  | main: kept ---------|-------> | [1, 2, 3]         |
  +---------------------+         +-------------------+
```

Here is the proof. In the script below, `countdown` calls itself, a technique called *recursion* that Chapter 4 studies properly, and each call prints how tall the stack has become. Every frame has its own private `n`, and the last frame to arrive is the first to leave.

```python
# File: ch00/s0_4_how_memory_works/call_stack_peek.py
# Run:  python call_stack_peek.py
import inspect
import sys


def frames_deep():
    """How many calls are currently active (how tall the stack is)."""
    count, frame = 0, inspect.currentframe()
    while frame is not None:
        count += 1
        frame = frame.f_back
    return count


BASE = frames_deep()


# Each call gets its own frame, with its own private n.
def countdown(n):
    level = frames_deep() - BASE
    pad = "  " * (level - 1)
    print(f"{pad}enter countdown({n})  depth {level}")
    if n > 0:
        countdown(n - 1)
    print(f"{pad}leave countdown({n})  depth {level}")


countdown(2)


# --- The name dies with the frame; the object survives on the heap -----
def make_list():
    local = [1, 2, 3]            # 'local' lives in this call's frame
    return local                 # the list itself lives on


kept = make_list()
print("\nafter make_list() returned, the list survives:", kept)

# --- Running out of stack ------------------------------------------------
deepest = 0


def runaway(k):
    global deepest
    deepest = k
    runaway(k + 1)               # no way out: calls itself forever


print("\nPython's call-depth limit:", sys.getrecursionlimit())
try:
    runaway(1)
except RecursionError:
    print("RecursionError caught (stack nearly full)")
    print("reached a depth of at least 900:", deepest >= 900)
```

```text
enter countdown(2)  depth 1
  enter countdown(1)  depth 2
    enter countdown(0)  depth 3
    leave countdown(0)  depth 3
  leave countdown(1)  depth 2
leave countdown(2)  depth 1

after make_list() returned, the list survives: [1, 2, 3]

Python's call-depth limit: 1000
RecursionError caught (stack nearly full)
reached a depth of at least 900: True
```

Read the enter and leave lines like a stack of plates: enter 2, enter 1, enter 0, then leave 0, leave 1, leave 2. This also explains the lockout bug of 0.3b, where a counter vanished between calls: its name lived in a frame, and the frame was removed on return.

`make_list` shows the split between the two regions. The *name* `local` died with the frame, but the *list* lives on the heap, so returning it hands the caller a reference to something that survives. And `runaway` is a function that calls itself with no way out. Each call adds a frame, frames take space, and space is finite. A real stack overflow can crash the whole program; Python steps in earlier with a `RecursionError` at a depth of about a thousand calls, which is the limit printed above. Section 4.5 returns to this.

#### Industry story: reading past the end

Memory has no walls. It is one long row of cells, and the object you asked for is stored right beside other things that belong to somebody else. Modern languages build walls in software, with bounds checks that stop you indexing past the end of a list. C does not, and a lot of important software is written in C.

In April 2014 the world learned what that costs. A security researcher at Google, Neel Mehta, reported to the OpenSSL project on 1 April 2014 a flaw in the library that a huge share of the internet used to encrypt traffic. It was named Heartbleed, catalogued as CVE-2014-0160, and it lived in a small feature called the *heartbeat*: a message a computer sends to ask "are you still there?" The message carries a short payload and a number saying how long the payload is, and the receiver echoes that many bytes back.

The receiving code trusted the number. It never checked the claimed length against the length of the payload that had actually arrived. Send a one-byte payload and claim it was 64 kilobytes, and the program dutifully copied 64 kilobytes starting at your payload, which meant your byte plus everything stored next to it. That neighbouring memory could hold other users' requests, session information, passwords, even the server's private keys. An attacker could repeat the request again and again; the attacker could choose how much to read, but not where, and simply kept collecting. The fix in OpenSSL 1.0.1g, released on 7 April 2014, was essentially a bounds check. The vulnerable versions, 1.0.1 through 1.0.1f, had been in the field since March 2012.

The class of flaw has a name: a *buffer over-read*, which means reading past the end of a *buffer*, a block of memory set aside for one purpose. The script models the shape of it with one flat strip of memory.

```python
# File: ch00/s0_4_how_memory_works/adjacent_memory_model.py
# Run:  python adjacent_memory_model.py
#
# A MODEL of the failure in this section's industry story, not OpenSSL's
# code. One flat strip of memory: a small request sits right next to
# data that belongs to somebody else.

memory = bytearray(8)                      # 8 unrelated bytes first
PAYLOAD_START = len(memory)
memory += b"bird"                          # the 4-byte request payload
memory += b"|user=ana;password=hunter2;key=7f3a"   # its neighbours

PAYLOAD_LEN = 4
AVAILABLE = len(memory) - PAYLOAD_START    # everything from the payload on


# An "echo" service: the sender states a length, we send back that many bytes.
def echo_buggy(claimed_length):
    return bytes(memory[PAYLOAD_START:PAYLOAD_START + claimed_length])


# The fix: never trust a length the sender claims without checking it.
def echo_fixed(claimed_length):
    if claimed_length > PAYLOAD_LEN:
        return None                        # reject the request
    return bytes(memory[PAYLOAD_START:PAYLOAD_START + claimed_length])


print("honest request, length 4:")
print("   buggy ->", echo_buggy(4))
print("   fixed ->", echo_fixed(4))

print(f"\nlying request, length {AVAILABLE}:")
print("   buggy ->", echo_buggy(AVAILABLE))
print("   fixed ->", echo_fixed(AVAILABLE))

assert echo_buggy(AVAILABLE).endswith(b"key=7f3a")
assert echo_fixed(AVAILABLE) is None

# Most languages check bounds for you on their own structures:
try:
    [1, 2, 3][10]
except IndexError:
    print("\n[1, 2, 3][10] -> IndexError (the language built the wall)")
```

```text
honest request, length 4:
   buggy -> b'bird'
   fixed -> b'bird'

lying request, length 39:
   buggy -> b'bird|user=ana;password=hunter2;key=7f3a'
   fixed -> None

[1, 2, 3][10] -> IndexError (the language built the wall)
```

An honest request gets back four bytes. A request that *claims* it is 39 bytes long gets back its own four bytes and a neighbour's password. The fixed version refuses to believe the length it is told. Notice that the model needed a hand-built flat buffer to produce the leak: ordinary Python lists simply raise an `IndexError`, as the last line shows. A language that builds those walls for you prevents this whole family of bug, while a language that leaves them to you demands a habit that looks a lot like the REQUIRE line from 0.2: *never trust a length or an index that came from outside.*

That is the memory side of things: where data lives, what names attach to, and what copying really copies. One fact has stayed deliberately vague throughout, though. We said a byte holds a number from 0 to 255 and that numbers can run out of room, and the next section, 0.5, opens up exactly how numbers are stored in those bytes and what happens when they don't fit.

---

### Sources for 0.4

- OpenSSL Project, Security Advisory "TLS heartbeat read overrun (CVE-2014-0160)," 7 April 2014
- US-CERT (CISA), Alert TA14-098A, "OpenSSL 'Heartbleed' vulnerability (CVE-2014-0160)"
- Python Software Foundation, *The Python Language Reference: Data model* (objects, identity, mutability)
- Python Software Foundation, *The Python Standard Library: copy, shallow and deep copy operations*

Verified on: 2026-12-16

---

## 0.5a Binary, Two's Complement and Overflow

You add two positive numbers and the computer tells you the answer is negative.

A small game keeps the player's gold in a one-byte counter. The player has 100 coins and picks up 50 more. The screen shows **-106**. Nothing crashed, no error message appeared, and the code just says `gold = gold + 50`.

The machine isn't broken, and neither is the program. The counter has only eight binary digits to work with, and 150 doesn't fit in them. When a result outgrows its container, the machine doesn't stop, it rolls over, like a car odometer going from 99999 back to 00000. The rest of this section explains how numbers are stored, what exactly "rolls over" means, and why a one-line bug of this kind once destroyed a rocket.

### Building the vocabulary

A **bit** is a single binary digit: a 0 or a 1. It is the smallest unit of storage, and it is what a physical circuit can reliably tell apart: current flowing or not, charged or not. A **byte** is a group of 8 bits. Section 0.4 said a byte holds a number from 0 to 255; now we can see why: 8 bits can form 2 × 2 × 2 × 2 × 2 × 2 × 2 × 2 = 256 different patterns.

A short piece of notation: **2^n** means 2 multiplied by itself n times, so 2^8 = 256. Section 0.8 treats exponents properly; for now that is all we need.

**Binary** is counting with only two digits. It is the same idea as everyday decimal counting, with a different **base**, the number of digits you have before you need to carry. In decimal (base 10), each position is worth ten times the one to its right: ones, tens, hundreds. In binary (base 2), each position is worth *two* times the one to its right: 1, 2, 4, 8, 16, 32, 64, 128.

**Hexadecimal**, or *hex*, is base 16, with the digits 0 to 9 and then A to F for ten to fifteen. Programmers like it because one hex digit stands for exactly four bits, so a byte is always two hex digits: the byte `11111111` is `FF`. It is shorthand for binary, nothing more.

The next pair of words is where people most often get lost. A bit pattern has no built-in meaning; you decide how to read it. Read as an **unsigned** integer, every pattern is a whole number from 0 upward. Read as a **signed** integer, the patterns have to cover negative numbers too. Nearly every computer stores signed integers using **two's complement**, a scheme where the leftmost bit counts as a *negative* amount. Here is the same byte read both ways:

| Bit pattern | Read as unsigned | Read as signed |
|---|---|---|
| `00000000` | 0 | 0 |
| `01111111` | 127 | 127 |
| `10000000` | 128 | -128 |
| `11111111` | 255 | -1 |

The number of bits a value gets is its **width**: 8, 16, 32 and 64 are the common ones. Width fixes the range:

| Width | Signed range | Unsigned range |
|---|---|---|
| 8 bits | -128 to 127 | 0 to 255 |
| 16 bits | -32,768 to 32,767 | 0 to 65,535 |
| 32 bits | -2,147,483,648 to 2,147,483,647 | 0 to 4,294,967,295 |
| 64 bits | -2^63 to 2^63 - 1 (about 9.2 × 10^18) | 0 to 2^64 - 1 |

Finally, **overflow** is what happens when a result doesn't fit in the width it was given. In most languages the result **wraps around**: it is cut down to fit, and the leftover is thrown away. One more caveat about our tooling: Python's own integers grow as large as needed, so they never overflow. C, Java, Go and most other languages use fixed widths, so the scripts below imitate a fixed width by wrapping results by hand.

### At the whiteboard

#### Counting in binary

Each bit is a switch that adds its place value to the total. Here is `01011010`:

```text
  bit position:      7     6     5     4     3     2     1     0
  place value:     128    64    32    16     8     4     2     1
  bits:              0     1     0     1     1     0     1     0
                           |           |     |           |
  adds:                   64          16     8           2

                = 64 + 16 + 8 + 2 = 90
```

To *produce* those bits from a number, we use the DIV and MOD operators from 0.3a. Divide by 2 and note the remainder; that remainder is the next bit, working from the right. Repeat until nothing is left. To go the other way, each step doubles the running total and adds the next bit. The script does both, and checks itself against Python's built-in formatting.

```python
# File: ch00/s0_5a_binary_and_overflow/binary_basics.py
# Run:  python binary_basics.py

# Pseudocode: turn a whole number into bits.
#
# FUNCTION to_bits(n)
#     REQUIRE n >= 0
#     bits <- empty text
#     WHILE n > 0
#         put (n MOD 2) at the FRONT of bits
#         n <- n DIV 2
#     RETURN bits          // or "0" when n was 0


def to_bits(n, width=None):
    assert n >= 0
    bits = ""
    while n > 0:
        bits = str(n % 2) + bits
        n = n // 2
    if bits == "":
        bits = "0"
    if width is not None:
        bits = bits.rjust(width, "0")        # pad with zeros on the left
    return bits


# Going back: each step doubles the running total and adds the next bit.
def from_bits(bits):
    total = 0
    for ch in bits:
        total = total * 2 + int(ch)
    return total


# How many bits does n need? Count how many times it can be halved.
def bits_needed(n):
    count = 0
    while n > 0:
        n = n // 2
        count = count + 1
    return count


print(f"{'number':>6}  {'binary':>10}  {'hex':>4}  bits needed")
for n in [0, 1, 2, 5, 90, 255, 256, 1000]:
    print(f"{n:>6}  {to_bits(n):>10}  {n:>4X}  {bits_needed(n):>5}")
    assert to_bits(n) == format(n, "b")          # agrees with the built-in
    assert from_bits(to_bits(n)) == n

# Place values: each bit is worth double the one to its right.
bits = to_bits(90, 8)
pieces = []
for position, ch in enumerate(bits):
    if ch == "1":
        pieces.append(str(2 ** (7 - position)))
print(f"\n{bits} = {' + '.join(pieces)} = {from_bits(bits)}")

# The ranges that n bits can hold.
print()
for width in (8, 16, 32, 64):
    print(f"{width:>2}-bit signed   : {-2 ** (width - 1)} to {2 ** (width - 1) - 1}")
    print(f"{width:>2}-bit unsigned : 0 to {2 ** width - 1}")
```

```text
number      binary   hex  bits needed
     0           0     0      0
     1           1     1      1
     2          10     2      2
     5         101     5      3
    90     1011010    5A      7
   255    11111111    FF      8
   256   100000000   100      9
  1000  1111101000   3E8     10

01011010 = 64 + 16 + 8 + 2 = 90

 8-bit signed   : -128 to 127
 8-bit unsigned : 0 to 255
16-bit signed   : -32768 to 32767
16-bit unsigned : 0 to 65535
32-bit signed   : -2147483648 to 2147483647
32-bit unsigned : 0 to 4294967295
64-bit signed   : -9223372036854775808 to 9223372036854775807
64-bit unsigned : 0 to 18446744073709551615
```

The last column is a callback. In 0.3b a loop halved 1000 until it dropped below 1 and reported *10* halvings. Here it is again: 1000 needs 10 bits, because the number of times you can halve a number is exactly how many binary digits it takes to write. Section 0.8 gives this count a name, the logarithm, and it will keep reappearing all the way to binary search in Chapter 13.

**A common misconception** is that `255`, `FF` and `11111111` are three different numbers. They are one number in three notations, the way "twelve", "12" and "XII" are one number in three notations.

#### Negative numbers: two's complement

Eight bits give 256 patterns. To store negative numbers too, we split the 256 patterns roughly in half: 0 to 127 stay as they are, and the remaining patterns stand for -128 to -1. In two's complement the leftmost bit has weight -128 instead of +128, so `10000000` is -128, and `11111111` is -128 + 127 = -1. There is a convenient shortcut for finding the pattern of a negative number: *flip every bit, then add 1*.

```text
  counting up in an 8-bit signed counter:

   ... 125   126   127  | -128  -127  -126 ...
                        ^
       one past the largest lands on the smallest

  counting up in an 8-bit unsigned counter:

   ... 253   254   255  |    0     1     2 ...
```

Why do all computers use this odd-looking scheme? Because it lets one adder circuit handle positive and negative numbers alike. The script below shows it: it adds the patterns as if they were unsigned, throws away the carry that falls off the top, and the result, read as signed, is the right answer.

```python
# File: ch00/s0_5a_binary_and_overflow/twos_complement.py
# Run:  python twos_complement.py


def to_bits(n, width):
    bits = ""
    while n > 0:
        bits = str(n % 2) + bits
        n = n // 2
    return bits.rjust(width, "0")


def from_bits(bits):
    total = 0
    for ch in bits:
        total = total * 2 + int(ch)
    return total


# Reading a pattern as SIGNED: the leftmost bit has a NEGATIVE weight.
def from_twos(bits):
    width = len(bits)
    total = 0
    for position, ch in enumerate(bits):          # position 0 = leftmost
        weight = 2 ** (width - 1 - position)
        if position == 0:
            weight = -weight
        total = total + weight * int(ch)
    return total


# Negating: flip every bit, then add 1 (dropping any carry out of the top).
def negate(bits):
    flipped = ""
    for ch in bits:
        flipped = flipped + ("1" if ch == "0" else "0")
    value = from_bits(flipped) + 1
    return to_bits(value % 2 ** len(bits), len(bits))


print(f"{'pattern':>8}  {'unsigned':>8}  {'signed':>6}")
for p in ["00000000", "00000001", "01111111", "10000000",
          "11111110", "11111111"]:
    print(f"{p:>8}  {from_bits(p):>8}  {from_twos(p):>6}")

five = "00000101"
minus_five = negate(five)
print(f"\n 5 = {five}")
print(f"-5 = {minus_five}   (flip the bits, add 1)")
print("check by weights: -128 + 64 + 32 + 16 + 8 + 2 + 1 =",
      -128 + 64 + 32 + 16 + 8 + 2 + 1)
assert from_twos(minus_five) == -5
assert negate("00000000") == "00000000"           # zero negates to zero
assert negate(negate("01011010")) == "01011010"   # negating twice undoes it

# The odd one out: the smallest number has no positive twin.
print("\nnegate(10000000) =", negate("10000000"),
      " <- -128 negated is -128 again")
assert from_twos(negate("10000000")) == -128

# The payoff: ONE adder circuit handles positive and negative numbers.
# Add as if unsigned, throw away the carry out of the top, then READ signed.
print("\nplain addition, then read as signed:")
for a, b in [(5, -5), (100, -30), (-3, -4)]:
    pa = to_bits(a % 256, 8)
    pb = to_bits(b % 256, 8)
    total = to_bits((from_bits(pa) + from_bits(pb)) % 256, 8)
    print(f"  {a:>4} + {b:>4}:  {pa} + {pb} = {total}  -> {from_twos(total)}")
    assert from_twos(total) == a + b
```

```text
 pattern  unsigned  signed
00000000         0       0
00000001         1       1
01111111       127     127
10000000       128    -128
11111110       254      -2
11111111       255      -1

 5 = 00000101
-5 = 11111011   (flip the bits, add 1)
check by weights: -128 + 64 + 32 + 16 + 8 + 2 + 1 = -5

negate(10000000) = 10000000  <- -128 negated is -128 again

plain addition, then read as signed:
     5 +   -5:  00000101 + 11111011 = 00000000  -> 0
   100 +  -30:  01100100 + 11100010 = 01000110  -> 70
    -3 +   -4:  11111101 + 11111100 = 11111001  -> -7
```

Look at the sum `5 + -5`. The patterns `00000101` and `11111011` add up to a nine-bit result, and the ninth bit has nowhere to live, so it is dropped, leaving `00000000`. That discarded bit is not a bug. It is the mechanism that makes subtraction free.

Also notice the odd one out near the top of the output: negating -128 gives -128 again. There are 128 negative numbers but only 127 positive ones, so the smallest value has no positive twin. In languages with fixed widths this makes "take the absolute value" a function that can quietly fail on exactly one input.

**A common misconception** is that the leftmost bit is just a minus-sign flag, with the rest storing the size. That scheme exists, but it needs two zeros (a "+0" and a "-0") and a more complicated adder. Two's complement has exactly one zero, and it counts as part of the number line.

#### Overflow: the opening puzzle solved

Now back to the 100 coins. The sum is 150, but an 8-bit signed counter tops out at 127. The rule for what happens next is simple to state: *wrap the result around the number of patterns*. With 256 patterns, 150 lands on the pattern that reads as 150 - 256 = -106. The script shows this, along with the same effect at 32 and 64 bits, and two ways to refuse to be surprised.

```python
# File: ch00/s0_5a_binary_and_overflow/overflow_wraparound.py
# Run:  python overflow_wraparound.py
#
# Python's own integers grow as needed, so they never overflow.
# C, Java, Go and most others use FIXED widths. These helpers imitate
# a fixed-width integer by wrapping results back into range.


def wrap_signed(x, width):
    span = 2 ** width
    x = x % span
    if x >= span // 2:
        x = x - span
    return x


def wrap_unsigned(x, width):
    return x % 2 ** width


print("8-bit signed counter:")
print("   100 + 50   =", wrap_signed(100 + 50, 8), "  (the puzzle: two positives, a negative)")
print("   127 + 1    =", wrap_signed(127 + 1, 8))
print("  -128 - 1    =", wrap_signed(-128 - 1, 8))

print("\n8-bit unsigned counter:")
print("   255 + 1    =", wrap_unsigned(255 + 1, 8))
print("   0 - 1      =", wrap_unsigned(0 - 1, 8))

print("\n32-bit signed:")
print("   2147483647 + 1 =", wrap_signed(2147483647 + 1, 32))
print("64-bit signed:")
print("   largest + 1    =", wrap_signed(2 ** 63 - 1 + 1, 64))

print("\nPython's own integers never wrap:")
print("   2 ** 100 =", 2 ** 100)


# --- Catching overflow instead of living with it -------------------------
def checked_add(a, b, width=32):
    result = a + b
    if result < -2 ** (width - 1) or result > 2 ** (width - 1) - 1:
        raise OverflowError(f"{a} + {b} does not fit in {width} bits")
    return result


try:
    checked_add(2147483647, 1)
except OverflowError as err:
    print("\nchecked_add ->", err)


# In a fixed-width language the check itself must not overflow, so it is
# done with subtraction, never by computing the sum first.
def add_would_overflow(a, b, width=32):
    biggest = 2 ** (width - 1) - 1
    smallest = -2 ** (width - 1)
    if b > 0:
        return a > biggest - b
    if b < 0:
        return a < smallest - b
    return False


for a, b in [(2147483647, 1), (2147483646, 1), (-2147483648, -1), (5, 5)]:
    print(f"add_would_overflow({a}, {b}) = {add_would_overflow(a, b)}")
    expected = not (-2 ** 31 <= a + b <= 2 ** 31 - 1)
    assert add_would_overflow(a, b) == expected
```

```text
8-bit signed counter:
   100 + 50   = -106   (the puzzle: two positives, a negative)
   127 + 1    = -128
  -128 - 1    = 127

8-bit unsigned counter:
   255 + 1    = 0
   0 - 1      = 255

32-bit signed:
   2147483647 + 1 = -2147483648
64-bit signed:
   largest + 1    = -9223372036854775808

Python's own integers never wrap:
   2 ** 100 = 1267650600228229401496703205376

checked_add -> 2147483647 + 1 does not fit in 32 bits
add_would_overflow(2147483647, 1) = True
add_would_overflow(2147483646, 1) = False
add_would_overflow(-2147483648, -1) = True
add_would_overflow(5, 5) = False
```

Every row is the odometer idea. Add one to the largest signed value and you get the smallest. Subtract one from zero in an unsigned counter and you get the largest.

What a language does when this happens is not the same everywhere, and the difference matters. Python never overflows. Java defines the wraparound, so you get the wrapped answer. C defines wraparound for unsigned integers, but for *signed* ones the language standard promises nothing at all, a situation called *undefined behaviour*, where the compiler is free to assume the overflow never occurs and generate code that does anything. The practical rule: where a result might not fit, check *before* you add. Notice that `add_would_overflow` uses subtraction to ask the question, because computing the sum first would be the very overflow it is trying to detect.

#### A realistic case: the middle of a binary search

Binary search, which Chapter 13 covers in full, looks for a value in a sorted list by repeatedly checking the middle and discarding half. The textbook line for the middle position is "add the low and high positions and halve the result":

```text
mid <- (low + high) DIV 2
```

In 2006 Joshua Bloch, then a software engineer at Google, published a short post with a startling title: nearly all binary searches and merge sorts were broken. He had discovered that the binary search he had written for Java's standard library contained this bug, and that it had sat there for about nine years before a real program tripped over it. The same line appeared in the proved-correct version in Jon Bentley's classic book *Programming Pearls*. The line is mathematically fine. On a computer with 32-bit integers, the sum `low + high` can exceed 2,147,483,647 once the array has around a billion elements, wrap to a negative number, and produce a negative middle position. In Java that throws an exception; in C the result is undefined.

The script reproduces this with a simulated 32-bit integer and shows two repairs.

```python
# File: ch00/s0_5a_binary_and_overflow/midpoint_bug.py
# Run:  python midpoint_bug.py
#
# The middle position in a binary search, in a language with 32-bit ints.


def wrap32(x):
    x = x % 2 ** 32
    return x - 2 ** 32 if x >= 2 ** 31 else x


def divide_toward_zero(a, b):             # what C and Java do for a / b
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def mid_buggy(low, high):
    total = wrap32(low + high)            # the SUM can overflow
    return divide_toward_zero(total, 2)


def mid_safe(low, high):
    return low + divide_toward_zero(high - low, 2)   # the DIFFERENCE cannot


def mid_unsigned(low, high):
    return (low + high) % 2 ** 32 // 2    # treat the sum as unsigned first


print(f"{'low':>12} {'high':>12} {'buggy':>13} {'safe':>12}")
cases = [
    (0, 10),
    (1_000_000_000, 1_000_001_000),
    (1_500_000_000, 2_000_000_000),
    (2_000_000_000, 2_147_483_646),
]
for low, high in cases:
    print(f"{low:>12} {high:>12} {mid_buggy(low, high):>13} {mid_safe(low, high):>12}")
    assert mid_safe(low, high) == mid_unsigned(low, high)
    assert low <= mid_safe(low, high) <= high

assert mid_buggy(1_500_000_000, 2_000_000_000) < 0     # a NEGATIVE index

print("\nlargest 32-bit int:", 2 ** 31 - 1)
print("an array of about", 2 ** 30, "items can trigger it")
```

```text
         low         high         buggy         safe
           0           10             5            5
  1000000000   1000001000    1000000500   1000000500
  1500000000   2000000000    -397483648   1750000000
  2000000000   2147483646     -73741825   2073741823

largest 32-bit int: 2147483647
an array of about 1073741824 items can trigger it
```

In the third row, the true middle is 1,750,000,000, and the buggy version returns a negative number. The first fix, `low + (high - low) DIV 2`, never builds a number bigger than `high`, because `high - low` can't overflow when `low` is no larger than `high`. The second treats the sum as unsigned before halving, which is what Java's `>>> 1` does. Bloch's own lesson was humility: a proof about the *mathematical* algorithm says nothing about integers of a fixed width unless the proof counts that too. For years, nobody tested arrays that large, because arrays that large didn't exist; as they became common, a correct program became a broken one without a single line changing.

#### Industry story: a number that didn't fit on the rocket

On 4 June 1996, the first Ariane 5 rocket left the launch site at Kourou, French Guiana, on its maiden flight. About 37 seconds after the main engine ignition sequence began, roughly 30 seconds after liftoff, it veered off course, broke up and exploded at an altitude of about 4,000 metres. An independent inquiry board chaired by Jacques-Louis Lions investigated and published its report on 19 July 1996.

Flight guidance depended on an *inertial reference system*: a unit that senses the rocket's motion with gyroscopes and accelerometers and computes where it is pointing. Its software was largely carried over from the earlier Ariane 4. Inside it, one routine converted a 64-bit floating-point number (a decimal number, the subject of 0.5b) into a 16-bit signed integer. That number was derived from the rocket's horizontal velocity, and the Ariane 5 flew a faster trajectory than its predecessor, so the value was bigger than 32,767, the largest a 16-bit signed integer can hold. The conversion failed with what the report calls an Operand Error, an exception, a hardware-level signal that an operation cannot be carried out. The software hadn't been written to handle it, and the unit shut itself down.

Several details turn this from a one-line mistake into a lesson. The board found that seven conversions in this software were at risk; four had protection added and three, including this one, did not. The report says a maximum workload target of 80% for the computer had been set, which was part of why not every conversion was protected. The calculation that overflowed was an alignment function that served no purpose after liftoff on the Ariane 5, kept running for about 40 seconds because the Ariane 4 had needed it. And the rocket did have a backup, a second inertial reference unit with identical hardware and identical software. It received the same data and failed the same way, almost at the same moment. Redundancy protects against a part wearing out; it can't protect against a bug that every copy shares.

The script is a model with made-up numbers, to show the shape of the failure. Run it and you can see the same value being accepted on the old rocket's trajectory, rejected on the new one, and the identical backup unit failing alongside the primary.

```python
# File: ch00/s0_5a_binary_and_overflow/ariane_conversion_model.py
# Run:  python ariane_conversion_model.py
#
# A MODEL of the failure in this section's industry story. The numbers
# are made up for illustration; the real values are in the inquiry
# report. A decimal number is forced into a 16-bit signed integer.

INT16_MIN, INT16_MAX = -32768, 32767


def to_int16_unprotected(x):
    n = int(x)
    if n < INT16_MIN or n > INT16_MAX:
        raise OverflowError("does not fit in 16 bits")
    return n


def to_int16_clamped(x):                  # one possible protection
    return max(INT16_MIN, min(INT16_MAX, int(x)))


for label, bias in [("old rocket", 12000.0), ("new rocket", 52000.0)]:
    try:
        print(f"{label}: bias {bias} -> {to_int16_unprotected(bias)}")
    except OverflowError as err:
        print(f"{label}: bias {bias} -> overflow: {err}")

print("\nthe same value with a clamp:", to_int16_clamped(52000.0))


# Two identical units running identical code on identical data.
def run_unit(name, bias):
    try:
        return f"{name}: {to_int16_unprotected(bias)}"
    except OverflowError:
        return f"{name}: FAILED"


print("\nredundancy against a hardware fault, not a software one:")
for unit in ["primary unit", "backup unit"]:
    print("  ", run_unit(unit, 52000.0))
```

```text
old rocket: bias 12000.0 -> 12000
new rocket: bias 52000.0 -> overflow: does not fit in 16 bits

the same value with a clamp: 32767

redundancy against a hardware fault, not a software one:
   primary unit: FAILED
   backup unit: FAILED
```

The inquiry board's central finding was about assumptions, not arithmetic. The software had assumed that a 16-bit range was enough, and that assumption was true for the rocket it was written for, but nobody wrote it down as something to re-check when the rocket changed. This is why this section keeps asking the same question: *what is the largest value this variable can ever hold, and what happens one past it?* Writing the range into the plan, as a REQUIRE line from 0.2, is cheap. Discovering it in flight is not.

Whole numbers, then, are stored as bit patterns of fixed width, negatives use two's complement, and a result that doesn't fit simply wraps. But all of this was about integers. Numbers with a decimal point are stored by an entirely different scheme, one that makes `0.1 + 0.2` come out as something slightly *other* than `0.3`, and that is where 0.5b picks up.

---

### Sources for 0.5a

- Inquiry Board chaired by Jacques-Louis Lions, "ARIANE 5, Flight 501 Failure: Report by the Inquiry Board" (Paris, 19 July 1996)
- Joshua Bloch, "Extra, Extra - Read All About It: Nearly All Binary Searches and Mergesorts are Broken," Google Research Blog, 2 June 2006
- Python Software Foundation, *The Python Standard Library: Numeric Types* (integers of unlimited size)
- ISO/IEC 9899:1999 (the C99 standard), on signed integer overflow being undefined, as cited in Bloch's post

Verified on: 2026-12-16

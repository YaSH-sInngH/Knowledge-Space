# Chapter 0: Prerequisites

*Before the first algorithm comes a short toolbox. This chapter gathers the habits and background that everything later leans on, one topic at a time.*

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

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

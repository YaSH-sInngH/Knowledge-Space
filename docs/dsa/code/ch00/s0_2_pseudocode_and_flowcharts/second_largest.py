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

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

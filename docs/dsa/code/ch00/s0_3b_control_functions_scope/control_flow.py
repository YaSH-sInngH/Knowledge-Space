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

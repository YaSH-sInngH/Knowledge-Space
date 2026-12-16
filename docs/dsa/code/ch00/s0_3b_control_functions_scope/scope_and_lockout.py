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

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

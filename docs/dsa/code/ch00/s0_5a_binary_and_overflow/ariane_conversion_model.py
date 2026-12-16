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
        raise OverflowError(f"{x} does not fit in 16 bits")
    return n


def to_int16_clamped(x):                  # one possible protection
    return max(INT16_MIN, min(INT16_MAX, int(x)))


for label, bias in [("old rocket", 12000.0), ("new rocket", 52000.0)]:
    try:
        print(f"{label}: bias {bias} -> {to_int16_unprotected(bias)}")
    except OverflowError as err:
        print(f"{label}: bias {bias} -> OverflowError: {err}")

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

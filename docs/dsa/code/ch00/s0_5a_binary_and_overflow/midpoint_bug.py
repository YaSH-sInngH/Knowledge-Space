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
print("searching an array of about", 2 ** 30, "items can push low + high past it")

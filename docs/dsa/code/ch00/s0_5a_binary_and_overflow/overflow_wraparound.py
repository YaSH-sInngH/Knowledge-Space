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

# File: ch00/s0_5a_binary_and_overflow/binary_basics.py
# Run:  python binary_basics.py

# Pseudocode: turn a whole number into bits.
#
# FUNCTION to_bits(n)
#     REQUIRE n >= 0
#     bits <- empty text
#     WHILE n > 0
#         put (n MOD 2) at the FRONT of bits
#         n <- n DIV 2
#     RETURN bits          // or "0" when n was 0


def to_bits(n, width=None):
    assert n >= 0
    bits = ""
    while n > 0:
        bits = str(n % 2) + bits
        n = n // 2
    if bits == "":
        bits = "0"
    if width is not None:
        bits = bits.rjust(width, "0")        # pad with zeros on the left
    return bits


# Going back: each step doubles the running total and adds the next bit.
def from_bits(bits):
    total = 0
    for ch in bits:
        total = total * 2 + int(ch)
    return total


# How many bits does n need? Count how many times it can be halved.
def bits_needed(n):
    count = 0
    while n > 0:
        n = n // 2
        count = count + 1
    return count


print(f"{'number':>6}  {'binary':>10}  {'hex':>4}  bits needed")
for n in [0, 1, 2, 5, 90, 255, 256, 1000]:
    print(f"{n:>6}  {to_bits(n):>10}  {n:>4X}  {bits_needed(n):>5}")
    assert to_bits(n) == format(n, "b")          # agrees with the built-in
    assert from_bits(to_bits(n)) == n

# Place values: each bit is worth double the one to its right.
bits = to_bits(90, 8)
pieces = []
for position, ch in enumerate(bits):
    if ch == "1":
        pieces.append(str(2 ** (7 - position)))
print(f"\n{bits} = {' + '.join(pieces)} = {from_bits(bits)}")

# The ranges that n bits can hold.
print()
for width in (8, 16, 32, 64):
    print(f"{width:>2}-bit signed   : {-2 ** (width - 1)} to {2 ** (width - 1) - 1}")
    print(f"{width:>2}-bit unsigned : 0 to {2 ** width - 1}")

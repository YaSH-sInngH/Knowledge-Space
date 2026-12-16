# File: ch00/s0_5a_binary_and_overflow/twos_complement.py
# Run:  python twos_complement.py


def to_bits(n, width):
    bits = ""
    while n > 0:
        bits = str(n % 2) + bits
        n = n // 2
    return bits.rjust(width, "0")


def from_bits(bits):
    total = 0
    for ch in bits:
        total = total * 2 + int(ch)
    return total


# Reading a pattern as SIGNED: the leftmost bit has a NEGATIVE weight.
def from_twos(bits):
    width = len(bits)
    total = 0
    for position, ch in enumerate(bits):          # position 0 = leftmost
        weight = 2 ** (width - 1 - position)
        if position == 0:
            weight = -weight
        total = total + weight * int(ch)
    return total


# Negating: flip every bit, then add 1 (dropping any carry out of the top).
def negate(bits):
    flipped = ""
    for ch in bits:
        flipped = flipped + ("1" if ch == "0" else "0")
    value = from_bits(flipped) + 1
    return to_bits(value % 2 ** len(bits), len(bits))


print(f"{'pattern':>8}  {'unsigned':>8}  {'signed':>6}")
for p in ["00000000", "00000001", "01111111", "10000000",
          "11111110", "11111111"]:
    print(f"{p:>8}  {from_bits(p):>8}  {from_twos(p):>6}")

five = "00000101"
minus_five = negate(five)
print(f"\n 5 = {five}")
print(f"-5 = {minus_five}   (flip the bits, add 1)")
print("check by weights: -128 + 64 + 32 + 16 + 8 + 2 + 1 =",
      -128 + 64 + 32 + 16 + 8 + 2 + 1)
assert from_twos(minus_five) == -5
assert negate("00000000") == "00000000"           # zero negates to zero
assert negate(negate("01011010")) == "01011010"   # negating twice undoes it

# The odd one out: the smallest number has no positive twin.
print("\nnegate(10000000) =", negate("10000000"),
      " <- -128 negated is -128 again")
assert from_twos(negate("10000000")) == -128

# The payoff: ONE adder circuit handles positive and negative numbers.
# Add as if unsigned, throw away the carry out of the top, then READ signed.
print("\nplain addition, then read as signed:")
for a, b in [(5, -5), (100, -30), (-3, -4)]:
    pa = to_bits(a % 256, 8)
    pb = to_bits(b % 256, 8)
    total = to_bits((from_bits(pa) + from_bits(pb)) % 256, 8)
    print(f"  {a:>4} + {b:>4}:  {pa} + {pb} = {total}  -> {from_twos(total)}")
    assert from_twos(total) == a + b

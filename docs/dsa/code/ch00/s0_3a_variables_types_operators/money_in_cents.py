# File: ch00/s0_3a_variables_types_operators/money_in_cents.py
# Run:  python money_in_cents.py
from decimal import Decimal   # a type for exact decimal arithmetic

# Ten items at $0.10 each, added with decimals (floats).
float_total = 0
for _ in range(10):
    float_total = float_total + 0.10
print("float total   :", float_total, "  equals 1.0?", float_total == 1.0)
print("0.1 + 0.2 == 0.3?", 0.1 + 0.2 == 0.3, "  (section 0.5 explains why)")


# The same job with whole numbers of cents.
def format_money(cents):
    assert cents >= 0
    return f"${cents // 100}.{cents % 100:02d}"


total_cents = 0
for _ in range(10):
    total_cents = total_cents + 10
print("cents total   :", total_cents, "->", format_money(total_cents))

# --- A small invoice, all in cents ------------------------------------
items = [1999, 549, 1250]          # $19.99, $5.49, $12.50
subtotal = 0
for price in items:
    subtotal = subtotal + price

discount = subtotal * 15 // 100    # 15% off, rounded DOWN (a policy choice)
after_discount = subtotal - discount
tax = after_discount * 8 // 100    # 8% tax, rounded down
total = after_discount + tax

print()
print("subtotal      :", format_money(subtotal))
print("discount (15%):", format_money(discount))
print("tax (8%)      :", format_money(tax))
print("total         :", format_money(total))
assert (subtotal, discount, tax, total) == (3798, 569, 258, 3487)

# Decimal also works, if you need real decimal fractions.
print()
print("Decimal('0.10') * 10 == Decimal('1.00')?",
      Decimal("0.10") * 10 == Decimal("1.00"))

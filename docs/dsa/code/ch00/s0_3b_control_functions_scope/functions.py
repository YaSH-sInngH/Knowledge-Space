# File: ch00/s0_3b_control_functions_scope/functions.py
# Run:  python functions.py


# IN: a price in cents and a percentage off (0 to 100).
# OUT: the new price in cents. The discount is rounded DOWN.
# Pure: the answer depends only on the inputs, and nothing else changes.
def apply_discount(price_cents, percent):
    return price_cents - price_cents * percent // 100


# IN: a price in cents and a tax percentage.   OUT: price including tax.
def add_tax(price_cents, percent):
    return price_cents + price_cents * percent // 100


# A function built from other functions (decomposition, from 0.1).
def final_price(subtotal_cents):
    return add_tax(apply_discount(subtotal_cents, 15), 8)


print("apply_discount(3798, 15)             =", apply_discount(3798, 15))
print("by name (any order)                =",
      apply_discount(percent=15, price_cents=3798))
print("final_price(3798)                    =", final_price(3798))
assert final_price(3798) == 3487            # matches money_in_cents.py
assert apply_discount(3798, 15) == apply_discount(3798, 15)   # same in, same out


# --- A function that returns nothing returns NONE ---------------------
def shout(message):
    print("   ", message.upper())


print("\ncalling shout:")
result = shout("hello")
print("what shout returned:", result)


# --- Falling off the end: a missing case quietly returns NONE ---------
def sign_word(n):
    if n > 0:
        return "positive"
    elif n < 0:
        return "negative"
    # forgot the n == 0 case: nothing is returned


print("\nsign_word(5) =", sign_word(5))
print("sign_word(0) =", sign_word(0), "  <- the edge case from section 0.2")

# --- Side effects: changing the world outside the function -------------
discount_calls = 0


def apply_discount_noisy(price_cents, percent):
    global discount_calls            # reach outside and change it
    discount_calls = discount_calls + 1
    print("    (side effect: printed this line, changed discount_calls)")
    return price_cents - price_cents * percent // 100


print("\nnoisy version, called twice:")
apply_discount_noisy(3798, 15)
apply_discount_noisy(3798, 15)
print("discount_calls is now", discount_calls)

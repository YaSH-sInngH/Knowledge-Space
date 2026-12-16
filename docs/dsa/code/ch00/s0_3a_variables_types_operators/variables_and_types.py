# File: ch00/s0_3a_variables_types_operators/variables_and_types.py
# Run:  python variables_and_types.py

# --- Assignment: attach a name to a value ---------------------------
x = 5
y = x            # y names the value x names right now
x = 9            # x moves to a new value; y does not follow
print("x =", x, "  y =", y)

count = 3
count = count + 1    # as maths this is nonsense; as an instruction it is fine
print("count =", count)

# --- Every value has a type -----------------------------------------
print()
for v in [7, 7.0, "7", True, None]:
    print(f"{v!r:>6}  has type {type(v).__name__}")

# In Python the type belongs to the VALUE, not the name.
thing = 10
print("\nthing holds", type(thing).__name__, end="")
thing = "ten"
print(", then", type(thing).__name__)

# --- The same symbol means different things for different types -----
print("\n7 + 7     =", 7 + 7)
print("7.0 + 7.0 =", 7.0 + 7.0)
print("'7' + '7' =", repr("7" + "7"))
print("True + True =", True + True, "  (a Python quirk: True counts as 1)")

# --- Converting between types ---------------------------------------
print("\n7 + 0.5          =", 7 + 0.5, "   (int mixed with float: result is float)")
print("int('42') + 1    =", int("42") + 1, "   (text to number, on purpose)")
print("int(3.9), int(-3.9) =", int(3.9), int(-3.9), "  (chops the decimals; no rounding)")
print("round(3.9)       =", round(3.9))

# Python refuses to guess when a mix makes no sense.
try:
    "7" + 7
except TypeError as err:
    print("\n'7' + 7 -> TypeError:", err)

# Remember Chloe, "seventy", from section 0.1?
print()
for text in ["82", " 91 ", "seventy"]:
    try:
        print(f"int({text!r}) -> {int(text)}")
    except ValueError:
        print(f"int({text!r}) -> ValueError (not a whole number)")

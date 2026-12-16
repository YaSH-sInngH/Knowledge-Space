# File: ch00/s0_4_how_memory_works/aliasing.py
# Run:  python aliasing.py
import gc
import weakref

# --- Numbers and text can't change in place, so sharing is harmless ----
s = "abc"
t = s
t = t + "d"              # builds a NEW string; s is untouched
print("s =", s, "  t =", t)

# --- A list CAN change in place, so sharing is not harmless ------------
a = [1, 2, 3]
b = a                    # NOT a copy: a second name for the same list
b.append(4)
print("\na =", a, "  b =", b)

c = [1, 2, 3, 4]
print("a is b :", a is b, "   (the very same object)")
print("a == c :", a == c, "   (equal contents)")
print("a is c :", a is c, "  (but two separate objects)")


# --- The undo bug from the chapter opening -----------------------------
def edit_with_history(copy_the_state):
    state = ["A"]                         # the document
    history = []
    for letter in ["B", "C", "D"]:
        if copy_the_state:
            history.append(list(state))   # a snapshot: an independent copy
        else:
            history.append(state)         # another name for the one document
        state.append(letter)
    return history


print("\nhistory when we save the document itself:")
for snapshot in edit_with_history(False):
    print("   ", snapshot)
print("history when we save a copy:")
for snapshot in edit_with_history(True):
    print("   ", snapshot)


# --- What a function receives: a copy of the REFERENCE -----------------
def add_bonus_in_place(scores):
    for i in range(len(scores)):
        scores[i] = scores[i] + 5        # changes the caller's list


def with_bonus(scores):
    result = []
    for score in scores:
        result.append(score + 5)         # builds a new list
    return result


def bump(n):
    n = n + 1                            # rebinds the local name only
    return n


marks = [70, 80]
x = 10
print("\nwith_bonus(marks) ->", with_bonus(marks), "  marks still", marks)
add_bonus_in_place(marks)
print("add_bonus_in_place  ->  marks is now", marks)
bump(x)
print("bump(x) returned", bump(x), "  x is still", x)


# --- Cleaning up: an object lives while any name refers to it ----------
class Note:                              # a tiny custom type; classes come later
    pass


note = Note()
watcher = weakref.ref(note)              # watches without keeping it alive
print("\nalive while a name refers to it :", watcher() is not None)
del note
gc.collect()
print("alive after the last name is gone:", watcher() is not None)

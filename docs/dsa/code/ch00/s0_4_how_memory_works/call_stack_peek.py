# File: ch00/s0_4_how_memory_works/call_stack_peek.py
# Run:  python call_stack_peek.py
import inspect
import sys


def frames_deep():
    """How many calls are currently active (how tall the stack is)."""
    count, frame = 0, inspect.currentframe()
    while frame is not None:
        count += 1
        frame = frame.f_back
    return count


BASE = frames_deep()


# Each call gets its own frame, with its own private n.
def countdown(n):
    level = frames_deep() - BASE
    pad = "  " * (level - 1)
    print(f"{pad}enter countdown({n})  depth {level}")
    if n > 0:
        countdown(n - 1)
    print(f"{pad}leave countdown({n})  depth {level}")


countdown(2)


# --- The name dies with the frame; the object survives on the heap -----
def make_list():
    local = [1, 2, 3]            # 'local' lives in this call's frame
    return local                 # the list itself lives on


kept = make_list()
print("\nafter make_list() returned, the list survives:", kept)

# --- Running out of stack ------------------------------------------------
deepest = 0


def runaway(k):
    global deepest
    deepest = k
    runaway(k + 1)               # no way out: calls itself forever


print("\nPython's call-depth limit:", sys.getrecursionlimit())
try:
    runaway(1)
except RecursionError:
    print("RecursionError caught (stack nearly full)")
    print("reached a depth of at least 900:", deepest >= 900)

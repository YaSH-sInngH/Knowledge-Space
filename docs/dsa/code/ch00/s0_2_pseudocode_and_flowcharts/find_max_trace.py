# File: ch00/s0_2_pseudocode_and_flowcharts/find_max_trace.py
# Run:  python find_max_trace.py
#
# The flowchart in the chapter, as code, plus a "trace table": a record
# of every variable after every step, the way you would do it by hand.

def find_max(items):
    best = items[0]
    i = 1
    while i < len(items):
        if items[i] > best:
            best = items[i]
        i = i + 1
    return best


def find_max_traced(items):
    best = items[0]
    i = 1
    print(f"{'i':>2} | {'items[i]':>8} | {'best before':>11} | "
          f"{'items[i] > best?':<16} | best after")
    print("-" * 59)
    while i < len(items):
        before = best
        x = items[i]
        bigger = x > best
        if bigger:
            best = x
        print(f"{i:>2} | {x:>8} | {before:>11} | {str(bigger):<16} | {best:>10}")
        i = i + 1
    return best


if __name__ == "__main__":
    data = [4, 9, 2, 9, 7]
    print("items:", data, "  (best starts as items[0] =", data[0], ")\n")
    result = find_max_traced(data)
    print("\nreturned:", result)
    assert result == find_max(data) == max(data)

    # The pseudocode quietly assumed a non-empty list. Real inputs don't care.
    print()
    try:
        find_max([])
    except IndexError as err:
        print("find_max([]) ->", type(err).__name__ + ":", err)

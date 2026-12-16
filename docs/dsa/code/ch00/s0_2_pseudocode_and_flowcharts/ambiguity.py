# File: ch00/s0_2_pseudocode_and_flowcharts/ambiguity.py
# Run:  python ambiguity.py
#
# The spec, in full: "Remove duplicates from the list."
# Three programmers, one sentence, three honest readings.

items = [3, 1, 3, 2, 1]


# Reading A: keep each value's FIRST appearance, in original order.
def reading_a(xs):
    seen, out = set(), []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


# Reading B: "tidy" means sorted, one of each.
def reading_b(xs):
    return sorted(set(xs))


# Reading C: keep each value's LAST appearance, in original order.
def reading_c(xs):
    seen, out = set(), []
    for x in reversed(xs):
        if x not in seen:
            seen.add(x)
            out.append(x)
    out.reverse()
    return out


# The pinned-down version, matching the pseudocode in the chapter:
# first appearance wins, original order kept, a NEW list is returned,
# and the input list is left untouched.
def dedupe_keep_first(items):
    seen = set()
    result = []
    for x in items:
        if x not in seen:
            seen.add(x)
            result.append(x)
    return result


if __name__ == "__main__":
    print("input    :", items)
    print("reading A:", reading_a(items))
    print("reading B:", reading_b(items))
    print("reading C:", reading_c(items))
    print()

    before = list(items)
    print("pinned   :", dedupe_keep_first(items))
    assert items == before, "the function must not modify its input"
    assert dedupe_keep_first([]) == []
    assert dedupe_keep_first([7, 7, 7]) == [7]
    print("input after the call:", items, "(unchanged)")

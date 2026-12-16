# File: ch00/s0_1_computational_thinking/pattern_recognition.py
# Run:  python pattern_recognition.py
#
# Three problems that sound different. Written out the long way, their
# loops are the same loop wearing different clothes.

temps = {"Mon": 31, "Tue": 36, "Wed": 33}
words = ["tree", "orchard", "fig"]
flights = [
    {"name": "Dawn Air", "price": 212},
    {"name": "Skyline", "price": 189},
    {"name": "Nimbus", "price": 240},
]


# --- The long way: three separate loops -------------------------------
def hottest_day_v1(temps):
    best = None
    for day, t in temps.items():
        if best is None or t > temps[best]:
            best = day
    return best


def longest_word_v1(words):
    best = None
    for w in words:
        if best is None or len(w) > len(best):
            best = w
    return best


def cheapest_flight_v1(flights):
    best = None
    for f in flights:
        if best is None or f["price"] < best["price"]:
            best = f
    return best


# --- The pattern, pulled out ------------------------------------------
# What changed between the three loops? Only two things:
#   1. how to score an item (temperature, length, price)
#   2. whether bigger or smaller is better
# Those become slots you fill in when you call the function.
def best_by(items, score, highest=True):
    best = None
    best_score = None
    for item in items:
        s = score(item)
        if best is None:
            best, best_score = item, s      # first item wins by default
        elif (s > best_score) if highest else (s < best_score):
            best, best_score = item, s
    return best


if __name__ == "__main__":
    # 'lambda' just writes a tiny one-use function inline.
    hot = best_by(temps, score=lambda day: temps[day])
    long_word = best_by(words, score=len)
    cheap = best_by(flights, score=lambda f: f["price"], highest=False)

    print("Hottest day    :", hot)
    print("Longest word   :", long_word)
    print("Cheapest flight:", cheap["name"], cheap["price"])

    # Same answers as the three long-way loops...
    assert hot == hottest_day_v1(temps)
    assert long_word == longest_word_v1(words)
    assert cheap == cheapest_flight_v1(flights)
    # ...and as the language's own built-in version of this very pattern.
    assert long_word == max(words, key=len)
    assert cheap == min(flights, key=lambda f: f["price"])
    print("All five checks passed.")

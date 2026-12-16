# File: ch00/s0_1_computational_thinking/abstraction.py
# Run:  python abstraction.py
#
# A metro reduced to the one thing a rider's question needs:
# "which stations are directly next to which?" No distances, no curves,
# no street names. (Chapter 28 gives this structure its formal name: a graph.)

METRO = {
    "Ash":   ["Birch"],
    "Birch": ["Ash", "Cedar", "Fern"],
    "Cedar": ["Birch", "Dune", "Elm"],
    "Dune":  ["Cedar"],
    "Elm":   ["Cedar", "Fern"],
    "Fern":  ["Birch", "Elm"],
}


# Finds a route with the fewest stops, exploring outward in ripples:
# every station one stop away, then every station two stops away, and so on.
# IN: the metro table, a start, a goal.   OUT: a list of stations, or None.
def fewest_stops(metro, start, goal):
    from collections import deque  # a line where first in is first out

    waiting = deque([[start]])     # routes still to extend
    seen = {start}                 # stations we have already reached
    while waiting:
        route = waiting.popleft()
        here = route[-1]
        if here == goal:
            return route
        for neighbour in sorted(metro[here]):
            if neighbour not in seen:
                seen.add(neighbour)
                waiting.append(route + [neighbour])
    return None


if __name__ == "__main__":
    for start, goal in [("Ash", "Elm"), ("Dune", "Ash"), ("Fern", "Fern")]:
        route = fewest_stops(METRO, start, goal)
        print(f"{start} -> {goal}: {' > '.join(route)}   ({len(route) - 1} stops)")

    # Notice what this function never asked for: how far apart two
    # stations are. That omission is the abstraction doing its job.
    # It is also its limit: fewest stops is not the same as fastest trip.

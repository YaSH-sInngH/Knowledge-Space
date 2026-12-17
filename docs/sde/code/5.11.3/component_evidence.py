"""Deterministic burst scheduling and exact expected cache-latency arithmetic."""
from fractions import Fraction
import heapq


def schedule(arrivals, workers, service_seconds):
    arrivals = tuple(arrivals)
    if (type(workers) is not int or workers <= 0
            or type(service_seconds) is not int or service_seconds <= 0
            or any(type(t) is not int or t < 0 for t in arrivals)
            or arrivals != tuple(sorted(arrivals))):
        raise ValueError("positive workers/service and ordered nonnegative integer arrivals required")
    available = [0] * workers
    heapq.heapify(available)
    outcomes = []
    for arrived in arrivals:
        free = heapq.heappop(available)
        started = max(arrived, free)
        finished = started + service_seconds
        heapq.heappush(available, finished)
        outcomes.append((arrived, started, finished))
    return outcomes


def on_time(outcomes, deadline_seconds):
    return sum(finished - arrived <= deadline_seconds
               for arrived, started, finished in outcomes)


def cached_read_ms(hits, total, lookup_ms=2, origin_ms=20):
    if (type(total) is not int or type(hits) is not int
            or total <= 0 or not 0 <= hits <= total
            or type(lookup_ms) is not int or lookup_ms < 0
            or type(origin_ms) is not int or origin_ms < 0):
        raise ValueError("valid counts and nonnegative integer costs required")
    return Fraction(lookup_ms) + Fraction(total - hits, total) * origin_ms


if __name__ == "__main__":
    burst = [0] * 400
    initial = schedule(burst, 8, 2)
    slower = schedule(burst, 8, 8)
    scaled = schedule(burst, 12, 8)
    assert max(row[2] for row in initial) == 100
    assert max(row[2] for row in slower) == 400
    assert on_time(slower, 300) == 296
    assert on_time(scaled, 300) == 400 and max(row[2] for row in scaled) == 272
    assert slower[:9] == [(0, 0, 8)] * 8 + [(0, 8, 16)]
    assert cached_read_ms(0, 10) == 22
    assert cached_read_ms(1, 10) == 20
    assert cached_read_ms(100, 400) == 17
    assert schedule([], 8, 2) == []
    print("400-job burst: 100s initial, 400s slower, 272s with 12 modeled workers")
    print("slower case: 296/400 within 300s; cache at 25% hits: 17ms versus 20ms origin")

"""Enumerate direct and one-stop itineraries on a time-slotted flight network."""
from math import asin, ceil, cos, radians, sin, sqrt

AIRPORTS = {"JFK": (40.6413, -73.7781), "AMS": (52.3105, 4.7683), "BOM": (19.0896, 72.8656)}
SPEED = 600          # miles per hour
SLOT_H = 2           # hours per slot
T = range(36)        # 3 days; departure at the start of a slot
C_MIN = 2 // SLOT_H  # slots
C_MAX = 6 // SLOT_H  # slots


def great_circle_miles(a, b):
    (p, l), (q, m) = (map(radians, AIRPORTS[a]), map(radians, AIRPORTS[b]))
    h = sin((q - p) / 2) ** 2 + cos(p) * cos(q) * sin((m - l) / 2) ** 2
    return 2 * 3958.8 * asin(sqrt(h))


LEGS = [(a, b) for a in AIRPORTS for b in AIRPORTS if a != b]
DIST = {leg: great_circle_miles(*leg) for leg in LEGS}
TAU = {leg: ceil(DIST[leg] / SPEED / SLOT_H) for leg in LEGS}


def build_itineraries(horizon=None, cyclic=False):
    """Each itinerary is a tuple of flights (origin, destination, departure slot).

    cyclic: the horizon repeats, so flights and connections wrap around its end.
    """
    horizon = horizon or len(T)  # unless cyclic, a flight must land by the end of the horizon
    direct = [((a, b, t),) for a, b in LEGS for t in range(horizon)
              if cyclic or t + TAU[a, b] <= horizon]
    one_stop = []
    for ((a, b, t1),) in direct:
        arrive = t1 + TAU[a, b]
        for b2, c in LEGS:
            if b2 != b or c == a:
                continue
            for t2 in range(arrive + C_MIN, arrive + C_MAX + 1):
                if cyclic or t2 + TAU[b, c] <= horizon:
                    one_stop.append(((a, b, t1), (b, c, t2 % horizon)))
    return direct + one_stop


def build_incidence(itineraries):
    """USES[flight] = indices i with A[flight, i] = 1."""
    uses = {}
    for i, itinerary in enumerate(itineraries):
        for flight in itinerary:
            uses.setdefault(flight, []).append(i)
    return uses


if __name__ == "__main__":
    I = build_itineraries()
    USES = build_incidence(I)
    for leg in LEGS:
        print(f"{leg[0]}->{leg[1]}: {DIST[leg]:6.0f} mi, tau = {TAU[leg]} slots")
    n_direct = sum(len(i) == 1 for i in I)
    print(f"itineraries: {len(I)} ({n_direct} direct, {len(I) - n_direct} one-stop); flights: {len(USES)}")
    print("JFK->BOM departing slot 0:")
    for i in I:
        if i[0][0] == "JFK" and i[-1][1] == "BOM" and i[0][2] == 0:
            print("  ", i)

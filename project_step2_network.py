"""Step 2 network: 6 airports, great-circle distances, 2-hour slots.

SIN was dropped (no DXB-SIN demand source). Reuses the Step 1 itinerary rules (project_itineraries.py); Step 1 is unaffected.
"""
import csv
from math import ceil
from pathlib import Path

import project_itineraries as base

# lat, lon (degrees); to be checked against OpenFlights airports.dat
base.AIRPORTS.update({
    "CDG": (49.0097, 2.5479),
    "DXB": (25.2532, 55.3657),
    "IST": (41.2753, 28.7519),
})
AIRPORTS = base.AIRPORTS
LEGS = [(a, b) for a in AIRPORTS for b in AIRPORTS if a != b]
DIST = {leg: base.great_circle_miles(*leg) for leg in LEGS}
TAU = {leg: ceil(DIST[leg] / base.SPEED / base.SLOT_H) for leg in LEGS}
base.LEGS, base.DIST, base.TAU = LEGS, DIST, TAU
T = base.T
build_itineraries = base.build_itineraries
build_incidence = base.build_incidence


def detour(itinerary):
    """Distance flown divided by the direct origin-destination distance."""
    flown = sum(DIST[f[:2]] for f in itinerary)
    return flown / DIST[itinerary[0][0], itinerary[-1][1]]


if __name__ == "__main__":
    # tank-limit check with the Step 1 placeholder aircraft
    from project_step1 import F_B, MARGIN, Q, S, W_O, W_P

    out = Path(__file__).parent / "project_results" / "step2_legs.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["origin", "destination", "miles", "tau_slots", "max_passengers_tank"])
        for a, b in LEGS:
            gross_max = Q / ((1 + MARGIN) * F_B * DIST[a, b])
            pax = max(0, min(S, int((gross_max - W_O) / W_P)))
            w.writerow([a, b, round(DIST[a, b]), TAU[a, b], pax])
            if a < b:
                print(f"{a}-{b}: {DIST[a, b]:6.0f} mi, tau {TAU[a, b]}, tank allows {pax} pax")

    itineraries = build_itineraries()
    one_stop = [i for i in itineraries if len(i) == 2]
    print(f"legs {len(LEGS)}, flights {len(build_incidence(itineraries))}, "
          f"itineraries {len(itineraries)} ({len(one_stop)} one-stop)")
    for limit in (1.1, 1.25, 1.5, 2.0):
        kept = sum(detour(i) <= limit for i in one_stop)
        print(f"one-stop with detour <= {limit}: {kept}")

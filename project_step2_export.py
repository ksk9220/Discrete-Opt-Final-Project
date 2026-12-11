"""Export the Step 2 itineraries as CSV: a readable list and the flight-itinerary matrix."""
import csv
from pathlib import Path

import project_step2_network as net

OUT = Path(__file__).parent / "project_results"


def name(flight):
    a, b, t = flight
    return f"{a}-{b}@{t}"


def main():
    itineraries = net.build_itineraries()
    uses = net.build_incidence(itineraries)  # flight -> itineraries with A = 1
    flights = [(a, b, t) for a, b in net.LEGS for t in net.T if (a, b, t) in uses]
    ids = [f"i{i}" for i in range(len(itineraries))]

    with (OUT / "step2_itineraries.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["itinerary", "origin", "destination", "stops", "flight_1", "flight_2",
                    "detour"])
        for i, it in zip(ids, itineraries):
            w.writerow([i, it[0][0], it[-1][1], len(it) - 1, name(it[0]),
                        name(it[1]) if len(it) == 2 else "", round(net.detour(it), 3)])

    # A[flight, itinerary] = 1 if the itinerary uses the flight
    with (OUT / "step2_itinerary_matrix.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["flight", *ids])
        for f in flights:
            row = [0] * len(itineraries)
            for i in uses[f]:
                row[i] = 1
            w.writerow([name(f), *row])

    ones = sum(len(v) for v in uses.values())
    print(f"{len(flights)} flights x {len(itineraries)} itineraries, {ones} ones")


if __name__ == "__main__":
    main()

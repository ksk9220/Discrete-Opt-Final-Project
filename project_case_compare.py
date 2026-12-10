"""The three policy cases side by side.

Run command
python project_case_compare.py   (run the three case scripts first)

Figures: project_results/compare_trip_summary.png (all cases),
compare_trip_case1.png to compare_trip_case3.png (one case each against demand and
baseline); the trip figures show CDG to DXB and IST above JFK to CDG and DXB, compare_itinerary_mix.png and compare_map.png (all airports; needs geopandas).
Nothing is solved; the plots are built from the saved results.
"""

import json

import matplotlib.pyplot as plt

import project_step2_solve as step2
import project_step3_solve as s3

ps = step2.ps
ORIGINS, DESTINATIONS = ("CDG", "AMS"), ("DXB", "IST")
LEGS = [(o, d) for o in ORIGINS for d in DESTINATIONS]
# trip figures: JFK to CDG against JFK to DXB, to show traffic moving off the EU hub
TRIP_LEGS = [("CDG", "DXB"), ("CDG", "IST"), ("JFK", "CDG"), ("JFK", "DXB")]
CASES = ("Case 1\nCORSIA", "Case 2\nETS", "Case 3\nSAF")
BLUE, ORANGE = "#2a78d6", "#eb6834"
BAR = dict(width=0.8, edgecolor="white", linewidth=1)


def read(name):
    return json.loads((ps.OUT / f"{name}_results.json").read_text(encoding="utf-8"))


def grid(ylabel, legs=LEGS):
    fig, axes = plt.subplots(2, 2, figsize=(12, 10), sharey=True, layout="constrained")
    cells = {}
    for ax, (origin, destination) in zip(axes.flat, legs):
        cells[origin, destination] = ax
        ps.style(ax)
        ax.grid(axis="x", visible=False)
        ax.set_title(f"{origin} to {destination}", fontweight="bold")
        ax.tick_params(axis="x", length=0)
    fig.supylabel(ylabel)
    return fig, cells


def plot_trips(demand, schedules, filename, top):
    """Annual demand, then seats in each schedule split into passengers on board and vacant.

    schedules is a list of (tick label, saved results); top is the y-axis limit.
    """
    fig, cells = grid("annual passengers or seats (millions)", TRIP_LEGS)
    for (origin, destination), ax in cells.items():
        leg = f"{origin}-{destination}"
        wanted = demand[origin, destination] / 1e6
        bars = ax.bar(0, wanted, color=BLUE, label="O-D demand", **BAR)
        ax.bar_label(bars, fmt="%.2f", padding=2, color=ps.INK)
        for k, (_, case) in enumerate(schedules, start=1):
            # a path uses the leg if the two airports are consecutive in it
            onboard = sum(v for path, v in case["annual_passengers_by_path"].items()
                          if leg in path) / 1e6
            seats = ps.S * case["annual_flights_by_leg"].get(leg, 0) / 1e6
            bars = ax.bar(k, onboard, color=ORANGE,
                          label="Passengers on board (incl. connecting)" if k == 1 else None, **BAR)
            # no inside label on a bar too short to hold it
            ax.bar_label(bars, labels=[f"{onboard:.2f}" if onboard >= 0.15 else ""],
                         label_type="center", color=ps.INK)
            bars = ax.bar(k, seats - onboard, bottom=onboard, color=ORANGE, alpha=0.5,
                          label="Vacant seats" if k == 1 else None, **BAR)
            ax.bar_label(bars, labels=[f"{seats:.2f}"], padding=2, color=ps.INK)
        ax.set_xticks(range(len(schedules) + 1), ["Demand", *(name for name, _ in schedules)])
    next(iter(cells.values())).set_ylim(0, top)  # shared by all cells
    s3.save_grid(fig, cells, filename)


def plot_mix(cases):
    """Direct and one-stop shares of the passengers served, in each case."""
    fig, cells = grid("share of passengers served (%)")
    for (origin, destination), ax in cells.items():
        for k, case in enumerate(cases):
            counts = case["od_direct_connecting"][f"{origin}-{destination}"]
            bottom = 0
            for count, color, label in zip(counts, (BLUE, ORANGE), ("Direct", "One-stop")):
                share = 100 * count / sum(counts)
                bars = ax.bar(k, share, bottom=bottom, color=color,
                              label=label if k == 0 else None, **BAR)
                ax.bar_label(bars, labels=[f"{share:.0f}%" if share >= 5 else ""],
                             label_type="center", color=ps.INK,
                             bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
                bottom += share
        ax.set_xticks(range(3), CASES)
    next(iter(cells.values())).set_ylim(0, 100)
    s3.save_grid(fig, cells, "compare_itinerary_mix.png")


def onboard_by_leg(case):
    """Annual passengers on board by (origin, destination), connecting ones on both legs."""
    legs = {}
    for path, v in case["annual_passengers_by_path"].items():
        codes = path.split("-")
        for leg in zip(codes, codes[1:]):
            legs[leg] = legs.get(leg, 0) + v
    return legs


def plot_maps(cases):
    """Passengers on board by direction, one map per case, line widths on a common scale."""
    import geopandas as gpd

    from project_step1_map import DIRECT, STOP, WORLD, base_map

    world = gpd.read_file(WORLD)
    flows = [onboard_by_leg(case) for case in cases]
    top = max(v for flow in flows for v in flow.values())
    offset = {"JFK": (-5, -7), "AMS": (1, 7), "CDG": (-9, -3),
              "IST": (4, 7), "DXB": (5, 7), "BOM": (5, -7)}
    with plt.rc_context({"font.size": 17, "axes.titlesize": 19}):
        fig, axes = plt.subplots(1, 3, figsize=(18, 4.4), layout="constrained")
        for ax, name, flow in zip(axes, CASES, flows):
            base_map(ax, world, "")  # its title is left aligned
            ax.set_title(name.replace("\n", ": "), fontweight="bold")
            ax.set_xlim(-85, 85)
            ax.set_ylim(-5, 75)
            for (a, b), pax in sorted(flow.items(), key=lambda kv: kv[1]):
                east = step2.net.AIRPORTS[a][1] < step2.net.AIRPORTS[b][1]
                ax.plot(*step2.direction_arc(a, b, 1 if east else -1),
                        color=DIRECT if east else STOP, alpha=0.65, lw=max(0.6, 9 * pax / top),
                        solid_capstyle="round", zorder=3)
            for code, (lat, lon) in step2.net.AIRPORTS.items():
                ax.plot(lon, lat, "o", ms=8, color="#0b0b0b", mec="white", mew=1.5, zorder=5)
                ax.text(lon + offset[code][0], lat + offset[code][1], code, ha="center",
                        va="center", fontweight="bold", fontsize=14, zorder=6)
        handles = [plt.Line2D([], [], color=color, lw=6, label=label) for color, label in
                   [(DIRECT, "Eastbound"), (STOP, "Westbound")]]
        fig.legend(handles=handles, frameon=False, ncol=2, loc="outside upper center")
        fig.savefig(ps.OUT / "compare_map.png", dpi=150)
        plt.close(fig)


def main():
    demand = {}
    for (origin, destination, quarter, _), v in s3.read_demand().items():
        pair = origin, destination
        demand[pair] = demand.get(pair, 0) + s3.WEEKS[quarter] * v
    ets, saf = read("case2"), read("case3")
    # Case 1 does not change the schedule, so it is the baseline that Case 2 saved
    cases = (ets["no_ets"], ets["ets"], saf["mandate"])
    # one y-axis limit for all four trip figures, so they can be compared
    seats = (ps.S * case["annual_flights_by_leg"].get(f"{o}-{d}", 0)
             for case in cases for o, d in TRIP_LEGS)
    top = 1.12 * max(*(demand[leg] for leg in TRIP_LEGS), *seats) / 1e6
    plot_trips(demand, list(zip(CASES, cases)), "compare_trip_summary.png", top)
    for number, (name, case) in enumerate(zip(CASES, cases), start=1):
        plot_trips(demand, [("Baseline", ets["no_ets"]), (name, case)],
                   f"compare_trip_case{number}.png", top)
    plot_mix(cases)
    plot_maps(cases)
    for origin in ORIGINS:
        for destination in DESTINATIONS:
            for name, case in zip(CASES, cases):
                paths = {p: v for p, v in case["annual_passengers_by_path"].items()
                         if p.split("-")[0] == origin and p.split("-")[-1] == destination}
                print(origin, destination, name.split("\n")[0],
                      {p: round(v) for p, v in sorted(paths.items())})


if __name__ == "__main__":
    main()

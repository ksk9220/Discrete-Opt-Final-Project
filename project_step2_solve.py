"""Step 2 solve: Step 1 formulation on 6 airports with synthetic average-day demand.

Demand ratios between airport pairs follow the 2024 annual totals; the formulation
(project_1e.txt, coded in project_step1.py) is unchanged.
"""
import csv
import json

import numpy as np

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import matplotlib.pyplot as plt

ROOT = ps.OUT.parent

# ASSUMED annual passengers (both directions) for pairs with no downloaded data
ASSUMED = {("BOM", "DXB"): 2_390_000,  # secondary source, 2025, not verified
           ("BOM", "JFK"): 200_000,    # assumption by Claude
           ("DXB", "JFK"): 800_000}    # assumption by Claude
NOISE = 0.2         # +/- uniform noise per request, as in Step 1
FLEET_PER_AIRPORT = 100  # PLACEHOLDER, large enough not to bind


def annual_passengers():
    """{(a, b): passengers}, a < b; reporter columns are averaged when two exist."""
    annual = {}
    with (ROOT / "data" / "pair_passengers_eurostat.csv").open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            values = [int(row[c]) for c in ("passengers_nl", "passengers_fr", "passengers_tr")
                      if row[c]]
            annual[row["airport_a"], row["airport_b"]] = round(sum(values) / len(values))
    annual.update(ASSUMED)
    return annual


def synthetic_demand(annual):
    """One average day (split equally by direction) at each Step 1 request slot."""
    rng = np.random.default_rng(ps.SEED)
    return {(o, d, t): int(round(total / 365 / 2 * rng.uniform(1 - NOISE, 1 + NOISE)))
            for (a, b), total in sorted(annual.items())
            for o, d in ((a, b), (b, a))
            for t in ps.REQUEST_SLOTS}


def aircraft_used(yv):
    """Aircraft each airport must hold to fly this schedule."""
    used = {}
    for k in net.AIRPORTS:
        stock, low = 0, 0
        for t in net.T:
            stock += sum(c for (a, b, s), c in yv.items() if b == k and s + net.TAU[a, b] == t)
            stock -= sum(c for (a, b, s), c in yv.items() if a == k and s == t)
            low = min(low, stock)
        used[k] = -low
    return used


def pair_totals(annual, demand, summary, yv, load):
    """Per airport pair, both directions: demand, on board, seats, direct, one-stop."""
    rows = []
    for a, b in annual:
        both = ((a, b), (b, a))
        od = [summary["od_direct_connecting"].get(f"{o}-{d}", [0, 0]) for o, d in both]
        rows.append({
            "pair": f"{a}-{b}",
            "demand": sum(v for r, v in demand.items() if r[:2] in both),
            "onboard": sum(v for f, v in load.items() if f[:2] in both),
            "seats": ps.S * sum(c for f, c in yv.items() if f[:2] in both),
            "direct": od[0][0] + od[1][0],
            "one_stop": od[0][1] + od[1][1],
        })
    return sorted(rows, key=lambda r: r["demand"])


def plot_trip_summary(rows, filename="step2_trip_summary.png",
                      xlabel="Passengers or seats (3 requests, both directions)"):
    pos, height = np.arange(len(rows)), 0.27
    fig, ax = plt.subplots(figsize=(18, 15))
    for k, (key, color, label) in enumerate([
            ("demand", "#2a78d6", "O-D demand"),
            ("onboard", "#eb6834", "Passengers on board (incl. connecting)"),
            ("seats", "#c3c2b7", "Seats supplied")]):
        ax.barh(pos + (1 - k) * height, [r[key] for r in rows], height, color=color,
                edgecolor="white", linewidth=1, label=label)
    ax.set_yticks(pos, [r["pair"] for r in rows])
    ax.set_xlabel(xlabel)
    ax.xaxis.set_major_formatter("{x:,.0f}")
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    ps.style(ax)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(ps.OUT / filename, dpi=150)
    plt.close(fig)


def plot_itinerary_mix(rows, filename="step2_itinerary_mix.png"):
    names = [r["pair"] for r in rows]
    counts = np.array([[r["direct"], r["one_stop"]] for r in rows], dtype=float)
    share = 100 * counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(16, 12))
    for k, (color, label) in enumerate([("#2a78d6", "Direct"), ("#eb6834", "One-stop")]):
        bars = ax.barh(names, share[:, k], height=0.7, left=share[:, :k].sum(axis=1),
                       color=color, edgecolor="white", linewidth=1.5, label=label)
        ax.bar_label(bars, labels=[f"{v:.0f}%" if v >= 5 else "" for v in share[:, k]],
                     label_type="center", color=ps.INK,
                     bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    ax.set_xlim(0, 100)
    ax.set_xlabel("Share of passengers served (%)")
    ax.legend(frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    ps.style(ax)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(ps.OUT / filename, dpi=150)
    plt.close(fig)


def direction_arc(a, b, side, n=200):
    """Arc between two airports, bulging up (side=1) or down (side=-1) from the chord."""
    (lat_a, lon_a), (lat_b, lon_b) = sorted((net.AIRPORTS[a], net.AIRPORTS[b]),
                                            key=lambda p: p[1])  # west end first
    s = np.linspace(0, 1, n)
    dx, dy = lon_b - lon_a, 1.2 * (lat_b - lat_a)  # 1.2 is the map aspect
    bulge = side * 0.15 * 4 * s * (1 - s)
    return lon_a + s * dx - bulge * dy, lat_a + (s * dy + bulge * dx) / 1.2


def plot_map(rows, filename="step2_map.png", title="Step 2 flights flown", square=False,
             directional=None, note=None):
    """directional: {(origin, destination): passengers on board} draws one arc per direction.
    note: text box in the lower right corner."""
    import geopandas as gpd

    from project_step1_map import DIRECT, FLIGHT, STOP, WORLD, base_map, great_circle

    top = max(directional.values()) if directional else max(r["onboard"] for r in rows)
    fig, ax = plt.subplots(figsize=(14, 14) if square else (20, 10))
    both = "" if directional else ", both directions"
    base_map(ax, gpd.read_file(WORLD),
             f"{title}{chr(10) if square else ' '}(line width: passengers on board{both})")
    if square:  # show more latitude rather than stretching the map
        ax.set_xlim(-90, 90)
        ax.set_ylim(-60, 90)  # 180 deg lon / aspect 1.2 = 150 deg lat
    if directional:  # eastbound on the upper (convex) arc, westbound on the lower (concave)
        for (a, b), pax in sorted(directional.items(), key=lambda kv: kv[1]):
            if pax:
                east = net.AIRPORTS[a][1] < net.AIRPORTS[b][1]
                ax.plot(*direction_arc(a, b, 1 if east else -1), color=DIRECT if east else STOP,
                        alpha=0.65, lw=max(1.0, 11 * pax / top), solid_capstyle="round", zorder=3)
        for color, label in [(DIRECT, "Eastbound (upper arc)"), (STOP, "Westbound (lower arc)")]:
            ax.plot([], [], color=color, lw=6, label=label)
        ax.legend(loc="lower left", frameon=False)
    for r in [] if directional else rows:  # ascending demand, so thick routes are drawn last
        if r["onboard"]:
            ax.plot(*great_circle(*r["pair"].split("-")), color=FLIGHT, alpha=0.6,
                    lw=max(1.0, 18 * r["onboard"] / top), solid_capstyle="round", zorder=3)
    offset = {"JFK": (-4, -4), "AMS": (2, 5), "CDG": (-7, -3),
              "IST": (3, 5), "DXB": (4, 4), "BOM": (4, -5)}
    for code, (lat, lon) in net.AIRPORTS.items():
        ax.plot(lon, lat, "o", ms=12, color="#0b0b0b", mec="white", mew=2, zorder=5)
        ax.text(lon + offset[code][0], lat + offset[code][1], code, ha="center",
                va="center", fontweight="bold", zorder=6)
    if note:
        ax.text(0.98, 0.02, note, transform=ax.transAxes, ha="right", va="bottom", zorder=6,
                bbox=dict(facecolor="white", edgecolor="#c3c2b7", pad=8))
    fig.tight_layout()
    # a tight bounding box would crop the square canvas
    fig.savefig(ps.OUT / filename, dpi=150, bbox_inches=None if square else "tight")
    plt.close(fig)


def main():
    ps.AIRPORTS, ps.LEGS, ps.DIST, ps.TAU = net.AIRPORTS, net.LEGS, net.DIST, net.TAU
    ps.N0 = {k: FLEET_PER_AIRPORT for k in net.AIRPORTS}
    annual = annual_passengers()
    demand = synthetic_demand(annual)
    itineraries = net.build_itineraries()

    results = {"annual_passengers": {f"{a}-{b}": v for (a, b), v in annual.items()}}
    for name, its in [("with_connections", itineraries),
                      ("direct_only", [i for i in itineraries if len(i) == 1])]:
        summary, yv, load, _ = ps.solve(demand, its, log_file=ps.OUT / f"step2_{name}.log")
        summary["aircraft_used"] = aircraft_used(yv)
        results[name] = summary
        print(f"\n== {name} ==")
        for key, value in summary.items():
            if key != "passengers_by_path":
                print(f"  {key}: {value}")
        if name == "with_connections":
            rows = pair_totals(annual, demand, summary, yv, load)
            plot_trip_summary(rows)
            plot_itinerary_mix(rows)
            plot_map(rows)
            for r in rows[::-1]:
                print("  ", r)

    results["demand_by_request"] = {f"{o}-{d}@{t}": v for (o, d, t), v in demand.items()}
    (ps.OUT / "step2_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Flat world map of the Step 1 solution: flights flown and passenger itineraries."""
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import pyogrio

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

import project_step1 as ps

# Natural Earth country outlines that ship with pyogrio (no download needed)
WORLD = Path(pyogrio.__file__).parent / "tests/fixtures/naturalearth_lowres/naturalearth_lowres.shp"
LAND, BORDER = "#eceae4", "#ffffff"
FLIGHT, DIRECT, STOP = "#52514e", "#2a78d6", "#eb6834"
MAX_WIDTH = 22.0  # points, for the busiest route


def great_circle(a, b, n=200):
    """Longitudes and latitudes along the great circle from airport a to b."""
    def xyz(code):
        lat, lon = np.radians(ps.AIRPORTS[code])
        return np.array([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])

    p, q = xyz(a), xyz(b)
    angle = np.arccos(p @ q)
    s = np.linspace(0, 1, n)[:, None]
    v = (np.sin((1 - s) * angle) * p + np.sin(s * angle) * q) / np.sin(angle)
    return np.degrees(np.arctan2(v[:, 1], v[:, 0])), np.degrees(np.arcsin(v[:, 2]))


def base_map(ax, world, title):
    world.plot(ax=ax, color=LAND, edgecolor=BORDER, linewidth=0.8)
    ax.set_xlim(-100, 100)
    ax.set_ylim(0, 75)
    ax.set_aspect(1.2)
    ax.set_axis_off()
    ax.set_title(title, loc="left")


def airports(ax):
    offset = {"JFK": (-3, -6), "AMS": (-3, 4), "BOM": (3, -5)}
    for code, (lat, lon) in ps.AIRPORTS.items():
        ax.plot(lon, lat, "o", ms=13, color="#0b0b0b", mec="white", mew=2, zorder=5)
        dx, dy = offset[code]
        ax.text(lon + dx, lat + dy, code, ha="center", va="center", fontweight="bold", zorder=6)


def label(ax, a, b, text, dy):
    lon, lat = great_circle(a, b)
    ax.text(lon[100], lat[100] + dy, text, ha="center", va="center", zorder=6,
            bbox={"fc": "white", "ec": "none", "alpha": 0.9, "pad": 4})


def main():
    summary, yv, load, _ = ps.solve(ps.synthetic_demand(), ps.build_itineraries(),
                                    verbose=False)
    flights, onboard = {}, {}
    for f, count in yv.items():
        flights[f[:2]] = flights.get(f[:2], 0) + count
        onboard[f[:2]] = onboard.get(f[:2], 0) + load[f]

    pairs = [("JFK", "AMS"), ("AMS", "BOM"), ("JFK", "BOM")]
    both = {p: onboard.get(p, 0) + onboard.get(p[::-1], 0) for p in pairs}
    # itineraries by airport sequence, both directions combined
    routes = {}
    for path, pax in summary["passengers_by_path"].items():
        stops = tuple(path.split("-"))
        key = min(stops, stops[::-1], key=lambda s: s[0] != "JFK" and s[-1] != "BOM")
        routes[key] = routes.get(key, 0) + pax
    top = max(max(both.values()), max(routes.values()))

    def width(pax):
        return max(2.0, MAX_WIDTH * pax / top)  # floor keeps thin routes visible

    world = gpd.read_file(WORLD)
    fig, axes = plt.subplots(2, 1, figsize=(18, 17))

    ax = axes[0]
    base_map(ax, world, "Flights flown (line width: passengers on board, both directions)")
    text_dy = {("JFK", "AMS"): -9, ("AMS", "BOM"): -9, ("JFK", "BOM"): 11}
    for a, b in pairs:
        if both[a, b] == 0:
            continue
        ax.plot(*great_circle(a, b), color=FLIGHT, lw=width(both[a, b]), alpha=0.75,
                solid_capstyle="round", zorder=3)
        n = flights.get((a, b), 0) + flights.get((b, a), 0)
        name = f"{a}–{b}" if onboard.get((a, b)) and onboard.get((b, a)) else (
            f"{a}→{b}" if onboard.get((a, b)) else f"{b}→{a}")
        label(ax, a, b, f"{name}: {both[a, b]:,} pax, {n} flight{'s' * (n > 1)}", text_dy[a, b])
    airports(ax)

    ax = axes[1]
    base_map(ax, world, "Passenger itineraries (line width: passengers, both directions)")
    for stops, pax in sorted(routes.items(), key=lambda kv: -kv[1]):
        connecting = len(stops) == 3
        legs = [great_circle(a, b) for a, b in zip(stops, stops[1:])]
        lon = np.concatenate([leg[0] for leg in legs])
        lat = np.concatenate([leg[1] for leg in legs])
        # connecting paths are shifted south so they sit beside the direct legs
        shift = -3.5 if connecting else 0.0
        ax.plot(lon, lat + shift, color=STOP if connecting else DIRECT, lw=width(pax),
                alpha=0.85, solid_capstyle="round", zorder=4 if connecting else 3)
    for stops, pax in routes.items():
        if len(stops) == 3:
            label(ax, "JFK", "AMS", f"{'–'.join(stops)} (one stop): {pax:,} pax", -15)
        else:
            a, b = stops
            dy = 11 if {a, b} == {"JFK", "BOM"} else 7 if {a, b} == {"JFK", "AMS"} else 8
            only_back = {a, b} == {"JFK", "BOM"} and "JFK-BOM" not in summary["passengers_by_path"]
            name = "BOM→JFK" if only_back else f"{a}–{b}"
            label(ax, a, b, f"{name} direct: {pax:,} pax", dy)
    airports(ax)
    ax.legend(handles=[Line2D([], [], color=DIRECT, lw=6, label="Direct"),
                       Line2D([], [], color=STOP, lw=6, label="One stop")],
              loc="lower left", frameon=False)

    fig.tight_layout()
    out = ps.OUT / "step1_map.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    print(f"fuel {summary['fuel_t']:.2f} t; saved {out}")
    print("flights", flights, "\nonboard", onboard, "\nroutes", routes)


if __name__ == "__main__":
    main()

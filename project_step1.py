"""Step 1: flight scheduling and passenger assignment (formulation: project_1e.txt)."""
import json
from math import ceil
from pathlib import Path

import gurobipy as gp
import matplotlib
import numpy as np
from gurobipy import GRB, quicksum

matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams.update({"font.family": "Arial", "font.size": 18, "axes.titlesize": 18})

from project_itineraries import (AIRPORTS, DIST, LEGS, TAU, T, build_incidence,
                                 build_itineraries)

# ---------------------------------------------------------------------------
# PLACEHOLDER parameters: replace with the student's values / real data
# ---------------------------------------------------------------------------
W = 3              # departure window after the requested slot (slots)
S = 290            # seats (787-9-like)
W_O = 128.8        # empty weight, tonnes (787-9-like)
W_P = 0.1          # tonnes per passenger
F_B = 6.5e-5       # tonnes fuel / tonne gross / mile (rough calibration)
Q = 101.0          # tank capacity, tonnes (787-9-like)
MARGIN = 0.10      # safety fuel margin
N0 = {k: 2 for k in AIRPORTS}
PI = 500.0         # penalty per unserved passenger, tonnes fuel equivalent
REQUEST_SLOTS = [0, 8, 16]
MEAN_DEMAND = {("JFK", "AMS"): 220, ("AMS", "JFK"): 220,
               ("AMS", "BOM"): 200, ("BOM", "AMS"): 200,
               ("JFK", "BOM"): 60, ("BOM", "JFK"): 60}
SEED = 1

OUT = Path(__file__).parent / "project_results"


def synthetic_demand():
    rng = np.random.default_rng(SEED)
    return {(o, d, t): int(round(mean * rng.uniform(0.8, 1.2)))
            for (o, d), mean in MEAN_DEMAND.items() for t in REQUEST_SLOTS}


def solve(demand, itineraries, verbose=True, log_file=None):
    uses = build_incidence(itineraries)
    flights = [(a, b, t) for a, b in LEGS for t in T if t + TAU[a, b] <= len(T)]
    I_r = {(o, d, t): [i for i, it in enumerate(itineraries)
                       if it[0][0] == o and it[-1][1] == d and t <= it[0][2] <= t + W]
           for o, d, t in demand}
    pairs = [(r, i) for r in demand for i in I_r[r]]
    on_flight = {f: [] for f in flights}
    for r, i in pairs:
        for f in itineraries[i]:
            on_flight[f].append((r, i))

    m = gp.Model("step1")
    m.Params.OutputFlag = int(verbose)
    if log_file:
        Path(log_file).unlink(missing_ok=True)  # Gurobi appends; keep only this run
        m.Params.LogFile = str(log_file)
    m.Params.TimeLimit = 600
    y = m.addVars(flights, vtype=GRB.INTEGER, name="y")
    x = {(r, i): m.addVar(vtype=GRB.INTEGER, name=f"x[{r},{i}]") for r, i in pairs}
    u = m.addVars(list(demand), name="u")
    n = m.addVars(list(AIRPORTS), range(len(T) + 1), name="n")
    X = {f: quicksum(x[p] for p in on_flight[f]) for f in flights}
    burn = {f: F_B * DIST[f[:2]] * (W_O * y[f] + W_P * X[f]) for f in flights}

    m.setObjective(quicksum(burn.values()) + PI * u.sum(), GRB.MINIMIZE)
    m.addConstrs((quicksum(x[r, i] for i in I_r[r]) + u[r] == demand[r] for r in demand), "demand")
    m.addConstrs((X[f] <= S * y[f] for f in flights), "seats")
    m.addConstrs(((1 + MARGIN) * burn[f] <= Q * y[f] for f in flights), "tank")
    for k in AIRPORTS:
        m.addConstr(n[k, 0] == N0[k])
        m.addConstr(n[k, len(T)] == N0[k])
        for t in T:
            dep = quicksum(y[a, b, s] for a, b, s in flights if a == k and s == t)
            arr = quicksum(y[a, b, s] for a, b, s in flights if b == k and s + TAU[a, b] == t + 1)
            m.addConstr(n[k, t + 1] == n[k, t] - dep + arr)
            m.addConstr(dep <= n[k, t])
    # Valid inequality: rounded-up departures for the requests made at k in slot t
    for k, t in sorted({(r[0], r[2]) for r in demand}):
        group = [r for r in demand if (r[0], r[2]) == (k, t)]
        total = sum(demand[r] for r in group)
        if total == 0:
            continue
        needed = ceil(total / S)
        rho = total - S * (needed - 1)  # passengers on the last, partly filled aircraft
        m.addConstr(quicksum(y[f] for f in flights if f[0] == k and t <= f[2] <= t + W)
                    + quicksum(u[r] for r in group) / rho >= needed, f"rounding[{k},{t}]")
    m.optimize()
    if m.SolCount == 0:
        raise RuntimeError(f"No solution, Gurobi status {m.Status}")

    yv = {f: round(y[f].X) for f in flights if y[f].X > 0.5}
    xv = {p: round(x[p].X) for p in pairs if x[p].X > 0.5}
    load = {f: sum(v for (r, i), v in xv.items() if f in itineraries[i]) for f in yv}
    od, paths = {}, {}
    for (r, i), v in xv.items():
        row = od.setdefault(r[:2], [0, 0])
        row[len(itineraries[i]) - 1] += v
        path = "-".join([r[0]] + [f[1] for f in itineraries[i]])
        paths[path] = paths.get(path, 0) + v
    summary = {
        "status": m.Status, "mip_gap": m.MIPGap, "runtime_s": m.Runtime,
        "fuel_t": sum(F_B * DIST[f[:2]] * (W_O * c + W_P * load[f]) for f, c in yv.items()),
        "flights": sum(yv.values()),
        "load_factor": sum(load.values()) / (S * sum(yv.values())),
        "demand": sum(demand.values()),
        "unserved": sum(u[r].X for r in demand),
        "od_direct_connecting": {f"{o}-{d}": v for (o, d), v in od.items()},
        "passengers_by_path": paths,
    }
    parked = {k: [round(n[k, t].X) for t in range(len(T) + 1)] for k in AIRPORTS}
    return summary, yv, load, parked


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
COLOR = {"JFK": "#2a78d6", "AMS": "#1baf7a", "BOM": "#eda100"}


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=MUTED)
    ax.grid(color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)


def plot_schedule(yv, load):
    level = {"JFK": 2, "AMS": 1, "BOM": 0}
    fig, ax = plt.subplots(figsize=(20, 9))
    for (a, b, t), count in yv.items():
        end = t + TAU[a, b]
        ax.plot([t, end], [level[a], level[b]], color=COLOR[a], linewidth=2 * count, label=a)
        # label near the departure end, so crossing lines do not stack their labels
        share = 0.22 if abs(level[a] - level[b]) == 2 else 0.35
        text = f"{load[a, b, t]}" + (f" ({count} ac)" if count > 1 else "")
        ax.text(t + share * (end - t), level[a] + share * (level[b] - level[a]), text,
                ha="center", va="center", color=INK,
                bbox=dict(facecolor="white", edgecolor="none", pad=1))
    handles = dict(zip(*ax.get_legend_handles_labels()[::-1]))
    ax.legend([handles[k] for k in AIRPORTS], [f"departs {k}" for k in AIRPORTS],
              frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    ax.set_yticks(list(level.values()), list(level))
    ax.set_xticks(range(0, len(T) + 1, 2))
    ax.set_xlabel("Time slot (2 h); labels = passengers on board")
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "step1_schedule.png", dpi=180)
    plt.close(fig)


def plot_parked(parked):
    fig, axes = plt.subplots(len(parked), 1, figsize=(16, 9), sharex=True, sharey=True)
    for ax, (k, values) in zip(axes, parked.items()):
        ax.step(range(len(values)), values, where="post", color=COLOR[k], linewidth=2)
        ax.set_title(k, loc="left", color=INK)
        ax.set_ylim(0, max(map(max, parked.values())) + 0.3)  # shared by all panels
        ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
        style(ax)
    axes[1].set_ylabel("Aircraft parked")
    axes[-1].set_xlabel("Time slot (2 h)")
    fig.tight_layout()
    fig.savefig(OUT / "step1_parked.png", dpi=180)
    plt.close(fig)


def plot_trip_summary(demand, yv, load):
    names = [f"{o}-{d}" for o, d in MEAN_DEMAND]
    wanted = [sum(v for r, v in demand.items() if r[:2] == p) for p in MEAN_DEMAND]
    flown = [sum(v for f, v in load.items() if f[:2] == p) for p in MEAN_DEMAND]
    seats = [S * sum(c for f, c in yv.items() if f[:2] == p) for p in MEAN_DEMAND]
    pos, width = np.arange(len(names)), 0.27
    fig, ax = plt.subplots(figsize=(20, 9))
    for k, (values, color, label) in enumerate([
            (wanted, "#2a78d6", "O-D demand"),
            (flown, "#eb6834", "Passengers on board (incl. connecting)"),
            (seats, "#c3c2b7", "Seats supplied")]):
        bars = ax.bar(pos + (k - 1) * width, values, width, color=color,
                      edgecolor="white", linewidth=1.5, label=label)
        ax.bar_label(bars, color=INK, padding=2)
    ax.set_xticks(pos, names)
    ax.set_xlabel("Route")
    ax.set_ylabel("Passengers or seats (3 days)")
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    style(ax)
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(OUT / "step1_trip_summary.png", dpi=180)
    plt.close(fig)


def plot_itinerary_mix(od):
    names = [f"{o}-{d}" for o, d in MEAN_DEMAND]
    counts = np.array([od.get(p, [0, 0]) for p in names], dtype=float)
    share = 100 * counts / np.maximum(counts.sum(axis=1, keepdims=True), 1)
    fig, ax = plt.subplots(figsize=(14, 8))
    for k, (color, label) in enumerate([("#2a78d6", "Direct"), ("#eb6834", "One-stop")]):
        bars = ax.bar(names, share[:, k], width=0.6, bottom=share[:, :k].sum(axis=1),
                      color=color, edgecolor="white", linewidth=1.5, label=label)
        ax.bar_label(bars, labels=[f"{v:.0f}%" if v else "" for v in share[:, k]],
                     label_type="center", color=INK,
                     bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
    ax.set_ylim(0, 100)
    ax.set_xlabel("Origin-destination")
    ax.set_ylabel("Share of passengers served (%)")
    ax.legend(frameon=False, ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    style(ax)
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(OUT / "step1_itinerary_mix.png", dpi=180)
    plt.close(fig)


def aircraft_routes(yv):
    """Split the aggregated flights into one route per aircraft (first in, first out).

    The model only counts aircraft, so this assignment is one of several possible.
    """
    queue = {k: [(k, i) for i in range(N0[k])] for k in AIRPORTS}
    routes = {tail: [] for tails in queue.values() for tail in tails}
    landing = {}
    for t in range(len(T) + 1):
        for tail, airport in landing.pop(t, []):
            queue[airport].append(tail)
        for (a, b, s), count in sorted(yv.items()):
            if s == t:
                for _ in range(count):
                    tail = queue[a].pop(0)
                    routes[tail].append((a, b, s))
                    landing.setdefault(s + TAU[a, b], []).append((tail, b))
    return routes


def plot_aircraft_timeline(yv, load, base="JFK"):
    routes = aircraft_routes(yv)
    # the aircraft based at `base` that flies the most legs
    route = max((r for (k, _), r in routes.items() if k == base), key=len)
    fig, ax = plt.subplots(figsize=(22, 5))
    clock, here, seen = 0, base, set()

    def ground(start, end, airport):
        if end > start:
            ax.barh(0, 2 * (end - start), left=2 * start, height=0.5, color=GRID,
                    edgecolor="white", linewidth=2)
            ax.text(start + end, 0, f"{airport}\n{2 * (end - start)} h", ha="center",
                    va="center", color=MUTED)

    for a, b, t in route:
        ground(clock, t, a)
        ax.barh(0, 2 * TAU[a, b], left=2 * t, height=0.5, color=COLOR[a], edgecolor="white",
                linewidth=2, label=None if a in seen else f"flight from {a}")
        seen.add(a)
        pax = round(load[a, b, t] / yv[a, b, t])
        ax.text(2 * t + TAU[a, b], 0, f"{a}-{b}\n{pax} pax", ha="center", va="center", color=INK, bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
        clock, here = t + TAU[a, b], b
    ground(clock, len(T), here)
    for day in range(3):
        ax.text(24 * day + 12, 0.42, f"Day {day + 1}", ha="center", color=INK)
        ax.axvline(24 * day, color=MUTED, linewidth=0.8, linestyle=":")
    ax.set_xlim(0, 72)
    ax.set_ylim(-0.35, 0.55)
    ax.set_xticks(range(0, 73, 6))
    ax.set_yticks([])
    ax.set_xlabel("Hours from start of horizon (single clock); grey = on the ground")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(colors=MUTED)
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout()
    fig.savefig(OUT / "step1_aircraft_timeline.png", dpi=180)
    plt.close(fig)
    return route


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    demand = synthetic_demand()
    itineraries = build_itineraries()

    results = {}
    for name, its in [("with_connections", itineraries),
                      ("direct_only", [i for i in itineraries if len(i) == 1])]:
        summary, yv, load, parked = solve(demand, its, log_file=OUT / f"step1_{name}.log")
        results[name] = summary
        print(f"\n== {name} ==")
        for key, value in summary.items():
            print(f"  {key}: {value}")
        if name == "with_connections":
            plot_schedule(yv, load)
            plot_parked(parked)
            plot_trip_summary(demand, yv, load)
            plot_itinerary_mix(summary["od_direct_connecting"])
            print("  aircraft route:", plot_aircraft_timeline(yv, load))

    results["demand_by_request"] = {f"{o}-{d}@{t}": v for (o, d, t), v in demand.items()}
    (OUT / "step1_results.json").write_text(json.dumps(results, indent=2))

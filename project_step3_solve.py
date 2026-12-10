"""Step 3 solve: one representative week per quarter on the 6-airport network.

Two time scales: demand per quarter and day (data/demand_daily.csv, project_step3_demand.py),
flights per quarter and 2-hour slot. A day's demand must depart that day or is penalised as
unserved. Each week is cyclic. The objective weights each week by the weeks in its quarter.
"""
import csv
import json
import sys
from importlib.util import find_spec
from itertools import combinations
from math import ceil
from pathlib import Path

import gurobipy as gp
import numpy as np
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step2_solve as step2
import matplotlib.pyplot as plt
from project_step3_demand import DAYS_2025, OUT as DEMAND_CSV, QUARTERS

SLOTS_PER_DAY = 12
H = 7 * SLOTS_PER_DAY  # slots in a week; slot 0 is Monday 00:00 (single clock)
WEEKS = {s: n / 7 for s, n in zip(QUARTERS, DAYS_2025)}  # weight of each representative week
FLEET = 600            # PLACEHOLDER, aircraft available in each quarter (loose)
TIME_LIMIT = 1200      # seconds per run, baseline and policy cases
COMPARE_TIME_LIMIT = 600  # seconds per run in the comparison of solution methods
MIP_GAP = 0.005
CUTS = ("origin_day", "groups")  # valid inequality families of the model
DAYS = range(7)
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
LHV = 45.0             # MJ/kg, fossil jet fuel and SAF
EI_JET = 91.0          # g CO2eq/MJ, fossil jet fuel
COLOR = {**ps.COLOR, "CDG": "#008300", "DXB": "#4a3aa7", "IST": "#e34948"}


def read_demand():
    """{(origin, destination, quarter, day): passengers}."""
    with DEMAND_CSV.open(encoding="utf-8") as fh:
        return {(r["origin"], r["destination"], r["quarter"], int(r["day"])): int(r["passengers"])
                for r in csv.DictReader(fh)}


def add_rounding(m, flights, demand, u, group, name):
    """Flights that must carry `group`, rounded up: sum y + unserved / rho >= ceil(D / S)."""
    total = sum(demand[r] for r in group)
    if total == 0:
        return
    needed = ceil(total / ps.S)
    rho = total - ps.S * (needed - 1)  # passengers on the last, partly filled aircraft
    m.addConstr(quicksum(flights) + quicksum(u[r] for r in group) / rho >= needed, name)


def emissions_t(fuel_t, intensity=EI_JET):
    """Tonnes of CO2eq from tonnes of fuel with the given emission intensity (g CO2eq/MJ)."""
    return fuel_t * LHV * intensity / 1000


def solve(demand, itineraries, quarters=QUARTERS, time_limit=TIME_LIMIT, log_file=None,
          mip_gap=MIP_GAP, policy=None, cuts=CUTS, start=None, extend=None):
    """policy: function (model, burn, y, u) that sets its own objective and tank constraint.
    cuts: valid inequality families to add. start: {(quarter, flight): aircraft}, MIP start.
    extend: function (model, y, u, demand) that adds to the model before it is solved."""
    demand = {r: v for r, v in demand.items() if r[2] in quarters}
    flights = [(a, b, t) for a, b in net.LEGS for t in range(H)]
    choices = {}  # (origin, destination, day of first departure) -> itineraries
    for i, it in enumerate(itineraries):
        choices.setdefault((it[0][0], it[-1][1], it[0][2] // SLOTS_PER_DAY), []).append(i)
    pairs = [(r, i) for r in demand for i in choices[r[0], r[1], r[3]]]
    on_flight = {(s, f): [] for s in quarters for f in flights}
    for r, i in pairs:
        for f in itineraries[i]:
            on_flight[r[2], f].append((r, i))

    m = gp.Model("step3")
    if log_file:
        Path(log_file).unlink(missing_ok=True)  # Gurobi appends; keep only this run
        m.Params.LogFile = str(log_file)
    m.Params.TimeLimit = time_limit
    m.Params.MIPGap = mip_gap
    y ={(s, f): m.addVar(vtype=GRB.INTEGER, name=f"y[{s},{f}]") for s, f in on_flight}
    x = {p: m.addVar() for p in pairs}
    u = {r: m.addVar(name=f"u[{r}]") for r in demand}
    n = m.addVars(quarters, list(net.AIRPORTS), range(H), name="n")
    X = {key: quicksum(x[p] for p in on_flight[key]) for key in on_flight}
    burn = {(s, f): ps.F_B * net.DIST[f[:2]] * (ps.W_O * y[s, f] + ps.W_P * X[s, f])
            for s, f in on_flight}

    if policy:
        policy(m, burn, y, u)
    else:
        m.setObjective(quicksum(WEEKS[s] * burn[s, f] for s, f in on_flight)
                       + quicksum(WEEKS[r[2]] * ps.PI * u[r] for r in demand), GRB.MINIMIZE)
    for r in demand:
        m.addConstr(quicksum(x[r, i] for i in choices[r[0], r[1], r[3]]) + u[r] == demand[r])
    for key in on_flight:
        m.addConstr(X[key] <= ps.S * y[key])
        if not policy:
            m.addConstr((1 + ps.MARGIN) * burn[key] <= ps.Q * y[key])

    departing = {(k, t): [f for f in flights if f[0] == k and f[2] == t]
                 for k in net.AIRPORTS for t in range(H)}
    landing = {(k, t): [f for f in flights if f[1] == k and (f[2] + net.TAU[f[:2]]) % H == t]
               for k in net.AIRPORTS for t in range(H)}
    overnight = [f for f in flights if f[2] + net.TAU[f[:2]] > H]  # in the air at slot 0
    for s in quarters:
        for k in net.AIRPORTS:
            for t in range(H):
                dep = quicksum(y[s, f] for f in departing[k, t])
                arr = quicksum(y[s, f] for f in landing[k, (t + 1) % H])
                m.addConstr(n[s, k, (t + 1) % H] == n[s, k, t] - dep + arr)
                m.addConstr(dep <= n[s, k, t])
        m.addConstr(quicksum(n[s, k, 0] for k in net.AIRPORTS)
                    + quicksum(y[s, f] for f in overnight) <= FLEET, f"fleet[{s}]")

    # Valid inequalities (mixed-integer rounding): flights that must carry a set of requests
    if "origin_day" in cuts:  # departures from k on one day
        groups = {}
        for r in demand:
            groups.setdefault((r[2], r[0], r[3]), []).append(r)
        for (s, k, day), group in groups.items():
            slots = range(day * SLOTS_PER_DAY, (day + 1) * SLOTS_PER_DAY)
            add_rounding(m, [y[s, f] for t in slots for f in departing[k, t]], demand, u, group,
                         f"rounding[{s},{k},{day}]")
    if "groups" in cuts:  # departures from a set of airports during the week
        for s in quarters:
            for size in range(1, len(net.AIRPORTS)):
                for K in combinations(net.AIRPORTS, size):
                    add_rounding(m, [y[s, f] for f in flights if f[0] in K and f[1] not in K],
                                 demand, u,
                                 [r for r in demand if r[2] == s and r[0] in K and r[1] not in K],
                                 f"group[{s},{','.join(K)}]")
    if extend:
        extend(m, y, u, demand)
    if start:
        for key, v in y.items():
            v.Start = start.get(key, 0)
    m.optimize()
    if m.SolCount == 0:
        raise RuntimeError(f"No solution, Gurobi status {m.Status}")

    yv = {key: round(v.X) for key, v in y.items() if v.X > 0.5}
    xv = {p: v.X for p, v in x.items() if v.X > 1e-6}
    uv = {r: max(v.X, 0.0) for r, v in u.items()}  # drop solver noise below zero
    solver = {"status": m.Status, "mip_gap": m.MIPGap, "objective": m.ObjVal,
              "bound": m.ObjBound, "runtime_s": m.Runtime}
    return solver, yv, xv, uv


def aircraft_needed(yv, quarter):
    """Smallest fleet that can fly one quarter's weekly schedule."""
    # >= H: a flight landing exactly at slot 0 is not in the parked count below either
    total = sum(c for (s, f), c in yv.items()
                if s == quarter and f[2] + net.TAU[f[:2]] >= H)
    for k in net.AIRPORTS:
        stock, low = 0, 0
        for t in range(H):
            for (s, (a, b, dep)), count in yv.items():
                if s != quarter:
                    continue
                if b == k and (dep + net.TAU[a, b]) % H == t:
                    stock += count
                if a == k and dep == t:
                    stock -= count
            low = min(low, stock)
        assert stock == 0, f"{quarter} {k}: arrivals and departures differ"
        total -= low
    return total


def summarize(demand, itineraries, solver, yv, xv, uv):
    """Check the solution, then report each representative week and the weighted year."""
    quarters = sorted({r[2] for r in uv})
    load, served = {}, dict(uv)
    for (r, i), v in xv.items():
        served[r] += v
        for f in itineraries[i]:
            load[r[2], f] = load.get((r[2], f), 0) + v
    assert all(abs(served[r] - demand[r]) < 1e-4 for r in served), "demand not balanced"
    assert all(v <= ps.S * yv.get(key, 0) + 1e-4 for key, v in load.items()), "seats exceeded"

    weeks = {}
    for s in quarters:
        flown = {f: c for (quarter, f), c in yv.items() if quarter == s}
        onboard = sum(v for (quarter, f), v in load.items() if quarter == s)
        weeks[s] = {
            "weight_weeks": WEEKS[s],
            "demand": sum(v for r, v in demand.items() if r[2] == s),
            "unserved": sum(v for r, v in uv.items() if r[2] == s),
            "flights": sum(flown.values()),
            "fuel_t": sum(ps.F_B * net.DIST[f[:2]] * (ps.W_O * c + ps.W_P * load.get((s, f), 0))
                          for f, c in flown.items()),
            "load_factor": onboard / (ps.S * sum(flown.values())),
            "aircraft_needed": aircraft_needed(yv, s),
        }
        assert weeks[s]["aircraft_needed"] <= FLEET, "fleet exceeded"
    annual = {key: sum(WEEKS[s] * weeks[s][key] for s in quarters)
              for key in ("demand", "unserved", "flights", "fuel_t")}

    od = {}  # annual passengers by origin-destination: [direct, one-stop]
    for (r, i), v in xv.items():
        row = od.setdefault(f"{r[0]}-{r[1]}", [0, 0])
        row[len(itineraries[i]) - 1] += WEEKS[r[2]] * v
    summary = {**solver, "annual": annual, "weeks": weeks, "od_direct_connecting": od}
    return summary, load


def airport_grid(ylabel):
    """k x k subplots, row = origin, column = destination; the diagonal is left blank."""
    codes = list(net.AIRPORTS)
    k = len(codes)
    fig, axes = plt.subplots(k, k, figsize=(18, 16), sharey=True, layout="constrained")
    cells = {}
    for i, origin in enumerate(codes):
        axes[0, i].set_title(codes[i], fontweight="bold")
        axes[i, 0].annotate(origin, (-0.42, 0.5), xycoords="axes fraction", rotation=90,
                            ha="center", va="center", fontweight="bold",
                            fontsize=axes[0, i].title.get_fontsize())
        for j, destination in enumerate(codes):
            ax = axes[i, j]
            if i == j:
                ax.axis("off")
                continue
            cells[origin, destination] = ax
            ps.style(ax)
            ax.grid(axis="x", visible=False)
            ax.set_xticks([])
            ax.tick_params(axis="y", labelleft=j == (1 if i == 0 else 0))
    fig.supxlabel("Destination (columns)")
    fig.supylabel(f"Origin (rows): {ylabel}")
    return fig, cells


def save_grid(fig, cells, filename):
    handles, labels = next(iter(cells.values())).get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, ncol=len(labels), loc="outside upper center")
    fig.savefig(ps.OUT / filename, dpi=150)
    plt.close(fig)


def plot_trip_grid(demand, seats, onboard, filename="step3_trip_summary.png"):
    """Annual demand, and seats split into passengers on board and vacant, in millions."""
    fig, cells = airport_grid("annual passengers or seats (millions)")
    style = dict(width=0.9, edgecolor="white", linewidth=1)
    for leg, ax in cells.items():
        wanted, flown, supplied = (t.get(leg, 0) / 1e6 for t in (demand, onboard, seats))
        bars = ax.bar(0, wanted, color="#2a78d6", label="O-D demand", **style)
        ax.bar_label(bars, fmt="%.2f", padding=2, fontsize=9, color=ps.INK)
        bars = ax.bar(1, flown, color="#eb6834", label="Passengers on board (incl. connecting)",
                      **style)
        ax.bar_label(bars, fmt="%.2f", label_type="center", fontsize=9, color=ps.INK)
        bars = ax.bar(1, supplied - flown, bottom=flown, color="#eb6834", alpha=0.5,
                      label="Vacant seats", **style)
        ax.bar_label(bars, labels=[f"{supplied:.2f}"], padding=2, fontsize=9, color=ps.INK)
    top = max(*demand.values(), *seats.values()) / 1e6
    next(iter(cells.values())).set_ylim(0, 1.15 * top)  # shared by all cells
    save_grid(fig, cells, filename)


def plot_mix_grid(od, filename="step3_itinerary_mix.png"):
    """Direct and one-stop shares of passengers served by (origin, destination)."""
    fig, cells = airport_grid("share of passengers served (%)")
    for (origin, destination), ax in cells.items():
        counts = np.array(od.get(f"{origin}-{destination}", [0, 0]), dtype=float)
        share = 100 * counts / max(counts.sum(), 1)
        for k, (color, label) in enumerate([("#2a78d6", "Direct"), ("#eb6834", "One-stop")]):
            bars = ax.bar(0, share[k], 0.7, bottom=share[:k].sum(), color=color,
                          edgecolor="white", linewidth=1.5, label=label)
            ax.bar_label(bars, labels=[f"{share[k]:.0f}%" if share[k] >= 5 else ""],
                         label_type="center", color=ps.INK,
                         bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
        ax.set_xlim(-0.6, 0.6)
    next(iter(cells.values())).set_ylim(0, 100)
    save_grid(fig, cells, filename)


def figures(demand, summary, yv, load, prefix="step3", map_title="Step 3 flights flown in a year",
            note=None):
    """Annual origin-destination grids and the airport-pair map."""
    totals = [{}, {}, {}]  # demand, flights, passengers on board by (origin, destination)
    for table, items in zip(totals, [
            ((r[:2], r[2], v) for r, v in demand.items()),
            ((f[:2], s, c) for (s, f), c in yv.items()),
            ((f[:2], s, v) for (s, f), v in load.items())]):
        for leg, s, value in items:
            table[leg] = table.get(leg, 0) + WEEKS[s] * value
    pairs = [(a, b) for a, b in net.LEGS if a < b]
    rows = step2.pair_totals(pairs, totals[0], summary, totals[1], totals[2])
    demand_od, flights, onboard = totals
    plot_trip_grid(demand_od, {leg: ps.S * c for leg, c in flights.items()}, onboard,
                   f"{prefix}_trip_summary.png")
    plot_mix_grid(summary["od_direct_connecting"], f"{prefix}_itinerary_mix.png")
    if find_spec("geopandas"):
        step2.plot_map(rows, f"{prefix}_map.png", map_title, square=True,
                       directional=onboard, note=note)
    else:
        print(f"geopandas is not installed: {prefix}_map.png not updated")


def aircraft_routes(yv, quarter):
    """One (base, flights) route per aircraft for one quarter's week (first in, first out).

    The model only counts aircraft, so this assignment is one of several possible. The base is
    where the aircraft is on Monday 00:00, or where it lands if it is then in the air.
    """
    week = {f: c for (s, f), c in yv.items() if s == quarter}
    departures, arrivals = {}, {}
    for (a, b, t), count in sorted(week.items()):
        departures.setdefault(t, []).extend([(a, b, t)] * count)
        arrivals.setdefault((t + net.TAU[a, b]) % H, []).extend([b] * count)

    start = {}  # aircraft each airport needs on the ground at slot 0
    for k in net.AIRPORTS:
        stock, low = 0, 0
        for t in range(H):
            stock += arrivals.get(t, []).count(k) - sum(f[0] == k for f in departures.get(t, []))
            low = min(low, stock)
        start[k] = -low

    routes = []
    queue = {k: [] for k in net.AIRPORTS}
    for k, n in start.items():
        for _ in range(n):
            routes.append((k, []))
            queue[k].append(routes[-1][1])
    landing = {}  # slot -> [(airport, route)]
    for (a, b, t), count in week.items():  # still flying from last week
        if t + net.TAU[a, b] >= H:  # includes landing exactly at slot 0
            for _ in range(count):
                routes.append((b, []))
                landing.setdefault(t + net.TAU[a, b] - H, []).append((b, routes[-1][1]))
    for t in range(H):
        for airport, route in landing.pop(t, []):
            queue[airport].append(route)
        for a, b, dep in departures.get(t, []):
            route = queue[a].pop(0)
            route.append((a, b, dep))
            landing.setdefault(t + net.TAU[a, b], []).append((b, route))
    return routes


def plot_aircraft_timeline(yv, load, quarter="Q1", filename="step3_aircraft_timeline.png"):
    """The week of the aircraft that flies the most legs, one row per day."""
    base, route = max(aircraft_routes(yv, quarter), key=lambda r: len(r[1]))
    fig, ax = plt.subplots(figsize=(20, 11), layout="constrained")
    per_day, slot_h = SLOTS_PER_DAY, 24 / SLOTS_PER_DAY

    def block(start, end, text, **style):
        """Bar from slot start to end, split at midnight; the longest part is labelled."""
        parts = []
        while start < end:
            day = start // per_day
            stop = min(end, (day + 1) * per_day)
            parts.append((stop - start, day, start - day * per_day))
            start = stop
        longest = max(parts, default=None)
        for part in parts:
            length, day, offset = part
            if day >= len(DAYS):  # lands in the following week
                continue
            ax.barh(day, slot_h * length, left=slot_h * offset, height=0.7, edgecolor="white",
                    linewidth=2, **style)
            if part == longest or day == len(DAYS) - 1:
                ax.text(slot_h * (offset + length / 2), day, text, ha="center", va="center",
                        color=ps.INK if "label" in style else ps.MUTED, fontsize=9,
                        bbox=dict(facecolor="white", edgecolor="none", pad=1.5)
                        if "label" in style else None)

    clock, here, seen = 0, base, set()
    for a, b, t in route:
        block(clock, t, f"{a}\n{slot_h * (t - clock):.0f} h", color=ps.GRID)
        pax = load.get((quarter, (a, b, t)), 0) / yv[quarter, (a, b, t)]
        block(t, t + net.TAU[a, b], f"{a}-{b}\n{pax:.0f} pax", color=COLOR[a],
              label="_" if a in seen else f"flight from {a}")
        seen.add(a)
        clock, here = t + net.TAU[a, b], b
    block(clock, H, f"{here}\n{slot_h * (H - clock):.0f} h", color=ps.GRID)

    ax.set_xlim(0, 24)
    ax.set_xticks(range(0, 25, 2))
    ax.set_yticks(list(DAYS), DAY_NAMES)
    ax.invert_yaxis()
    ax.set_xlabel("Hour of day (single clock); grey = on the ground")
    fig.suptitle(f"{quarter}: one aircraft's week, {len(route)} flights, starting at {base}")
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(colors=ps.MUTED, left=False)
    handles, labels = ax.get_legend_handles_labels()
    unique = dict(zip(labels, handles))  # a split flight repeats its label
    unique.pop("_", None)
    ax.legend(unique.values(), unique.keys(), frameon=False, ncol=len(unique),
              loc="lower center", bbox_to_anchor=(0.5, 1.0))
    fig.savefig(ps.OUT / filename, dpi=150)
    plt.close(fig)


def solution_path():
    return ps.OUT / "step3_solution.json"


def save_solution(itineraries, solver, yv, xv, uv):
    """The baseline schedule, so the policy cases can start from it and compare with it."""
    data = {"solver": solver,
            "y": [[s, *f, c] for (s, f), c in yv.items()],
            "x": [[*r, itineraries[i], v] for (r, i), v in xv.items()],
            "u": [[*r, v] for r, v in uv.items()]}
    solution_path().write_text(json.dumps(data), encoding="utf-8")


def load_solution(itineraries):
    """solver, yv, xv, uv of the saved baseline."""
    data = json.loads(solution_path().read_text(encoding="utf-8"))
    index = {tuple(it): i for i, it in enumerate(itineraries)}
    yv = {(s, (a, b, t)): c for s, a, b, t, c in data["y"]}
    xv = {((a, b, s, day), index[tuple(map(tuple, legs))]): v
          for a, b, s, day, legs, v in data["x"]}
    uv = {(a, b, s, day): v for a, b, s, day, v in data["u"]}
    return data["solver"], yv, xv, uv


def main():
    demand = read_demand()
    itineraries = net.build_itineraries(horizon=H, cyclic=True)
    results = {"fleet": FLEET}
    runs = [("with_connections", itineraries)]  # direct or one-stop is chosen by the model
    if "--benchmark" in sys.argv:  # restricted model, only to measure what connections save
        runs.append(("direct_only", [i for i in itineraries if len(i) == 1]))
    for name, its in runs:
        solver, yv, xv, uv = solve(demand, its, log_file=ps.OUT / f"step3_{name}.log")
        summary, load = summarize(demand, its, solver, yv, xv, uv)
        results[name] = summary
        print(f"\n== {name} ==")
        print(f"  gap {summary['mip_gap']:.4%}, runtime {summary['runtime_s']:.0f} s")
        for s, week in summary["weeks"].items():
            print(f"  {s}: " + ", ".join(f"{k} {v:,.2f}" for k, v in week.items()))
        print("  year: " + ", ".join(f"{k} {v:,.0f}" for k, v in summary["annual"].items()))
        if name == "with_connections":
            plot_data = (demand, summary, yv, load)
            save_solution(its, solver, yv, xv, uv)
            results["fuel_Mt"] = summary["annual"]["fuel_t"] / 1e6
            results["E_tot_MtCO2e"] = emissions_t(summary["annual"]["fuel_t"]) / 1e6
    # save before plotting, so a figure error cannot lose the solves
    (ps.OUT / "step3_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    figures(*plot_data)
    plot_aircraft_timeline(plot_data[2], plot_data[3])


if __name__ == "__main__":
    main()

"""Step 3 in two stages: flights per day first, then 2-hour slots.

Stage 1 chooses flights per leg and day. It is a relaxation of project_step3_solve.py
(any slot schedule adds up to a feasible daily plan), so its bound is a valid lower bound
for the slot model. Stage 2 fixes the daily flight counts in the slot model to get a
timed schedule. Quarters share no constraint, so each is solved on its own.
Figures are saved to project_results/step3_daily_*.png.

python project_step3_daily.py             solve; each passenger flies direct or one-stop
python project_step3_daily.py --compare   also compare weak and tight daily formulations

The Gurobi log is shown and saved to project_results/step3_daily_<run>.log. In each file the
quarters follow in order: stage 1 LP relaxation, stage 1 MIP, stage 2 MIP.
"""
import json
import sys
from itertools import combinations
from math import ceil

import gurobipy as gp
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3
import matplotlib.pyplot as plt
from project_step3_demand import QUARTERS

DAYS = range(7)
TIME_LIMIT = 120       # seconds per quarter, stage 1
MIP_GAP = 1e-4         # stage 1
PLACE_GAP = 1e-3       # stage 2
LHV = 45.0             # MJ/kg, fossil jet fuel and SAF
EI_JET = 91.0          # g CO2eq/MJ, fossil jet fuel
COLOR = {**ps.COLOR, "CDG": "#008300", "DXB": "#4a3aa7", "IST": "#e34948"}
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
CUTS = {"no_cuts": (), "origin_day": ("origin_day",), "origin_day_and_groups": ("origin_day", "groups")}


def daily_itineraries(itineraries):
    """Slot itineraries with each departure slot replaced by its day, without repeats."""
    return sorted({tuple((a, b, t // s3.SLOTS_PER_DAY) for a, b, t in it) for it in itineraries})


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


def add_daily_plan(m, demand, itineraries, cuts=CUTS["origin_day_and_groups"]):
    """Add one quarter's flights, passengers and constraints. Returns flights, unserved, loads."""
    choices = {}  # (origin, destination, day of first departure) -> itineraries
    for i, it in enumerate(itineraries):
        choices.setdefault((it[0][0], it[-1][1], it[0][2]), []).append(i)

    y = m.addVars([(a, b, d) for a, b in net.LEGS for d in DAYS], vtype=GRB.INTEGER, name="y")
    x = {(r, i): m.addVar() for r in demand for i in choices[r[0], r[1], r[3]]}
    u = {r: m.addVar(name=f"u[{r}]") for r in demand}
    load = {f: gp.LinExpr() for f in y}
    for (r, i), v in x.items():
        for f in itineraries[i]:
            load[f] += v

    m.addConstrs((quicksum(x[r, i] for i in choices[r[0], r[1], r[3]]) + u[r] == demand[r]
                  for r in demand), "demand")
    m.addConstrs((load[f] <= ps.S * y[f] for f in y), "seats")
    # With a fleet that does not bind, a repeating week only needs departures = arrivals
    m.addConstrs((y.sum(k, "*", "*") == y.sum("*", k, "*") for k in net.AIRPORTS), "balance")

    if "origin_day" in cuts:
        for k in net.AIRPORTS:
            for day in DAYS:
                add_rounding(m, [y[f] for f in y if f[0] == k and f[2] == day], demand, u,
                             [r for r in demand if r[0] == k and r[3] == day], f"origin[{k},{day}]")
    if "groups" in cuts:  # flights leaving a set of airports during the week
        for size in range(1, len(net.AIRPORTS)):
            for K in combinations(net.AIRPORTS, size):
                add_rounding(m, [y[f] for f in y if f[0] in K and f[1] not in K], demand, u,
                             [r for r in demand if r[0] in K and r[1] not in K],
                             f"group[{','.join(K)}]")
    return y, u, load


def solve_daily(demand, itineraries, cuts=CUTS["origin_day_and_groups"], time_limit=TIME_LIMIT):
    """One quarter's weekly plan. demand: {(origin, destination, quarter, day): passengers}."""
    m = gp.Model("step3_daily")
    m.Params.TimeLimit = time_limit
    m.Params.MIPGap = MIP_GAP
    y, u, load = add_daily_plan(m, demand, itineraries, cuts)
    m.setObjective(quicksum(ps.F_B * net.DIST[f[:2]] * (ps.W_O * y[f] + ps.W_P * load[f]) for f in y)
                   + quicksum(ps.PI * u[r] for r in demand), GRB.MINIMIZE)
    m.update()
    relaxed = m.relax()
    relaxed.optimize()
    m.optimize()
    if m.SolCount == 0:
        raise RuntimeError(f"No solution, Gurobi status {m.Status}")
    stats = {"lp": relaxed.ObjVal, "objective": m.ObjVal, "bound": m.ObjBound,
             "runtime_s": m.Runtime, "status": m.Status}
    return stats, {f: round(v.X) for f, v in y.items()}


def solve_two_stage(demand, itineraries):
    """All quarters. Returns the checked summary, flights and loads of the timed schedule."""
    by_day = daily_itineraries(itineraries)
    yv, xv, uv, bound, runtime = {}, {}, {}, 0.0, 0.0
    for s in QUARTERS:
        quarter = {r: v for r, v in demand.items() if r[2] == s}
        print(f"\n---- {s}, stage 1: flights per day (LP relaxation, then MIP) ----", flush=True)
        stats, counts = solve_daily(quarter, by_day)
        fixed = {(s, *f): c for f, c in counts.items()}
        print(f"\n---- {s}, stage 2: place flights in slots ----", flush=True)
        solver, y_s, x_s, u_s = s3.solve(demand, itineraries, quarters=[s], daily=fixed,
                                         mip_gap=PLACE_GAP)
        yv.update(y_s)
        xv.update(x_s)
        uv.update(u_s)
        bound += s3.WEEKS[s] * stats["bound"]
        runtime += stats["runtime_s"] + solver["runtime_s"]
    summary, load = s3.summarize(demand, itineraries, {}, yv, xv, uv)
    objective = summary["annual"]["fuel_t"] + ps.PI * summary["annual"]["unserved"]
    summary = {"objective": objective, "bound": bound,
               "mip_gap": (objective - bound) / objective, "runtime_s": runtime, **summary}
    return summary, yv, load


def compare(demand, itineraries):
    """Weighted annual LP bound, MIP bound and gap of each daily formulation."""
    by_day = daily_itineraries(itineraries)
    table = {}
    for name, cuts in CUTS.items():
        row = {"lp": 0.0, "objective": 0.0, "bound": 0.0, "runtime_s": 0.0}
        for s in QUARTERS:
            stats, _ = solve_daily({r: v for r, v in demand.items() if r[2] == s}, by_day, cuts)
            for key in row:
                row[key] += stats[key] * (1 if key == "runtime_s" else s3.WEEKS[s])
        row["lp_gap"] = (row["objective"] - row["lp"]) / row["objective"]
        row["mip_gap"] = (row["objective"] - row["bound"]) / row["objective"]
        table[name] = row
    return table


def aircraft_routes(yv, quarter):
    """One (base, flights) route per aircraft for one quarter's week (first in, first out).

    The model only counts aircraft, so this assignment is one of several possible. The base is
    where the aircraft is on Monday 00:00, or where it lands if it is then in the air.
    """
    week = {f: c for (s, f), c in yv.items() if s == quarter}
    departures, arrivals = {}, {}
    for (a, b, t), count in sorted(week.items()):
        departures.setdefault(t, []).extend([(a, b, t)] * count)
        arrivals.setdefault((t + net.TAU[a, b]) % s3.H, []).extend([b] * count)

    start = {}  # aircraft each airport needs on the ground at slot 0
    for k in net.AIRPORTS:
        stock, low = 0, 0
        for t in range(s3.H):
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
        if t + net.TAU[a, b] >= s3.H:  # includes landing exactly at slot 0
            for _ in range(count):
                routes.append((b, []))
                landing.setdefault(t + net.TAU[a, b] - s3.H, []).append((b, routes[-1][1]))
    for t in range(s3.H):
        for airport, route in landing.pop(t, []):
            queue[airport].append(route)
        for a, b, dep in departures.get(t, []):
            route = queue[a].pop(0)
            route.append((a, b, dep))
            landing.setdefault(t + net.TAU[a, b], []).append((b, route))
    return routes


def plot_aircraft_timeline(yv, load, quarter="Q1", filename="step3_daily_aircraft_timeline.png"):
    """The week of the aircraft that flies the most legs, one row per day."""
    base, route = max(aircraft_routes(yv, quarter), key=lambda r: len(r[1]))
    fig, ax = plt.subplots(figsize=(20, 11), layout="constrained")
    per_day, slot_h = s3.SLOTS_PER_DAY, 24 / s3.SLOTS_PER_DAY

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
    block(clock, s3.H, f"{here}\n{slot_h * (s3.H - clock):.0f} h", color=ps.GRID)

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


def start_log(name):
    """Send the solver log of every following model to one file, replacing the last run's."""
    path = ps.OUT / f"step3_daily_{name}.log"
    gp.setParam("LogFile", "")  # close the previous file
    path.unlink(missing_ok=True)
    gp.setParam("LogFile", str(path))


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    start_log("with_connections")
    summary, yv, load = solve_two_stage(demand, itineraries)  # model chooses direct or one-stop
    fuel_mt = summary["annual"]["fuel_t"] / 1e6
    E_tot = emissions_t(summary["annual"]["fuel_t"]) / 1e6  # million t CO2eq
    results = {"with_connections": summary, "fuel_Mt": fuel_mt, "E_tot_MtCO2e": E_tot}
    print("\n== with_connections ==")
    print(f"  objective {summary['objective']:,.0f}, bound {summary['bound']:,.0f}, "
          f"gap {summary['mip_gap']:.4%}, runtime {summary['runtime_s']:.0f} s")
    print("  year: " + ", ".join(f"{k} {v:,.0f}" for k, v in summary["annual"].items()))
    print(f"  fuel {fuel_mt:.4f} Mt, emissions E_tot {E_tot:.4f} Mt CO2eq")
    direct, one_stop = map(sum, zip(*summary["od_direct_connecting"].values()))
    print(f"  passengers: direct {direct:,.0f}, one-stop {one_stop:,.0f}")
    print("  aircraft needed: " + ", ".join(f"{s} {w['aircraft_needed']}"
                                            for s, w in summary["weeks"].items()))
    if "--compare" in sys.argv:
        start_log("compare")
        results["formulations"] = compare(demand, itineraries)
        print("\n== daily formulations, with connections ==")
        for name, row in results["formulations"].items():
            print(f"  {name:22s} LP gap {row['lp_gap']:.3%}, final gap {row['mip_gap']:.4%}, "
                  f"runtime {row['runtime_s']:.0f} s")
    # save before plotting, so a figure error cannot lose the solves
    (ps.OUT / "step3_daily_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    s3.figures(demand, summary, yv, load, "step3_daily",
               "Step 3 two-stage flights flown in a year",
               note=f"Fuel burned: {fuel_mt:.3f} Mt/year\nEmissions E_tot: {E_tot:.3f} Mt CO2eq/year")
    plot_aircraft_timeline(yv, load)


if __name__ == "__main__":
    main()

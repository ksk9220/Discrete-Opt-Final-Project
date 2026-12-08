"""Step 3 in two stages: flights per day first, then 2-hour slots.

Stage 1 chooses flights per leg and day. It is a relaxation of project_step3_solve.py
(any slot schedule adds up to a feasible daily plan), so its bound is a valid lower bound
for the slot model. Stage 2 fixes the daily flight counts in the slot model to get a
timed schedule. Seasons share no constraint, so each is solved on its own.

python project_step3_daily.py             solve; each passenger flies direct or one-stop
python project_step3_daily.py --benchmark also solve a direct-only model for comparison
python project_step3_daily.py --compare   also compare weak and tight daily formulations

The Gurobi log is shown and saved to project_results/step3_daily_<run>.log. In each file the
seasons follow in order: stage 1 LP relaxation, stage 1 MIP, stage 2 MIP.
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
from project_step3_demand import SEASONS

DAYS = range(7)
TIME_LIMIT = 120       # seconds per season, stage 1
MIP_GAP = 1e-4         # stage 1
PLACE_GAP = 1e-3       # stage 2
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


def solve_daily(demand, itineraries, cuts=CUTS["origin_day_and_groups"], time_limit=TIME_LIMIT):
    """One season's weekly plan. demand: {(origin, destination, season, day): passengers}."""
    choices = {}  # (origin, destination, day of first departure) -> itineraries
    for i, it in enumerate(itineraries):
        choices.setdefault((it[0][0], it[-1][1], it[0][2]), []).append(i)

    m = gp.Model("step3_daily")
    m.Params.TimeLimit = time_limit
    m.Params.MIPGap = MIP_GAP
    y = m.addVars([(a, b, d) for a, b in net.LEGS for d in DAYS], vtype=GRB.INTEGER, name="y")
    x = {(r, i): m.addVar() for r in demand for i in choices[r[0], r[1], r[3]]}
    u = {r: m.addVar(name=f"u[{r}]") for r in demand}
    load = {f: gp.LinExpr() for f in y}
    for (r, i), v in x.items():
        for f in itineraries[i]:
            load[f] += v

    m.setObjective(quicksum(ps.F_B * net.DIST[f[:2]] * (ps.W_O * y[f] + ps.W_P * load[f]) for f in y)
                   + quicksum(ps.PI * u[r] for r in demand), GRB.MINIMIZE)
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
    """All seasons. Returns the checked summary of the timed schedule."""
    by_day = daily_itineraries(itineraries)
    yv, xv, uv, bound, runtime = {}, {}, {}, 0.0, 0.0
    for s in SEASONS:
        season = {r: v for r, v in demand.items() if r[2] == s}
        print(f"\n---- {s}, stage 1: flights per day (LP relaxation, then MIP) ----", flush=True)
        stats, counts = solve_daily(season, by_day)
        fixed = {(s, *f): c for f, c in counts.items()}
        print(f"\n---- {s}, stage 2: place flights in slots ----", flush=True)
        solver, y_s, x_s, u_s = s3.solve(demand, itineraries, seasons=[s], daily=fixed,
                                         mip_gap=PLACE_GAP)
        yv.update(y_s)
        xv.update(x_s)
        uv.update(u_s)
        bound += s3.WEEKS[s] * stats["bound"]
        runtime += stats["runtime_s"] + solver["runtime_s"]
    summary, _ = s3.summarize(demand, itineraries, {}, yv, xv, uv)
    objective = summary["annual"]["fuel_t"] + ps.PI * summary["annual"]["unserved"]
    return {"objective": objective, "bound": bound, "mip_gap": (objective - bound) / objective,
            "runtime_s": runtime, **summary}


def compare(demand, itineraries):
    """Weighted annual LP bound, MIP bound and gap of each daily formulation."""
    by_day = daily_itineraries(itineraries)
    table = {}
    for name, cuts in CUTS.items():
        row = {"lp": 0.0, "objective": 0.0, "bound": 0.0, "runtime_s": 0.0}
        for s in SEASONS:
            stats, _ = solve_daily({r: v for r, v in demand.items() if r[2] == s}, by_day, cuts)
            for key in row:
                row[key] += stats[key] * (1 if key == "runtime_s" else s3.WEEKS[s])
        row["lp_gap"] = (row["objective"] - row["lp"]) / row["objective"]
        row["mip_gap"] = (row["objective"] - row["bound"]) / row["objective"]
        table[name] = row
    return table


def start_log(name):
    """Send the solver log of every following model to one file, replacing the last run's."""
    path = ps.OUT / f"step3_daily_{name}.log"
    gp.setParam("LogFile", "")  # close the previous file
    path.unlink(missing_ok=True)
    gp.setParam("LogFile", str(path))


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    results = {}
    runs = [("with_connections", itineraries)]  # direct or one-stop is chosen by the model
    if "--benchmark" in sys.argv:  # restricted model, only to measure what connections save
        runs.append(("direct_only", [i for i in itineraries if len(i) == 1]))
    for name, its in runs:
        start_log(name)
        summary = results[name] = solve_two_stage(demand, its)
        print(f"\n== {name} ==")
        print(f"  objective {summary['objective']:,.0f}, bound {summary['bound']:,.0f}, "
              f"gap {summary['mip_gap']:.4%}, runtime {summary['runtime_s']:.0f} s")
        print("  year: " + ", ".join(f"{k} {v:,.0f}" for k, v in summary["annual"].items()))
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
    (ps.OUT / "step3_daily_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Case 3: SAF blending mandate, at least 5% of all fuel burned must be SAF.

The two-stage model of project_step3_daily.py with fossil jet fuel and SAF purchases per
flight and a fuel cost objective. CORSIA (no emission cap) and EU ETS (no allowance cost)
are both disabled. The mandate is on the system-wide total, imposed on each quarter: SAF and
jet fuel have one price everywhere, so this costs the same as one annual constraint, quarters
can still be solved on their own, and only the SAF total is meaningful, not its split across
flights. The same model with a 0% mandate is the comparison baseline.

python project_case3_saf.py   solve SAF shares of 0% (baseline) and 5%

Results: project_results/case3_results.json, case3_saf<percent>.log, figures case3_*.png (5%).
"""
import json

import gurobipy as gp
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3
import project_step3_daily as s3d
from project_case1_corsia import EI_SAF, PENALTY, PRICE_JET, PRICE_SAF, daily_counts
from project_step3_demand import QUARTERS

SAF_SHARE = 0.05  # minimum share of fuel mass (same energy share, SAF and jet have one LHV)


def add_policy(m, burn, y, u, share):
    """Fuel purchases, tank capacity, SAF mandate and cost objective. Returns the SAF variables.

    burn, y: {(quarter, flight): fuel burned, aircraft}; u: {request: unserved passengers}.
    """
    jet = m.addVars(list(burn), name="jet")
    saf = m.addVars(list(burn), name="saf")
    for key in burn:
        m.addConstr(jet[key] + saf[key] == burn[key])
        m.addConstr((1 + ps.MARGIN) * (jet[key] + saf[key]) <= ps.Q * y[key])
    for s in {k[0] for k in burn}:
        keys = [k for k in burn if k[0] == s]
        m.addConstr(quicksum(saf[k] for k in keys)
                    >= share * quicksum(jet[k] + saf[k] for k in keys), f"mandate[{s}]")
    m.setObjective(
        quicksum(s3.WEEKS[k[0]] * (PRICE_JET * jet[k] + PRICE_SAF * saf[k]) for k in burn)
        + quicksum(s3.WEEKS[r[2]] * PENALTY * u[r] for r in u), GRB.MINIMIZE)
    return saf


def solve_stage1(quarter, demand, by_day, share):
    """Flights per leg and day in one quarter."""
    m = gp.Model("case3_daily")
    m.Params.TimeLimit = s3d.TIME_LIMIT
    m.Params.MIPGap = s3d.MIP_GAP
    flights, u, load = s3d.add_daily_plan(
        m, {r: v for r, v in demand.items() if r[2] == quarter}, by_day)
    y = {(quarter, f): v for f, v in flights.items()}
    burn = {(quarter, f): ps.F_B * net.DIST[f[:2]] * (ps.W_O * v + ps.W_P * load[f])
            for f, v in flights.items()}
    add_policy(m, burn, y, u, share)
    m.optimize()
    if m.SolCount == 0:
        raise RuntimeError(f"No solution, Gurobi status {m.Status}")
    stats = {"bound": m.ObjBound, "runtime_s": m.Runtime}
    return stats, {(s, *f): round(v.X) for (s, f), v in y.items()}


def solve_case(demand, itineraries, share):
    """Both stages and all quarters at one SAF share. Returns the summary, flights and loads."""
    by_day = s3d.daily_itineraries(itineraries)
    yv, xv, uv, saf, bound, runtime = {}, {}, {}, 0.0, 0.0, 0.0
    for s in QUARTERS:
        print(f"\n---- SAF {share:.0%}, {s}, stage 1: flights per day ----", flush=True)
        stats, fixed = solve_stage1(s, demand, by_day, share)
        bought = {}

        def policy(m, burn, y, u):
            bought["saf"] = add_policy(m, burn, y, u, share)
            bought["model"] = m  # variable values are lost if the model is freed

        print(f"\n---- SAF {share:.0%}, {s}, stage 2: place flights in slots ----", flush=True)
        solver, y_s, x_s, u_s = s3.solve(demand, itineraries, quarters=[s], daily=fixed,
                                         mip_gap=s3d.PLACE_GAP, policy=policy)
        yv.update(y_s)
        xv.update(x_s)
        uv.update(u_s)
        saf += s3.WEEKS[s] * sum(v.X for v in bought["saf"].values())
        bound += stats["bound"]  # the objective already carries the quarter weights
        runtime += stats["runtime_s"] + solver["runtime_s"]
    summary, load = s3.summarize(demand, itineraries, {}, yv, xv, uv)

    fuel = summary["annual"]["fuel_t"]
    assert saf >= share * fuel * (1 - 1e-6), "SAF mandate not met"
    jet = fuel - saf
    cost = PRICE_JET * jet + PRICE_SAF * saf
    objective = cost + PENALTY * summary["annual"]["unserved"]
    return {"saf_mandate": share, "fuel_t": fuel, "jet_t": jet, "saf_t": saf,
            "saf_share": saf / fuel, "cost_usd": cost,
            "emissions_t": s3d.emissions_t(jet) + s3d.emissions_t(saf, EI_SAF),
            "objective": objective, "bound": bound,
            "mip_gap": (objective - bound) / objective, "runtime_s": runtime,
            **summary}, yv, load


def report(base, case):
    """Print the baseline and mandate results side by side."""
    rows = [("fuel (t)", lambda r: r["fuel_t"]),
            ("  fossil jet (t)", lambda r: r["jet_t"]),
            ("  SAF (t)", lambda r: r["saf_t"]),
            ("fuel cost (M$)", lambda r: r["cost_usd"] / 1e6),
            ("emissions (t CO2eq)", lambda r: r["emissions_t"]),
            ("flights", lambda r: r["annual"]["flights"]),
            ("unserved passengers", lambda r: r["annual"]["unserved"])]
    print(f"\n{'annual':22s}{'no mandate':>14s}{f'SAF {SAF_SHARE:.0%}':>14s}{'change':>14s}")
    for name, value in rows:
        a, b = value(base), value(case)
        print(f"{name:22s}{a:14,.1f}{b:14,.1f}{b - a:+14,.1f}")
    for r in (base, case):
        print(f"SAF {r['saf_mandate']:.0%}: gap {r['mip_gap']:.4%}, "
              f"runtime {r['runtime_s']:.0f} s")


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    runs = []
    for share in (0.0, SAF_SHARE):
        gp.setParam("LogFile", "")  # close the previous file
        log = ps.OUT / f"case3_saf{share * 100:.0f}.log"
        log.unlink(missing_ok=True)
        gp.setParam("LogFile", str(log))
        runs.append(solve_case(demand, itineraries, share))
    (base, base_yv, _), (case, yv, load) = runs

    counts, base_counts = daily_counts(yv), daily_counts(base_yv)
    case["vs_no_mandate"] = {
        # weekly flights per quarter, leg and day that are not in the no-mandate plan
        "weekly_flights_moved": sum(max(c - base_counts.get(k, 0), 0) for k, c in counts.items()),
        "weekly_flights": sum(base_counts.values())}
    results = {"no_mandate": base, "mandate": case}
    # save before plotting, so a figure error cannot lose the solves
    (ps.OUT / "case3_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    report(base, case)
    print(f"weekly flights moved: {case['vs_no_mandate']['weekly_flights_moved']} of "
          f"{case['vs_no_mandate']['weekly_flights']}")

    note = (f"Fuel burned: {case['fuel_t'] / 1e6:.3f} Mt/year\n"
            f"  fossil jet {case['jet_t'] / 1e6:.3f} Mt, SAF {case['saf_t'] / 1e6:.3f} Mt\n"
            f"Emissions: {case['emissions_t'] / 1e6:.3f} Mt CO2eq/year\n"
            f"Fuel cost: ${case['cost_usd'] / 1e6:,.1f}M/year")
    s3.figures(demand, case, yv, load, "case3",
               f"Case 3 ({SAF_SHARE:.0%} SAF mandate) flights flown in a year", note=note)
    s3d.plot_aircraft_timeline(yv, load, filename="case3_aircraft_timeline.png")


if __name__ == "__main__":
    main()

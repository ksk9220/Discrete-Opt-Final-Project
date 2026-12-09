"""Case 1: CORSIA offsetting requirement as a priced system-wide annual emission cap.

The two-stage model of project_step3_daily.py with fossil jet fuel and SAF purchases per
flight, a cost objective, and emissions <= cap share x E_tot (baseline emissions) + offsets,
with each tonne of offsets (the slack) bought at OFFSET_PRICE. The cap
couples the quarters, so each stage is one model over all four quarters. SAF is available at
every airport at one price, so only its total is meaningful, not its split across flights.

python project_case1_corsia.py   solve the baseline, then caps of 100% (check) and 85%

Results: project_results/case1_results.json, case1_cap<share>.log, figures case1_*.png (85%).
"""
import json

import gurobipy as gp
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3
import project_step3_daily as s3d
from project_step3_demand import QUARTERS

PRICE_JET = 700.0      # $/t fossil jet fuel
PRICE_SAF = 1200.0     # $/t SAF
EI_SAF = 30.0          # g CO2eq/MJ
OFFSET_PRICE = 15.0    # $/t CO2eq emitted above the cap
PENALTY = ps.PI * PRICE_JET  # $ per unserved passenger, the baseline penalty valued as jet fuel
CAPS = (1.00, 0.85)    # shares of E_tot; the last one is plotted


def add_policy(m, burn, y, u, cap_t):
    """Fuel purchases, tank capacity, offsettable cap (t CO2eq per year) and cost objective.

    burn, y: {(quarter, flight): fuel burned, aircraft}; u: {request: unserved passengers}.
    """
    jet = m.addVars(list(burn), name="jet")
    saf = m.addVars(list(burn), name="saf")
    for key in burn:
        m.addConstr(jet[key] + saf[key] == burn[key])
        m.addConstr((1 + ps.MARGIN) * (jet[key] + saf[key]) <= ps.Q * y[key])
    emitted = quicksum(s3.WEEKS[k[0]] * (s3d.emissions_t(1) * jet[k]
                                         + s3d.emissions_t(1, EI_SAF) * saf[k]) for k in burn)
    offset = m.addVar(name="offset")  # t CO2eq per year above the cap
    cap = m.addConstr(emitted - offset <= cap_t, "cap")
    m.setObjective(quicksum(s3.WEEKS[k[0]] * (PRICE_JET * jet[k] + PRICE_SAF * saf[k])
                            for k in burn)
                   + OFFSET_PRICE * offset
                   + quicksum(s3.WEEKS[r[2]] * PENALTY * u[r] for r in u), GRB.MINIMIZE)
    return saf, offset


def solve_stage1(demand, by_day, cap_t):
    """Flights per quarter, leg and day with the annual cap."""
    m = gp.Model("case1_daily")
    m.Params.TimeLimit = len(QUARTERS) * s3d.TIME_LIMIT
    m.Params.MIPGap = s3d.MIP_GAP
    y, u, burn = {}, {}, {}
    for s in QUARTERS:
        flights, unserved, load = s3d.add_daily_plan(
            m, {r: v for r, v in demand.items() if r[2] == s}, by_day)
        u.update(unserved)
        for f, v in flights.items():
            y[s, f] = v
            burn[s, f] = ps.F_B * net.DIST[f[:2]] * (ps.W_O * v + ps.W_P * load[f])
    add_policy(m, burn, y, u, cap_t)
    m.update()
    relaxed = m.relax()
    relaxed.optimize()
    shadow = -relaxed.getConstrByName("cap").Pi  # $ saved per extra t CO2eq allowed
    m.optimize()
    if m.SolCount == 0:
        raise RuntimeError(f"No solution, Gurobi status {m.Status}")
    stats = {"bound": m.ObjBound, "runtime_s": m.Runtime, "cap_shadow_price": shadow}
    return stats, {(s, *f): round(v.X) for (s, f), v in y.items()}


def solve_case(demand, itineraries, cap_t):
    """Both stages under one cap. Returns the summary, flights and loads."""
    stats, fixed = solve_stage1(demand, s3d.daily_itineraries(itineraries), cap_t)
    bought = {}

    def policy(m, burn, y, u):
        bought["saf"], bought["offset"] = add_policy(m, burn, y, u, cap_t)
        bought["model"] = m  # variable values are lost if the model is freed

    solver, yv, xv, uv = s3.solve(demand, itineraries, daily=fixed, mip_gap=s3d.PLACE_GAP,
                                  policy=policy)
    summary, load = s3.summarize(demand, itineraries, {}, yv, xv, uv)

    fuel = summary["annual"]["fuel_t"]
    saf = sum(s3.WEEKS[k[0]] * v.X for k, v in bought["saf"].items())
    jet = fuel - saf
    emitted = s3d.emissions_t(jet) + s3d.emissions_t(saf, EI_SAF)
    offset = bought["offset"].X
    assert emitted - offset <= cap_t * (1 + 1e-6), "cap exceeded"
    fuel_cost = PRICE_JET * jet + PRICE_SAF * saf
    cost = fuel_cost + OFFSET_PRICE * offset
    objective = cost + PENALTY * summary["annual"]["unserved"]
    return {"cap_t": cap_t, "emissions_t": emitted, "fuel_t": fuel, "jet_t": jet, "saf_t": saf,
            "saf_share": saf / fuel, "offset_t": offset, "fuel_cost_usd": fuel_cost,
            "offset_cost_usd": OFFSET_PRICE * offset, "cost_usd": cost, "objective": objective,
            "bound": stats["bound"], "mip_gap": (objective - stats["bound"]) / objective,
            "runtime_s": stats["runtime_s"] + solver["runtime_s"],
            "cap_shadow_price_usd_per_t": stats["cap_shadow_price"], **summary}, yv, load


def daily_counts(yv):
    """{(quarter, origin, destination, day): flights} of a slot schedule."""
    counts = {}
    for (s, (a, b, t)), c in yv.items():
        key = s, a, b, t // s3.SLOTS_PER_DAY
        counts[key] = counts.get(key, 0) + c
    return counts


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    gp.setParam("LogFile", "")
    base, base_yv, _ = s3d.solve_two_stage(demand, itineraries)
    base_fuel = base["annual"]["fuel_t"]
    E_tot = s3d.emissions_t(base_fuel)  # t CO2eq per year
    base_counts = daily_counts(base_yv)
    results = {"baseline": {"fuel_t": base_fuel, "E_tot_t": E_tot,
                            "flights": base["annual"]["flights"],
                            "cost_usd": PRICE_JET * base_fuel}}

    for share in CAPS:
        name = f"cap{share:.0%}".rstrip("%")
        log = ps.OUT / f"case1_{name}.log"
        gp.setParam("LogFile", "")
        log.unlink(missing_ok=True)
        gp.setParam("LogFile", str(log))
        summary, yv, load = solve_case(demand, itineraries, share * E_tot)
        counts = daily_counts(yv)
        keys = set(counts) | set(base_counts)
        summary["vs_baseline"] = {
            "fuel_diff": summary["fuel_t"] / base_fuel - 1,
            # weekly flights per quarter, leg and day that are not in the baseline plan
            "weekly_flights_moved": sum(max(counts.get(k, 0) - base_counts.get(k, 0), 0)
                                        for k in keys),
            "weekly_flights": sum(base_counts.values())}
        results[name] = summary

    # save before plotting, so a figure error cannot lose the solves
    (ps.OUT / "case1_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nbaseline: fuel {base_fuel:,.0f} t, E_tot {E_tot:,.0f} t CO2eq, "
          f"flights {base['annual']['flights']:,.0f}")
    for share, name in zip(CAPS, list(results)[1:]):
        r = results[name]
        print(f"cap {share:.0%}: fuel {r['fuel_t']:,.0f} t (jet {r['jet_t']:,.0f}, "
              f"SAF {r['saf_t']:,.0f} = {r['saf_share']:.2%}), emissions {r['emissions_t']:,.0f} t, "
              f"offsets {r['offset_t']:,.0f} t (${r['offset_cost_usd'] / 1e6:,.1f}M), "
              f"total cost ${r['cost_usd'] / 1e6:,.1f}M, flights {r['annual']['flights']:,.0f}, "
              f"unserved {r['annual']['unserved']:,.0f}, gap {r['mip_gap']:.4%}, "
              f"cap price ${r['cap_shadow_price_usd_per_t']:,.1f}/t")
        print(f"  vs baseline: fuel {r['vs_baseline']['fuel_diff']:+.4%}, weekly flights moved "
              f"{r['vs_baseline']['weekly_flights_moved']} of "
              f"{r['vs_baseline']['weekly_flights']}")

    note = (f"Fuel burned: {summary['fuel_t'] / 1e6:.3f} Mt/year\n"
            f"  fossil jet {summary['jet_t'] / 1e6:.3f} Mt, SAF {summary['saf_t'] / 1e6:.3f} Mt\n"
            f"Emissions: {summary['emissions_t'] / 1e6:.3f} Mt CO2eq/year "
            f"Offsets above {CAPS[-1]:.0%} of E_tot: {summary['offset_t'] / 1e6:.3f} Mt "
            f"(${summary['offset_cost_usd'] / 1e6:,.1f}M)")
    s3.figures(demand, summary, yv, load, "case1",
               f"Case 1 ({CAPS[-1]:.0%} cap) flights flown in a year", note=note)
    s3d.plot_aircraft_timeline(yv, load, filename="case1_aircraft_timeline.png")


if __name__ == "__main__":
    main()

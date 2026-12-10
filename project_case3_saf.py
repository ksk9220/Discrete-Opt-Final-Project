"""Case 3: SAF blending mandate, at least 10% of the fuel of EU departures must be SAF.

The model of project_step3_solve.py with fossil jet fuel and SAF purchases per
flight and a fuel cost objective. CORSIA (no emission cap) and EU ETS (no allowance cost)
are both disabled. As under ReFuelEU Aviation, the mandate covers fuel supplied at EU
airports: flights leaving AMS or CDG. It is imposed on each quarter's total, so only the SAF
total is meaningful, not its split across EU flights. With a 0% mandate this is the baseline
of project_step3_solve.py, so its saved solution is the comparison and the MIP start.

python project_case3_saf.py   solve a SAF share of 10% (run project_step3_solve.py first)

Results: project_results/case3_results.json, case3_saf<percent>.log, figures case3_*.png (10%).
"""
import json

import gurobipy as gp
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3
from project_case1_corsia import PENALTY, PRICE_JET, PRICE_SAF, daily_counts
from project_case2_ets import EU, describe as describe_fuel, print_changes

SAF_SHARE = 0.10  # minimum share of EU departure fuel mass (equals the energy share)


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
        keys = [k for k in burn if k[0] == s and k[1][0] in EU]
        m.addConstr(quicksum(saf[k] for k in keys)
                    >= share * quicksum(jet[k] + saf[k] for k in keys), f"mandate[{s}]")
    m.setObjective(
        quicksum(s3.WEEKS[k[0]] * (PRICE_JET * jet[k] + PRICE_SAF * saf[k]) for k in burn)
        + quicksum(s3.WEEKS[r[2]] * PENALTY * u[r] for r in u), GRB.MINIMIZE)
    return saf


def solve_case(demand, itineraries, share, start):
    """The model at one SAF share. Returns the summary, flights and loads."""
    bought = {}

    def policy(m, burn, y, u):
        bought["saf"] = add_policy(m, burn, y, u, share)
        bought["model"] = m  # variable values are lost if the model is freed

    solver, yv, xv, uv = s3.solve(demand, itineraries, policy=policy, start=start)
    saf = {key: v.X for key, v in bought["saf"].items()}
    return describe(demand, itineraries, share, yv, xv, uv, saf, solver["bound"],
                    solver["runtime_s"])


def describe(demand, itineraries, share, yv, xv, uv, saf_bought, bound, runtime):
    """Fuel, SAF, emissions, cost and routing of a solution at one SAF share."""
    # at an ETS price of 0 the Case 2 description is the fuel and SAF account
    case, _, load = describe_fuel(demand, itineraries, 0.0, yv, xv, uv, saf_bought, bound,
                                  runtime)
    eu = case["eu_departures"]
    assert eu["saf_t"] >= share * eu["fuel_t"] * (1 - 1e-6), "SAF mandate not met"
    del case["ets_price"], case["ets_paid_usd"], case["total_cost_usd"]
    return {"saf_mandate": share, "cost_usd": case.pop("fuel_cost_usd"),
            "saf_share": case["saf_t"] / case["fuel_t"], **case}, yv, load


def report(base, case):
    """Print the baseline and mandate results side by side, then the largest routing changes."""
    rows = [("fuel (t)", lambda r: r["fuel_t"]),
            ("  fossil jet (t)", lambda r: r["jet_t"]),
            ("  SAF (t)", lambda r: r["saf_t"]),
            ("fuel cost (M$)", lambda r: r["cost_usd"] / 1e6),
            ("emissions (t CO2eq)", lambda r: r["emissions_t"]),
            ("  EU departures", lambda r: r["eu_departures"]["emissions_t"]),
            ("  other departures", lambda r: r["other_departures"]["emissions_t"]),
            ("flights", lambda r: r["annual"]["flights"]),
            ("  EU departures", lambda r: r["eu_departures"]["flights"]),
            ("unserved passengers", lambda r: r["annual"]["unserved"])]
    print(f"\n{'annual':22s}{'no mandate':>14s}{f'SAF {SAF_SHARE:.0%}':>14s}{'change':>14s}")
    for name, value in rows:
        a, b = value(base), value(case)
        print(f"{name:22s}{a:14,.1f}{b:14,.1f}{b - a:+14,.1f}")
    for r in (base, case):
        print(f"SAF {r['saf_mandate']:.0%}: gap {r['mip_gap']:.4%}, "
              f"runtime {r['runtime_s']:.0f} s")
    print_changes(base, case)


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    solver, base_yv, base_xv, base_uv = s3.load_solution(itineraries)
    # without SAF the cost is the fuel baseline's objective times the jet fuel price
    base, _, _ = describe(demand, itineraries, 0.0, base_yv, base_xv, base_uv, {},
                          PRICE_JET * solver["bound"], solver["runtime_s"])
    log = ps.OUT / f"case3_saf{SAF_SHARE * 100:.0f}.log"
    log.unlink(missing_ok=True)
    gp.setParam("LogFile", str(log))
    case, yv, load = solve_case(demand, itineraries, SAF_SHARE, base_yv)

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
    s3.plot_aircraft_timeline(yv, load, filename="case3_aircraft_timeline.png")


if __name__ == "__main__":
    main()

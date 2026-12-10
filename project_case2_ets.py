"""Case 2: EU ETS extended to all flights departing the EU (AMS and CDG, including AMS-CDG).

The model of project_step3_solve.py with fossil jet fuel and SAF purchases per
flight and a cost objective: fuel + ETS price x CO2eq of the fossil jet fuel burned on
flights leaving AMS or CDG. SAF pays no ETS. There is no emission cap (Case 1 is not
included). At an ETS price of 0 this is the baseline of project_step3_solve.py, so its saved
solution is the comparison and the MIP start.

python project_case2_ets.py   solve an ETS price of 80 $/t (run project_step3_solve.py first)

Results: project_results/case2_results.json, case2_ets<price>.log, figures case2_*.png (80 $/t).
"""
import json

import gurobipy as gp
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3
from project_case1_corsia import EI_SAF, PENALTY, PRICE_JET, PRICE_SAF, daily_counts

EU = ("AMS", "CDG")
ETS_PRICE = 80.0  # $/t CO2eq
# ETS price at which SAF becomes cheaper than fossil jet fuel plus its allowances
BREAK_EVEN = (PRICE_SAF - PRICE_JET) / s3.emissions_t(1)


def add_policy(m, burn, y, u, price):
    """Fuel purchases, tank capacity and cost objective with ETS. Returns the SAF variables.

    burn, y: {(quarter, flight): fuel burned, aircraft}; u: {request: unserved passengers}.
    """
    jet = m.addVars(list(burn), name="jet")
    saf = m.addVars(list(burn), name="saf")
    for key in burn:
        m.addConstr(jet[key] + saf[key] == burn[key])
        m.addConstr((1 + ps.MARGIN) * (jet[key] + saf[key]) <= ps.Q * y[key])
    allowances = price * s3.emissions_t(1)  # $ per t of fossil jet fuel on EU departures
    m.setObjective(
        quicksum(s3.WEEKS[s] * ((PRICE_JET + (allowances if f[0] in EU else 0)) * jet[s, f]
                                + PRICE_SAF * saf[s, f]) for s, f in burn)
        + quicksum(s3.WEEKS[r[2]] * PENALTY * u[r] for r in u), GRB.MINIMIZE)
    return saf


def solve_case(demand, itineraries, price, start):
    """The model at one ETS price. Returns the summary, flights and loads."""
    bought = {}

    def policy(m, burn, y, u):
        bought["saf"] = add_policy(m, burn, y, u, price)
        bought["model"] = m  # variable values are lost if the model is freed

    solver, yv, xv, uv = s3.solve(demand, itineraries, policy=policy, start=start)
    saf = {key: v.X for key, v in bought["saf"].items()}
    return describe(demand, itineraries, price, yv, xv, uv, saf, solver["bound"],
                    solver["runtime_s"])


def describe(demand, itineraries, price, yv, xv, uv, saf_bought, bound, runtime):
    """Costs, emissions and routing of a solution at one ETS price."""
    summary, load = s3.summarize(demand, itineraries, {}, yv, xv, uv)

    fuel = {True: 0.0, False: 0.0}  # tonnes per year, keyed by "departs the EU"
    saf = {True: 0.0, False: 0.0}
    legs, paths = {}, {}
    for (s, f), c in yv.items():
        gross = ps.W_O * c + ps.W_P * load.get((s, f), 0)
        fuel[f[0] in EU] += s3.WEEKS[s] * ps.F_B * net.DIST[f[:2]] * gross
        leg = f"{f[0]}-{f[1]}"
        legs[leg] = legs.get(leg, 0) + s3.WEEKS[s] * c
    for (s, f), v in saf_bought.items():
        saf[f[0] in EU] += s3.WEEKS[s] * v
    for (r, i), v in xv.items():
        path = "-".join([r[0]] + [f[1] for f in itineraries[i]])
        paths[path] = paths.get(path, 0) + s3.WEEKS[r[2]] * v

    jet = {eu: fuel[eu] - saf[eu] for eu in fuel}
    emitted = {eu: s3.emissions_t(jet[eu]) + s3.emissions_t(saf[eu], EI_SAF) for eu in fuel}
    fuel_cost = PRICE_JET * sum(jet.values()) + PRICE_SAF * sum(saf.values())
    ets_paid = price * s3.emissions_t(jet[True])
    objective = fuel_cost + ets_paid + PENALTY * summary["annual"]["unserved"]
    return {"ets_price": price, "fuel_t": sum(fuel.values()), "jet_t": sum(jet.values()),
            "saf_t": sum(saf.values()), "fuel_cost_usd": fuel_cost, "ets_paid_usd": ets_paid,
            "total_cost_usd": fuel_cost + ets_paid,
            "emissions_t": sum(emitted.values()),
            "eu_departures": {"fuel_t": fuel[True], "jet_t": jet[True], "saf_t": saf[True],
                              "emissions_t": emitted[True],
                              "flights": sum(c for k, c in legs.items() if k[:3] in EU)},
            "other_departures": {"fuel_t": fuel[False], "emissions_t": emitted[False]},
            "objective": objective, "bound": bound,
            "mip_gap": (objective - bound) / objective, "runtime_s": runtime,
            "annual_flights_by_leg": legs, "annual_passengers_by_path": paths,
            **summary}, yv, load


def print_changes(base, case):
    """The largest changes in annual flights by leg and passengers by path."""
    for key, title in (("annual_flights_by_leg", "flights by leg"),
                       ("annual_passengers_by_path", "passengers by path")):
        a, b = base[key], case[key]
        moved = sorted(set(a) | set(b), key=lambda k: -abs(b.get(k, 0) - a.get(k, 0)))
        print(f"\nlargest changes in annual {title}:")
        for k in moved[:12]:
            print(f"  {k:12s}{a.get(k, 0):14,.0f}{b.get(k, 0):14,.0f}"
                  f"{b.get(k, 0) - a.get(k, 0):+14,.0f}")


def report(base, case):
    """Print the baseline and ETS results side by side, then the largest routing changes."""
    rows = [("fuel (t)", lambda r: r["fuel_t"]),
            ("  fossil jet (t)", lambda r: r["jet_t"]),
            ("  SAF (t)", lambda r: r["saf_t"]),
            ("fuel cost (M$)", lambda r: r["fuel_cost_usd"] / 1e6),
            ("ETS paid (M$)", lambda r: r["ets_paid_usd"] / 1e6),
            ("total cost (M$)", lambda r: r["total_cost_usd"] / 1e6),
            ("emissions (t CO2eq)", lambda r: r["emissions_t"]),
            ("  EU departures", lambda r: r["eu_departures"]["emissions_t"]),
            ("  other departures", lambda r: r["other_departures"]["emissions_t"]),
            ("flights", lambda r: r["annual"]["flights"]),
            ("  EU departures", lambda r: r["eu_departures"]["flights"]),
            ("unserved passengers", lambda r: r["annual"]["unserved"])]
    print(f"\n{'annual':22s}{'no ETS':>14s}{f'ETS {ETS_PRICE:.0f} $/t':>14s}{'change':>14s}")
    for name, value in rows:
        a, b = value(base), value(case)
        print(f"{name:22s}{a:14,.1f}{b:14,.1f}{b - a:+14,.1f}")
    for r in (base, case):
        print(f"ETS {r['ets_price']:.0f}: gap {r['mip_gap']:.4%}, runtime {r['runtime_s']:.0f} s")
    print_changes(base, case)
    print(f"\nSAF becomes cheaper than jet fuel plus allowances above {BREAK_EVEN:.1f} $/t CO2eq")


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    solver, base_yv, base_xv, base_uv = s3.load_solution(itineraries)
    # without ETS and SAF the cost is the fuel baseline's objective times the jet fuel price
    base, _, _ = describe(demand, itineraries, 0.0, base_yv, base_xv, base_uv, {},
                          PRICE_JET * solver["bound"], solver["runtime_s"])
    log = ps.OUT / f"case2_ets{ETS_PRICE:.0f}.log"
    log.unlink(missing_ok=True)
    gp.setParam("LogFile", str(log))
    case, yv, load = solve_case(demand, itineraries, ETS_PRICE, base_yv)

    counts, base_counts = daily_counts(yv), daily_counts(base_yv)
    case["vs_no_ets"] = {
        # weekly flights per quarter, leg and day that are not in the no-ETS plan
        "weekly_flights_moved": sum(max(c - base_counts.get(k, 0), 0) for k, c in counts.items()),
        "weekly_flights": sum(base_counts.values()),
        # allowances the unchanged no-ETS schedule would have had to buy
        "ets_on_no_ets_schedule_usd": ETS_PRICE * s3.emissions_t(base["eu_departures"]["jet_t"])}
    results = {"eu_airports": EU, "saf_break_even_usd_per_t": BREAK_EVEN,
               "no_ets": base, "ets": case}
    # save before plotting, so a figure error cannot lose the solves
    (ps.OUT / "case2_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    report(base, case)
    print(f"weekly flights moved: {case['vs_no_ets']['weekly_flights_moved']} of "
          f"{case['vs_no_ets']['weekly_flights']}; the no-ETS schedule would pay "
          f"{case['vs_no_ets']['ets_on_no_ets_schedule_usd'] / 1e6:,.1f} M$ of ETS")

    note = (f"Fuel burned: {case['fuel_t'] / 1e6:.3f} Mt/year\n"
            f"  fossil jet {case['jet_t'] / 1e6:.3f} Mt, SAF {case['saf_t'] / 1e6:.3f} Mt\n"
            f"Emissions: {case['emissions_t'] / 1e6:.3f} Mt CO2eq/year\n"
            f"ETS paid: ${case['ets_paid_usd'] / 1e6:,.1f}M/year")
    s3.figures(demand, case, yv, load, "case2",
               f"Case 2 (EU ETS {ETS_PRICE:.0f} $/t) flights flown in a year", note=note)
    s3.plot_aircraft_timeline(yv, load, filename="case2_aircraft_timeline.png")


if __name__ == "__main__":
    main()

"""Case 1: CORSIA offsetting requirement as a priced system-wide annual emission cap.

Emissions <= cap share x E_tot (baseline emissions) + offsets, with each tonne of offsets
bought at OFFSET_PRICE. Offsets are far cheaper than abating with SAF, so the cap adds the
same price to every tonne of fuel: the optimal schedule is the baseline one and nothing has
to be solved. This script evaluates the saved solution of project_step3_solve.py.

python project_case1_corsia.py   a cap of 80% (run project_step3_solve.py first)

Results: project_results/case1_results.json, figures case1_*.png (80%).
"""
import json

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3

PRICE_JET = 700.0      # $/t fossil jet fuel
PRICE_SAF = 1900.0     # $/t SAF
EI_SAF = 30.0          # g CO2eq/MJ
OFFSET_PRICE = 15.0    # $/t CO2eq emitted above the cap
PENALTY = ps.PI * PRICE_JET  # $ per unserved passenger, the baseline penalty valued as jet fuel
CAPS = (0.80,)         # shares of E_tot; the last one is plotted


def evaluate(demand, itineraries, cap_t, solver, yv, xv, uv):
    """The cap applied to the baseline schedule, which is also optimal under the cap.

    Every tonne of fuel emits the same, and offsets are cheaper than the SAF that would avoid
    the same tonne of CO2eq, so a binding cap adds one price to all fuel and no SAF is bought.
    Fuel is then still what is minimised. Returns the summary and loads.
    """
    abatement = (PRICE_SAF - PRICE_JET) / (s3.emissions_t(1) - s3.emissions_t(1, EI_SAF))
    assert OFFSET_PRICE < abatement, "SAF would be bought: the case has to be solved"
    summary, load = s3.summarize(demand, itineraries, {}, yv, xv, uv)
    fuel = summary["annual"]["fuel_t"]
    emitted = s3.emissions_t(fuel)
    assert emitted > cap_t, "the cap does not bind"
    offset = emitted - cap_t
    fuel_cost = PRICE_JET * fuel
    cost = fuel_cost + OFFSET_PRICE * offset
    objective = cost + PENALTY * summary["annual"]["unserved"]
    # the same price change applied to the baseline's lower bound (in tonnes of fuel)
    bound = (PRICE_JET + OFFSET_PRICE * s3.emissions_t(1)) * solver["bound"] - OFFSET_PRICE * cap_t
    return {"cap_t": cap_t, "emissions_t": emitted, "fuel_t": fuel, "jet_t": fuel, "saf_t": 0.0,
            "saf_share": 0.0, "offset_t": offset, "fuel_cost_usd": fuel_cost,
            "offset_cost_usd": OFFSET_PRICE * offset, "cost_usd": cost, "objective": objective,
            "bound": bound, "mip_gap": (objective - bound) / objective, "runtime_s": 0.0,
            "cap_shadow_price_usd_per_t": OFFSET_PRICE, **summary}, load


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
    solver, yv, xv, uv = s3.load_solution(itineraries)
    base, _ = s3.summarize(demand, itineraries, {}, yv, xv, uv)
    base_fuel = base["annual"]["fuel_t"]
    E_tot = s3.emissions_t(base_fuel)  # t CO2eq per year
    results = {"baseline": {"fuel_t": base_fuel, "E_tot_t": E_tot,
                            "flights": base["annual"]["flights"],
                            "cost_usd": PRICE_JET * base_fuel}}

    for share in CAPS:
        name = f"cap{share:.0%}".rstrip("%")
        summary, load = evaluate(demand, itineraries, share * E_tot, solver, yv, xv, uv)
        results[name] = summary

    # save before plotting, so a figure error cannot lose the results
    (ps.OUT / "case1_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nbaseline: fuel {base_fuel:,.0f} t, E_tot {E_tot:,.0f} t CO2eq, "
          f"flights {base['annual']['flights']:,.0f}")
    for share, name in zip(CAPS, list(results)[1:]):
        r = results[name]
        print(f"cap {share:.0%}: same schedule as the baseline, offsets {r['offset_t']:,.0f} t "
              f"(${r['offset_cost_usd'] / 1e6:,.1f}M), total cost ${r['cost_usd'] / 1e6:,.1f}M")

    note = (f"Fuel burned: {summary['fuel_t'] / 1e6:.3f} Mt/year\n"
            f"  fossil jet {summary['jet_t'] / 1e6:.3f} Mt, SAF {summary['saf_t'] / 1e6:.3f} Mt\n"
            f"Emissions: {summary['emissions_t'] / 1e6:.3f} Mt CO2eq/year "
            f"Offsets above {CAPS[-1]:.0%} of E_tot: {summary['offset_t'] / 1e6:.3f} Mt "
            f"(${summary['offset_cost_usd'] / 1e6:,.1f}M)")
    s3.figures(demand, summary, yv, load, "case1",
               f"Case 1 ({CAPS[-1]:.0%} cap) flights flown in a year", note=note)
    s3.plot_aircraft_timeline(yv, load, filename="case1_aircraft_timeline.png")


if __name__ == "__main__":
    main()

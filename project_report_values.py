"""Write the numbers used in project_report.tex from the saved results and solver logs.

No model is solved. Parameters come from the model scripts, solutions from
project_results/*_results.json, and model sizes and LP relaxation values from the Gurobi logs.
Re-run the models first after changing them, then this script, then compile the report.

python project_report_values.py   write project_results/report_values.tex
"""
import json
import re

import project_step2_network  # noqa: F401  (must be imported before project_step1)
import project_step1 as ps
import project_step3_solve as s3
import project_step3_daily as s3d
from project_case1_corsia import CAPS, EI_SAF, OFFSET_PRICE, PENALTY, PRICE_JET, PRICE_SAF
from project_case2_ets import BREAK_EVEN, ETS_PRICE
from project_case3_saf import SAF_SHARE
from project_step3_demand import QUARTERS

TARGET = ps.OUT / "report_values.tex"
NUMBER = r"([-+0-9.e]+)"


def read_json(name):
    return json.loads((ps.OUT / name).read_text(encoding="utf-8"))


def parse_log(name):
    """One record per optimize() call in a Gurobi log, in the order they ran."""
    text = (ps.OUT / name).read_text(encoding="utf-8", errors="replace")
    solves = []
    for chunk in text.split("Optimize a model with ")[1:]:
        def find(pattern):
            match = re.search(pattern, chunk)
            return match and [float(g) for g in match.groups()]

        rows, cols = find(r"^(\d+) rows, (\d+) columns")
        types = find(r"Variable types: \d+ continuous, (\d+) integer")  # first one: original model
        explored = find(rf"Explored \d+ nodes? \(.*?\) in {NUMBER} seconds")
        record = {"rows": int(rows), "cols": int(cols), "ints": int(types[0]) if explored else 0}
        if explored:  # MIP
            best = find(rf"Best objective {NUMBER}, best bound {NUMBER}")
            root = find(rf"Root relaxation: objective {NUMBER},")
            record.update(mip=True, runtime=explored[0], objective=best[0], bound=best[1],
                          lp=root and root[0], timed_out="Time limit reached" in chunk)
        else:  # LP relaxation solved on its own
            record.update(mip=False, runtime=find(rf"Solved in .*? and {NUMBER} seconds")[0],
                          lp=find(rf"Optimal objective\s+{NUMBER}")[0])
        solves.append(record)
    return solves


def baselines():
    """Size, LP relaxation and solution of the monolithic and two-stage baselines."""
    (mono_log,) = parse_log("step3_with_connections.log")
    mono_run = read_json("step3_results.json")["with_connections"]
    mono = {**mono_log, "runtime": mono_run["runtime_s"],
            "objective": mono_run["annual"]["fuel_t"] + ps.PI * mono_run["annual"]["unserved"]}

    # per quarter: stage 1 LP relaxation, stage 1 MIP, stage 2 MIP
    solves = parse_log("step3_daily_with_connections.log")
    assert len(solves) == 3 * len(QUARTERS), "unexpected two-stage log layout"
    lps, first, second = solves[0::3], solves[1::3], solves[2::3]
    assert not any(r["mip"] for r in lps) and all(r["mip"] for r in first + second)
    run = read_json("step3_daily_results.json")["with_connections"]
    two = {key: sum(r[key] for r in first + second) for key in ("rows", "cols", "ints")}
    two.update(lp=sum(s3.WEEKS[s] * r["lp"] for s, r in zip(QUARTERS, lps)),
               objective=run["objective"], bound=run["bound"], runtime=run["runtime_s"],
               timed_out=any(r["timed_out"] for r in first + second))
    for model in (mono, two):
        model["lp_gap"] = (model["objective"] - model["lp"]) / model["objective"]
        model["gap"] = (model["objective"] - model["bound"]) / model["objective"]
    stages = [{key: group[0][key] for key in ("rows", "cols", "ints")} for group in (first, second)]
    return mono, two, stages


def cases():
    """Fuel, SAF, emissions and cost of the baseline and the three policy cases."""
    daily = read_json("step3_daily_results.json")
    base = daily["with_connections"]
    fuel = base["annual"]["fuel_t"]
    # the baseline objective is in tonnes of fuel; every tonne is jet fuel
    base_cost = PRICE_JET * base["objective"]
    rows = [{"fuel_t": fuel, "saf_t": 0.0, "emissions_t": s3d.emissions_t(fuel), "offset_t": 0.0,
             "payment_usd": 0.0, "objective": base_cost, "flights": base["annual"]["flights"],
             "unserved": base["annual"]["unserved"], "mip_gap": base["mip_gap"],
             "runtime_s": base["runtime_s"]}]

    corsia = read_json("case1_results.json")
    case1 = corsia[f"cap{CAPS[-1]:.0%}".rstrip("%")]
    case2 = read_json("case2_results.json")["ets"]
    case3 = read_json("case3_results.json")["mandate"]
    stale = "results do not match the script, re-run "
    assert abs(case1["cap_t"] / corsia["baseline"]["E_tot_t"] - CAPS[-1]) < 1e-9, stale + "case 1"
    assert abs(corsia["baseline"]["E_tot_t"] / s3d.emissions_t(fuel) - 1) < 1e-3, stale + "case 1"
    assert case2["ets_price"] == ETS_PRICE, stale + "case 2"
    assert case3["saf_mandate"] == SAF_SHARE, stale + "case 3"

    for run, offset, payment in ((case1, case1["offset_t"], case1["offset_cost_usd"]),
                                 (case2, 0.0, case2["ets_paid_usd"]),
                                 (case3, 0.0, 0.0)):
        rows.append({"fuel_t": run["fuel_t"], "saf_t": max(run["saf_t"], 0.0),
                     "emissions_t": run["emissions_t"], "offset_t": offset,
                     "payment_usd": payment, "objective": run["objective"],
                     "flights": run["annual"]["flights"], "unserved": run["annual"]["unserved"],
                     "mip_gap": run["mip_gap"], "runtime_s": run["runtime_s"]})
    for row in rows:
        row["saf_share"] = row["saf_t"] / row["fuel_t"]
        row["compliance_usd"] = row["objective"] - base_cost
        row["fuel_change"] = row["fuel_t"] / rows[0]["fuel_t"] - 1
        row["emissions_change"] = row["emissions_t"] / rows[0]["emissions_t"] - 1
    return rows, case2, read_json("case2_results.json")["no_ets"]


def count(value):
    return f"{value:,.0f}".replace(",", "{,}")


def num(value, digits=2):
    return f"{value:,.{digits}f}".replace(",", "{,}")


def percent(value, digits=2):
    text = f"{100 * value:.{digits}f}"
    return (text.lstrip("-") if float(text) == 0 else text) + r"\%"


def signed(value, digits=2):
    text = percent(value, digits)
    return text if text.startswith("-") or float(text[:-2]) == 0 else "+" + text


def table(header, lines):
    """A booktabs tabular; lines are (label, [cells])."""
    body = "\n".join(f"{label} & " + " & ".join(cells) + r" \\" for label, cells in lines)
    return "\n".join([r"\begin{tabular}{@{}l" + "r" * (len(header) - 1) + "@{}}", r"\toprule",
                      " & ".join(header) + r" \\", r"\midrule", body, r"\bottomrule",
                      r"\end{tabular}"])


def main():
    mono, two, stages = baselines()
    rows, ets, no_ets = cases()

    def both(fmt, key):
        return [fmt(mono[key]), fmt(two[key])]

    comparison = table(["", "Monolithic", "Two-stage"], [
        ("Constraints", both(count, "rows")),
        ("Variables", both(count, "cols")),
        (r"\quad of which integer", both(count, "ints")),
        ("LP relaxation value (t)", both(count, "lp")),
        ("MIP gap of LP relaxation", both(percent, "lp_gap")),
        ("Solution time (s)", [num(m["runtime"], 0) + (r"$^{\dagger}$" if m["timed_out"] else "")
                               for m in (mono, two)]),
        ("Optimal value $Z$ (t)", both(count, "objective")),
        ("Best lower bound (t)", both(count, "bound")),
        ("Final MIP gap", [percent(m["gap"], 3) for m in (mono, two)]),
    ])

    def each(fmt, key, scale=1.0):
        return [fmt(row[key] / scale) for row in rows]

    results = table(["", "Baseline", "Case 1", "Case 2", "Case 3"], [
        (r"Total fuel use (Mt)", each(lambda v: num(v, 4), "fuel_t", 1e6)),
        (r"\quad change from baseline", each(signed, "fuel_change")),
        (r"SAF share", each(percent, "saf_share")),
        (r"Total emissions (Mt CO$_2$eq)", each(lambda v: num(v, 3), "emissions_t", 1e6)),
        (r"\quad change from baseline", each(signed, "emissions_change")),
        (r"Offsets bought (Mt CO$_2$eq)", each(lambda v: num(v, 3), "offset_t", 1e6)),
        (r"Offset or ETS payment (M\$)", each(lambda v: num(v, 1), "payment_usd", 1e6)),
        (r"Objective (M\$)", each(lambda v: num(v, 1), "objective", 1e6)),
        (r"\textbf{Cost of compliance (M\$)}", each(lambda v: num(v, 1), "compliance_usd", 1e6)),
        (r"Flights", each(count, "flights")),
        (r"Unserved passengers", each(count, "unserved")),
        (r"MIP gap", each(lambda v: percent(v, 3), "mip_gap")),
        (r"Solution time (s)", each(count, "runtime_s")),
    ])

    base, case1, case2, case3 = rows
    macros = {
        "PriceJet": count(PRICE_JET), "PriceSAF": count(PRICE_SAF),
        "EIJet": num(s3d.EI_JET, 0), "EISAF": num(EI_SAF, 0), "LHVFuel": num(s3d.LHV, 0),
        "EmisJet": num(s3d.emissions_t(1), 3), "EmisSAF": num(s3d.emissions_t(1, EI_SAF), 3),
        "CapShare": percent(CAPS[-1], 0), "OffsetPrice": count(OFFSET_PRICE),
        "ETSPrice": count(ETS_PRICE), "SAFShare": percent(SAF_SHARE, 0),
        "PenaltyPax": count(ps.PI), "PenaltyUSD": count(PENALTY),
        "BreakEven": num(BREAK_EVEN, 1),
        "MonoRows": count(mono["rows"]), "TwoRows": count(two["rows"]),
        "StageOneRows": count(stages[0]["rows"]), "StageOneCols": count(stages[0]["cols"]),
        "StageTwoRows": count(stages[1]["rows"]), "StageTwoCols": count(stages[1]["cols"]),
        "SpeedUp": num(mono["runtime"] / two["runtime"], 0),
        "ObjGain": percent(1 - two["objective"] / mono["objective"]),
        "MonoTimeLimit": count(s3.TIME_LIMIT), "MonoGapTol": percent(s3.MIP_GAP, 1),
        "StageOneTimeLimit": count(s3d.TIME_LIMIT), "StageOneGapTol": percent(s3d.MIP_GAP),
        "StageTwoGapTol": percent(s3d.PLACE_GAP, 1),
        "SAFAbatement": num((PRICE_SAF - PRICE_JET)
                            / (s3d.emissions_t(1) - s3d.emissions_t(1, EI_SAF)), 0),
        "BaseETot": num(base["emissions_t"] / 1e6, 3),
        "CaseOneOffsets": num(case1["offset_t"] / 1e6, 3),
        "CaseOneCost": num(case1["compliance_usd"] / 1e6, 1),
        "CaseTwoCost": num(case2["compliance_usd"] / 1e6, 1),
        "CaseTwoETS": num(case2["payment_usd"] / 1e6, 1),
        "CaseTwoEmisChange": signed(case2["emissions_change"]),
        "EUEmisBefore": num(no_ets["eu_departures"]["emissions_t"] / 1e6, 3),
        "EUEmisAfter": num(ets["eu_departures"]["emissions_t"] / 1e6, 3),
        "OtherEmisBefore": num(no_ets["other_departures"]["emissions_t"] / 1e6, 3),
        "OtherEmisAfter": num(ets["other_departures"]["emissions_t"] / 1e6, 3),
        "CaseThreeCost": num(case3["compliance_usd"] / 1e6, 1),
        "CaseThreeEmisChange": signed(case3["emissions_change"]),
        "CaseThreePerTonne": num(case3["compliance_usd"]
                                 / (base["emissions_t"] - case3["emissions_t"]), 0),
        "ComparisonTable": comparison, "ResultsTable": results,
    }
    TARGET.write_text("% Generated by project_report_values.py; do not edit.\n" + "".join(
        f"\\newcommand{{\\{name}}}{{{value}}}\n" for name, value in macros.items()),
        encoding="utf-8")
    print(f"wrote {TARGET}")
    for block in (comparison, results):
        print(block)


if __name__ == "__main__":
    main()

"""What the rounding valid inequalities contribute, apart from the two-stage decomposition.

Daily (Stage 1) model: no cuts, origin-day cuts, origin-day and airport group cuts.
Monolithic slot model: origin-day and airport group cuts. Its origin-day only run is
the one saved by project_step3_solve.py.

python project_step3_ablation.py   write project_results/ablation_results.json
"""
import json
from itertools import combinations

import gurobipy as gp
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3
import project_step3_daily as s3d
from project_report_values import parse_log
from project_step3_demand import QUARTERS

TARGET = ps.OUT / "ablation_results.json"
MONO_LOG = ps.OUT / "step3_mono_group_cuts.log"


def mono_with_group_cuts(demand, itineraries):
    """The monolithic model of project_step3_solve.py with the airport group cuts added."""

    def policy(m, burn, y, u):
        # the baseline objective and tank constraint, which solve() leaves to the policy
        m.setObjective(quicksum(s3.WEEKS[s] * burn[s, f] for s, f in burn)
                       + quicksum(s3.WEEKS[r[2]] * ps.PI * u[r] for r in u), GRB.MINIMIZE)
        for key in burn:
            m.addConstr((1 + ps.MARGIN) * burn[key] <= ps.Q * y[key])
        for s in QUARTERS:
            for size in range(1, len(net.AIRPORTS)):
                for K in combinations(net.AIRPORTS, size):
                    s3d.add_rounding(
                        m, [y[q, f] for q, f in y if q == s and f[0] in K and f[1] not in K],
                        demand, u,
                        [r for r in demand if r[2] == s and r[0] in K and r[1] not in K],
                        f"group[{s},{','.join(K)}]")

    solver = s3.solve(demand, itineraries, log_file=MONO_LOG, policy=policy)[0]
    (log,) = parse_log(MONO_LOG.name)
    return {**log, "runtime": solver["runtime_s"]}


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    s3d.start_log("compare")
    results = {"daily": s3d.compare(demand, itineraries)}
    TARGET.write_text(json.dumps(results, indent=2), encoding="utf-8")  # keep if the next fails
    gp.setParam("LogFile", "")
    results["monolithic_group_cuts"] = mono_with_group_cuts(demand, itineraries)
    TARGET.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

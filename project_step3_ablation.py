"""What the rounding valid inequalities contribute to the model of project_step3_solve.py.

Solves the baseline without and with them, at the time limit of the method comparison.

python project_step3_ablation.py
Logs: project_results/step3_mono_<run>.log, read by project_report_values.py.
"""
import sys

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3

RUNS = {"no_cuts": (), "mir_cuts": s3.CUTS}


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    for name in sys.argv[1:] or RUNS:
        solver = s3.solve(demand, itineraries, cuts=RUNS[name],
                          time_limit=s3.COMPARE_TIME_LIMIT,
                          log_file=ps.OUT / f"step3_mono_{name}.log")[0]
        print(f"{name}: objective {solver['objective']:,.0f}, bound {solver['bound']:,.0f}, "
              f"gap {solver['mip_gap']:.4%}, runtime {solver['runtime_s']:.0f} s")


if __name__ == "__main__":
    main()

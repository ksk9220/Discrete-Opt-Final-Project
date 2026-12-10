"""The baseline by Dantzig-Wolfe reformulation and column generation (price-and-branch).

One block b per quarter, origin and day. Its departures Y_b and the passengers u_r it leaves
unserved must satisfy S Y_b + sum u_r >= D_b with Y_b integer, and a column q is one such
(Y, u). The master is the model of project_step3_solve.py without valid inequalities, plus

    sum of the block's slot flights y_f >= sum_q Y_q lambda_q
    u_r = sum_q u_rq lambda_q,    sum_q lambda_q = 1,    lambda >= 0.

Columns are generated for the LP relaxation, whose value is a lower bound for the slot model.
The MIP (integer y) is then solved over those columns only. That is a heuristic: its own bound
holds for the restricted master, not for the slot model, so the LP bound is the one reported.

python project_step3_dw.py    write project_results/step3_dw_results.json and step3_dw.log
"""
import json
import time
from math import ceil

import gurobipy as gp
from gurobipy import GRB, quicksum

import project_step2_network as net  # must be imported before project_step1
import project_step1 as ps
import project_step3_solve as s3

TOLERANCE = 1e-4  # a column enters if its reduced cost is below minus this


def price(requests, alpha, pi):
    """The block's plan of least reduced cost: min pi Y + sum alpha_r u_r.

    requests: {r: D_r}. alpha: duals of the u_r links. pi >= 0: dual of the departure link,
    so no more than ceil(D / S) departures are ever worth proposing. Returns value, Y, u.
    """
    total = sum(requests.values())
    best = None
    for flights in range(ceil(total / ps.S) + 1):
        unserved = {r: d for r, d in requests.items() if alpha[r] < 0}
        need = total - ps.S * flights - sum(unserved.values())
        for r in sorted(requests, key=alpha.get):
            if need <= 0:
                break
            if alpha[r] >= 0:
                unserved[r] = min(requests[r], need)
                need -= unserved[r]
        value = pi * flights + sum(alpha[r] * v for r, v in unserved.items())
        if best is None or value < best[0]:
            best = value, flights, unserved
    return best


def solve(demand, itineraries, time_limit=s3.COMPARE_TIME_LIMIT, log_file=None):
    """Returns statistics, then flights, passengers and unserved as in s3.solve."""
    stats = {}

    def extend(m, y, u, demand):
        started = time.perf_counter()
        blocks = {}
        for r in demand:
            blocks.setdefault((r[2], r[0], r[3]), {})[r] = demand[r]
        link = {r: m.addConstr(u[r] == 0, f"unserved[{r}]") for r in demand}
        departures, convex = {}, {}
        for b in blocks:
            s, k, day = b
            slots = range(day * s3.SLOTS_PER_DAY, (day + 1) * s3.SLOTS_PER_DAY)
            departures[b] = m.addConstr(
                quicksum(y[s, (k, j, t)] for j in net.AIRPORTS if j != k for t in slots) >= 0,
                f"departures[{s},{k},{day}]")
            convex[b] = m.addLConstr(gp.LinExpr(), GRB.EQUAL, 1, f"convex[{s},{k},{day}]")
        m.update()

        def add_column(b, flights, unserved):
            m.addVar(column=gp.Column(
                [-flights, 1] + [-v for v in unserved.values()],
                [departures[b], convex[b]] + [link[r] for r in unserved]))

        for b, requests in blocks.items():  # a feasible start: serve nobody, or everybody
            add_column(b, 0, requests)
            add_column(b, ceil(sum(requests.values()) / ps.S), {})
        columns, iterations = 2 * len(blocks), 0

        for v in y.values():
            v.VType = GRB.CONTINUOUS
        m.Params.OutputFlag = 0
        while True:
            m.optimize()
            if m.Status != GRB.OPTIMAL:
                raise RuntimeError(f"Master LP not solved, Gurobi status {m.Status}")
            iterations += 1
            alpha = {r: c.Pi for r, c in link.items()}
            entering = []
            for b, requests in blocks.items():
                value, flights, unserved = price(requests, alpha, departures[b].Pi)
                if value - convex[b].Pi < -TOLERANCE:
                    entering.append((b, flights, unserved))
            stats["lp"] = m.ObjVal
            print(f"column generation {iterations}: LP {m.ObjVal:,.1f}, "
                  f"{len(entering)} columns enter", flush=True)
            if not entering:
                break
            for column in entering:
                add_column(*column)
            columns += len(entering)
            m.Params.Method = 0  # primal simplex restarts from the last basis

        for v in y.values():
            v.VType = GRB.INTEGER
        m.reset()
        stats.update(iterations=iterations, columns=columns,
                     cg_s=time.perf_counter() - started)
        m.Params.Method = -1
        m.Params.OutputFlag = 1
        m.Params.TimeLimit = max(time_limit - stats["cg_s"], 1)

    solver, yv, xv, uv = s3.solve(demand, itineraries, time_limit=time_limit, log_file=log_file,
                                  cuts=(), extend=extend)
    stats.update(objective=solver["objective"], bound=stats["lp"],
                 restricted_bound=solver["bound"], runtime_s=stats["cg_s"] + solver["runtime_s"],
                 mip_gap=(solver["objective"] - stats["lp"]) / solver["objective"])
    return stats, yv, xv, uv


def main():
    demand = s3.read_demand()
    itineraries = net.build_itineraries(horizon=s3.H, cyclic=True)
    stats, yv, xv, uv = solve(demand, itineraries, log_file=ps.OUT / "step3_dw.log")
    s3.summarize(demand, itineraries, {}, yv, xv, uv)  # checks the solution
    (ps.OUT / "step3_dw_results.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()

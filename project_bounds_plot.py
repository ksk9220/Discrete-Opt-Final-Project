"""Upper and lower bound over solve time for the three methods on the baseline, from the logs.

Run command
python project_bounds_plot.py

Figure: project_results/compare_bounds.png. Nothing is solved.
"""

import json
import re

import matplotlib.pyplot as plt

import project_step2_solve as step2

ps = step2.ps
BLUE, ORANGE = "#2a78d6", "#eb6834"

# a node log line: incumbent, best bound, gap %, [iterations per node,] seconds
NODE = re.compile(r"\s(\d[\d.]*(?:e\+\d+)?)\s+(\d[\d.]*)\s+[\d.]+%\s+\S+\s+(\d+)s$")
END_TIME = re.compile(r"Explored .* in ([\d.]+) seconds")
END = re.compile(r"Best objective ([\d.e+]+), best bound ([\d.e+]+)")


def read_log(name, offset=0):
    """Times, incumbents and best bounds; offset is the time spent before the log's clock."""
    times, upper, lower = [], [], []
    for line in (ps.OUT / name).read_text(encoding="utf-8").splitlines():
        if found := NODE.search(line):
            u, bound, t = map(float, found.groups())
        elif found := END_TIME.search(line):
            end = float(found[1])
            continue
        elif found := END.search(line):
            (u, bound), t = map(float, found.groups()), end
        else:
            continue
        times.append(t + offset)
        upper.append(u / 1e6)
        lower.append(bound / 1e6)
    return times, upper, lower


def main():
    dw = json.loads((ps.OUT / "step3_dw_results.json").read_text(encoding="utf-8"))
    runs = (("No cuts", read_log("step3_mono_no_cuts.log")),
            ("MIR cuts", read_log("step3_mono_mir_cuts.log")),
            ("Column generation", read_log("step3_dw.log", offset=dw["cg_s"])))

    fig, axes = plt.subplots(1, 3, figsize=(15, 5), sharex=True, sharey=True,
                             layout="constrained")
    for ax, (name, (times, upper, lower)) in zip(axes, runs):
        ps.style(ax)
        line = dict(where="post", linewidth=2)
        ax.step(times, upper, color=BLUE, label="Upper bound (best solution)", **line)
        if name == "Column generation":
            # the MIP's bound covers only the generated columns; the LP value is the valid one
            ax.step(times, lower, color=ORANGE, linestyle="--",
                    label="Bound of the restricted master only", **line)
            lower = [dw["bound"] / 1e6] * len(times)
        ax.step(times, lower, color=ORANGE, label="Lower bound", **line)
        gap = 100 * (upper[-1] - lower[-1]) / upper[-1]
        ax.set_title(f"{name}: final gap {gap:.2f}%", fontweight="bold")
        ax.set_xlabel("solve time (s)")
        print(f"{name}: UB {upper[-1]:.6f}  LB {lower[-1]:.6f}  gap {gap:.3f}%  "
              f"t {times[-1]:.0f}s  {len(times)} points")
    axes[0].set_xlim(0, 630)
    axes[0].set_ylim(1.39, 1.58)  # the first heuristic solutions lie far above
    axes[0].set_ylabel("objective (millions of tonnes,\npenalty included)")
    handles, labels = axes[2].get_legend_handles_labels()
    order = [0, 2, 1]
    fig.legend([handles[i] for i in order], [labels[i] for i in order], frameon=False, ncol=3,
               loc="outside upper center")
    fig.savefig(ps.OUT / "compare_bounds.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()

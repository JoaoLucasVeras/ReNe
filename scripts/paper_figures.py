"""Vector (PDF) figures for the final report, read only from committed result summaries.

Inputs:
  results/summaries/final_report.json            frozen comparison (Sec. V)
  results/summaries/ext/E{1,2,3,5,6}.json        extension variants (Sec. VI)
  results/summaries/ext/extension_summary.json   oracle headroom per world (Sec. VI)
Output: paper/figures/*.pdf
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path("paper/figures")
SUM = Path("results/summaries")
plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 8,
    "axes.titlesize": 8,
    "axes.labelsize": 8,
    "legend.fontsize": 7,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "pdf.fonttype": 42,
    "axes.spines.top": False,
    "axes.spines.right": False,
})
COL = {"one_shot": "#2B5FB8", "paper_cancel_merge_adapted": "#A94E17",
       "matched_heuristic": "#C9A227", "learned": "#2E8B57",
       "matched_heuristic_yield": "#8E6BB8"}
NAME = {"one_shot": "B1 never cancel", "paper_cancel_merge_adapted": "B2 published rule",
        "matched_heuristic": "B3 timing rule", "learned": "B4 PPO",
        "matched_heuristic_yield": "B3+yield"}
SINGLE = (3.45, 2.1)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def paired(report: dict, ref: str, cand: str, metric: str) -> tuple[float, float, float]:
    for row in report["paired"]:
        if (row["reference"], row["candidate"], row["metric"]) == (ref, cand, metric):
            return (100 * row["mean_difference"], 100 * row["ci95_low"], 100 * row["ci95_high"])
    raise KeyError((ref, cand, metric))


def overall(final: dict) -> None:
    managers = ["one_shot", "learned", "paper_cancel_merge_adapted", "matched_heuristic"]
    fig, ax = plt.subplots(figsize=SINGLE)
    x = range(len(managers))
    merge = [100 * final["overall"][m]["completed_merge"] for m in managers]
    deal = [100 * final["overall"][m]["agreement_completion"] for m in managers]
    ax.bar([i - 0.19 for i in x], merge, 0.36, color="#D9D4C7", label="Merge completed (any way)")
    ax.bar([i + 0.19 for i in x], deal, 0.36, color=[COL[m] for m in managers],
           label="Merge through the agreement")
    seeds = [100 * v["agreement_completion"] for v in final["learned_by_seed"].values()]
    ax.scatter([1 + 0.19] * len(seeds), seeds, s=7, color="black", zorder=3,
               label="PPO training seeds")
    tops = [max(seeds) if m == "learned" else d for m, d in zip(managers, deal)]
    for i, (a, b, t) in enumerate(zip(merge, deal, tops)):
        ax.text(i - 0.19, a + 0.8, f"{a:.1f}", ha="center", fontsize=6)
        ax.text(i + 0.19, t + (2.0 if t != b else 0.8), f"{b:.1f}", ha="center", fontsize=6)
    ax.set_xticks(list(x), [NAME[m].replace(" ", "\n", 1) for m in managers])
    ax.set_ylabel("% of 7,680 test episodes")
    ax.set_ylim(0, 55)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False, ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "final_overall.pdf")


def differences(final: dict) -> None:
    rows = [("B4 PPO $-$ B1", "one_shot", "learned"),
            ("B4 PPO $-$ B2", "paper_cancel_merge_adapted", "learned"),
            ("B2 $-$ B1", "one_shot", "paper_cancel_merge_adapted")]
    # Merges completed differ by at most 0.02 points for every pair (stated in the text).
    metrics = [("agreement_completion", "Agreement merges"), ("canceled", "Cancellations")]
    fig, axes = plt.subplots(1, 2, figsize=(3.45, 1.5), sharey=True)
    for ax, (metric, title) in zip(axes, metrics):
        for j, (_, ref, cand) in enumerate(rows):
            mean, lo, hi = paired(final, ref, cand, metric)
            ax.errorbar(mean, j, xerr=[[mean - lo], [hi - mean]], fmt="o", ms=3,
                        color=COL[cand], capsize=2, lw=1)
        ax.axvline(0, color="grey", lw=0.6, ls="--")
        ax.set_title(title)
        ax.set_xlabel("points")
    axes[0].set_yticks(range(len(rows)), [r[0] for r in rows])
    axes[0].invert_yaxis()
    fig.tight_layout(w_pad=0.6)
    fig.savefig(OUT / "final_differences.pdf")


def by_ramp(final: dict) -> None:
    table = final["by_ramp_end_m"]["agreement_completion"]
    ramps = sorted(table, key=float)
    fig, ax = plt.subplots(figsize=SINGLE)
    for m in ["one_shot", "learned", "paper_cancel_merge_adapted"]:
        ax.plot([float(r) for r in ramps], [100 * table[r][m] for r in ramps], marker="o", ms=3,
                lw=1.2, color=COL[m], label=NAME[m])
    for r, label in [(240, "control"), (280, "held-out"), (320, "edge"), (400, "control")]:
        ax.axvline(r, color="#BBBBBB", lw=0.5, ls=":")
        ax.text(r, 30.6, label, rotation=90, fontsize=6, color="#777777", ha="right", va="bottom")
    ax.axvspan(258, 302, color="#EEEEEE", zorder=0)
    ax.text(280, 52.6, "training 260-300 m (280 held out)", ha="center", fontsize=6, color="#555555")
    ax.set_xlabel("Ramp end (m)")
    ax.set_ylabel("Agreement merges (%)")
    ax.set_ylim(30, 54)
    ax.legend(frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(OUT / "final_by_ramp.pdf")


def worlds(summary: dict) -> None:
    variants = ["E1", "E2", "E3", "E5", "E6"]
    labels = ["E1\ncurriculum", "E2\ncostly deals", "E3\nyield action", "E5\ncourtesy+\nsensing",
              "E6\ncombined"]
    fig, axes = plt.subplots(1, 2, figsize=(7.1, 2.1))
    for ax, metric, okey, title in [
        (axes[0], "completed_merge", "merge_gain", "Merges completed: change vs. B1 (points)"),
        (axes[1], "agreement_completion", "deal_gain", "Agreement merges: change vs. B1 (points)"),
    ]:
        report_by_v = {v: load(SUM / "ext" / f"{v}.json") for v in variants}
        for i, v in enumerate(variants):
            oracle = 100 * summary["oracle_test"][v][okey]
            ax.bar(i - 0.27, oracle, 0.25, color="#D9D4C7",
                   label="One-change oracle (upper ref.)" if i == 0 else None)
            for k, (cand, name) in enumerate([("paper_cancel_merge_adapted", "B2"),
                                              ("learned", "PPO")]):
                mean, lo, hi = paired(report_by_v[v], "one_shot", cand, metric)
                ax.errorbar(i + (k * 0.27), mean, yerr=[[mean - lo], [hi - mean]], fmt="o",
                            ms=3.5, color=COL[cand], capsize=2, lw=1,
                            label=(NAME[cand] if i == 0 else None))
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_xticks(range(len(variants)), labels)
        ax.set_title(title)
    axes[0].legend(frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "worlds.pdf")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    final = load(SUM / "final_report.json")
    overall(final)
    differences(final)
    by_ramp(final)
    worlds(load(SUM / "ext" / "extension_summary.json"))
    print("saved", sorted(p.name for p in OUT.glob("*.pdf")))


if __name__ == "__main__":
    main()

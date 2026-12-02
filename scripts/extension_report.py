"""Extension report: oracle headroom and partner cost (analysis only).

Reads the latest full oracle run and every full partner-cost run, checks their acceptance
flags, and writes results/summaries/extension_report.json plus two figures. Manager rates
are taken from the frozen final runs on exactly the oracle's scenarios.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ORACLE = Path("results/raw/oracle")
PARTNER = Path("results/raw/partner_cost")
FINAL = Path("results/raw/final")
OUT = Path("results/summaries/extension_report.json")
FIG = Path("results/figures")
NAMES = {"one_shot": "Never cancel (B1)", "learned": "AI (B4, 5 seeds)",
         "paper_cancel_merge_adapted": "Paper's rule (B2)",
         "matched_heuristic": "Timing rule (B3)"}
DISTURBANCES = ["none", "intent_mismatch", "braking", "cut_in"]
LABEL = {"none": "No disturbance", "intent_mismatch": "Intent change",
         "braking": "Front car brakes", "cut_in": "Car cuts in"}


def latest(root: Path, pattern: str) -> Path:
    runs = sorted(root.glob(pattern))
    if not runs:
        raise SystemExit(f"no {pattern} under {root}")
    return runs[-1]


def main() -> None:
    oracle_dir = latest(ORACLE, "oracle-full-*")
    summary = json.loads((oracle_dir / "summary.json").read_text(encoding="utf-8"))
    if not summary.get("never_cancel_reproduces_frozen_b1"):
        raise SystemExit("oracle B1 replay does not match the frozen B1; stop")
    oracle = pd.read_csv(oracle_dir / "oracle.csv")

    frozen = pd.concat([pd.read_csv(p) for p in FINAL.glob("*20261119*/episodes.csv")])
    frozen = frozen[frozen.scenario_id.isin(oracle.scenario_id)]
    frozen["deal"] = frozen.completion_mode == "agreement"
    deal_by_dist = (frozen.groupby(["disturbance", "manager"]).deal.mean().unstack() * 100)
    oracle["oracle_deal"] = oracle.oracle_all_rank == 3
    deal_by_dist["oracle"] = oracle.groupby("disturbance").oracle_deal.mean() * 100

    headroom = oracle[oracle.oracle_all_rank > oracle.base_rank]
    cells = (headroom.groupby(["oracle_all_action", "disturbance", "ramp_end_m",
                               "traffic_density"]).size().rename("scenarios").reset_index())
    captured = frozen[frozen.scenario_id.isin(headroom.scenario_id)].merge(
        headroom[["scenario_id", "oracle_all_mode"]], on="scenario_id")
    captured = (captured.completion_mode == captured.oracle_all_mode).groupby(
        captured.manager).mean()

    runs = sorted(PARTNER.glob("*-full-*"))
    checks = {r.name: json.loads((r / "reproduction_check.json").read_text(encoding="utf-8"))
              for r in runs}
    if any(c["outcome_mismatches"] for c in checks.values()):
        raise SystemExit("a partner-cost run does not reproduce the frozen outcomes; stop")
    partner = pd.concat([pd.read_csv(r / "partner_cost.csv") for r in runs])
    cols = ["rear_yield_s", "wasted_yield_s", "rear_speed_shed_mps", "rear_hard_brake_s",
            "rear_min_speed_mps", "follower_speed_shed_mps", "follower_min_speed_mps"]
    cost = partner.groupby("manager")[cols].mean()
    grouped = partner.groupby("manager")
    cost["wasted_share"] = grouped.wasted_yield_s.sum() / grouped.rear_yield_s.sum()

    report = {
        "oracle_run": oracle_dir.name,
        "oracle_overall": summary["overall"],
        "oracle_by_disturbance": summary["by_disturbance"],
        "oracle_by_ramp_end_m": summary["by_ramp_end_m"],
        "managers_same_scenarios": summary["managers_same_scenarios"],
        "headroom_scenarios": int(len(headroom)),
        "headroom_decision_steps": sorted(headroom.oracle_all_step.dropna().astype(int)
                                          .unique().tolist()),
        "headroom_cells": cells.to_dict("records"),
        "headroom_captured_by_manager": captured.round(4).to_dict(),
        "deal_rate_by_disturbance_pct": deal_by_dist.round(2).to_dict("index"),
        "partner_cost_runs": checks,
        "partner_cost_by_manager": cost.round(3).to_dict("index"),
        "scope": "offline analysis on frozen test scenarios; oracle uses the true future",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, default=float), encoding="utf-8")

    FIG.mkdir(parents=True, exist_ok=True)
    order = ["one_shot", "learned", "paper_cancel_merge_adapted", "oracle"]
    colors = {"one_shot": "#4C78A8", "learned": "#F58518",
              "paper_cancel_merge_adapted": "#54A24B", "oracle": "#333333"}
    labels = {**NAMES, "oracle": "Oracle (knows the future)"}
    fig, ax = plt.subplots(figsize=(9, 4.6))
    width = 0.2
    for i, name in enumerate(order):
        xs = [j + (i - 1.5) * width for j in range(len(DISTURBANCES))]
        ys = [deal_by_dist.loc[d, name] for d in DISTURBANCES]
        ax.bar(xs, ys, width, label=labels[name], color=colors[name],
               hatch="//" if name == "oracle" else None, edgecolor="white")
        for x, y in zip(xs, ys, strict=True):
            ax.text(x, y + 1, f"{y:.0f}", ha="center", fontsize=7)
    ax.set_xticks(range(len(DISTURBANCES)), [LABEL[d] for d in DISTURBANCES])
    ax.set_ylabel("% merged through the deal")
    ax.set_ylim(0, 110)
    ax.set_title("Even an oracle that knows the future barely beats never-cancel")
    ax.legend(fontsize=8, frameon=False, ncol=2)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG / "extension_oracle_by_disturbance.png", dpi=150)

    fig, ax = plt.subplots(figsize=(9, 2.8))
    ax.axis("off")
    rows = ["one_shot", "learned", "paper_cancel_merge_adapted"]
    table = ax.table(
        cellText=[[f"{cost.loc[m, 'rear_yield_s']:.1f} s",
                   f"{cost.loc[m, 'wasted_yield_s']:.1f} s ({cost.loc[m, 'wasted_share']:.0%})",
                   f"{cost.loc[m, 'rear_speed_shed_mps']:.2f} m/s",
                   f"{cost.loc[m, 'rear_hard_brake_s']:.2f} s",
                   f"{cost.loc[m, 'rear_min_speed_mps']:.1f} m/s"] for m in rows],
        rowLabels=[NAMES[m] for m in rows],
        colLabels=["Rear car holds\nthe deal", "...in deals that\nfail (share)",
                   "Speed the rear\ncar gives up", "Hard braking\n(>1.5 m/s²)",
                   "Lowest rear\ncar speed"],
        loc="center", cellLoc="center")
    table.scale(1, 2.0)
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    ax.set_title("What holding the deal costs the partner car (mean per episode, 7,680 each)",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "extension_partner_cost.png", dpi=150)
    print(json.dumps({k: report[k] for k in ("headroom_scenarios", "headroom_decision_steps",
                                             "headroom_captured_by_manager")}, indent=1))
    print(OUT.resolve())


if __name__ == "__main__":
    main()

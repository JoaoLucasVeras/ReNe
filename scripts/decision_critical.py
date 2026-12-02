"""Part C: where does the agreement decision matter? (descriptive, post-freeze extension)

Splits the frozen test scenarios into a decision-critical set and a control set and reports
every frozen manager on each, with paired bootstrap intervals against B1 and B2.

critical: the oracle-headroom scenarios (frozen-world oracle beats never-cancel) plus every
          scenario where at least one frozen manager's outcome differs from B1's.
control:  every other scenario in the frozen final evaluation.

The sets are chosen with test-seed outcomes, so this is a description of where the decision
mattered, not a new benchmark.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from paired_analysis import bootstrap_difference

ORACLE = Path("results/raw/oracle")
FINAL = Path("results/raw/final")
OUT = Path("results/summaries/ext/decision_critical.json")
METRICS = ("agreement_completion", "completed_merge")
MANAGERS = ("one_shot", "paper_cancel_merge_adapted", "matched_heuristic", "learned")
REFERENCES = ("one_shot", "paper_cancel_merge_adapted")


def main() -> None:
    oracle_dir = sorted(ORACLE.glob("oracle-full-*"))[-1]
    oracle = pd.read_csv(oracle_dir / "oracle.csv")
    headroom = set(oracle.loc[oracle.oracle_all_rank > oracle.base_rank, "scenario_id"])

    data = pd.concat([pd.read_csv(p) for p in FINAL.glob("*20261119*/episodes.csv")],
                     ignore_index=True)
    data = data[data.manager.isin(MANAGERS)].copy()
    data["agreement_completion"] = (data.completion_mode == "agreement").astype(float)
    data["completed_merge"] = data.completed_merge.astype(float)
    data["outcome"] = data.completion_mode.fillna("none").astype(str) + "/" + \
        data.completed_merge.astype(str)

    b1 = data[data.manager == "one_shot"].set_index("scenario_id").outcome
    others = data[data.manager != "one_shot"]
    differs = set(others.loc[others.outcome.to_numpy()
                             != b1.loc[others.scenario_id].to_numpy(), "scenario_id"])
    all_ids = set(b1.index)
    critical = sorted((headroom | differs) & all_ids)
    control = sorted(all_ids - set(critical))

    report = {
        "label": "post-freeze extension, exploratory; descriptive (sets chosen with test outcomes)",
        "oracle_run": oracle_dir.name,
        "definition": {
            "critical": "oracle headroom (frozen world) or any frozen manager's outcome != B1's",
            "control": "all other frozen test scenarios",
        },
        "counts": {"all": len(all_ids), "critical": len(critical), "control": len(control),
                   "oracle_headroom": len(headroom), "manager_differs_from_b1": len(differs),
                   "both": len(headroom & differs)},
        "sets": {},
        "scenario_ids": {"critical": critical, "control": control},
    }
    for name, ids in (("critical", critical), ("control", control)):
        part = data[data.scenario_id.isin(ids)]
        block = {
            "mean": part.groupby("manager")[list(METRICS)].mean().round(4).to_dict("index"),
            "learned_by_seed": part[part.manager == "learned"].groupby("training_seed")
            [list(METRICS)].mean().round(4).to_dict("index"),
            "by_ramp_end_m": part.groupby(["ramp_end_m", "manager"]).agreement_completion
            .mean().unstack().round(4).to_dict("index"),
            "scenarios_by_ramp_end_m": part[part.manager == "one_shot"].ramp_end_m
            .value_counts().sort_index().to_dict(),
            "paired": [],
        }
        for ref in REFERENCES:
            base = part[part.manager == ref].set_index("scenario_id")
            for cand, group in part[part.manager != ref].groupby("manager"):
                for metric in METRICS:
                    matrix = group.pivot(index="training_seed", columns="scenario_id",
                                         values=metric)
                    diff = matrix.to_numpy() - base.loc[matrix.columns, metric].to_numpy()
                    block["paired"].append({"reference": ref, "candidate": cand,
                                            "metric": metric,
                                            **bootstrap_difference(diff, draws=1000)})
        report["sets"][name] = block

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, default=float), encoding="utf-8")
    print(json.dumps(report["counts"]))
    for name in ("critical", "control"):
        print(name, json.dumps(report["sets"][name]["mean"]))
        for row in report["sets"][name]["paired"]:
            print(f"  {row['candidate'][:18]:18} vs {row['reference'][:10]:10} "
                  f"{row['metric']:20} {row['mean_difference']*100:+.2f} pp "
                  f"[{row['ci95_low']*100:+.2f}, {row['ci95_high']*100:+.2f}]")
    print(OUT.resolve())


if __name__ == "__main__":
    main()

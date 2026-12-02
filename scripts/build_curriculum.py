"""E1: build the decision-critical curriculum from the development-seed oracle.

Reads oracle.csv from a development-seed oracle run (seeds 2001-2010, training ramps only;
never the test seeds) and writes configs/curriculum/decision_critical.json: every
condition (density, delay, loss, disturbance, ramp) with a nonzero headroom rate, weighted
by that rate. Severity and trigger are fixed to the evaluation defaults (moderate, 5 s),
the setting the oracle measured.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from rene.envs.scenarios import TRAINING_RAMP_ENDS_M

KEYS = ["traffic_density", "delay_ms", "packet_loss", "disturbance", "ramp_end_m"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", default="results/raw/ext/oracle-dev")
    parser.add_argument("--output", default="configs/curriculum/decision_critical.json")
    args = parser.parse_args()
    runs = sorted(Path(args.oracle).glob("oracle-*"))
    if not runs:
        raise SystemExit(f"no oracle run under {args.oracle}")
    run = runs[-1]
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    if any(seed <= 1005 and seed >= 1001 for seed in summary.get("seeds", [])):
        raise SystemExit("curriculum must not be built from test seeds 1001-1005")
    rows = pd.read_csv(run / "oracle.csv")
    if not set(rows.ramp_end_m.unique()) <= set(TRAINING_RAMP_ENDS_M):
        raise SystemExit("curriculum oracle must use training ramps only")
    rows["headroom"] = (rows.oracle_all_rank > rows.base_rank).astype(float)
    rates = rows.groupby(KEYS).headroom.agg(["mean", "size"]).reset_index()
    rates = rates[rates["mean"] > 0].sort_values("mean", ascending=False)
    conditions = [
        {
            "condition": {
                "traffic_density": r.traffic_density,
                "communication_delay_ms": float(r.delay_ms),
                "packet_loss": float(r.packet_loss),
                "disturbance_type": r.disturbance,
                "ramp_end_m": float(r.ramp_end_m),
                "disturbance_severity": "moderate",
                "disturbance_trigger_s": 5.0,
            },
            "weight": round(float(r["mean"]), 4),
            "headroom_rate": round(float(r["mean"]), 4),
            "scenarios": int(r["size"]),
        }
        for r in rates.itertuples()
    ]
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({
        "label": "post-freeze extension, exploratory (E1 curriculum)",
        "source_oracle_run": str(run).replace("\\", "/"),
        "seeds": summary.get("seeds"),
        "overall_headroom_rate": round(float(rows.headroom.mean()), 4),
        "conditions": conditions,
    }, indent=2), encoding="utf-8")
    print(f"{len(conditions)} decision-critical conditions of "
          f"{rows.groupby(KEYS).ngroups}; headroom {rows.headroom.mean():.1%}")
    print(out.resolve())


if __name__ == "__main__":
    main()

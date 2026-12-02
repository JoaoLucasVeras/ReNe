"""Offline one-change oracle: was there room to beat never-cancel?

For every frozen test scenario, the never-cancel (B1) trajectory is replayed. At each
decision step where the agreement is still active, the full simulator is copied and every
alternative the manager could have taken there (cancel, or a feasible +/-1 s timing
revision) is applied once, after which the copy continues exactly like never-cancel. The
best outcome over all of these single changes is the scenario's oracle outcome.

This is an analysis tool only. It uses the true future (simulator copies) and must never
be used as a manager input. It does not modify src/, so the source fingerprint of the
frozen evaluation is unchanged.

Outcome ranks (higher is better): 0 collision or ramp-end violation, 1 no merge,
2 merged on its own after cancelling (fallback), 3 merged through the agreement.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from copy import deepcopy
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

import rene  # noqa: F401
from rene.agreements.state import AgreementState, ManagerAction
from rene.envs.merge_lifecycle_env import MergeLifecycleEnv
from rene.evaluation.manifest import build_manifest, reset_options
from rene.utils.configuration import load_yaml
from rene.utils.provenance import source_fingerprint

ACTIVE = {AgreementState.ACCEPTED, AgreementState.EXECUTING, AgreementState.RENEGOTIATING}
FAMILY = {
    ManagerAction.CANCEL: "cancel",
    ManagerAction.RENEGOTIATE_DELAY: "timing",
    ManagerAction.RENEGOTIATE_ADVANCE: "timing",
}
# Every other action the environment unmasks (for example an extension action) is
# tried too and reported under "other".


def family(action: ManagerAction) -> str:
    return FAMILY.get(action, "other")


MODE_NAME = {0: "unsafe", 1: "no_merge", 2: "fallback", 3: "agreement"}

_BASE_CONFIG: dict = {}


def outcome_rank(metrics: dict) -> int:
    if metrics["collision"] or metrics["ramp_end_violation"]:
        return 0
    if not metrics["completed_merge"]:
        return 1
    return 3 if metrics["completion_mode"] == "agreement" else 2


def finish(sim: MergeLifecycleEnv, first_action: int) -> dict:
    """Apply one action, then continue like never-cancel until the episode ends."""
    _, _, terminated, truncated, info = sim.step(int(first_action))
    while not (terminated or truncated):
        _, _, terminated, truncated, info = sim.step(int(ManagerAction.CONTINUE))
    return info["episode_metrics"]


def _init(base_config: dict) -> None:
    global _BASE_CONFIG
    _BASE_CONFIG = base_config


def run_scenario(scenario: dict) -> dict:
    env = MergeLifecycleEnv(config=_BASE_CONFIG)
    env.reset(seed=scenario["seed"], options=reset_options(scenario))
    best = {key: (-1, None, None) for key in ("all", "cancel", "timing", "other")}
    decisions = alternatives = unsafe_alternatives = 0
    step = 0
    done = False
    info: dict = {}
    while not done:
        if env.agreement.state in ACTIVE and not env.canceled:
            decisions += 1
            mask = env.action_masks()
            for index, allowed in enumerate(mask):
                action = ManagerAction(index)
                if not allowed or action == ManagerAction.CONTINUE:
                    continue
                rank = outcome_rank(finish(deepcopy(env), action))
                alternatives += 1
                unsafe_alternatives += rank == 0
                for key in ("all", family(action)):
                    if rank > best[key][0]:
                        best[key] = (rank, action.name, step)
        _, _, terminated, truncated, info = env.step(int(ManagerAction.CONTINUE))
        done = terminated or truncated
        step += 1
    base_rank = outcome_rank(info["episode_metrics"])
    row = {
        "scenario_id": scenario["scenario_id"],
        "seed": scenario["seed"],
        "traffic_density": scenario["traffic_density"],
        "delay_ms": scenario["communication_delay_ms"],
        "packet_loss": scenario["packet_loss"],
        "disturbance": scenario["disturbance_type"],
        "ramp_end_m": scenario.get("ramp_end_m"),
        "ramp_role": scenario.get("ramp_role"),
        "decisions": decisions,
        "alternatives": alternatives,
        "unsafe_alternatives": unsafe_alternatives,
        "base_rank": base_rank,
        "base_mode": MODE_NAME[base_rank],
    }
    for key, (rank, action, at_step) in best.items():
        # The oracle may always keep never-cancel's own outcome.
        oracle = max(rank, base_rank)
        row[f"oracle_{key}_rank"] = oracle
        row[f"oracle_{key}_mode"] = MODE_NAME[oracle]
        row[f"oracle_{key}_action"] = action if rank > base_rank else "CONTINUE"
        row[f"oracle_{key}_step"] = at_step if rank > base_rank else None
    return row


def check_determinism(base_config: dict, scenarios: list[dict]) -> None:
    """A copied simulator that continues must reproduce the original episode."""
    for scenario in scenarios:
        env = MergeLifecycleEnv(config=base_config)
        env.reset(seed=scenario["seed"], options=reset_options(scenario))
        copy = deepcopy(env)
        a = finish(env, ManagerAction.CONTINUE)
        b = finish(copy, ManagerAction.CONTINUE)
        keys = ("completed_merge", "completion_mode", "collision", "merge_completion_time_s")
        if any(a[k] != b[k] for k in keys):
            raise SystemExit(f"copy is not deterministic for {scenario['scenario_id']}")


def summarize(rows: pd.DataFrame, final_dir: Path | None) -> dict:
    def rates(frame: pd.DataFrame) -> dict:
        out = {
            "episodes": int(len(frame)),
            "never_cancel_merge": float((frame.base_rank >= 2).mean()),
            "never_cancel_deal": float((frame.base_rank == 3).mean()),
        }
        for key in ("all", "cancel", "timing", "other"):
            out[f"oracle_{key}_merge"] = float((frame[f"oracle_{key}_rank"] >= 2).mean())
            out[f"oracle_{key}_deal"] = float((frame[f"oracle_{key}_rank"] == 3).mean())
        out["scenarios_with_headroom"] = float((frame.oracle_all_rank > frame.base_rank).mean())
        out["unsafe_alternative_share"] = float(
            frame.unsafe_alternatives.sum() / max(frame.alternatives.sum(), 1)
        )
        return out

    report = {
        "scope": "one-change oracle over never-cancel; synthetic simulator; offline only",
        "overall": rates(rows),
        "by_disturbance": {k: rates(g) for k, g in rows.groupby("disturbance")},
        "by_ramp_end_m": {str(k): rates(g) for k, g in rows.groupby("ramp_end_m")},
    }
    if final_dir is not None:
        # Only the frozen final runs (19 Nov), not older development runs in the same folder.
        frames = [pd.read_csv(p) for p in final_dir.glob("*20261119*/episodes.csv")]
        final = pd.concat(frames, ignore_index=True)
        final = final[final.scenario_id.isin(rows.scenario_id)]
        final["deal"] = (final.completion_mode == "agreement").astype(float)
        final["merge"] = final.completed_merge.astype(float)
        report["managers_same_scenarios"] = {
            name: {"merge": float(g["merge"].mean()), "deal": float(g["deal"].mean()),
                   "rows": int(len(g))}
            for name, g in final.groupby("manager")
        }
        one_shot = final[final.manager == "one_shot"].set_index("scenario_id")
        if len(one_shot):
            joined = rows.set_index("scenario_id").join(one_shot[["merge", "deal"]])
            report["never_cancel_reproduces_frozen_b1"] = bool(
                ((joined.base_rank >= 2) == (joined["merge"] > 0)).all()
                and ((joined.base_rank == 3) == (joined["deal"] > 0)).all()
            )
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/experiments/final_eval.yaml")
    parser.add_argument("--ramps", default="260,270,280,290,300,320",
                        help="comma-separated ramp lengths (decision-window ramps by default)")
    parser.add_argument("--seeds", default="",
                        help="comma-separated seeds (default: the frozen test seeds 1001-1005)")
    parser.add_argument("--env-overrides", default="",
                        help="YAML file whose 'environment' keys override the evaluation config")
    parser.add_argument("--limit", type=int, help="first N scenarios only (timing runs)")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--output", default="results/raw/oracle")
    parser.add_argument("--final", default="results/raw/final",
                        help="frozen final results to compare against ('' to skip)")
    args = parser.parse_args()

    run = load_yaml(args.config)
    env_data = load_yaml(run["env_config"])
    base = dict(env_data.get("environment", {}))
    if args.env_overrides:
        base.update(load_yaml(args.env_overrides).get("environment", {}))
    seeds = ([int(x) for x in args.seeds.split(",")] if args.seeds
             else list(run["experiment"]["seeds"]))
    manifest = build_manifest(env_data.get("grid", {}), seeds)
    ramps = {float(r) for r in args.ramps.split(",")}
    manifest = [s for s in manifest if s.get("ramp_end_m") in ramps]
    if args.limit:
        # Seeded shuffle, not a fixed stride: a stride that divides the condition count
        # picks the same condition (e.g. one disturbance) every time.
        manifest = random.Random(2026).sample(manifest, min(args.limit, len(manifest)))

    check_determinism(base, manifest[:3])
    started = time.perf_counter()
    with Pool(args.workers, initializer=_init, initargs=(base,)) as pool:
        rows = list(pool.imap_unordered(run_scenario, manifest, chunksize=4))
    elapsed = time.perf_counter() - started

    frame = pd.DataFrame(rows).sort_values("scenario_id")
    tag = "sample" if args.limit else "full"
    out = Path(args.output) / f"oracle-{tag}-{time.strftime('%Y%m%dT%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "oracle.csv", index=False)
    report = summarize(frame, Path(args.final) if args.final else None)
    report.update(
        elapsed_s=round(elapsed, 1),
        seconds_per_episode=round(elapsed / max(len(frame), 1), 3),
        workers=args.workers,
        ramps=sorted(ramps),
        seeds=seeds,
        env_overrides=args.env_overrides or None,
        source_fingerprint=source_fingerprint(),
    )
    (out / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    o = report["overall"]
    print(f"{len(frame)} episodes in {elapsed:.0f} s ({report['seconds_per_episode']} s/episode,"
          f" {args.workers} workers)")
    print(f"never-cancel  merge {o['never_cancel_merge']:.1%}  deal {o['never_cancel_deal']:.1%}")
    for key in ("all", "cancel", "timing", "other"):
        print(f"oracle {key:6} merge {o[f'oracle_{key}_merge']:.1%}"
              f"  deal {o[f'oracle_{key}_deal']:.1%}")
    print(f"scenarios with headroom {o['scenarios_with_headroom']:.1%}")
    if "never_cancel_reproduces_frozen_b1" in report:
        print("matches frozen B1:", report["never_cancel_reproduces_frozen_b1"])
    print(out.resolve())


if __name__ == "__main__":
    main()

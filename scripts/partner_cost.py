"""Measure what holding an agreement costs the partners (extension, analysis only).

Re-runs frozen managers on the frozen test scenarios and records, per episode, how much
the cooperating rear peer and the non-connected follower behind it had to give up. The
simulator is observed through a read-only wrapper around ``_advance_vehicles``; no
dynamics, rewards or manager inputs change and src/ is not modified. Each re-run is
checked against the frozen episodes.csv so a mismatch is reported, not hidden.

Per-episode measures:
  rear_yield_s         time the rear peer spent yielding for the agreement
  wasted_yield_s       the same, in episodes that did not end in an agreement merge
  rear_speed_shed_mps  total speed the rear peer shed (sum of decelerations x dt)
  rear_min_speed_mps   lowest rear-peer speed
  follower_speed_shed_mps / follower_min_speed_mps  the same for the follower
  rear_hard_brake_s    time the rear peer braked harder than --hard-brake m/s^2
"""

from __future__ import annotations

import argparse
import json
import random
import time
from multiprocessing import Pool
from pathlib import Path

import gymnasium as gym
import pandas as pd

import rene  # noqa: F401
from rene.envs.merge_lifecycle_env import MergeLifecycleEnv
from rene.evaluation.manifest import build_manifest, reset_options
from rene.policies.rule_based import make_manager
from rene.utils.configuration import load_yaml
from rene.utils.provenance import source_fingerprint

FROZEN_GLOB = "*20261119*/episodes.csv"
_STATE: dict = {}


def _instrument(hard_brake: float) -> None:
    original = MergeLifecycleEnv._advance_vehicles

    def advance(self, dt_s=None):
        dt = self.config["dt_s"] if dt_s is None else dt_s
        log = self.__dict__.setdefault("_partner_log", _empty_log())
        cooperating = self._rear_cooperating()
        rear_before = self.rear_speed_mps
        follower_before = self.follower_speed_mps if self.follower_x_m is not None else None
        original(self, dt_s)
        shed = max(rear_before - self.rear_speed_mps, 0.0)
        log["rear_yield_s"] += dt if cooperating else 0.0
        log["rear_speed_shed_mps"] += shed
        log["rear_min_speed_mps"] = min(log["rear_min_speed_mps"], self.rear_speed_mps)
        log["rear_hard_brake_s"] += dt if dt > 0 and shed / dt > hard_brake else 0.0
        if follower_before is not None:
            log["follower_speed_shed_mps"] += max(follower_before - self.follower_speed_mps, 0.0)
            log["follower_min_speed_mps"] = min(
                log["follower_min_speed_mps"], self.follower_speed_mps
            )

    MergeLifecycleEnv._advance_vehicles = advance


def _empty_log() -> dict:
    return {
        "rear_yield_s": 0.0,
        "rear_speed_shed_mps": 0.0,
        "rear_min_speed_mps": float("inf"),
        "rear_hard_brake_s": 0.0,
        "follower_speed_shed_mps": 0.0,
        "follower_min_speed_mps": float("inf"),
    }


def _load_learned(model_path: str, base: dict):
    import torch
    from sb3_contrib import MaskablePPO
    from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize

    # One thread per worker process: the policy is tiny and processes already run in parallel.
    torch.set_num_threads(1)
    model = MaskablePPO.load(model_path, device="cpu")
    dummy = DummyVecEnv([lambda: gym.make("ReNeMergeLifecycle-v0", config=base)])
    normalizer = VecNormalize.load(str(Path(model_path).with_name("vec_normalize.pkl")), dummy)
    normalizer.training = False
    normalizer.norm_reward = False
    return model, normalizer


def _init(base: dict, manager: str, model: str | None, hard_brake: float) -> None:
    _instrument(hard_brake)
    _STATE.update(base=base, manager=manager)
    if model:
        _STATE["learned"] = _load_learned(model, base)
    else:
        _STATE["policy"] = make_manager(manager)


def run_scenario(scenario: dict) -> dict:
    env = MergeLifecycleEnv(config=_STATE["base"])
    obs, info = env.reset(seed=scenario["seed"], options=reset_options(scenario))
    env._partner_log = _empty_log()
    done = False
    while not done:
        if "learned" in _STATE:
            model, normalizer = _STATE["learned"]
            action, _ = model.predict(
                normalizer.normalize_obs(obs), deterministic=True, action_masks=env.action_masks()
            )
            selected = int(action)
        else:
            selected = int(_STATE["policy"].act(obs, info))
        obs, _, terminated, truncated, info = env.step(selected)
        done = terminated or truncated
    metrics = info["episode_metrics"]
    log = env._partner_log
    deal = metrics["completion_mode"] == "agreement" and metrics["completed_merge"]
    return {
        "scenario_id": scenario["scenario_id"],
        "disturbance": scenario["disturbance_type"],
        "ramp_end_m": scenario.get("ramp_end_m"),
        "completed_merge": bool(metrics["completed_merge"]),
        "completion_mode": metrics["completion_mode"],
        "canceled": bool(metrics["canceled"]),
        "collision": bool(metrics["collision"]),
        "shield_overrides": metrics["shield_overrides"],
        "near_collision": bool(metrics["near_collision"]),
        "min_ttc_s": metrics["min_ttc_s"],
        "total_reward": metrics["total_reward"],
        **log,
        "wasted_yield_s": 0.0 if deal else log["rear_yield_s"],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manager", required=True,
                        help="one_shot, paper_cancel_merge_adapted, matched_heuristic or learned")
    parser.add_argument("--model", help="model.zip for --manager learned")
    parser.add_argument("--config", default="configs/experiments/final_eval.yaml")
    parser.add_argument("--ramps", default="", help="comma-separated ramp lengths (default all)")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--hard-brake", type=float, default=1.5)
    parser.add_argument("--output", default="results/raw/partner_cost")
    parser.add_argument("--final", default="results/raw/final")
    parser.add_argument("--env-overrides", default="",
                        help="YAML whose 'environment' keys override the evaluation config; "
                             "outcomes are then expected to differ from the frozen run")
    args = parser.parse_args()
    if args.manager == "learned" and not args.model:
        parser.error("--model is required for a learned manager")

    run = load_yaml(args.config)
    env_data = load_yaml(run["env_config"])
    base = dict(env_data.get("environment", {}))
    if args.env_overrides:
        base.update(load_yaml(args.env_overrides).get("environment", {}))
    manifest = build_manifest(env_data.get("grid", {}), list(run["experiment"]["seeds"]))
    if args.ramps:
        ramps = {float(r) for r in args.ramps.split(",")}
        manifest = [s for s in manifest if s.get("ramp_end_m") in ramps]
    if args.limit:
        # Seeded shuffle, not a fixed stride: a stride that divides the condition count
        # picks the same condition (e.g. one disturbance) every time.
        manifest = random.Random(2026).sample(manifest, min(args.limit, len(manifest)))

    started = time.perf_counter()
    with Pool(args.workers, initializer=_init,
              initargs=(base, args.manager, args.model, args.hard_brake)) as pool:
        rows = list(pool.imap_unordered(run_scenario, manifest, chunksize=8))
    elapsed = time.perf_counter() - started
    frame = pd.DataFrame(rows).sort_values("scenario_id")
    training_seed = -1
    if args.model:
        training_seed = json.loads(Path(args.model).with_name("metadata.json")
                                   .read_text(encoding="utf-8"))["seed"]
    frame.insert(0, "manager", args.manager)
    frame.insert(1, "training_seed", training_seed)

    # Reproduction check against the frozen final evaluation.
    frozen = pd.concat([pd.read_csv(p) for p in Path(args.final).glob(FROZEN_GLOB)])
    frozen = frozen[(frozen.manager == args.manager) & (frozen.training_seed == training_seed)]
    joined = frame.merge(frozen[["scenario_id", "completed_merge", "completion_mode",
                                 "total_reward"]],
                         on="scenario_id", suffixes=("", "_frozen"))
    mismatches = int(((joined.completed_merge != joined.completed_merge_frozen.astype(bool))
                      | (joined.completion_mode != joined.completion_mode_frozen)).sum())

    name = args.manager if training_seed < 0 else f"learned-seed-{training_seed}"
    tag = ("sample" if args.limit else "full") + ("-override" if args.env_overrides else "")
    out = Path(args.output) / f"{name}-{tag}-{time.strftime('%Y%m%dT%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out / "partner_cost.csv", index=False)
    check = {"rows": len(frame), "matched_frozen_rows": len(joined),
             "outcome_mismatches": mismatches, "elapsed_s": round(elapsed, 1),
             "reward_mismatches": int(((joined.total_reward - joined.total_reward_frozen).abs()
                                         > 1e-6).sum()),
             "env_overrides": args.env_overrides or None,
             "source_fingerprint": source_fingerprint()}
    if args.env_overrides:
        # A changed world is not a reproduction; report the differences as a transfer check.
        check["outcome_differences_vs_frozen"] = check.pop("outcome_mismatches")
        check["reward_differences_vs_frozen"] = check.pop("reward_mismatches")
        check["reproduction_check"] = "not_applicable_env_overrides"
    (out / "reproduction_check.json").write_text(json.dumps(check, indent=2), encoding="utf-8")
    cols = ["rear_yield_s", "wasted_yield_s", "rear_speed_shed_mps", "rear_hard_brake_s",
            "follower_speed_shed_mps", "shield_overrides"]
    print(frame[cols].mean().round(3).to_string())
    print(check)
    print(out.resolve())


if __name__ == "__main__":
    main()

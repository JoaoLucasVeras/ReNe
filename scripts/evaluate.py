"""Evaluate one manager across seeded scenarios.

``--workers N`` (extension, December 2026) splits the same manifest across N processes;
every episode is still reset from its own manifest row, and rows are written in manifest
order, so the output is identical to the single-process run.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import gymnasium as gym
from sb3_contrib import MaskablePPO
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import DummyVecEnv, VecNormalize

import rene  # noqa: F401
from rene.envs.manager_inputs import input_version_for
from rene.evaluation.manifest import build_manifest, reset_options
from rene.metrics.counterfactual import cancellation_snapshot, evaluate_retention
from rene.policies.rule_based import make_manager
from rene.utils.configuration import load_yaml
from rene.utils.logging import make_run_dir, save_rows
from rene.utils.provenance import source_fingerprint

_STATE: dict = {}


def _setup(base: dict, manager_name: str, model_path: str | None, metadata: dict | None):
    """Build the policy for one process (main or worker)."""
    import torch

    torch.set_num_threads(1)
    learned = normalizer = None
    if model_path:
        algo_cls = MaskablePPO if metadata.get("algorithm", "ppo") == "maskable_ppo" else PPO
        learned = algo_cls.load(model_path, device="cpu")
        normalization_path = Path(model_path).with_name("vec_normalize.pkl")
        if normalization_path.exists():
            dummy = DummyVecEnv([lambda: gym.make("ReNeMergeLifecycle-v0", config=base)])
            normalizer = VecNormalize.load(normalization_path, dummy)
            normalizer.training = False
            normalizer.norm_reward = False
    _STATE.update(
        base=base,
        manager_name=manager_name,
        learned=learned,
        normalizer=normalizer,
        manager=None if learned else make_manager(manager_name),
        training_seed=metadata["seed"] if learned else -1,
        fingerprint=source_fingerprint(),
        env=gym.make("ReNeMergeLifecycle-v0", config=base),
    )


def run_scenario(scenario: dict) -> dict:
    env, learned, normalizer = _STATE["env"], _STATE["learned"], _STATE["normalizer"]
    base = _STATE["base"]
    obs, info = env.reset(seed=scenario["seed"], options=reset_options(scenario))
    done = False
    snapshot = None
    while not done:
        if learned:
            policy_obs = normalizer.normalize_obs(obs) if normalizer else obs
            if isinstance(learned, MaskablePPO):
                action, _ = learned.predict(
                    policy_obs,
                    deterministic=True,
                    action_masks=env.unwrapped.action_masks(),
                )
            else:
                action, _ = learned.predict(policy_obs, deterministic=True)
            selected = int(action)
        else:
            selected = int(_STATE["manager"].act(obs, info))
        if snapshot is None:
            snapshot = cancellation_snapshot(env.unwrapped, selected)
        obs, _, terminated, truncated, info = env.step(selected)
        done = terminated or truncated
    row = dict(info["episode_metrics"])
    row.update(
        source_fingerprint=_STATE["fingerprint"],
        scenario_id=scenario["scenario_id"],
        manager=_STATE["manager_name"],
        training_seed=_STATE["training_seed"],
        traffic_density=scenario["traffic_density"],
        delay_ms=scenario["communication_delay_ms"],
        packet_loss=scenario["packet_loss"],
        disturbance=scenario["disturbance_type"],
        ramp_end_m=scenario.get("ramp_end_m", base.get("ramp_end_m", 240.0)),
        ramp_role=scenario.get("ramp_role", "unlisted"),
    )
    row.update(evaluate_retention(snapshot))
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/experiments/final_eval.yaml")
    parser.add_argument("--manager", required=True)
    parser.add_argument("--model")
    parser.add_argument("--episodes", type=int)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.manager == "learned" and not args.model:
        parser.error("--model is required for a learned manager")
    run = load_yaml(args.config)
    exp = run["experiment"]
    env_data = load_yaml(run["env_config"])
    grid = env_data.get("grid", {})
    base = env_data.get("environment", {})
    episode_budget = args.episodes or int(exp["episodes"])
    seeds = list(exp.get("seeds", [1001]))
    manifest = build_manifest(grid, seeds)
    if episode_budget > len(manifest):
        parser.error("episode budget exceeds the unique condition/seed manifest")
    manifest = manifest[:episode_budget]
    # Learned runs are named by checkpoint folder so parallel seeds never collide.
    prefix = args.manager
    if args.manager == "learned":
        prefix = f"learned-{Path(args.model).parent.name}"
    fingerprint = source_fingerprint()
    metadata = None
    if args.manager == "learned":
        metadata_path = Path(args.model).with_name("metadata.json")
        if not metadata_path.exists():
            parser.error(
                "checkpoint metadata.json missing; old checkpoints require explicit migration"
            )
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if (
            metadata.get("input_version") != input_version_for(base)
            or metadata.get("source_fingerprint") != fingerprint
        ):
            parser.error("checkpoint input/source provenance does not match this evaluation")
        if not Path(args.model).with_name("vec_normalize.pkl").exists():
            parser.error("trained VecNormalize statistics are required")
    output = make_run_dir(exp["output_dir"], prefix)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    model_path = args.model if args.manager == "learned" else None
    if args.workers > 1:
        with Pool(args.workers, initializer=_setup,
                  initargs=(base, args.manager, model_path, metadata)) as pool:
            rows = list(pool.imap(run_scenario, manifest, chunksize=8))
    else:
        _setup(base, args.manager, model_path, metadata)
        rows = [run_scenario(scenario) for scenario in manifest]
        _STATE["env"].close()
    save_rows(output / "episodes.csv", rows)
    print(f"evaluated {len(rows)} episodes")
    print(output.resolve())


if __name__ == "__main__":
    main()

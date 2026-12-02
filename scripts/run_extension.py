"""Unattended driver for the post-freeze extension (docs/EXTENSION_HANDOFF.md, sections 3-4).

Stages (each skipped when its output already exists, so the driver can be restarted):
  gate     equivalence gate with every flag off; stops the driver on any failure
  freeze2  records the source fingerprint all extension models must match
  pilot    E2 weight pilot (100k steps, w in 0/1/2/4) on development seeds
  configs  writes the E1-E6 configs with the chosen weight
  oracle   per-world oracle gate on development seeds (E3-E6)
  train    trains surviving variants (priority E6, E4, E2, E3, E1, E5), 3 seeds each,
           evaluating rules and models on the test grid in the background
  report   final_report per variant, test-seed oracle per trained world

Everything is logged to results/raw/ext/driver.log and results/raw/ext/driver_state.json.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "results" / "raw" / "ext"
LOG = EXT / "driver.log"
STATE_FILE = EXT / "driver_state.json"
PY = sys.executable
DEV_SEEDS = "2001,2002,2003,2004,2005,2006,2007,2008,2009,2010"
TRAIN_RAMPS = "260,270,290,300"
PRIORITY = ["E6", "E4", "E2", "E3", "E1", "E5"]
GATED = {"E3", "E4", "E5", "E6"}
GATE_POINTS = 0.03
BASELINES = ["one_shot", "paper_cancel_merge_adapted", "matched_heuristic"]


def log(message: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def env() -> dict:
    return {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONUNBUFFERED": "1"}


def run(args: list[str], name: str) -> str:
    """Run a step in the foreground; return its last output line (usually a path)."""
    log(f"start {name}: {' '.join(args)}")
    started = time.time()
    out_path = EXT / "logs" / f"{name}.log"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        process = subprocess.Popen([PY, *args], cwd=ROOT, env=env(), stdout=handle,
                                   stderr=subprocess.STDOUT)
        while process.poll() is None:
            BG.pump()
            time.sleep(10)
    lines = out_path.read_text(encoding="utf-8").strip().splitlines()
    if process.returncode != 0:
        log(f"FAILED {name} (exit {process.returncode}); see {out_path}")
        raise SystemExit(f"step {name} failed")
    log(f"done {name} in {time.time() - started:.0f} s")
    return lines[-1] if lines else ""


class Background:
    """Queue of background jobs (evaluations), at most `limit` running at once.

    submit() never blocks; pump() starts queued jobs and reaps finished ones. The
    foreground run() pumps while it waits, so evaluation overlaps training.
    """

    def __init__(self, limit: int):
        self.limit, self.jobs, self.pending = limit, [], []

    def submit(self, args: list[str], name: str) -> None:
        self.pending.append((args, name))
        log(f"queued (bg) {name}")
        self.pump()

    def pump(self) -> None:
        alive = []
        for process, name, handle, started in self.jobs:
            if process.poll() is None:
                alive.append((process, name, handle, started))
                continue
            handle.close()
            status = "done" if process.returncode == 0 else f"FAILED exit {process.returncode}"
            log(f"{status} (bg) {name} in {time.time() - started:.0f} s")
        self.jobs = alive
        while self.pending and len(self.jobs) < self.limit:
            args, name = self.pending.pop(0)
            out_path = EXT / "logs" / f"{name.replace('/', '-')}.log"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            handle = out_path.open("w", encoding="utf-8")
            log(f"start (bg) {name}")
            process = subprocess.Popen([PY, *args], cwd=ROOT, env=env(), stdout=handle,
                                       stderr=subprocess.STDOUT)
            self.jobs.append((process, name, handle, time.time()))

    def names(self) -> set[str]:
        return {job[1] for job in self.jobs} | {name for _, name in self.pending}

    def drain(self) -> None:
        while self.jobs or self.pending:
            self.pump()
            time.sleep(20)


BG = Background(limit=1)

def fingerprint() -> str:
    code = "from rene.utils.provenance import source_fingerprint as f; print(f())"
    return subprocess.run([PY, "-c", code], cwd=ROOT, env=env(), capture_output=True,
                          text=True, check=True).stdout.strip()


def finished(pattern: str) -> bool:
    """True when a background job left its final output (written only on success)."""
    return bool(glob.glob(str(ROOT / pattern)))


def latest(pattern: str) -> Path | None:
    found = sorted(glob.glob(str(ROOT / pattern)))
    return Path(found[-1]) if found else None


# --------------------------------------------------------------------------- stages


def stage_gate(state: dict, workers: int) -> None:
    if state.get("gate", {}).get("passed"):
        return
    gate = {"fingerprint": fingerprint(), "checks": {}}
    run(["-m", "pytest", "-q"], "gate-pytest")
    gate["checks"]["pytest"] = "passed"
    out = EXT / "gate"
    for manager in BASELINES:
        path = run(["scripts/partner_cost.py", "--manager", manager, "--workers", str(workers),
                    "--output", str(out)], f"gate-{manager}")
        gate["checks"][manager] = json.loads(
            (Path(path) / "reproduction_check.json").read_text(encoding="utf-8"))
    for seed in range(1, 6):
        path = run(["scripts/partner_cost.py", "--manager", "learned", "--model",
                    f"models/ppo_final/seed-{seed}/model.zip", "--limit", "1920",
                    "--workers", str(workers), "--output", str(out)], f"gate-learned-{seed}")
        gate["checks"][f"learned-{seed}"] = json.loads(
            (Path(path) / "reproduction_check.json").read_text(encoding="utf-8"))
    run(["scripts/oracle_headroom.py", "--limit", "300", "--workers", str(workers),
         "--output", str(out / "oracle")], "gate-oracle")
    summary = json.loads((latest("results/raw/ext/gate/oracle/oracle-*") / "summary.json")
                         .read_text(encoding="utf-8"))
    gate["checks"]["oracle_reproduces_b1"] = summary.get("never_cancel_reproduces_frozen_b1")
    failures = [k for k, v in gate["checks"].items()
                if isinstance(v, dict) and (v["outcome_mismatches"] or v["reward_mismatches"])]
    if gate["checks"]["oracle_reproduces_b1"] is not True:
        failures.append("oracle_reproduces_b1")
    gate["passed"] = not failures
    gate["failures"] = failures
    state["gate"] = gate
    save_state(state)
    (EXT / "equivalence_gate.json").write_text(json.dumps(gate, indent=2), encoding="utf-8")
    if failures:
        log(f"EQUIVALENCE GATE FAILED: {failures}. Stopping; fix the code, do not loosen.")
        raise SystemExit(2)
    log("equivalence gate passed")


def stage_freeze2(state: dict) -> None:
    current = fingerprint()
    if "freeze2" not in state:
        state["freeze2"] = {"fingerprint": current, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
        save_state(state)
        (EXT / "freeze2.json").write_text(json.dumps(state["freeze2"], indent=2), "utf-8")
        log(f"Freeze 2 recorded: {current}")
    elif state["freeze2"]["fingerprint"] != current:
        log("src/ changed after Freeze 2; stopping (extension models would not match)")
        raise SystemExit(3)


def dev_eval_config(name: str, env_config: str, seeds: list[int]) -> Path:
    path = EXT / "configs" / f"{name}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "experiment": {"episodes": 768 * len(seeds), "seeds": seeds,
                       "output_dir": f"results/raw/ext/dev/{name}"},
        "env_config": env_config,
    }), encoding="utf-8")
    return path


def stage_pilot(state: dict, workers: int) -> None:
    if "weight" in state:
        return
    results = {}
    for weight in (0, 1, 2, 4):
        env_path = EXT / "configs" / f"pilot_w{weight}.yaml"
        env_path.parent.mkdir(parents=True, exist_ok=True)
        base = yaml.safe_load((ROOT / "configs/env/default.yaml").read_text(encoding="utf-8"))
        base["environment"]["partner_cost_weight"] = float(weight)
        env_path.write_text(yaml.safe_dump(base), encoding="utf-8")
        dev_env = yaml.safe_load((ROOT / "configs/env/evaluation_dev.yaml").read_text("utf-8"))
        dev_env["environment"]["partner_cost_weight"] = float(weight)
        dev_env_path = EXT / "configs" / f"pilot_dev_env_w{weight}.yaml"
        dev_env_path.write_text(yaml.safe_dump(dev_env), encoding="utf-8")
        train_path = EXT / "configs" / f"pilot_train_w{weight}.yaml"
        train = yaml.safe_load((ROOT / "configs/experiments/train_final.yaml").read_text("utf-8"))
        train["experiment"].update(total_timesteps=100_000,
                                   output_dir=f"models/ppo_ext/pilot_E2_w{weight}")
        train["env_config"] = str(env_path.relative_to(ROOT)).replace("\\", "/")
        train_path.write_text(yaml.safe_dump(train), encoding="utf-8")
        model = ROOT / f"models/ppo_ext/pilot_E2_w{weight}/seed-1/model.zip"
        if not model.exists():
            run(["scripts/train.py", "--config", str(train_path), "--seed", "1",
                 "--acknowledge-unvalidated-simulator"], f"pilot-train-w{weight}")
        config = dev_eval_config(f"pilot_w{weight}",
                                 str(dev_env_path.relative_to(ROOT)).replace("\\", "/"),
                                 [2001, 2002, 2003])
        path = run(["scripts/evaluate.py", "--config", str(config), "--manager", "learned",
                    "--model", str(model), "--workers", str(workers)], f"pilot-eval-w{weight}")
        rows = pd.read_csv(Path(path) / "episodes.csv")
        results[weight] = {
            "cancel_rate": float(rows.canceled.mean()),
            "deal_rate": float((rows.completion_mode == "agreement").mean()),
            "merge_rate": float(rows.completed_merge.mean()),
            "wasted_yield_s": float(rows.wasted_yield_s.mean()),
        }
        log(f"pilot w={weight}: {results[weight]}")
    base_cancel = results[0]["cancel_rate"]
    chosen = next((w for w in (1, 2, 4)
                   if abs(results[w]["cancel_rate"] - base_cancel) >= 0.02), None)
    rule = "smallest w moving PPO's cancel rate by >= 2 points vs w=0 (dev seeds 2001-2003)"
    if chosen is None:
        chosen = 4
        rule += "; none did, so the largest (4) was used"
    state["weight"] = chosen
    state["pilot"] = {"results": results, "chosen_weight": chosen, "rule": rule,
                      "lambda_per_s": chosen / 20.0,
                      "lambda_note": "reward-consistent: wasted yield costs 0.5w per s in the "
                                     "episode and 0.5w per s at the end, against +20 for a merge"}
    save_state(state)
    (EXT / "e2_pilot.json").write_text(json.dumps(state["pilot"], indent=2), encoding="utf-8")
    log(f"E2 weight chosen: {chosen}")


def stage_configs(state: dict) -> None:
    if state.get("configs_written"):
        return
    run(["scripts/make_ext_configs.py", "--weight", str(state["weight"])], "configs")
    if not (ROOT / "configs/curriculum/decision_critical.json").exists():
        run(["scripts/build_curriculum.py"], "curriculum")
    state["configs_written"] = True
    save_state(state)


def stage_oracle(state: dict, workers: int, limit: int) -> None:
    gates = state.setdefault("oracle_gate", {})
    for variant in sorted(GATED):
        if variant in gates:
            continue
        out = EXT / f"oracle-dev-{variant}"
        run(["scripts/oracle_headroom.py", "--workers", str(workers), "--seeds", DEV_SEEDS,
             "--ramps", TRAIN_RAMPS, "--final=", "--limit", str(limit), "--env-overrides",
             f"configs/env/evaluation_ext_{variant}.yaml", "--output", str(out)],
            f"oracle-dev-{variant}")
        run_dir = latest(f"results/raw/ext/oracle-dev-{variant}/oracle-*")
        summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
        rows = pd.read_csv(run_dir / "oracle.csv")
        overall = summary["overall"]
        deal_gain = overall["oracle_all_deal"] - overall["never_cancel_deal"]
        merge_gain = overall["oracle_all_merge"] - overall["never_cancel_merge"]
        unsafe_gain = float((rows.base_rank == 0).mean() - (rows.oracle_all_rank == 0).mean())
        passed = max(deal_gain, merge_gain) >= GATE_POINTS or (
            variant == "E4" and unsafe_gain >= GATE_POINTS)
        gates[variant] = {"run": run_dir.name, "deal_gain": deal_gain, "merge_gain": merge_gain,
                          "unsafe_reduction": unsafe_gain, "headroom_share":
                          overall["scenarios_with_headroom"], "passed": bool(passed)}
        save_state(state)
        log(f"oracle gate {variant}: {gates[variant]}")


def evaluate_args(variant: str, manager: str, workers: int, model: str | None = None):
    args = ["scripts/evaluate.py", "--config", f"configs/experiments/eval_ext_{variant}.yaml",
            "--manager", manager, "--workers", str(workers)]
    return args + (["--model", model] if model else [])


def stage_train(state: dict, seeds: list[int], eval_workers: int, background: Background):
    done = state.setdefault("trained", {})
    evaluated = state.setdefault("evaluated", {})
    order = [v for v in PRIORITY
             if v not in GATED or state["oracle_gate"].get(v, {}).get("passed")]
    state["train_order"] = order
    state["skipped_no_headroom"] = [v for v in PRIORITY if v not in order]
    save_state(state)
    log(f"training order {order}; skipped (no headroom) {state['skipped_no_headroom']}")
    for variant in order:
        managers = list(BASELINES)
        if variant in {"E3", "E6"}:
            managers.append("matched_heuristic_yield")
        for manager in managers:
            key = f"{variant}/{manager}"
            if key not in evaluated or (evaluated[key] == "submitted" and key not in
                                        background.names() and not finished(
                                            f"results/raw/ext/{variant}/{manager}-*/episodes.csv")):
                background.submit(evaluate_args(variant, manager, eval_workers), f"eval-{key}")
                evaluated[key] = "submitted"
                save_state(state)
        for seed in seeds:
            key = f"{variant}/seed-{seed}"
            model = f"models/ppo_ext/{variant}/seed-{seed}/model.zip"
            if key not in done:
                stage_freeze2(state)
                if not (ROOT / model).exists():
                    try:
                        run(["scripts/train.py", "--config",
                             f"configs/experiments/train_ext_{variant}.yaml", "--seed",
                             str(seed), "--acknowledge-unvalidated-simulator"],
                            f"train-{variant}-{seed}")
                    except SystemExit:
                        state.setdefault("failed", []).append(key)
                        save_state(state)
                        continue
                done[key] = time.strftime("%Y-%m-%d %H:%M:%S")
                save_state(state)
            if f"{key}/eval" not in evaluated or (
                    evaluated[f"{key}/eval"] == "submitted"
                    and f"eval-{variant}-learned-{seed}" not in background.names()
                    and not finished(f"results/raw/ext/{variant}/learned-seed-{seed}-*/"
                                     "episodes.csv")):
                background.submit(evaluate_args(variant, "learned", eval_workers, model),
                                  f"eval-{variant}-learned-{seed}")
                evaluated[f"{key}/eval"] = "submitted"
                save_state(state)
        if variant == "E4" and "E4/transfer" not in evaluated:
            for seed in (1, 2, 3):
                background.submit(["scripts/partner_cost.py", "--manager", "learned", "--model",
                                   f"models/ppo_final/seed-{seed}/model.zip", "--workers",
                                   str(eval_workers), "--env-overrides",
                                   "configs/env/evaluation_ext_E4.yaml", "--output",
                                   "results/raw/ext/E4_transfer"], f"transfer-E4-{seed}")
            evaluated["E4/transfer"] = "submitted"
            save_state(state)


def stage_report(state: dict, workers: int, background: Background) -> None:
    for variant in state.get("train_order", []):
        key = f"oracle-test-{variant}"
        if key in state.get("reported", {}) and finished(
                f"results/raw/ext/{key}/oracle-*/summary.json"):
            continue
        background.submit(["scripts/oracle_headroom.py", "--workers", str(workers), "--final=",
                           "--env-overrides", f"configs/env/evaluation_ext_{variant}.yaml",
                           "--output", f"results/raw/ext/oracle-test-{variant}"], key)
        state.setdefault("reported", {})[key] = "submitted"
        save_state(state)
    background.limit = 2  # training is over; give evaluation the whole machine
    background.drain()
    summaries = ROOT / "results/summaries/ext"
    summaries.mkdir(parents=True, exist_ok=True)
    for variant in state.get("train_order", []):
        try:
            run(["scripts/final_report.py", "--input", f"results/raw/ext/{variant}", "--output",
                 f"results/summaries/ext/{variant}.json"], f"report-{variant}")
        except SystemExit:
            state.setdefault("failed", []).append(f"report-{variant}")
            save_state(state)
    log("all stages finished")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=14)
    parser.add_argument("--eval-workers", type=int, default=6)
    parser.add_argument("--oracle-limit", type=int, default=3000)
    parser.add_argument("--seeds", default="1,2,3")
    parser.add_argument("--wait-for", default="results/raw/ext/oracle-dev/oracle-*/summary.json")
    args = parser.parse_args()
    EXT.mkdir(parents=True, exist_ok=True)
    while args.wait_for and not glob.glob(str(ROOT / args.wait_for)):
        time.sleep(30)
    state = load_state()
    log("driver start")
    stage_gate(state, args.workers)
    stage_freeze2(state)
    stage_pilot(state, args.workers)
    stage_freeze2(state)
    stage_configs(state)
    stage_oracle(state, args.workers, args.oracle_limit)
    stage_train(state, [int(s) for s in args.seeds.split(",")], args.eval_workers, BG)
    stage_report(state, args.eval_workers, BG)


if __name__ == "__main__":
    main()

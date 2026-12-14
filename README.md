# ReNe: Learning When to Renegotiate in V2X Cooperative Merging

Joao Lucas Veras · CMPE 249 Intelligent Autonomous Systems, San José State University

- **Paper:** [`paper/main.pdf`](paper/main.pdf) (source: `paper/main.tex`)
- **Video:** [2-minute demo (Google Drive)](https://drive.google.com/file/d/1CWhKHuawRmdx1qfDyC7nFmWR67sVM2L7/view?usp=sharing)
- **Slides:** [`presentation/`](presentation/)

## What this is

Two connected cars can agree on a freeway merge over V2X. But the agreement can go bad before
the merge happens: the partner brakes, a human driver cuts into the gap, or messages arrive late.
ReNe asks whether a **learned** manager can decide when to **continue, cancel or renegotiate** an
accepted merge agreement better than fixed rules, without reducing safety.

We built a simulator in which only the decision maker changes. All managers share the same V2X
channel (delay 0–500 ms, loss 0–20%), predictor, safety shield and driving controller. We
compared a MaskablePPO manager with three rules on 7,680 reserved test episodes per manager.

**Main result (frozen test):**

| Manager | Merges completed | Via the agreement | Cancelled | Collisions |
|---|---:|---:|---:|---:|
| B1 never cancel | 49.06% | **41.46%** | 54.17% | 0 |
| B4 PPO (mean of 5 models) | 49.06% | 39.97% | 56.48% | 0 |
| B2 published rule (adapted from Molina-Masegosa et al. 2026) | 49.06% | 38.33% | 58.37% | 0 |
| B3 timing rule | 49.06% | 38.33% | 58.37% | 0 |

- PPO beats the published rule (+1.64 points of agreement merges, 95% CI [+0.42, +2.76]).
- It loses to never-cancel (−1.49, [−2.70, −0.38]).
- A one-change oracle explains why: only 2.8% of scenarios leave any room to beat never-cancel.
- In an exploratory extension we changed the world so the decision matters (a yield-request
  action, courteous traffic, onboard sensing). There the same learner gains **+18.3 points** of
  completed merges over every rule.

## Repository layout

```
src/rene/            simulator and managers (installable package "rene")
  envs/              on-ramp merge environment, geometry, 58-feature manager inputs
  agreements/        agreement state, V2X channel, candidates, feasibility, revision, yield request
  disturbances/      braking, cut-in (intent mismatch lives in the environment)
  prediction/        rollout predictor (completes / fails / no completion)
  safety/            shield (12 m gap, 2 s TTC, 0.8 s headway)
  policies/          rule managers B1–B3 (rule_based.py, literature_cancellation.py)
  evaluation/        test-grid manifest (conditions × ramp lengths × seeds)
  metrics/           per-episode metrics, invalidity and counterfactual accounting
configs/
  env/               default.yaml (training), evaluation*.yaml (test grids), ext_E*.yaml (extension worlds)
  agents/            ppo.yaml (MaskablePPO hyperparameters), rules.yaml
  experiments/       train_final.yaml, final_eval.yaml, train_ext_E*.yaml, eval_ext_E*.yaml, smoke
scripts/             training, evaluation, analysis and figure scripts (table below)
tests/               252 unit and regression tests (pytest)
models/ppo_final/    the five frozen PPO models (seed-1 … seed-5): model.zip, vec_normalize.pkl, metadata.json
models/ppo_ext/      extension models: E1, E2, E3, E5, E6 × seeds 1–3, plus the E2 weight pilots
results/summaries/   JSON summaries that every number in the paper is read from
results/figures/     PNG figures and comparison GIFs
paper/               LaTeX source, bibliography, vector figures and compiled PDF
presentation/        slide deck source and speaking script
docs/                protocol, freeze record, results write-ups and the project log
```

## Setup

You need Python 3.11 or newer; we used 3.12. Everything runs on CPU: in our benchmark, 8 CPU
workers trained faster than an RTX 3060 Ti.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-lock.txt
pip install -e ".[dev]"
pytest
```

On Linux or macOS, activate with `source .venv/bin/activate`. `requirements-lock.txt` pins
the exact versions we used. `pip install -e .` makes the `rene` package importable by the
scripts.

Quick check that the simulator runs (10 episodes, about 10 seconds):

```powershell
python scripts/smoke_test.py
```

## How to run

All commands run from the repository root. Each script reads a YAML config and writes to
`results/raw/…`.

### Train (frozen study)

Five models, 300,000 steps each, 8 CPU workers (`configs/experiments/train_final.yaml`).
Training refuses to start without the acknowledgement flag, which marks the run as using our own
unvalidated simulator. It also refuses to overwrite an existing model, so move the
committed models aside or change `output_dir` first.

```powershell
python scripts/train.py --config configs/experiments/train_final.yaml --seed 1 --acknowledge-unvalidated-simulator
```

Repeat for seeds 2–5.

### Evaluate (inference on the reserved test grid)

The test grid is 192 conditions × 8 ramp lengths × seeds 1001–1005, which makes 7,680 episodes per
manager (`configs/experiments/final_eval.yaml`).

```powershell
python scripts/evaluate.py --manager one_shot --workers 8
python scripts/evaluate.py --manager paper_cancel_merge_adapted --workers 8
python scripts/evaluate.py --manager matched_heuristic --workers 8
python scripts/evaluate.py --manager learned --model models/ppo_final/seed-1/model.zip --workers 8
```

Manager names in code: B1 = `one_shot`, B2 = `paper_cancel_merge_adapted`,
B3 = `matched_heuristic`, B4 = `learned`. Each run writes `episodes.csv` and `manifest.json` to
`results/raw/final/<manager>-<timestamp>/`. Add `--episodes 20` for a short trial run, but note
that it still writes into the output folder the analysis scripts read.

**Model provenance check.** `evaluate.py` only loads a model whose recorded source fingerprint
matches the current `src/` (a hash of the raw bytes of every `.py` file).

- **Extension models (`models/ppo_ext/`):** these match the committed code (`b6b4de2e…`) and
  load on a clean clone. Example:
  `python scripts/evaluate.py --config configs/experiments/eval_ext_E6.yaml --manager learned --model models/ppo_ext/E6/seed-1/model.zip`.
- **Frozen models (`models/ppo_final/`):** these record `3713ff79…`. That is the same code, but
  hashed on a checkout whose files had Windows (CRLF) line endings, so `evaluate.py` refuses
  them on a clean clone. Their test results are already in `results/summaries/final_report.json`.
  `docs/EXTENSION_RESULTS.md` ("Provenance note") explains the mismatch.
- **Line endings:** `.gitattributes` keeps `src/` in LF. If your fingerprint differs, check
  `src/` out again.

### Analyse

```powershell
python scripts/final_report.py --input results/raw/final --output results/summaries/final_report.json
python scripts/oracle_headroom.py --workers 8
python scripts/partner_cost.py --manager one_shot --workers 8
python scripts/extension_report.py
python scripts/decision_critical.py
python scripts/paper_figures.py
```

`final_report.py` computes the rates and the paired hierarchical bootstrap: 1,000 draws that
resample both PPO models and scenarios. `paper_figures.py` rebuilds the paper's vector figures
from the JSON summaries alone, so it runs on a fresh clone.

### Extension (post-freeze, exploratory)

`scripts/run_extension.py` is a restartable driver. It runs these stages in order:

1. Equivalence gate: with every new flag off, the simulator must reproduce the frozen results.
2. E2 weight pilot.
3. Write the per-world configs.
4. Per-world oracle gate on development seeds.
5. Train 3 seeds per surviving world and evaluate them on the test grid.
6. Summarise.

```powershell
python scripts/run_extension.py --workers 14 --eval-workers 6
python scripts/ext_report.py
```

The worlds are set by flags in `configs/env/ext_E*.yaml`:

| World | Change |
|---|---|
| E1 | Curriculum |
| E2 | Wasted-yield cost |
| E3 | Yield-request action |
| E4 | Later shield (skipped by the gate) |
| E5 | Courteous follower and onboard sensing |
| E6 | E2 + E3 + E5 combined |

### Paper

```powershell
cd paper
tectonic -X compile main.tex
```

Any TeX distribution with `IEEEtran` works (`pdflatex main && bibtex main && pdflatex main && pdflatex main`).

## Where each number in the paper comes from

| Paper item | Source file | Produced by |
|---|---|---|
| Table I, Fig. 2, Fig. 4, Sec. V (rates, per-seed, by ramp, held-out 280 m) | `results/summaries/final_report.json` (`overall`, `learned_by_seed`, `by_ramp_end_m`) | `scripts/final_report.py` |
| Fig. 3 and all paired CIs in Sec. V | `results/summaries/final_report.json` (`paired`) | `scripts/final_report.py` |
| Sec. VII oracle (161 scenarios, 2.8%, +0.9 / +1.9, 108 delay / 53 cancel, none captured) | `results/summaries/extension_report.json` (`oracle_overall`, `headroom_*`) | `scripts/oracle_headroom.py` → `scripts/extension_report.py` |
| Sec. VII partner cost (4.4 s vs 4.6 s) | `results/summaries/extension_report.json` (`partner_cost_by_manager`) | `scripts/partner_cost.py` → `scripts/extension_report.py` |
| Sec. VII decision-critical set (593 scenarios, 72.9 / 53.6 / 32.4%) | `results/summaries/ext/decision_critical.json` | `scripts/decision_critical.py` |
| Table II, Fig. 5, Sec. VIII (PPO − B1 per world, E6 vs B2, wasted yield) | `results/summaries/ext/E1.json` … `E6.json` | `scripts/final_report.py` on each world's runs |
| Fig. 5 oracle bars, E4 gate, E2 weight | `results/summaries/ext/extension_summary.json` (`oracle_test`, `oracle_dev`, `driver`) | `scripts/run_extension.py` → `scripts/ext_report.py` |
| Sec. VI ablations A1–A4 (development seeds, before the freeze) | `docs/PROJECT_LOG.md`, `docs/STEP3*.md`, `docs/CPU_TO_TRAINING_HANDOFF.md` | `scripts/measure_decision_window.py`, `scripts/cpu_pilot.py`, `scripts/audit_simulator.py` |
| Sec. IV compute benchmark (143/198/208 vs 123/176/182 transitions/s) | `docs/PROJECT_LOG.md` | `scripts/benchmark_training.py`, `scripts/benchmark_workers.py` |
| Figures 2–5 (PDF) | `paper/figures/*.pdf` | `scripts/paper_figures.py` |

The written results are in `docs/FINAL_RESULTS.md` (frozen study) and
`docs/EXTENSION_RESULTS.md` (extension). The protocol, the frozen baselines and the freeze
fingerprint are recorded in `docs/EXPERIMENT_PROTOCOL.md` and `docs/BASELINE_FREEZE.md`.

**Raw episode logs.** The per-episode CSVs (`results/raw/`, about 250 MB) are not committed.
Re-running the evaluation commands above regenerates them. The scenarios are seeded, so the
same code and models give the same episodes; every run also records the source fingerprint.

## Protocol in brief

- **Frozen before testing:** the baselines, reward, input contract (v7) and test protocol were
  fixed before test seeds 1001–1005 were first used.
- **Ramp lengths:** PPO trains on 260, 270, 290 and 300 m. 280 m is held out, 320 m is an edge
  case, and 240 and 400 m are controls.
- **Fairness:** all managers see identical scenarios, and differences are paired.
- **Extension:** designed after the frozen results were seen, so it is labelled exploratory.

## Commit history

The history follows the project in order:

1. Simulator steps (physical merge, V2X channel, braking, cut-in).
2. Development ablations.
3. Baseline freeze.
4. Final training and evaluation (November 18–19, 2026).
5. Oracle and partner-cost analysis.
6. The E1–E6 extension.
7. The paper.

`docs/PROJECT_LOG.md` records each decision and why it was made.

## AI use

AI assistants helped write code, analysis scripts and text. Every reported number is read from
the files above, and every reference in the paper was checked against publisher records.

# Extension handoff: why never-cancel wins (oracle headroom and partner cost)

Branch: `extension/oracle-headroom`. Deadline: presentation and slides on Thursday, December 3, 2026.

**Ground rule:** the frozen results on `main` (`docs/FINAL_RESULTS.md`) are not changed. This
work is an analysis extension, reported in its own labelled section. Nothing under `src/` is
modified; both scripts only observe the simulator.

## Questions

- **A. Oracle headroom:** could *any* single change to never-cancel's decisions (cancel, or a
  feasible ±1 s timing revision, at any decision step) have done better? If not, no manager
  could beat B1, and the main result is explained.
- **B. Partner cost:** what does holding a deal cost the rear peer and the follower behind it
  (yield time, wasted yield in deals that fail, speed shed, hard braking)?
- **C. Optional:** one physics-changing action plus a retrain. Only if A shows real headroom
  and there is time left. Label it exploratory.

## Scripts

| Script | What it does | Output |
|---|---|---|
| `scripts/oracle_headroom.py` | Replays B1; at each active decision copies the simulator, tries each alternative once, then continues as B1. Checks that copies are deterministic and that B1 reproduces the frozen `one_shot` results. | `results/raw/oracle/<run>/oracle.csv`, `summary.json` |
| `scripts/partner_cost.py` | Re-runs a frozen manager with a read-only wrapper on `_advance_vehicles` and checks every outcome against the frozen `episodes.csv`. | `results/raw/partner_cost/<run>/partner_cost.csv`, `reproduction_check.json` |

Both default to the frozen test seeds 1001–1005 from `configs/experiments/final_eval.yaml`.
`--limit N` takes an evenly spread sample for timing. Run with `PYTHONPATH=src`.

## Outcome (desktop, December 1, evening)

Done. All acceptance checks passed. Results: [EXTENSION_RESULTS.md](EXTENSION_RESULTS.md).
Oracle headroom is 2.8% of scenarios (+1.9 points deal merges, +0.9 points merges) and no
manager captured any of it, so the decision point resolves to "no room to win"; Part C was
not run. The fingerprint mismatch is line endings only. The laptop sample figures below were
biased by the old `--limit` stride and are superseded.

## Status at handoff (laptop, December 1)

- Oracle, 96-episode sample on 260–320 m: B1 reproduced exactly. Merge-at-all: oracle =
  B1 (66.7%). Deal merges: B1 50.0%, **oracle 63.5%**, all of it from timing revisions;
  cancellation-only oracle = B1. Headroom in 13.5% of scenarios. ~0.79 s/episode with
  8 workers on the laptop. **Sample only; confirm with the full run.**
- Partner cost, 96-episode samples: `one_shot` and `paper_cancel_merge_adapted` both
  reproduce the frozen outcomes (0 mismatches). That sample spans all ramps, so it showed
  no difference between them.
- The PPO partner-cost run stalled on the laptop while the oracle also used all cores. Each
  worker now sets `torch.set_num_threads(1)`. Smoke-test with `--limit 16 --workers 2` first.
- The full oracle run was still in progress on the laptop and may not finish. Re-run it on
  the desktop.

## Provenance note

The committed `src/` fingerprints to `b0d6cf8f…` (LF) or `4a5fee42…` (CRLF checkout). The frozen
results and the PPO `metadata.json` record `3713ff79…`, which matches no commit, so the final
runs used a working tree that differed slightly from what was committed. `evaluate.py` would
therefore refuse the PPO models on a fresh clone. The extension scripts do not use that
check. Instead they verify **outcomes** against the frozen CSVs, which have matched so far.
Report this in the final report. If the desktop still has the original working tree,
`git diff` there will show the difference.

## Desktop run order

```powershell
git fetch origin; git switch extension/oracle-headroom
$env:PYTHONPATH = "src"
# A. Full oracle (5,760 episodes on 260-320 m)
.venv\Scripts\python.exe scripts\oracle_headroom.py --workers 12
# B. Partner cost, all 7,680 episodes per manager
foreach ($m in "one_shot","paper_cancel_merge_adapted","matched_heuristic") {
  .venv\Scripts\python.exe scripts\partner_cost.py --manager $m --workers 12 }
.venv\Scripts\python.exe scripts\partner_cost.py --manager learned --model models\ppo_final\seed-1\model.zip --limit 16 --workers 2
foreach ($s in 1..5) {
  .venv\Scripts\python.exe scripts\partner_cost.py --manager learned --model models\ppo_final\seed-$s\model.zip --workers 12 }
```

Acceptance: `summary.json` has `never_cancel_reproduces_frozen_b1: true`, and every
`reproduction_check.json` has `outcome_mismatches: 0`. If either fails, stop and investigate
before reporting numbers.

## Decision point and deliverables

- **Oracle deal ≈ B1 overall:** stop after A and B. The story is "there was no room to win."
- **Oracle beats B1 by a clear margin (the sample suggests timing does):** report where the
  headroom is (by disturbance and ramp). Compare it with PPO's +timing usage. Part C is
  optional.
- **For Thursday:** add 2–3 slides after the results (oracle vs B1/PPO/B2 bars by disturbance;
  partner-cost table) with conversational speaker notes. Then commit to this branch and open a PR.
  Do not merge into `main` without the student's approval.

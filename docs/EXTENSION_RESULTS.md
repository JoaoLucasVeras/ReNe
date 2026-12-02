# Extension results (December 1-2 2026)

**Post-freeze extension, exploratory.** Part 1 (sections A-B, December 1) explains
why never-cancel wins in the frozen world. Part 2 (sections C-F, December 2) asks
when the decision starts to matter, using new simulator flags that are off by
default.

Analysis extension on branch `extension/oracle-headroom`. The frozen comparison in
FINAL_RESULTS.md is unchanged; nothing under `src/` was modified. Both analyses replay the
frozen test seeds 1001-1005 and verify their outcomes against the frozen runs.

## Part 1 (December 1): why never-cancel wins

## Acceptance checks

- Oracle: `never_cancel_reproduces_frozen_b1: true` (5,760 scenarios, 260-320 m ramps).
- Partner cost: `outcome_mismatches: 0` in all 8 runs (B1, B2, B3, PPO seeds 1-5; 7,680
  episodes each).

## A. Oracle headroom (`scripts/oracle_headroom.py`)

The oracle replays never-cancel (B1) and, at every decision with an active agreement, tries
each available alternative (CANCEL, DELAY, ADVANCE) once on a simulator copy, then continues
as B1. It keeps the best outcome. It uses the true future and is an upper bound, not a policy.

| 260-320 m ramps (5,760) | Merged | Merged through the deal |
|---|---:|---:|
| Never cancel (B1) | 48.8% | 42.8% |
| Oracle, cancel only | 49.7% | 42.8% |
| Oracle, timing only | 48.8% | 44.7% |
| Oracle, any single change | 49.7% | 44.7% |
| AI (B4, five seeds) | 48.7% | 41.0% |
| Paper's rule (B2) | 48.8% | 38.6% |

- Any single change helps in **161 scenarios (2.8%)**; no alternative was ever unsafe.
- **108** (DELAY by 1 s): 260 m light traffic (61) and 270 m medium traffic (47), braking
  or intent change; a solo merge becomes a deal merge.
- **53** (CANCEL): 320 m, light traffic, braking; a failed merge becomes a solo merge. This
  is the only place in the test set where cancelling helps.
- In every case the earliest helpful decision is step 6 (t = 6 s), the first decision
  after the disturbance starts at 5 s, so the disturbance is already observable.
- **No manager captured any of the 161** (B1, B2, B3, PPO all five seeds, threshold rule).
- 280-300 m (including held-out 280 m): zero headroom. Cut-in and no-disturbance: zero.

Interpretation: B1 is within 0.9 points (merges) and 1.9 points (deal merges) of a
clairvoyant one-change oracle. The main result is explained by a near-absent ceiling, not by
a weak learner. Part C (physics change + retrain) was not run: the headroom does not justify
it before the deadline.

## B. Partner cost (`scripts/partner_cost.py`)

Mean per episode, 7,680 episodes per manager (PPO pooled over five seeds).

| Manager | Rear peer holds deal | ...in deals that fail | Speed shed | Hard braking >1.5 m/s² | Slowest rear speed (avg) |
|---|---:|---:|---:|---:|---:|
| B1 never cancel | 8.0 s | 4.4 s (55%) | 1.44 m/s | 0.38 s | 24.1 m/s |
| B4 AI | 7.9 s | 4.4 s (56%) | 1.44 m/s | 0.36 s | 24.1 m/s |
| B2 paper's rule | 7.8 s | 4.6 s (58%) | 1.50 m/s | 0.38 s | 24.0 m/s |
| B3 timing rule | 7.8 s | 4.6 s (58%) | 1.50 m/s | 0.38 s | 24.0 m/s |

The cost to the partner is small and nearly identical across managers. More than half of the
cooperation goes to deals that fail for every manager; cancelling early (B2) does not reduce
it. "Rear peer holds deal" is time committed to the agreement, not time spent braking.

## Provenance note (resolved)

The frozen runs record source fingerprint `3713ff79...`; the committed `src/` gives
`b0d6cf8f...` (LF). On the desktop that ran the final evaluation, `git diff` is empty and the
working tree fingerprints to `3713ff79...` because 30 of the 36 `src/rene` files had CRLF
line endings and 6 had LF. Normalized to LF, the same tree gives `b0d6cf8f...`. The final
runs therefore used exactly the committed code; only line endings differ. `evaluate.py` still
refuses the models on a fresh clone because the fingerprint hashes raw bytes; a future fix is
to normalize line endings in `source_fingerprint` (not done here: `src/` is frozen).

## Script fix

`--limit` previously took every Nth scenario. With 5,760 scenarios, N = 60 lines up with the
manifest order, so the handoff's 96-episode sample contained only "none" and "braking"
scenarios (hence its 66.7% merge rate and the misleading "oracle 63.5%"). Both scripts now
draw a seeded random sample, which covers all disturbances.

## Outputs

- `results/raw/oracle/oracle-full-*/` (oracle.csv, summary.json)
- `results/raw/partner_cost/*-full-*/` (partner_cost.csv, reproduction_check.json)
- `results/summaries/extension_report.json` (`scripts/extension_report.py`)
- `results/figures/extension_oracle_by_disturbance.png`, `extension_partner_cost.png`
- `docs/slides/extension_slides.pptx` (3 slides with speaker notes;
  `docs/slides/build_extension_slides.js` rebuilds it with pptxgenjs)
- `presentation/slides/oracle.html`, `presentation/slides/partner-cost.html`: the same
  findings as two slides in the main deck's format (slides 14-15, after the replay), with
  speaker notes also added to `presentation/SCRIPT.md`. The `.pptx` above is a standalone
  three-slide version.

## Part 2 (December 2): when does the decision matter?

Everything below is a **post-freeze extension, exploratory**. The frozen study
(`docs/FINAL_RESULTS.md`, `results/raw/final/`, `models/ppo_final/`) is unchanged. All new
outputs are under `results/raw/ext/`, `results/summaries/ext/` and `models/ppo_ext/`. Choices
(E2 weight, oracle gate, E1 curriculum) used only development seeds 2001-2010 on the training
ramps (260/270/290/300 m); test seeds 1001-1005 were used only for reporting.

## C. Where the decision matters in the frozen world (`scripts/decision_critical.py`)

Descriptive only: the sets are chosen with test-seed outcomes, so this is not a benchmark.
**Critical** = the 161 oracle-headroom scenarios plus every scenario where any frozen manager's
outcome differs from B1's (432; no overlap), 593 in total. **Control** = the other 7,087.

| Frozen test set | Scenarios | B1 deal / merge | B2 = B3 deal / merge | PPO (5 seeds) deal / merge |
|---|---:|---:|---:|---:|
| Critical | 593 | 72.9% / 91.1% | 32.4% / 91.1% | 53.6% / 91.0% |
| Control | 7,087 | 38.8% / 45.6% | identical | identical |

- On the control set every manager produces **exactly** the same outcome as B1 (all
  differences 0.0). All differences between managers live in 593 scenarios (7.7%).
- Within the critical set, PPO minus B1 on deal merges is -19.3 points [-34.9, -5.1]; the
  rules are -40.5 [-44.4, -36.8]. PPO beats the rules (+21.2 [+5.6, +35.5]) but not B1.
  Merges are equal to within 0.2 points for every manager.
- Per seed, PPO's critical-set deal rate ranges from 29.0% (seed 3) to 69.5% (seed 1).

Output: `results/summaries/ext/decision_critical.json` (with both scenario ID lists).

## D. Freeze 2 and the equivalence gate

Every flag is off by default; with all flags off the simulator reproduces the frozen study
exactly (`results/raw/ext/equivalence_gate.json`):

| Check | Result |
|---|---|
| `pytest -q` | passed |
| B1, B2, B3, all 7,680 episodes each | 0 outcome and 0 reward mismatches |
| PPO seeds 1-5, 1,920 episodes each | 0 outcome and 0 reward mismatches |
| Oracle `--limit 300` | `never_cancel_reproduces_frozen_b1: true` |

**Freeze 2** source fingerprint:
`b6b4de2e1caa5720b49dd6714431a15a3390ddcc23873986a8b4a2af5bd0271c`
(`results/raw/ext/freeze2.json`). `src/` is LF-only and pinned by `.gitattributes`. The
driver re-checked the fingerprint before every training run; it never changed. Every extension
model's `metadata.json` and every evaluation manifest records it.

New flags (`src/rene/envs/merge_lifecycle_env.py`, tests in `tests/test_extension_flags.py`):
`partner_cost_weight`, `enable_yield_request` (action 6, `REQUEST_YIELD`), `shield_mode`
(`late`), `follower_courtesy_prob`, `onboard_crosscheck`, and
`TrainingScenarios(condition_weights=...)` for the E1 curriculum. New matched rule:
`matched_heuristic_yield` (B3+yield), which asks for a yield where B3 would cancel.

## E. Choices made on development seeds

**E2 weight pilot** (100k steps, seed 1, dev seeds 2001-2003, 2,304 episodes each;
`results/raw/ext/e2_pilot.json`). Rule: the smallest w in {1, 2, 4} that moves PPO's cancel
rate by at least 2 points from w = 0.

| w | Cancel rate | Deal merges | Merges | Wasted partner yield |
|---:|---:|---:|---:|---:|
| 0 | 50.3% | 42.7% | 50.0% | 4.26 s |
| 1 | 50.4% | 42.7% | 50.0% | 3.80 s |
| **2 (chosen)** | 54.2% | 39.9% | 50.0% | 3.02 s |
| 4 | 99.9% | 0.1% | 27.3% | 2.08 s |

At w = 4 PPO learns to cancel almost every deal. The combined score uses lambda = w / 20 =
0.1 per second of wasted yield (the reward's own exchange rate against the +20 merge reward).

**Oracle gate per world** (one-change oracle, dev seeds, training ramps; train only if the
oracle beats B1 by at least 3 points on deals or merges, or on unsafe outcomes for E4). The
frozen-world dev oracle covers all 7,680 dev scenarios; the four new worlds used a seeded
3,000-scenario sample each to save time.

| World | Oracle gain: deals | Merges | Unsafe | Scenarios with headroom | Decision |
|---|---:|---:|---:|---:|---|
| Frozen (E1, E2) | +2.0 | +0.0 | 0 | 2.0% | not gated (see below) |
| E3 yield request | +2.7 | **+8.3** | 0 | 10.2% | trained |
| E4 late shield | +1.9 | +0.0 | 0 | 1.9% | **skipped: no headroom** |
| E5 courtesy + cross-check | +1.9 | **+11.3** | 0 | 13.2% | trained |
| E6 everything | **+13.1** | **+26.7** | 0 | 28.6% | trained |

E1 and E2 run in the frozen world and are not gated by design: E1 asks whether targeted
training captures the small headroom, E2 asks about a trade-off. **E4 was not trained**: with
the late shield, no single change avoided a collision because B1 never had one. So the E4 PPO
model, the frozen-PPO transfer check and figure (c) do not exist.

**E1 curriculum** (`configs/curriculum/decision_critical.json`): 32 of 768 dev conditions have
nonzero headroom; half of all training episodes are drawn from them in proportion to their
headroom rate.

## F. Results on the test grid (7,680 episodes per manager, seeds 1001-1005)

Each variant: PPO trained 300k steps, seeds 1-3 (23,040 PPO episodes pooled), and B1, B2, B3
(plus B3+yield in E3 and E6) re-evaluated under the same flags. Differences are paired on
scenarios, in points, with 95% bootstrap CIs (`results/summaries/ext/<V>.json`). **No manager
had a collision or near-collision in any variant.**

**PPO minus never-cancel (B1), same world**

| Variant | B1 deal / merge | PPO deal / merge | Deal merges | Merges |
|---|---:|---:|---:|---:|
| E1 curriculum | 41.5% / 49.1% | 39.8% / 48.9% | -1.7 [-3.7, -0.5] | -0.2 [-0.3, 0.0] |
| E2 costly deals (w = 2) | 41.5% / 49.1% | 38.8% / 48.7% | -2.6 [-5.1, -0.7] | -0.4 [-0.8, -0.0] |
| E3 yield request | 41.5% / 49.1% | 41.9% / 58.1% | +0.4 [-5.8, +3.9] | **+9.0 [+8.4, +9.7]** |
| E5 courtesy + cross-check | 41.5% / 49.1% | 40.3% / 52.6% | -1.2 [-3.2, -0.1] | **+3.6 [+2.9, +4.2]** |
| E6 everything | 44.4% / 49.8% | 48.7% / 68.1% | +4.3 [-1.2, +13.9] | **+18.3 [+15.2, +23.0]** |

**Rules minus B1**, deal merges (merges are identical to B1 for every rule in every world):

| Variant | B2 published rule | B3 timing rule | B3+yield |
|---|---:|---:|---:|
| E1, E2, E5 | -3.1 [-3.5, -2.8] | -3.1 [-3.5, -2.8] | n/a |
| E3 | -3.1 [-3.5, -2.8] | -3.1 [-3.5, -2.8] | -1.1 [-1.3, -0.9] |
| E6 | -4.2 [-4.6, -3.7] | -4.2 [-4.6, -3.7] | -2.2 [-2.5, -1.8] |

**PPO minus the published rule (B2)**, deal merges: E1 +1.4 [-0.5, +2.8], E2 +0.5
[-2.1, +2.4], E3 +3.6 [-2.7, +7.1], E5 +1.9 [+0.0, +3.2], E6 **+8.4 [+2.9, +18.2]**.

**PPO per seed** (merges / deal merges)

| Variant | Seed 1 | Seed 2 | Seed 3 |
|---|---:|---:|---:|
| E1 | 48.8% / 40.7% | 48.8% / 37.6% | 49.1% / 40.9% |
| E2 | 48.8% / 40.8% | 48.2% / 35.9% | 49.0% / 39.8% |
| E3 | 58.0% / 44.9% | 58.0% / 45.2% | 58.2% / 35.6% |
| E5 | 52.9% / 41.1% | 52.0% / 41.4% | 53.0% / 38.3% |
| E6 | 65.7% / 43.8% | 65.7% / 43.8% | 72.9% / 58.4% |

**Partner cost** (mean per episode; wasted = rear-peer yield in deals that did not end in an
agreement merge)

| Variant | Manager | Rear yield | Wasted yield | Hard braking |
|---|---|---:|---:|---:|
| E2 | B1 | 8.0 s | 4.4 s | 0.38 s |
| E2 | B2 = B3 | 7.8 s | 4.6 s | 0.38 s |
| E2 | PPO | 7.2 s | **3.8 s** | 0.22 s |
| E6 | B1 | 9.0 s | 5.0 s | 1.06 s |
| E6 | B2 = B3 | 8.8 s | 5.3 s | 1.06 s |
| E6 | PPO | 6.1 s | **1.5 s** | 0.52 s |

E2 combined score (deal merges - 0.1 x wasted yield in s; read with the separate metrics):
PPO +0.009, B1 -0.026, B2 = B3 -0.072.

**Test-seed oracle per trained world** (5,760 decision-window scenarios, 260-320 m, the same
scope as section A), deals / merges: frozen world (E1, E2) +1.9 / +0.9; E3 +4.1 / +7.5;
E5 +1.9 / +12.6; E6 +16.2 / +26.3. The best single change is mostly `REQUEST_YIELD` in E3 and
E6 (384 and 1,048 scenarios) and `CANCEL` in E5 (725), where cancelling hands the ego to a
courteous follower. No alternative was ever unsafe.

### Reading

1. **The world decides whether the decision matters, not the learner.** Where the oracle found
   room (E3, E5, E6), PPO gained merges: +9.0 in E3 (more than the one-change oracle's +7.5,
   since PPO can act more than once), +3.6 of a possible 12.6 in E5, and +18.3 of 26.3 in E6.
   Where there is almost no room (E1, E2), PPO stays at or slightly below B1, even when
   trained on the scenarios that matter (E1).
2. **E6 is the only world where learning beats every rule on both measures:** +18.3 merges
   over all rules and +8.4 deal merges over the published rule. Its deal gain over B1 (+4.3)
   is not significant. It wastes about 30% of the partner time that B1 wastes.
3. **The cancel rules never gain merges in any world.** After cancelling they wait instead of
   attempting a solo merge, so the courtesy in E5 never reaches them; their E5 outcomes are
   identical to the frozen world. The matched yield rule recovers 2 deal points over B2/B3 but
   still trails B1.
4. **E2 is a trade-off, not a win.** PPO wastes 14% less partner time than B1 and scores best
   on the combined measure, but makes 2.6 points fewer deal merges.

### What was cut or did not run

- **E4** (late shield): skipped by the oracle gate; no model, no transfer check, no figure (c).
- Seeds: 3 per variant (the frozen study used 5). 300k steps as planned.
- The four new worlds' dev-seed oracle gates used a 3,000-scenario sample each.

### Notes and incidents (all resolved; no check was loosened)

- The curriculum builder failed on its first run (a row-access bug in
  `scripts/build_curriculum.py`); fixed and re-run before any E1 training.
- A Windows update restarted the machine at 06:27 on December 2, during E1 seed 1 training and
  one E1 rule evaluation. The driver now resubmits any background evaluation without an
  `episodes.csv` (written only on success). The partial outputs were set aside and both jobs
  re-ran in full.
- E6 seeds 1 and 2 have identical rates. They are different models (different weights, and a
  different cancel time in 53% of episodes) that reach the same outcome in every episode.
- The frozen-world dev oracle (`results/raw/ext/oracle-dev/`) ran while the flags were being
  added. Its workers loaded the pre-edit code, which is outcome-equivalent (section D), but its
  recorded fingerprint is the post-edit one.

### Limitations

- Post-freeze and exploratory: these variants were designed after seeing the frozen results.
- The oracle uses the true future and only one change per episode. It bounds a single
  decision; it is not a policy and not a bound for managers that act more than once.
- Section C is descriptive (sets chosen with test outcomes).
- 3 seeds per variant; PPO deal-merge CIs are wide in E3 and E6 because seeds disagree.
- The new behaviors (yield request, courtesy, cross-check, late shield) are modeling choices
  in a synthetic simulator, not calibrated to real traffic.

### Outputs (Part 2)

- `results/summaries/ext/`: `decision_critical.json`, `E1.json`, `E2.json`, `E3.json`,
  `E5.json`, `E6.json`, `extension_summary.json`
- `results/raw/ext/`: `equivalence_gate.json`, `freeze2.json`, `e2_pilot.json`,
  `driver_state.json`, per-variant evaluation folders, dev and test oracle runs
- `models/ppo_ext/<V>/seed-<n>/` (model, VecNormalize statistics, metadata)
- `results/figures/ext_oracle_by_world.png`, `ext_vs_b1.png`, `ext_e2_tradeoff.png`
- Scripts: `decision_critical.py`, `build_curriculum.py`, `make_ext_configs.py`,
  `run_extension.py` (unattended driver), `ext_report.py`

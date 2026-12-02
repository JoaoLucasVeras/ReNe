# Extension results: why never-cancel wins (December 1 2026)

Analysis extension on branch `extension/oracle-headroom`. The frozen comparison in
FINAL_RESULTS.md is unchanged; nothing under `src/` was modified. Both analyses replay the
frozen test seeds 1001-1005 and verify their outcomes against the frozen runs.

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

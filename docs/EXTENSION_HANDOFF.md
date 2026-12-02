# Extension handoff: making the agreement decision matter

Branch: `extension/oracle-headroom`. Owner: Joao Lucas Veras. Target: results and slides by
**Thursday, December 3, 2026**. Updated December 1 (night) after the desktop's first pass.

## 0. Read this first

**Why this extension exists.** In the frozen study (`docs/FINAL_RESULTS.md`), every manager
merged 49.06% of the time. Never-cancel (B1) kept the most deals (41.46%). PPO (39.97%) beat
the published rule (B2, 38.33%) but not B1.

**What the first pass established** (`docs/EXTENSION_RESULTS.md`):
- **There was almost no room to win.** A clairvoyant one-change oracle beats B1 in only 2.8%
  of the 260–320 m test scenarios: +0.9 points of merges and +1.9 points of deal merges.
  - In 108 of those 161 scenarios, the better choice is a 1 s delay.
  - In the other 53, it is a cancel (320 m, braking).
  - No manager captured any of it.
- **Holding a deal costs the partners little, and about the same for every manager.**
- **The provenance mismatch was line endings only.**

So the frozen *world* leaves no decision worth learning. The remaining six ideas change the
world so the decision can matter, then ask again whether learning helps.

| # | Idea | Status / part |
|---|---|---|
| 1 | Oracle headroom before training | **Done** for the frozen world (Part A). Now also a **gate for every new world** (§4). |
| 2 | A cost for holding a doomed deal | Measured (**done**, Part B). Still to do: put it in the reward (E2). |
| 3 | An action that changes the physics | E3 |
| 4 | A shield that doesn't cover everyone | E4 |
| 5 | Decision-critical sets | Part C (report) and E1 (curriculum) |
| 6 | Reactive traffic and onboard cross-checking | E5 |
| all | Combined world | E6 (headline) |

**Hard rules**
1. **The frozen study stays frozen.** Do not edit `docs/FINAL_RESULTS.md`, `results/raw/final/`,
   `results/summaries/final_report.json`, or `models/ppo_final/`. New outputs go under
   `results/raw/ext/<V>/`, `results/summaries/ext/`, and `models/ppo_ext/<V>/`. Nothing merges
   into `main` without Joao's approval.
2. **Every new behavior sits behind a config flag whose default reproduces the frozen
   simulator exactly.** The equivalence gate (§3) must pass before any training.
3. **Test seeds 1001–1005 are for reporting only.** Anything used to *choose* something
   (curriculum, reward weight, which variants to train) uses development seeds 2001–2010 and
   the training ramps 260/270/290/300 m only.
4. **Finish every `src/` change before training.** Changing `src/` changes the source
   fingerprint, and `evaluate.py` refuses mismatched models. Order: implement → gate → record
   the fingerprint ("Freeze 2") → oracle per world → train → evaluate. Do not touch `src/`
   after Freeze 2.
5. **Label everything "post-freeze extension, exploratory."**
6. **Be honest about failures.** Write down every failed gate, cut variant and null result.
   A null result is still a result.

**Environment:** desktop with Ryzen 7 3700X, CPU only, ~200 transitions/s at 8–12 workers. One
300k-step model takes about 25 min. The full oracle (5,760 episodes) and a full evaluation
(7,680 episodes) each take well under an hour at 12 workers; check the timing in
`results/raw/oracle/*/summary.json`. Use `$env:PYTHONPATH = "src"` and run from the repo root.

## 1. Already done (first pass, December 1)

- **A. Oracle (frozen world):** `results/raw/oracle/oracle-full-20261201T182936/`. B1 reproduced.
- **B. Partner cost:** `results/raw/partner_cost/*-full-*`, 0 mismatches in all 8 runs.
- **Summary:** `results/summaries/extension_report.json` (`scripts/extension_report.py`).
- **Figures:** `results/figures/extension_oracle_by_disturbance.png`, `extension_partner_cost.png`.
- **Slides:** `presentation/slides/oracle.html` and `partner-cost.html`, now slides 14–15, so the
  deck has 17 slides. There's also `docs/slides/extension_slides.pptx`.
- **Script fix:** `--limit` now draws a seeded random sample. The laptop's 96-episode figures
  (13.5% headroom, oracle 63.5%) were wrong and are superseded.
- `scripts/oracle_headroom.py` now also tries **every unmasked action**, reporting extension
  actions under "other". It accepts `--seeds` and `--env-overrides <yaml>`.

## 2. Part C: decision-critical report (idea 5). Do first; no `src/` change needed.

Write `scripts/decision_critical.py`. It reads the frozen-world `oracle.csv` and the frozen
`results/raw/final/*20261119*/episodes.csv`, and defines two sets:
- **critical:** the 161 oracle-headroom scenarios, plus any scenario where at least one frozen
  manager's outcome differs from B1's.
- **control:** the rest.

For each set, report B1, B2, B3 and PPO (mean and per seed) for deal merges and merge-at-all,
with paired bootstrap CIs from `scripts/paired_analysis.bootstrap_difference`, using the call
pattern in `scripts/final_report.py`.

Save to `results/summaries/ext/decision_critical.json`, with the scenario ID lists. This set is
chosen with test-seed outcomes, so it is **descriptive** ("where does the decision matter?"),
not a new benchmark. Say so.

Also run the **development-seed oracle** for E1 (training ramps only):
```powershell
.venv\Scripts\python.exe scripts\oracle_headroom.py --workers 12 --seeds 2001,2002,2003,2004,2005,2006,2007,2008,2009,2010 --ramps 260,270,290,300 --final "" --output results\raw\ext\oracle-dev
```

## 3. Simulator extensions (ideas 2, 3, 4, 6, and the E1 curriculum). Wednesday morning.

Add each flag to `DEFAULT_CONFIG` in `src/rene/envs/merge_lifecycle_env.py` with the **off**
default shown. Add tests in `tests/` for each flag. All existing tests must still pass:
`.venv\Scripts\python.exe -m pytest -q`.

| Flag | Default | Idea |
|---|---|---|
| `partner_cost_weight` | `0.0` | 2 |
| `enable_yield_request` | `False` | 3 |
| `shield_mode` | `"nominal"` | 4 |
| `follower_courtesy_prob` | `0.0` | 6 |
| `onboard_crosscheck` | `False` | 6 |
| `TrainingScenarios(condition_weights=None)` | `None` | 5 (E1) |

### Idea 2: cost of holding a deal (`partner_cost_weight` = w)
In `_simulate_interval`, add a reward component `partner`. While `_rear_cooperating()` is true,
subtract `w * 0.5 * dt` (yield time) plus `w * 0.2 * shed`, where `shed` is the rear peer's speed
loss in m/s this substep. At termination, if the episode did **not** end in an agreement merge,
also subtract `w * 0.5 * wasted_yield_s`.

Part B showed the measured cost is small (about 4.4 s of wasted yield per episode). So `w` must
be large enough to matter against the +20 success reward. Choose `w` from {1, 2, 4} with a
100k-step pilot on **development seeds**: take the smallest `w` that moves PPO's cancel rate by
at least 2 points. Record the choice.

Also move the per-episode partner measures from `scripts/partner_cost.py` into `EpisodeMetrics`
(`rear_yield_s`, `wasted_yield_s`, `rear_speed_shed_mps`, `rear_hard_brake_s`,
`follower_speed_shed_mps`), and bump `metrics_version` to `event-accounting-v3`.

### Idea 3: a physics-changing action (`enable_yield_request`)
Add `ManagerAction.REQUEST_YIELD = 6`. With the flag off, the action and observation spaces must
not change (`Discrete(6)`, 58 features). Size the action space and mask as
`6 + enable_yield_request`, not `len(ManagerAction)`.

**Semantics**
- The ego asks the rear peer for a larger opening. The request travels over V2X with the
  episode's delay and loss, using the same send, retry and acknowledge pattern as
  `RevisionSession` in `src/rene/agreements/revision.py`.
- **Once the rear peer receives it,** for the rest of the agreement it uses:
  - `rear_cooperation_max_decel_mps2` 3.0 (instead of 2.0)
  - `rear_cooperation_min_speed_mps` 12.0 (instead of 15.0)
  - an extra 5 m margin behind the ego's projection in `_rear_following_accel`
- At most one request per episode, and it counts toward `max_renegotiations`.

**Mask:** allowed only while the agreement is active, before the ego is in the lane, when the
rear beacon has been received within 0.5 s, and when no request has been made yet. The shield
treats it like CONTINUE.

**Matched rule:** add `matched_heuristic_yield` to `make_manager`. It behaves like
`matched_heuristic`, except that when B2 would cancel and the yield request is allowed, it
requests the yield instead.

### Idea 4: a later shield (`shield_mode: "late"`)
Add a `thresholds` argument to `_feasibility()`. **Only the shield check in `step()`** uses:
- min gap 6.0 m
- TTC 1.0 s
- headway 0.4 s

Agreement feasibility, invalidity metrics and manager inputs keep the nominal thresholds. The
occupied-slot check always applies.

Collisions are now possible, and that is intended. Report collisions, near-collisions, minimum
TTC and `peak_abs_accel_mps2`.

### Idea 6: reactive traffic and cross-checking
- **`follower_courtesy_prob` (p = 0.5 in E5):** at reset, draw `courteous ~ Bernoulli(p)` from a
  **separate** `np.random.default_rng(episode_seed + 7919)`.
  - Never draw from `self.np_random`. Otherwise episodes with the flag off change.
  - A courteous follower yields like the cooperative rear peer (max decel 1.5 m/s², min speed
    15 m/s) once the ego, in fallback mode, is beside it.
- **`onboard_crosscheck`:** in `_manager_values`, when the true front vehicle is within
  `local_sensor_range_m`, set `front_accel_mps2` to the onboard-measured acceleration. Compute it
  as the front speed change over the last substep, which needs a stored previous speed.
  - The feature count is unchanged and the shared predictor uses it, so all managers benefit.
    The target case is intent mismatch.
  - Tag the metadata `input_version` with `-xc` when the flag is on.

### E1 curriculum (idea 5)
- **`scripts/build_curriculum.py`:** reads the development-seed `oracle.csv` and writes
  `configs/curriculum/decision_critical.json`, a list of conditions (density, delay, loss,
  disturbance, ramp) with their headroom rate.
- **`TrainingScenarios(condition_weights=...)`:** with probability 0.5, sample a condition in
  proportion to its headroom rate; otherwise sample as now. With `None`, behavior is identical.
- **`train.py`:** passes the weights from `experiment.curriculum`.

### Equivalence gate (mandatory)
With every flag off:
1. `pytest -q` passes.
2. `scripts\partner_cost.py` for `one_shot`, `paper_cancel_merge_adapted` and `matched_heuristic`
   on all 7,680 episodes shows **0 mismatches**.
3. `scripts\partner_cost.py` for learned seeds 1–5 with `--limit 1920` shows **0 mismatches**.
4. `scripts\oracle_headroom.py --limit 300` shows `never_cancel_reproduces_frozen_b1: true`.

**If any step fails:** fix the code. Do not loosen the checks.

**Once all four pass:**
- Commit, and record **Freeze 2** (the new fingerprint, from
  `python -c "from rene.utils.provenance import source_fingerprint as f; print(f())"`) in
  `docs/EXTENSION_RESULTS.md`.
- Evaluate `models/ppo_final` only through `partner_cost.py`, which checks outcomes, never by
  weakening `evaluate.py`.
- Add `--env-overrides` to `partner_cost.py` the same way `oracle_headroom.py` has it.

## 4. Oracle gate per world, then experiments (Wednesday afternoon → Thursday morning)

Each variant V needs three config files:
- `configs/env/ext_<V>.yaml` for training (`default.yaml` + flags)
- `configs/env/evaluation_ext_<V>.yaml` for evaluation (`evaluation.yaml` + the same flags)
- `configs/experiments/train_ext_<V>.yaml` (`train_final.yaml` with the new `env_config` and
  `output_dir: models/ppo_ext/<V>`)

**Step 1, the idea-1 gate:** for every new world (E3, E4, E5, E6), run the oracle on
**development seeds** (training ramps) with `--env-overrides configs\env\evaluation_ext_<V>.yaml`.
- **Train PPO for that world only if the oracle beats B1 by ≥ 3 points** on deal merges or
  merges, or on collisions for E4.
- Otherwise record "no headroom in world V" and skip training. This is the lesson of the first
  pass: don't train where nothing can be learned.
- E2 changes only the reward, so its world's headroom equals the frozen world's. Its question is
  the *trade-off* (deals vs partner cost), so it is not gated.

**Step 2, train and evaluate:**
- Train 3 seeds (1–3) at 300k steps; drop to 200k if behind schedule.
- Evaluate on the full 7,680-episode test grid with `scripts\evaluate.py` into
  `results/raw/ext/<V>/`.
- Re-evaluate B1, B2 and B3 under the same flags in that folder, plus `matched_heuristic_yield`
  for E3 and E6.
- Report with
  `scripts\final_report.py --input results\raw\ext\<V> --output results\summaries\ext\<V>.json`.
- Also re-run the oracle on **test seeds** for that world, for reporting.

| Variant | Flags | New manager(s) | Question |
|---|---|---|---|
| **E1** curriculum | none | PPO with decision-critical oversampling | Can PPO capture the small headroom (161 scenarios) when it trains where decisions matter? |
| **E2** costly deals | `partner_cost_weight: w` | PPO | When failing deals cost something, does PPO trade a little deal rate for less wasted partner effort, and beat B1 on the combined objective? |
| **E3** yield action | `enable_yield_request: true` | PPO, `matched_heuristic_yield` | With an action that changes the physics, can any manager change merge-at-all? |
| **E4** late shield | `shield_mode: late` | PPO, plus frozen PPO seeds 1–3 as a transfer check | When the shield no longer covers everyone, does anticipating pay off in safety? |
| **E5** realistic world | `follower_courtesy_prob: 0.5`, `onboard_crosscheck: true` | PPO | Do reactive traffic and better sensing widen the decision window? |
| **E6** combined | everything in E2–E5 | PPO, `matched_heuristic_yield` | Headline: in a world where the decision matters, does learning beat every rule? |

**For E2:** report a combined score per manager, deal merges − λ · wasted yield, with λ fixed
from the same development pilot, *alongside* the separate metrics. Never report the combined
score alone.

**Priority if time runs short:**
- Order: E6 → E4 → E2 → E3 → E1 → E5. E1 is lower than before because its ceiling is only
  +1.9 points.
- Cut seeds before variants, but never below 2.
- Train one model at a time; don't run them in parallel.

## 5. Schedule

| When | What |
|---|---|
| Tue night | Part C and the development-seed oracle (unattended). |
| Wed morning | Implement §3 (flags, tests, curriculum). Pass the equivalence gate. Freeze 2. |
| Wed noon | Oracle gate for E3–E6 on development seeds. E2 `w` pilot. Start the training queue. |
| Wed evening and overnight | Training queue. Evaluate each model as soon as it finishes. |
| Thu morning | Reports, figures, results doc, slides, PR. |

**Go/no-go checkpoints:**
- **Wed 2 pm:** if the gate hasn't passed, implement only E4 and E2 (the smallest changes) and
  drop E3 and E5.
- **Wed 10 pm:** if fewer than 6 models are done, drop to 2 seeds for whatever is left.

## 6. Deliverables

1. **`docs/EXTENSION_RESULTS.md`:** add sections for C, Freeze 2, the oracle gate per world
   (including worlds that were skipped), E1–E6 tables with CIs, what was cut, and limitations:
   post-freeze, exploratory, oracle uses the true future, C is descriptive, 2–3 seeds per
   variant.
2. **Figures** (`results/figures/ext_*.png`, style as in `scripts/final_figures.py`):
   - (a) oracle headroom per world
   - (b) change in deal merges and merges vs B1 for each variant and manager, with CIs
   - (c) collisions and near-collisions under E4
   - (d) the E2 trade-off: deal rate vs wasted yield
3. **Slides:** the deck already has 17 slides, which is too long for 10 minutes.
   - Add **one** slide, "When does the decision matter?", summarizing the per-world oracle
     headroom and E1–E6 results.
   - Make room: merge `oracle` and `partner-cost` into one slide, merge `compute` into
     `setup`, and shorten `ablation-value`.
   - Keep the same conversational first-person tone in the `<aside>` notes, and regenerate
     `presentation/SCRIPT.md`.
   - The live deck is Joao's claude.ai artifact. List exactly which slides to add, remove or
     merge so he can apply the changes.
4. **Commit and push** to `extension/oracle-headroom`. Open a PR into `main` titled
   "Post-freeze extension: oracle headroom, partner cost, decision-critical variants".
   **Do not merge.**

## 7. Things that will bite you

- **Windows process spawning:**
  - Worker functions must be top-level.
  - Every entry point needs an `if __name__ == "__main__"` guard.
  - Use one PyTorch thread per worker.
- **Simulator copies:** `deepcopy(env)` copies the RNG too. That's intended for the oracle and
  is never allowed as a manager input.
- **Where decisions happen:** the decision window is about 260–320 m. 240/400 m are controls,
  and cut-ins leave no decision. In the frozen world, every helpful decision came at t = 6 s,
  right after the disturbance at 5 s. Expect similar timing in the new worlds.
- **Fairness:** new information (idea 6) must reach every manager through the shared predictor,
  not only PPO. A new action (idea 3) must come with a matched rule that can also use it.
- **Fingerprint:** after Freeze 2, any `src/` edit invalidates every extension model. Put
  analysis code in `scripts/`.
- **Line endings:** `source_fingerprint` hashes raw bytes, so a CRLF checkout fingerprints
  differently. Record Freeze 2 on the machine that trains and evaluates, and don't re-checkout
  `src/` between training and evaluation.

"""Extension E1-E6 summary and figures (post-freeze extension, exploratory).

Reads the driver state, the per-world oracle runs and the per-variant evaluation folders and
writes results/summaries/ext/extension_summary.json plus results/figures/ext_*.png:
  ext_oracle_by_world.png    (a) oracle headroom per world, development seeds
  ext_vs_b1.png              (b) change vs B1 per variant and manager, paired 95% CIs
  ext_e4_safety.png          (c) collisions and near-collisions under the late shield
  ext_e2_tradeoff.png        (d) deal rate vs wasted partner yield under E2
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

EXT = Path("results/raw/ext")
SUM = Path("results/summaries/ext")
FIG = Path("results/figures")
NAMES = {"one_shot": "B1 never cancel", "paper_cancel_merge_adapted": "B2 published rule",
         "matched_heuristic": "B3 timing rule", "matched_heuristic_yield": "B3+yield rule",
         "learned": "PPO"}
COLORS = {"one_shot": "#4C78A8", "learned": "#F58518", "paper_cancel_merge_adapted": "#54A24B",
          "matched_heuristic": "#B279A2", "matched_heuristic_yield": "#9D755D",
          "frozen_ppo": "#BAB0AC"}
WORLDS = ["frozen", "E3", "E4", "E5", "E6"]


def latest(pattern: str) -> Path | None:
    runs = sorted(Path().glob(pattern))
    return runs[-1] if runs else None


def oracle_block(run: Path | None) -> dict | None:
    if run is None:
        return None
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    rows = pd.read_csv(run / "oracle.csv")
    overall = summary["overall"]
    return {
        "run": str(run).replace("\\", "/"),
        "scenarios": len(rows),
        "never_cancel_merge": overall["never_cancel_merge"],
        "never_cancel_deal": overall["never_cancel_deal"],
        "oracle_merge": overall["oracle_all_merge"],
        "oracle_deal": overall["oracle_all_deal"],
        "deal_gain": overall["oracle_all_deal"] - overall["never_cancel_deal"],
        "merge_gain": overall["oracle_all_merge"] - overall["never_cancel_merge"],
        "never_cancel_unsafe": float((rows.base_rank == 0).mean()),
        "oracle_unsafe": float((rows.oracle_all_rank == 0).mean()),
        "headroom_share": overall["scenarios_with_headroom"],
        "best_action_counts": rows.loc[rows.oracle_all_rank > rows.base_rank,
                                       "oracle_all_action"].value_counts().to_dict(),
        "by_disturbance": summary.get("by_disturbance"),
    }


def episodes(variant: str) -> pd.DataFrame | None:
    files = list((EXT / variant).rglob("episodes.csv"))
    if not files:
        return None
    data = pd.concat([pd.read_csv(p) for p in files], ignore_index=True)
    data["deal"] = (data.completion_mode == "agreement").astype(float)
    return data


def main() -> None:
    state = json.loads((EXT / "driver_state.json").read_text(encoding="utf-8"))
    out: dict = {"label": "post-freeze extension, exploratory", "driver": {
        k: state.get(k) for k in ("gate", "freeze2", "pilot", "oracle_gate", "train_order",
                                  "skipped_no_headroom", "failed")}}
    dev = {"frozen": oracle_block(latest("results/raw/ext/oracle-dev/oracle-*"))}
    test = {}
    for world in WORLDS[1:]:
        dev[world] = oracle_block(latest(f"results/raw/ext/oracle-dev-{world}/oracle-*"))
        test[world] = oracle_block(latest(f"results/raw/ext/oracle-test-{world}/oracle-*"))
    for variant in ("E1", "E2"):
        test[variant] = oracle_block(latest(f"results/raw/ext/oracle-test-{variant}/oracle-*"))
    out["oracle_dev"], out["oracle_test"] = dev, test

    variants = {}
    for variant in state.get("train_order", []):
        data = episodes(variant)
        report_path = SUM / f"{variant}.json"
        if data is None or not report_path.exists():
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        block = {
            "episodes_per_manager": report["episodes_per_manager"],
            "learned_seeds": report["learned_seeds"],
            "overall": report["overall"],
            "learned_by_seed": report["learned_by_seed"],
            "vs_b1": [p for p in report["paired"] if p["reference"] == "one_shot"],
            "vs_b2": [p for p in report["paired"]
                      if p["reference"] == "paper_cancel_merge_adapted"],
            "partner": data.groupby("manager")[["rear_yield_s", "wasted_yield_s",
                                                "rear_speed_shed_mps", "rear_hard_brake_s"]]
            .mean().round(3).to_dict("index"),
            "safety": data.groupby("manager")[["collision", "near_collision"]].mean()
            .round(4).to_dict("index"),
            "yield_requested": data.groupby("manager").yield_requested.mean().round(4).to_dict(),
        }
        if variant == "E2" and state.get("pilot"):
            lam = state["pilot"]["lambda_per_s"]
            block["combined_score"] = {
                "lambda_per_s": lam,
                "score": (data.groupby("manager").deal.mean()
                          - lam * data.groupby("manager").wasted_yield_s.mean())
                .round(4).to_dict(),
                "note": "deal merges minus lambda x wasted yield; always read with the "
                        "separate metrics",
            }
        variants[variant] = block
    transfer = [json.loads((p / "reproduction_check.json").read_text(encoding="utf-8")) | {
        "rates": pd.read_csv(p / "partner_cost.csv")[["completed_merge", "collision",
                                                      "near_collision"]].mean().to_dict()}
        for p in sorted((EXT / "E4_transfer").glob("*"))] if (EXT / "E4_transfer").exists() else []
    out["variants"], out["e4_transfer_frozen_ppo"] = variants, transfer
    SUM.mkdir(parents=True, exist_ok=True)
    (SUM / "extension_summary.json").write_text(json.dumps(out, indent=2, default=float),
                                                encoding="utf-8")
    FIG.mkdir(parents=True, exist_ok=True)

    # (a) oracle headroom per world
    worlds = [w for w in WORLDS if dev.get(w)]
    if worlds:
        fig, ax = plt.subplots(figsize=(8, 4))
        xs = range(len(worlds))
        deal = [dev[w]["deal_gain"] * 100 for w in worlds]
        merge = [dev[w]["merge_gain"] * 100 for w in worlds]
        ax.bar([x - 0.2 for x in xs], deal, 0.4, label="deal merges", color="#4C78A8")
        ax.bar([x + 0.2 for x in xs], merge, 0.4, label="merges", color="#F58518")
        for x, d, m in zip(xs, deal, merge, strict=True):
            ax.text(x - 0.2, d + 0.2, f"{d:.1f}", ha="center", fontsize=8)
            ax.text(x + 0.2, m + 0.2, f"{m:.1f}", ha="center", fontsize=8)
        ax.axhline(3, color="#888", ls="--", lw=1)
        ax.text(-0.45, 3.3, "training gate (3 pts)", ha="left", fontsize=8, color="#555")
        for x, w in zip(xs, worlds, strict=True):
            gate = out["driver"].get("oracle_gate") or {}
            if w in gate and not gate[w]["passed"]:
                ax.text(x, max(dev[w]["deal_gain"], dev[w]["merge_gain"], 0.03) * 100 + 1.5,
                        "not trained", ha="center", fontsize=8, color="#B22")
        ax.set_xticks(list(xs), ["Frozen" if w == "frozen" else w for w in worlds])
        ax.set_ylabel("Oracle minus never-cancel (points)")
        ax.set_title("Room to win per world (one-change oracle, development seeds)")
        ax.legend(frameon=False, fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(FIG / "ext_oracle_by_world.png", dpi=150)
        plt.close(fig)

    # (b) change vs B1 per variant and manager
    rows = [(v, p) for v, b in variants.items() for p in b["vs_b1"]
            if p["metric"] in ("agreement_completion", "completed_merge")]
    if rows:
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
        for ax, metric, title in zip(axes, ("agreement_completion", "completed_merge"),
                                     ("Deal merges vs B1", "Merges vs B1"), strict=True):
            labels, ys = [], 0
            for variant in variants:
                for p in [p for v, p in rows if v == variant and p["metric"] == metric]:
                    mean = p["mean_difference"] * 100
                    err = [[mean - p["ci95_low"] * 100], [p["ci95_high"] * 100 - mean]]
                    ax.errorbar(mean, ys, xerr=err, fmt="o", color=COLORS[p["candidate"]],
                                capsize=3)
                    labels.append(f"{variant} {NAMES[p['candidate']]}")
                    ys += 1
                ys += 0.5
            ax.axvline(0, color="#888", lw=1)
            ax.set_title(title)
            ax.set_xlabel("points (paired 95% CI)")
            ax.spines[["top", "right"]].set_visible(False)
        ticks, ys = [], 0
        for variant in variants:
            count = len([1 for v, p in rows
                         if v == variant and p["metric"] == "agreement_completion"])
            ticks += [ys + i for i in range(count)]
            ys += count + 0.5
        axes[0].set_yticks(ticks, labels[: len(ticks)], fontsize=7)
        axes[0].invert_yaxis()
        fig.suptitle("Extension variants: each manager minus never-cancel, same world")
        fig.tight_layout()
        fig.savefig(FIG / "ext_vs_b1.png", dpi=150)
        plt.close(fig)

    # (c) E4 safety
    if "E4" in variants:
        safety = variants["E4"]["safety"]
        names = list(safety)
        labels = [NAMES.get(n, n) for n in names]
        coll = [safety[n]["collision"] * 100 for n in names]
        near = [safety[n]["near_collision"] * 100 for n in names]
        colors = [COLORS.get(n, "#999") for n in names]
        for check in transfer:
            labels.append("Frozen PPO (transfer)")
            coll.append(check["rates"]["collision"] * 100)
            near.append(check["rates"]["near_collision"] * 100)
            colors.append(COLORS["frozen_ppo"])
        fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
        for ax, values, title in zip(axes, (coll, near), ("Collisions (%)", "Near-collisions (%)"),
                                     strict=True):
            ax.barh(range(len(values)), values, color=colors)
            ax.set_yticks(range(len(values)), labels, fontsize=8)
            ax.invert_yaxis()
            ax.set_title(title)
            for i, v in enumerate(values):
                ax.text(v, i, f" {v:.2f}", va="center", fontsize=7)
            ax.spines[["top", "right"]].set_visible(False)
        fig.suptitle("E4 late shield: what happens when the shield stops covering everyone")
        fig.tight_layout()
        fig.savefig(FIG / "ext_e4_safety.png", dpi=150)
        plt.close(fig)

    # (d) E2 trade-off
    if "E2" in variants:
        data = episodes("E2")
        fig, ax = plt.subplots(figsize=(6.5, 4.2))
        points = data.groupby(["manager", "training_seed"]).agg(
            deal=("deal", "mean"), wasted=("wasted_yield_s", "mean")).reset_index()
        for manager, group in points.groupby("manager"):
            hollow = manager == "matched_heuristic"  # often identical to B2; draw as a ring
            ax.scatter(group.wasted, group.deal * 100, s=110 if hollow else 40,
                       facecolors="none" if hollow else COLORS.get(manager, "#999"),
                       edgecolors=COLORS.get(manager, "#999"), linewidths=1.5,
                       label=NAMES.get(manager, manager), zorder=3 if hollow else 2)
        ax.set_xlabel("Wasted partner yield per episode (s)")
        ax.set_ylabel("Deal merges (%)")
        ax.set_title("E2: deals kept vs partner effort wasted (one point per model)")
        ax.legend(frameon=False, fontsize=8, loc="lower right")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(FIG / "ext_e2_tradeoff.png", dpi=150)
        plt.close(fig)
    print((SUM / "extension_summary.json").resolve())


if __name__ == "__main__":
    main()

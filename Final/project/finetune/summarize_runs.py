"""Collect the training runs (runs/<name>/config.json + log.csv) into the tuning-set tables and the data-size curve.

Methods, from each run's config:
  E1  pretrained model.pt, interval-embedding weight / 20 (main run)
  E2  pretrained model.pt, no rescaling (control)
  E3  same architecture from scratch (control)
Every run is scored by its best tuning-set MAE (mean over k = 2, 4, 8 on HW1's 56 tuning trips), the epoch whose
checkpoint best.pt holds. Only completed runs with the dist loss, batch 64 and eligible trips count; every table but
seeds uses seed 0 only.

  comparison  full training set, 150 epochs, no early stopping: one row per method and learning rate
  dates       date split (trips_dates.pkl: train October + 11-30, tune 11-30): one row per method and learning rate
  curve       equal budget of 60 epochs x 148 batches (one pass over the full set per epoch) at 500 / 1,000 /
              3,000 / 9,449 training trips; per method and size, the best learning rate is kept
  seeds       full training set, 150 epochs, learning rate 1e-3: mean and sample sd over seeds per method

comparison, curve and seeds use HW1's split (trips_hw1.pkl).
Outputs: runs/eval/tune_runs.csv, tune_comparison.csv, tune_curve.csv, data_size_curve.png, tune_dates.csv,
         tune_seeds.csv
Run: python summarize_runs.py
"""
import json

import matplotlib.pyplot as plt
import pandas as pd

from common import RUNS

LABEL = {"E1": "Fine-tune (Δt scaling)", "E2": "Fine-tune w/o Δt scaling", "E3": "Scratch"}
COLOR = {"E1": "#0072B2", "E3": "#D55E00"}


def method(c):
    if c["init"] == "scratch":
        return "E3"
    return "E1" if c["dt_scale"] == 20 else "E2"


def collect():
    rows = []
    for cfg in sorted(RUNS.glob("*/config.json")):
        c, log = json.loads(cfg.read_text(encoding="utf-8")), cfg.parent / "log.csv"
        if not log.exists():
            continue
        d = pd.read_csv(log)
        best = d.loc[d.tune_MAE.idxmin()]
        rows.append({"run": c["name"], "data": c.get("data", "trips_hw1.pkl"), "method": method(c), "lr": c["lr"],
                     "loss": c.get("loss", "mse"),
                     "n_train": c.get("n_train"), "epochs": c["epochs"], "epoch_steps": c.get("epoch_steps"),
                     "completed": int(d.epoch.max()) == c["epochs"],
                     "seed": c.get("seed", 0),
                     "standard": c.get("loss") == "dist" and c["batch"] == 64
                     and not c.get("all_trips", False) and c.get("warmup_epochs") == 1.0,
                     "best_epoch": int(best.epoch), "tune_MAE": best.tune_MAE,
                     **{f"tune_MAE_k{k}": best[f"tune_MAE_k{k}"] for k in (2, 4, 8)},
                     "zero_shot": d.tune_MAE.iloc[0] if method(c) == "E1" else None})
    return pd.DataFrame(rows)


def main():
    runs = collect()
    out = RUNS / "eval"
    out.mkdir(parents=True, exist_ok=True)
    runs.to_csv(out / "tune_runs.csv", index=False)
    std = runs[runs.completed & runs.standard]
    dates = std[(std.seed == 0) & (std.data == "trips_dates.pkl")]
    if len(dates):
        tab = dates.pivot_table(index=["method", "epochs"], columns="lr", values="tune_MAE")
        tab.to_csv(out / "tune_dates.csv")
        print("date split: best tuning MAE (m) on 100 trips of 11-30 by learning rate\n" + tab.round(1).to_string()
              + "\n")
    hw1 = std[std.data == "trips_hw1.pkl"]
    rep = hw1[(hw1.n_train == hw1.n_train.max()) & (hw1.epochs == 150) & (hw1.lr == 1e-3)]
    cols = ["tune_MAE", "tune_MAE_k2", "tune_MAE_k4", "tune_MAE_k8"]
    seeds = rep.groupby("method")[cols].agg(["mean", "std"])
    seeds.insert(0, "seeds", rep.groupby("method").seed.apply(lambda s: ",".join(map(str, sorted(s)))))
    seeds.to_csv(out / "tune_seeds.csv")
    print("full set, 150 epochs, lr 1e-3: best tuning MAE (m) over seeds, mean and sample sd\n"
          + seeds.round(1).to_string() + "\n")

    ok = hw1[hw1.seed == 0]
    full = ok.n_train == ok.n_train.max()

    comp = ok[full & (ok.epochs == 150)].pivot_table(index="method", columns="lr", values="tune_MAE")
    comp.to_csv(out / "tune_comparison.csv")
    print("full set, 150 epochs: best tuning MAE (m) by learning rate\n" + comp.round(1).to_string())

    budget = (ok.epochs == 60) & (ok.epoch_steps.fillna(148) == 148)  # 148 = ceil(9,449 / 64), the full set's pass
    cur = ok[budget].sort_values("tune_MAE").groupby(["method", "n_train"], as_index=False).first()
    cur = cur[["method", "n_train", "lr", "tune_MAE", "tune_MAE_k2", "tune_MAE_k4", "tune_MAE_k8", "run"]]
    cur.to_csv(out / "tune_curve.csv", index=False)
    grid = ok[budget].pivot_table(index=["method", "n_train"], columns="lr", values="tune_MAE")
    print("\nequal budget (60 x 148 batches): best tuning MAE (m) by size and learning rate\n" + grid.round(1).to_string())
    print("\nkept (best learning rate per method and size)\n"
          + cur.round(1).assign(lr=cur.lr.map("{:g}".format)).to_string(index=False))

    zero = runs.zero_shot.dropna().iloc[0]
    fig, ax = plt.subplots(figsize=(6.4, 4.0), dpi=200)
    ax.axhline(zero, color="#8C8C8C", lw=1.2, ls="--")
    ax.text(cur.n_train.max(), zero - 1.0, f"Zero-shot (Δt scaling): {zero:.1f} m", color="#555555",
            fontsize=8.5, ha="right", va="top")
    for m in ("E1", "E3"):
        d = cur[cur.method == m].sort_values("n_train")
        ax.plot(d.n_train, d.tune_MAE, color=COLOR[m], lw=2, marker="o", ms=6, mec="white", mew=1.5, label=LABEL[m])
        for x, y in zip(d.n_train, d.tune_MAE):
            ax.annotate(f"{y:.1f}", (x, y), textcoords="offset points", xytext=(0, 8 if m == "E3" else -14),
                        ha="center", fontsize=8, color="#333333")
    ax.set_xscale("log")
    ticks = sorted(int(t) for t in cur.n_train.unique())
    ax.set_xticks(ticks, [f"{t:,}" for t in ticks])
    ax.minorticks_off()
    ax.set_xlabel("training trips (eligible, HW1's criteria)")
    ax.set_ylabel("tuning-set MAE (m), mean of k = 2, 4, 8")
    ax.grid(axis="y", color="#E6E6E6", lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_ylim(cur[cur.method.isin(["E1", "E3"])].tune_MAE.min() - 3, zero + 2)
    ax.legend(frameon=False, fontsize=8.5, loc="center right")
    ax.set_title("Equal training budget: 60 epochs x 148 batches", fontsize=10)
    fig.tight_layout()
    fig.savefig(out / "data_size_curve.png")
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()

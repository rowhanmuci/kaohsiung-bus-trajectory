"""Figures for the final-project deck, from the evaluation outputs under runs/.

  res_dates_delta.png   date split (12-01 test): MAE minus HMM's per k, mean over 3 seeds, error bar = seed sd
  res_split_ci.png      Fine-tune (3-seed mean) minus HMM per k on both splits, 95% trip-bootstrap interval
  res_r50.png           date split: each method's MAE under regular k = 2 and under random 50% masking
  res_tune_curves.png   tuning-set MAE per epoch (lr 1e-3, 150 epochs, seed 0): all epochs on a log axis, last 50
  data_size_curve.png   copied from runs/eval/ (summarize_runs.py)
  task_masking.png      the evaluation masks (k = 2, 4, 8 and random 50%) on the HW1 trip of the paper deck
  res_example1/2.png    two 12-01 test trips at k = 8: one where Fine-tune (seed 0) beats HMM, one the reverse
  eda_A/B/C.png         HW1's EDA figures A, B, D (renamed C) redrawn from HW1's tables without titles; A's interval
                        classes without the bracketed notes, B and C only the left panel

Colours: Okabe-Ito (colour-blind safe), one fixed colour per method on every figure.
Run: python make_figures.py [figure function names, e.g. hw1_eda]
"""
import importlib.util
import pickle
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "runs"
ROOT = HERE.parents[2]
HW1 = ROOT / "HW1"
VISIBLE, MASKED, ROAD = "#2a78d6", "#eb6834", "#d9d8d4"  # the paper deck's masking colours
FIG = HERE / "figures"
FIG.mkdir(exist_ok=True)
plt.rcParams.update({"font.family": ["Microsoft JhengHei", "DejaVu Sans"], "axes.unicode_minus": False,
                     "font.size": 12, "xtick.labelsize": 11.5, "ytick.labelsize": 11.5})

SEEDS = {  # method -> runs (seed 0, 1, 2), all October-only, lr 1e-3, 150 epochs
    "Fine-tune": ["F150_E1_lr1e-3", "F150_E1_lr1e-3_s1", "F150_E1_lr1e-3_s2"],
    "Fine-tune w/o Δt scaling": ["F150_E2_lr1e-3", "F150_E2_lr1e-3_s1", "F150_E2_lr1e-3_s2"],
    "Scratch": ["E3_long", "F150_E3_lr1e-3_s1", "F150_E3_lr1e-3_s2"],
}
SINGLE = {"HMM": "hmm", "Linear": "linear", "Zero-shot": "unitraj_zeroshot_dt/20"}
COLOR = {"HMM": "#009E73", "Linear": "#8C8C8C", "Zero-shot": "#CC79A7", "Scratch": "#D55E00",
         "Fine-tune w/o Δt scaling": "#E69F00", "Fine-tune": "#0072B2"}
INK, MUTED, GRID = "#222222", "#666666", "#E6E6E6"


def style(ax):
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK)


def per_method(summary, col="MAE"):
    """{method: (mean per k, sd per k)} from a test_summary.csv (seeds averaged)."""
    s = pd.read_csv(summary)
    out = {}
    for m, run in SINGLE.items():
        r = s[s.method == run].set_index("k")[col]
        out[m] = (r, r * 0)
    for m, runs in SEEDS.items():
        r = s[s.method.isin([f"unitraj_{x}" for x in runs])].groupby("k")[col]
        out[m] = (r.mean(), r.std())
    return out


def dates_delta():
    res = per_method(RUNS / "eval_dates" / "test_summary.csv")
    hmm = res["HMM"][0]
    order = ["Linear", "Zero-shot", "Scratch", "Fine-tune w/o Δt scaling", "Fine-tune"]
    ks = [2, 4, 8]
    fig, ax = plt.subplots(figsize=(7.6, 3.6), dpi=200)
    w = 0.15
    for i, m in enumerate(order):
        mean, sd = res[m]
        x = np.arange(len(ks)) + (i - 2) * (w + 0.02)
        d, e = (mean - hmm).loc[ks].to_numpy(), sd.loc[ks].fillna(0).to_numpy()
        ax.bar(x, d, w, color=COLOR[m], label=m, yerr=e if e.any() else None,
               error_kw={"elinewidth": 1, "capsize": 2, "ecolor": INK})
        for xi, di, ei in zip(x, d, e):  # label beyond the bar end and its error bar
            off = ei + 1.2
            ax.text(xi, di + off if di >= 0 else di - off, f"{di:+.0f}", ha="center",
                    va="bottom" if di >= 0 else "top", fontsize=10.5, color=INK)
    ax.axhline(0, color=INK, lw=1)
    ax.set_xticks(range(len(ks)), [f"k = {k}\n（HMM {hmm[k]:.0f} m）" for k in ks])
    ax.set_ylabel("MAE 減 HMM 的 MAE（m）", color=INK)
    style(ax)
    ax.legend(frameon=False, fontsize=10.5, ncol=3, loc="upper left")
    ax.set_ylim(-15, 62)
    fig.tight_layout()
    fig.savefig(FIG / "res_dates_delta.png")
    plt.close(fig)


def bootstrap(errs, base, runs, k, rng, n=4000):
    x = errs[errs.k == k]
    hm = base[base.k == k].groupby("trip_id").err_m.agg(["sum", "size"])
    u = x[x.method.isin(runs)].groupby(["trip_id", "method"]).err_m.sum().unstack().mean(axis=1)
    t = hm.join(u.rename("ft"), how="inner")
    obs = (t.ft.sum() - t["sum"].sum()) / t["size"].sum()
    idx = rng.integers(0, len(t), (n, len(t)))
    ft, hs, sz = t.ft.to_numpy()[idx].sum(1), t["sum"].to_numpy()[idx].sum(1), t["size"].to_numpy()[idx].sum(1)
    lo, hi = np.percentile((ft - hs) / sz, [2.5, 97.5])
    return obs, lo, hi


def split_ci():
    rng = np.random.default_rng(0)
    runs = [f"unitraj_{r}" for r in SEEDS["Fine-tune"]]
    sets = {"Random-trip split（HW1，224 趟）": (RUNS / "eval" / "test_errors.parquet",
                                              RUNS / "eval_hw1" / "baseline_errors.parquet"),
            "Date split（12/01，500 趟）": (RUNS / "eval_dates" / "test_errors.parquet",
                                         RUNS / "eval_dates" / "test_errors.parquet")}
    colors = ["#8C8C8C", "#0072B2"]
    fig, ax = plt.subplots(figsize=(6.4, 3.3), dpi=200)
    for j, (name, (e_path, b_path)) in enumerate(sets.items()):
        cols = ["trip_id", "k", "method", "err_m"]
        e = pd.read_parquet(e_path, columns=cols)
        b = pd.read_parquet(b_path, columns=cols)
        b = b[b.method == "hmm"]
        for i, k in enumerate((2, 4, 8)):
            obs, lo, hi = bootstrap(e, b, runs, k, rng)
            x = i + (j - 0.5) * 0.28
            ax.errorbar(x, obs, yerr=[[obs - lo], [hi - obs]], fmt="o", ms=7, color=colors[j], mec="white",
                        mew=1.2, elinewidth=1.6, capsize=3, label=name if i == 0 else None)
            ax.text(x + 0.06, obs, f"{obs:+.1f}", fontsize=10.5, color=INK, va="center")
    ax.axhline(0, color=INK, lw=1)
    ax.text(1.45, 0.6, "↑ HMM 較好", fontsize=10.5, color=MUTED, ha="center", va="bottom")
    ax.text(1.45, -0.6, "↓ Fine-tune 較好", fontsize=10.5, color=MUTED, ha="center", va="top")
    ax.set_xticks(range(3), ["k = 2", "k = 4", "k = 8"])
    ax.set_ylabel("Fine-tune 減 HMM 的 MAE（m）", color=INK)
    style(ax)
    ax.legend(frameon=False, fontsize=10.5, loc="lower left")
    fig.tight_layout()
    fig.savefig(FIG / "res_split_ci.png")
    plt.close(fig)


def r50():
    """Date split: the same method's MAE under regular k = 2 and random 50% (about the same number of masked points)."""
    order = ["HMM", "Fine-tune", "Fine-tune w/o Δt scaling", "Scratch", "Linear", "Zero-shot"]
    reg = per_method(RUNS / "eval_dates" / "test_summary.csv")
    rnd = per_method(RUNS / "eval_dates_r50" / "test_summary.csv")
    fig, ax = plt.subplots(figsize=(7.6, 3.4), dpi=200)
    y = np.arange(len(order))[::-1]
    for yi, m in zip(y, order):
        a_, b_ = reg[m][0].loc[2], rnd[m][0].iloc[0]
        ax.plot([a_, b_], [yi, yi], "-", color="#BBBBBB", lw=2.2, zorder=1)
        ax.plot(a_, yi, "o", ms=9, mfc="white", mec=COLOR[m], mew=2, zorder=2)
        ax.plot(b_, yi, "o", ms=9, color=COLOR[m], mec="white", mew=1, zorder=3)
        ax.text(b_ + 2.5, yi, f"+{b_ - a_:.0f}", va="center", fontsize=10.5, color=INK)
    ax.set_yticks(y, order)
    ax.set_xlim(100, 200)
    ax.set_xlabel("MAE（m），Date split（12/01，500 趟）", color=INK)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    handles = [Line2D([], [], ls="", marker="o", ms=9, mfc="white", mec=INK, mew=2, label="Regular k = 2"),
               Line2D([], [], ls="", marker="o", ms=9, color=INK, label="Random 50%")]
    ax.legend(handles=handles, frameon=False, fontsize=10.5, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    fig.tight_layout()
    fig.savefig(FIG / "res_r50.png")
    plt.close(fig)


def tune_curves():
    """Left: every epoch on a log axis (the first epochs are thousands of metres); right: the last epochs."""
    runs = {"Fine-tune": "F150_E1_lr1e-3", "Fine-tune w/o Δt scaling": "F150_E2_lr1e-3", "Scratch": "E3_long"}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.6, 3.5), dpi=200)
    for m, r in runs.items():
        d = pd.read_csv(RUNS / r / "log.csv")
        b = d.loc[d.tune_MAE.idxmin()]
        a1.plot(d.epoch, d.tune_MAE, color=COLOR[m], lw=1.4, label=m)
        z = d[d.epoch >= 100]
        a2.plot(z.epoch, z.tune_MAE, color=COLOR[m], lw=1.6)
        a2.plot(b.epoch, b.tune_MAE, "o", color=COLOR[m], ms=6, mec="white", mew=1)
        off = {"Fine-tune": (0, -14), "Fine-tune w/o Δt scaling": (-14, -14), "Scratch": (2, 8)}[m]
        a2.annotate(f"{b.tune_MAE:.1f}", (b.epoch, b.tune_MAE), textcoords="offset points", xytext=off,
                    ha="center", fontsize=10, color=INK)
    a1.set_yscale("log")
    a1.set_yticks([200, 500, 1000, 2000, 5000], ["200", "500", "1,000", "2,000", "5,000"])
    a1.minorticks_off()
    a1.set_title("全部 150 epochs（對數縱軸）", fontsize=12, color=INK)
    a2.set_title("epoch 100–150；點為最佳 epoch", fontsize=12, color=INK)
    for ax in (a1, a2):
        ax.set_xlabel("epoch", color=INK)
        style(ax)
    a1.set_ylabel("tuning MAE（m）", color=INK)
    top = max(pd.read_csv(RUNS / r / "log.csv").query("epoch >= 100").tune_MAE.max() for r in runs.values())
    a2.set_ylim(170, top + 3)
    a1.legend(frameon=False, fontsize=10.5)
    fig.tight_layout()
    fig.savefig(FIG / "res_tune_curves.png")
    plt.close(fig)


def hw1_eda():
    """HW1's EDA panels redrawn from HW1's own tables with HW1's plotting code and style (HW1/scripts/gps_eda.py):
    problem A both panels, the interval classes without the bracketed explanations; problem B and problem C (HW1's
    D) only their left panel. No titles (the slide title carries them); figure sizes smaller than HW1's so the text
    stays legible at the size the slides show them."""
    gps = HW1 / "data" / "processed" / "gps"
    fixes = pd.read_parquet(gps / "gps_fixes_eda.parquet", columns=["dt_s", "implied_kmh", "express"])
    raw = pd.read_parquet(gps / "gps_reports_raw.parquet", columns=["poll_time", "gps_time"])
    hw1_style = {"font.family": "Microsoft JhengHei", "axes.unicode_minus": False, "figure.dpi": 130,
                 "axes.grid": True, "grid.alpha": 0.3, "font.size": 10, "xtick.labelsize": 10, "ytick.labelsize": 10}
    with plt.rc_context(hw1_style):
        # A: interval histogram + interval classes
        dt = fixes.dt_s.dropna()
        bins = pd.cut(dt, [0, 45, 90, 150, 900, np.inf], labels=["<45 s", "45–90 s", "90–150 s", "150 s–15 min", ">15 min"])
        share, counts = bins.value_counts(normalize=True).sort_index(), bins.value_counts().sort_index()
        fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), gridspec_kw={"width_ratios": [1.4, 1], "wspace": 0.3})
        axes[0].hist(dt.clip(upper=600), bins=120, color="#3182bd")
        axes[0].set_yscale("log"); axes[0].axvline(60, color="r", ls="--", label="標稱 60 s")
        axes[0].set_xlabel("同一台公車相鄰兩次定位的時間差（秒，>600 歸為 600）"); axes[0].set_ylabel("次數（log）"); axes[0].legend()
        axes[1].barh(share.index.astype(str), share.values * 100, color=["#9ecae1", "#31a354", "#fdae6b", "#e6550d", "#a50f15"])
        axes[1].set_xlabel("%"); axes[1].set_xlim(0, 118); axes[1].invert_yaxis()
        for i, (v, c) in enumerate(zip(share.values, counts.values)):
            axes[1].text(v * 100 + 0.8, i, f"{v:.2%}（{c:,}）", va="center", fontsize=9)
        fig.savefig(FIG / "eda_A.png", bbox_inches="tight"); plt.close(fig)
        # B: how old a report is when received
        age = (raw.poll_time - raw.gps_time).dt.total_seconds()
        fig, ax = plt.subplots(figsize=(4.8, 3.6))
        ax.hist(age.clip(lower=1, upper=7200), bins=np.logspace(0, np.log10(7200), 80), color="#756bb1")
        ax.set_xscale("log"); ax.set_yscale("log")
        for s, lab in [(60, "1 min"), (600, "10 min"), (3600, "1 h"), (7200, "2 h")]:
            ax.axvline(s, color="#555", ls=":", lw=0.8); ax.text(s, ax.get_ylim()[1] * 0.3, lab, rotation=90, fontsize=8)
        ax.set_xlabel("收到時，這筆位置已經多舊（poll_time - GPSTime，秒）"); ax.set_ylabel("回報數（log）")
        fig.savefig(FIG / "eda_B.png", bbox_inches="tight"); plt.close(fig)
        # C (HW1's D): implied speed between consecutive fixes, city vs freeway express routes
        v = fixes.dropna(subset=["implied_kmh"])
        fig, ax = plt.subplots(figsize=(4.8, 3.6))
        ax.hist([v[~v.express].implied_kmh.clip(upper=200), v[v.express].implied_kmh.clip(upper=200)], bins=100,
                stacked=True, color=["#3182bd", "#fd8d3c"], label=["市區路線", "國道快線（E 線等）"])
        ax.set_yscale("log"); ax.axvline(100, color="r", ls="--"); ax.legend()
        ax.set_xlabel("相鄰定位換算出的車速（km/h，>200 歸為 200）"); ax.set_ylabel("次數（log）")
        fig.savefig(FIG / "eda_C.png", bbox_inches="tight"); plt.close(fig)
    print("A shares:", {k: f"{v:.2%}" for k, v in share.items()}, "age > 10 min:", f"{(age > 600).mean():.2%}",
          "city > 100 km/h:", int((v[~v.express].implied_kmh > 100).sum()))


def _paper_figures():
    spec = importlib.util.spec_from_file_location("paper_figures", ROOT / "Final" / "paper" / "make_figures.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _roads(box):
    edges = gpd.read_parquet(HW1 / "data" / "static" / "osm" / "kaohsiung_drive_edges.parquet").to_crs(3826)
    return edges.cx[box[0]:box[2], box[1]:box[3]]


def task_masking():
    """Same trip as the paper deck's masking figure; the masks the project evaluates."""
    clean = pd.read_parquet(HW1 / "data" / "processed" / "gps" / "gps_clean.parquet")
    trip = _paper_figures().pick_trip(clean)
    xy = trip[["x", "y"]].to_numpy()
    n = len(xy)
    rng = np.random.default_rng(7)
    masks = {}
    for k in (2, 4, 8):
        keep = np.zeros(n, bool); keep[::k] = True; keep[-1] = True
        masks[f"Regular k = {k}：約 {k} 分鐘一點"] = ~keep
    m = np.zeros(n, bool); m[1 + rng.choice(n - 2, n // 2, replace=False)] = True
    masks["Random 50%：論文的設定"] = m
    pad = 300
    box = (xy[:, 0].min() - pad, xy[:, 1].min() - pad, xy[:, 0].max() + pad, xy[:, 1].max() + pad)
    roads = _roads(box)
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.6), gridspec_kw={"wspace": 0.04})
    fig.subplots_adjust(left=0.01, right=0.99, top=0.84, bottom=0.07)
    for ax, (title, m) in zip(axes, masks.items()):
        roads.plot(ax=ax, color=ROAD, linewidth=0.7, zorder=1)
        ax.plot(xy[:, 0], xy[:, 1], "-", color="#8a8984", lw=0.8, alpha=0.6, zorder=2)
        ax.plot(xy[~m, 0], xy[~m, 1], "o", ms=5, color=VISIBLE, mec="white", mew=0.6, zorder=3)
        ax.plot(xy[m, 0], xy[m, 1], "o", ms=6, mfc="white", mec=MASKED, mew=1.8, zorder=4)
        ax.set_xlim(box[0], box[2]); ax.set_ylim(box[1], box[3]); ax.set_aspect("equal")
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(f"{title}\nmasked {m.sum()} / {n}", fontsize=15, color=INK)
    handles = [Line2D([], [], ls="", marker="o", ms=7, color=VISIBLE, label="visible points（輸入）"),
               Line2D([], [], ls="", marker="o", ms=7, mfc="white", mec=MASKED, mew=1.8, label="masked points（要還原的答案）")]
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=15, bbox_to_anchor=(0.5, -0.05))
    fig.savefig(FIG / "task_masking.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def examples(k=8):
    """Two 12-01 test trips (40-70 fixes) at k: the largest Fine-tune win over HMM in MAE among trips whose two MAEs
    are both below the 90th percentile, and the largest HMM win under the same rule. One figure per trip."""
    e = pd.read_parquet(RUNS / "eval_dates" / "test_errors.parquet")
    e = e[(e.k == k) & e.method.isin(["hmm", "unitraj_F150_E1_lr1e-3"])]
    trips = {t["trip_id"]: t for t in pickle.load(open(HERE.parent / "data" / "processed" / "trips_dates.pkl", "rb"))
             if t["split"] == "test"}
    mae = e.groupby(["trip_id", "method"]).err_m.mean().unstack()
    n = pd.Series({t: len(tr["t"]) for t, tr in trips.items()})
    mae = mae[(n.reindex(mae.index).between(40, 70)) & (mae.max(axis=1) < mae.stack().quantile(.9))]
    diff = mae["unitraj_F150_E1_lr1e-3"] - mae["hmm"]
    picks = [diff.idxmin(), diff.idxmax()]
    names = {"hmm": "HMM", "unitraj_F150_E1_lr1e-3": "Fine-tune"}
    handles = [Line2D([], [], ls="", marker="s", ms=8, color=INK, label="保留的點"),
               Line2D([], [], ls="", marker="o", ms=8, mfc="white", mec=MASKED, mew=1.5, label="被遮的真實點"),
               Line2D([], [], ls="", marker="o", ms=8, color=COLOR["HMM"], label="HMM 還原"),
               Line2D([], [], ls="", marker="o", ms=8, color=COLOR["Fine-tune"], label="Fine-tune 還原"),
               Line2D([], [], color=INK, lw=0.8, alpha=0.6, label="誤差")]
    for j, tid in enumerate(picks, 1):
        tr = trips[tid]
        xy = tr["xy"]
        keep = np.zeros(len(xy), bool); keep[::k] = True; keep[-1] = True
        pad = 250
        box = (xy[:, 0].min() - pad, xy[:, 1].min() - pad, xy[:, 0].max() + pad, xy[:, 1].max() + pad)
        roads = _roads(box)
        fig, axes = plt.subplots(1, 2, figsize=(11, 5.6), gridspec_kw={"wspace": 0.04})
        fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.08)
        for ax, m in zip(axes, ["hmm", "unitraj_F150_E1_lr1e-3"]):
            p = e[(e.trip_id == tid) & (e.method == m)].sort_values("idx")
            roads.plot(ax=ax, color=ROAD, linewidth=0.8, zorder=1)
            ax.plot(xy[:, 0], xy[:, 1], "-", color="#8a8984", lw=0.9, alpha=0.7, zorder=2)
            for (_, r) in p.iterrows():
                ax.plot([xy[int(r.idx), 0], r.x], [xy[int(r.idx), 1], r.y], "-", color=INK, lw=0.7, alpha=0.5, zorder=3)
            ax.plot(xy[keep, 0], xy[keep, 1], "s", ms=7, color=INK, mec="white", mew=0.6, zorder=6)
            ax.plot(xy[~keep, 0], xy[~keep, 1], "o", ms=7, mfc="white", mec=MASKED, mew=1.6, zorder=4)
            ax.plot(p.x, p.y, "o", ms=6, color=COLOR[names[m]], mec="white", mew=0.5, zorder=5)
            ax.set_xlim(box[0], box[2]); ax.set_ylim(box[1], box[3]); ax.set_aspect("equal")
            ax.set_xticks([]); ax.set_yticks([])
            ax.set_title(f"{names[m]}：MAE {mae.loc[tid, m]:.0f} m", fontsize=16, color=INK)
        fig.canvas.draw()  # the axes shrink to the map's aspect; put the legend right under them
        y0 = min(ax.get_position().y0 for ax in axes)
        fig.legend(handles=handles, loc="upper center", ncol=5, frameon=False, fontsize=14, bbox_to_anchor=(0.5, y0 - 0.01))
        fig.savefig(FIG / f"res_example{j}.png", bbox_inches="tight", dpi=200)
        plt.close(fig)
    print("examples:", [(t, len(trips[t]["t"]), mae.loc[t].round(0).to_dict()) for t in picks])


def data_size_curve():
    shutil.copy(RUNS / "eval" / "data_size_curve.png", FIG / "data_size_curve.png")


if __name__ == "__main__":
    import sys
    ALL = [hw1_eda, task_masking, examples, dates_delta, split_ci, r50, tune_curves, data_size_curve]
    for f in ALL:
        if len(sys.argv) == 1 or f.__name__ in sys.argv[1:]:
            f()
    print("->", FIG)

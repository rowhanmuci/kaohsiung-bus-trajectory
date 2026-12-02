"""Our own figures (the papers' figures are cropped in build_pptx.py).

In the deck:
  figures/own_masking_hw1.png   UniTraj's four masking strategies drawn on one real HW1 Kaohsiung bus trip
  figures/own_rope.png          RoPE with UniTraj's settings: the score depends only on the offset j - i, and decays
For the notes (UniTraj_notes.md):
  figures/own_mask_rope.png     how a [MASK] token, which has no coordinates, finds its visible neighbours
  figures/notes_rdp_example.png RDP on a 7-point example, step by step

Run: python make_figures.py   (needs the HW1 data: HW1/data/processed/gps/gps_clean.parquet and the OSM network)
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import geopandas as gpd  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = Path(__file__).resolve().parent
HW1 = HERE.parents[1] / "HW1"
FIG = HERE / "figures"
INK, INK2, MUTED, ROAD = "#0b0b0b", "#52514e", "#8a8984", "#d9d8d4"
VISIBLE, MASKED = "#2a78d6", "#eb6834"  # same blue / orange as the HW1 figures

font_manager.fontManager.addfont("C:/Windows/Fonts/msjh.ttc")
plt.rcParams.update({"font.family": "Microsoft JhengHei", "axes.unicode_minus": False, "figure.dpi": 130,
                     "axes.edgecolor": MUTED, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "savefig.dpi": 200})


def rdp_keypoints(xy, eps):
    """Interior points kept by Ramer-Douglas-Peucker with tolerance eps (UniTraj's key points, Algorithm 1)."""
    keep = set()

    def rec(s, e):
        if e <= s + 1:
            return
        a, b = xy[s], xy[e]
        ab = b - a
        L = np.hypot(*ab) or 1.0
        d = np.abs(ab[0] * (xy[s + 1:e, 1] - a[1]) - ab[1] * (xy[s + 1:e, 0] - a[0])) / L
        k = int(np.argmax(d))
        if d[k] > eps:
            keep.add(s + 1 + k)
            rec(s, s + 1 + k)
            rec(s + 1 + k, e)

    rec(0, len(xy) - 1)
    return np.array(sorted(keep), dtype=int)


def key_points(xy, rng, eps=11.0):
    """Key points as in the official dataset code: RDP with epsilon 1e-4 degrees (about 11 m), endpoints excluded,
    at most half of the points (a random subset when RDP finds more)."""
    idx = rdp_keypoints(xy, eps)
    return np.sort(rng.choice(idx, len(xy) // 2, replace=False)) if len(idx) > len(xy) // 2 else idx


def pick_trip(clean, eps=120.0):
    """A typical city trip (40-60 fixes, about the HW1 median of 46) with several clear turns and a compact shape."""
    g = clean[~clean.express].groupby("trip_id")
    n = g.size()
    for tid in n[(n >= 40) & (n <= 60)].index:
        t = clean[clean.trip_id == tid].sort_values("gps_time")
        xy = t[["x", "y"]].to_numpy()
        span = np.ptp(xy, axis=0)
        if 0.6 <= span[0] / max(span[1], 1) <= 1.6 and 4 <= len(rdp_keypoints(xy, eps)) <= 8:
            return t
    raise SystemExit("no suitable trip")


def masking_hw1():
    clean = pd.read_parquet(HW1 / "data" / "processed" / "gps" / "gps_clean.parquet")
    trip = pick_trip(clean)
    xy = trip[["x", "y"]].to_numpy()
    n = len(xy)
    rng = np.random.default_rng(7)
    masks = {
        "Random Masking\n零星掉點": np.sort(rng.choice(n, n // 2, replace=False)),
        "Block Masking\n隧道、斷訊": np.arange(n // 3, n // 3 + n * 2 // 5),
        "Key Points Masking（RDP）\n轉彎處缺點": key_points(xy, rng),
        "Last N Masking\n預測未來": np.arange(n - n // 4, n),
    }
    edges = gpd.read_parquet(HW1 / "data" / "static" / "osm" / "kaohsiung_drive_edges.parquet").to_crs(3826)
    pad = 300
    box = (xy[:, 0].min() - pad, xy[:, 1].min() - pad, xy[:, 0].max() + pad, xy[:, 1].max() + pad)
    roads = edges.cx[box[0]:box[2], box[1]:box[3]]
    fig, axes = plt.subplots(1, 4, figsize=(16, 4.6), gridspec_kw={"wspace": 0.04})
    fig.subplots_adjust(left=0.01, right=0.99, top=0.84, bottom=0.07)
    for ax, (title, idx) in zip(axes, masks.items()):
        roads.plot(ax=ax, color=ROAD, linewidth=0.7, zorder=1)
        m = np.zeros(n, bool)
        m[idx] = True
        ax.plot(xy[:, 0], xy[:, 1], "-", color=MUTED, lw=0.8, alpha=0.6, zorder=2)
        ax.plot(xy[~m, 0], xy[~m, 1], "o", ms=5, color=VISIBLE, mec="white", mew=0.6, zorder=3)
        ax.plot(xy[m, 0], xy[m, 1], "o", ms=6, mfc="white", mec=MASKED, mew=1.8, zorder=4)
        ax.set_xlim(box[0], box[2]); ax.set_ylim(box[1], box[3]); ax.set_aspect("equal")
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(f"{title}（masked {m.sum()} / {n}）", fontsize=15, color=INK)
    handles = [Line2D([], [], ls="", marker="o", ms=7, color=VISIBLE, label="visible points（encoder input）"),
               Line2D([], [], ls="", marker="o", ms=7, mfc="white", mec=MASKED, mew=1.8, label="masked points（decoder 重建）")]
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=15, bbox_to_anchor=(0.5, -0.05))
    fig.suptitle(f"UniTraj 的四種 masking strategy，套用在一趟 HW1 高雄公車：{trip.route_name.iloc[0]}，"
                 f"{trip.gps_time.iloc[0]:%m/%d %H:%M}，sampling interval 60 秒", fontsize=16, color=INK, y=1.02)
    fig.savefig(FIG / "own_masking_hw1.png", bbox_inches="tight")
    plt.close(fig)
    print("masking example:", trip.route_name.iloc[0], trip.plate.iloc[0], n, "fixes")


ROPE_D, ROPE_N = 128, 200  # UniTraj: embedding dimension d = 128, trajectories padded to 200 points (Appendix C.5)


def rope():
    """RoPE with UniTraj's settings (Appendix C.2, Eq. 42): point i, dimension pair k = 0..d/2-1 is rotated by
    theta_i = i / 10000^(2k/d). With q = k = all-ones vectors the score q_rot(i) . k_rot(j) shows the effect of
    position alone: each pair contributes cos((j - i) / 10000^(2k/d)); the plot shows their mean (1 at j = i)."""
    d, n = ROPE_D, ROPE_N
    freq = 10000.0 ** (-2 * np.arange(d // 2) / d)
    i = np.arange(n)
    score = np.cos((i[None, :] - i[:, None])[..., None] * freq).mean(-1)
    with plt.rc_context({"font.size": 14, "xtick.labelsize": 13, "ytick.labelsize": 13}):
        fig, axes = plt.subplots(1, 2, figsize=(10, 3.9), gridspec_kw={"width_ratios": [1, 1.3], "wspace": 0.38})
        im = axes[0].imshow(score, cmap="Blues", origin="upper", vmin=score.min(), vmax=1)
        axes[0].set_xticks([0, 100, 199]); axes[0].set_yticks([0, 100, 199])
        axes[0].set_xlabel("key position j"); axes[0].set_ylabel("query position i")
        axes[0].set_title("(a) 每一對 (i, j) 的 score\n同一條對角線的值相同", fontsize=15, color=INK)
        fig.colorbar(im, ax=axes[0], fraction=0.046, pad=0.04)
        o = np.arange(-(n - 1), n)
        axes[1].plot(o, np.cos(o[:, None] * freq).mean(-1), color=VISIBLE, lw=1.6)
        axes[1].axvline(0, color=MUTED, lw=0.8, ls="--")
        axes[1].set_xlabel("relative position j - i")
        axes[1].set_ylabel("attention score")
        axes[1].set_title("(b) score 只和 j - i 有關\n距離越遠越小", fontsize=15, color=INK)
        axes[1].grid(color="#ececea")
        fig.text(0.5, -0.1, f"自繪示意圖：d = {d}；第 i 個點的第 k 組維度旋轉 " + r"$\theta_i = i\,/\,10000^{2k/d}$"
                 f"（k = 0, …, {d // 2 - 1}）\nq、k 設為全 1 向量（只看 position 的影響）；position 0–{n - 1}（padding 200）",
                 ha="center", va="top", fontsize=14, color=INK2, linespacing=1.5)
    fig.savefig(FIG / "own_rope.png", bbox_inches="tight")
    plt.close(fig)


def mask_rope():
    """Schematic, as the paper describes it: the decoder input is visible tokens + mask tokens in the original order;
    RoPE gives each token its position."""
    fig, ax = plt.subplots(figsize=(12, 3.6))
    vis = [1, 2, 4, 7, 8]
    target = 5
    for p in range(1, 10):
        masked = p not in vis
        ax.add_patch(plt.Rectangle((p - 0.4, 0), 0.8, 0.8, fc="white" if masked else VISIBLE,
                                   ec=MASKED if masked else VISIBLE, lw=2.2 if p == target else 1.5, zorder=3))
        ax.text(p, 0.4 if masked else 0.52, "[M]" if masked else f"p{p}", ha="center", va="center", fontsize=15,
                color=MASKED if masked else "white", zorder=4)
        if not masked:
            ax.text(p, 0.2, f"{p - target:+d}", ha="center", va="center", fontsize=13, color="white", zorder=4)
        ax.text(p, -0.28, f"{p}", ha="center", va="center", fontsize=13, color=INK2)
    for p in vis:
        rad = 0.35 if p < target else -0.35
        ax.annotate("", xy=(p, 0.85), xytext=(target, 0.85),
                    arrowprops=dict(arrowstyle="->", color=INK2, lw=1.3, connectionstyle=f"arc3,rad={rad}"))
    ax.text(0.3, -0.28, "position", ha="right", va="center", fontsize=13, color=INK2)
    ax.text(target, 1.75, "position 5 的 mask token 做 attention 時，RoPE 提供 relative position j - i（藍色方塊下半的數字）",
            ha="center", fontsize=14, color=INK)
    ax.text(9.8, 0.4, "decoder input：\nvisible tokens（encoder output）\n＋mask tokens", fontsize=14, color=INK, va="center")
    ax.text(0.4, -0.75, "mask token 沒有座標，位置資訊來自 RoPE；ICR 讓每一格是固定的 Δt，"
            "所以「差幾格」就是「差幾個 Δt」。attention weight 由學習得到（示意圖）。", fontsize=13, color=INK2)
    ax.set_xlim(-0.6, 13.2); ax.set_ylim(-1.0, 2.0); ax.axis("off")
    fig.savefig(FIG / "own_mask_rope.png", bbox_inches="tight")
    plt.close(fig)


def rdp_example():
    """The notes' RDP example: 7 points (units of 100 m), epsilon 0.5; one key point (P4) survives."""
    pts = np.array([(0, 0), (1, 0.1), (2, 0), (3, 0.1), (3, 1), (3.1, 2), (3, 3)], dtype=float)
    eps = 0.5
    names = [f"P{i + 1}" for i in range(len(pts))]

    def foot(p, a, b):
        ab = b - a
        return a + np.dot(p - a, ab) / np.dot(ab, ab) * ab

    def dist(p, a, b):
        return float(np.linalg.norm(p - foot(p, a, b)))

    def band(ax, a, b):
        n = np.array([-(b - a)[1], (b - a)[0]]) / np.linalg.norm(b - a) * eps
        poly = np.array([a + n, b + n, b - n, a - n])
        ax.fill(poly[:, 0], poly[:, 1], color=VISIBLE, alpha=0.10, lw=0)
        ax.plot(*np.c_[a, b], "--", color=VISIBLE, lw=1.6)

    def points(ax, key=()):
        ax.plot(pts[:, 0], pts[:, 1], "-", color=MUTED, lw=0.8, alpha=0.6)
        for i, (p, nm) in enumerate(zip(pts, names)):
            k = i in key
            ax.plot(*p, "o", ms=10 if k else 7, mfc="white" if k else INK2, mec=MASKED if k else INK2, mew=2.2 if k else 1)
            ax.text(p[0] - 0.12, p[1] + 0.12, nm, fontsize=12, color=INK, ha="right")

    def segment_distances(ax, a, b, idx, highlight=None, near_point=False):
        """Perpendicular from each point to segment a-b, labelled with its length (point names sit upper-left,
        so labels sit beside the dotted line on the segment-direction side, or lower-right of the point when the
        distance is tiny)."""
        u = (b - a) / np.linalg.norm(b - a)
        for i in idx:
            f = foot(pts[i], a, b)
            d = dist(pts[i], a, b)
            col = MASKED if i == highlight else INK2
            ax.plot([pts[i][0], f[0]], [pts[i][1], f[1]], ":", color=col, lw=1.5)
            x, y = (pts[i][0] + 0.12, pts[i][1] - 0.3) if near_point else (pts[i] + f) / 2 + 0.22 * u
            ax.text(x, y, f"{d:.2f}", fontsize=11, color=col, va="center",
                    fontweight="bold" if i == highlight else None)

    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2), gridspec_kw={"wspace": 0.12})
    ax = axes[0]
    band(ax, pts[0], pts[6])
    segment_distances(ax, pts[0], pts[6], range(1, 6), highlight=3)
    points(ax)
    ax.set_title("Step 1：連接首尾 P1–P7\n最遠的 P4 距離 2.05 > ε → P4 是 key point", fontsize=13, color=INK)
    ax = axes[1]
    band(ax, pts[0], pts[3]); band(ax, pts[3], pts[6])
    segment_distances(ax, pts[0], pts[3], [1, 2], near_point=True)
    segment_distances(ax, pts[3], pts[6], [4, 5], near_point=True)
    points(ax, key=(3,))
    ax.set_title("Step 2：在 P4 切成兩段\n兩段的最大距離 0.07、0.10 < ε → 停止", fontsize=13, color=INK)
    ax = axes[2]
    ax.plot(pts[[0, 3, 6], 0], pts[[0, 3, 6], 1], "-", color=VISIBLE, lw=2.2)
    points(ax, key=(3,))
    ax.set_title("結果：保留 P1、P4、P7\nKey Points Masking 遮掉 P4（首尾除外）", fontsize=13, color=INK)
    for ax in axes:
        ax.set_xlim(-0.8, 3.9); ax.set_ylim(-0.8, 3.6); ax.set_aspect("equal")
        ax.set_xticks([]); ax.set_yticks([])
    handles = [Line2D([], [], color=VISIBLE, lw=1.6, ls="--", label="線段"),
               plt.Rectangle((0, 0), 1, 1, color=VISIBLE, alpha=0.10, label=f"容許範圍 ε = {eps}（50 m）"),
               Line2D([], [], ls="", marker="o", ms=10, mfc="white", mec=MASKED, mew=2.2, label="key point")]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=12, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle("RDP（Ramer–Douglas–Peucker）找 key points 的過程（單位 100 m）", fontsize=14, color=INK, y=1.02)
    fig.savefig(FIG / "notes_rdp_example.png", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    FIG.mkdir(exist_ok=True)
    masking_hw1()
    rope()
    mask_rope()
    rdp_example()
    print("figures written to", FIG)

"""Presentation charts for the evaluation (docs/charts/, PNG at 200 dpi).

* ``eval_per_class.png``  headline stat tiles + dot plot of recall per defect class with the exact
  one-sided 95 % Clopper-Pearson lower bound drawn as an interval, grouped critical / major / hold-out
* ``eval_throughput.png`` seconds per label for compile and verify: one worker vs the warm pool

Palette: validated reference slots (blue #257de0, orange #f47230), text inks #191919 / #5f6b7a,
hairline grid. One series per chart region, so identity never depends on colour alone.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from .. import config as C  # noqa: E402

DOCS = C.ROOT / "docs" / "charts"
INK, INK2, GRID, SLOT1, SLOT2, NAVY = "#191919", "#5f6b7a", "#e4e8ee", "#257de0", "#f47230", "#0F2C4C"


def _font() -> str:
    for name in ("segoeui.ttf", "calibri.ttf", "arial.ttf"):
        p = C.FONT_DIR / name
        if p.exists():
            font_manager.fontManager.addfont(str(p))
            return font_manager.FontProperties(fname=str(p)).get_name()
    return "DejaVu Sans"


def _pct(x: float, nd: int = 1) -> str:
    return f"{100 * x:.{nd}f}%"


def per_class(summary: dict, path: Path) -> Path:
    """Stat tiles + dot plot: pooled evidence first (with the go-live gate), then every class."""
    plt.rcParams.update({"font.family": _font(), "font.size": 10.5})
    rows = summary["per_class"]
    cm, cl, ho, mj = summary["critical_main"], summary["clean"], summary["holdout"], summary["major"]
    pooled = [{"label": f"All {cm['classes']} critical classes pooled", **cm, "gate": True},
              {"label": f"{ho['classes']} hold-out classes pooled", **ho},
              {"label": f"{mj['classes']} major / policy classes pooled", **mj}]
    groups = [("Pooled evidence (go-live gate applies to critical recall)", [
                  {"label": r["label"], "caught": r["caught"], "n": r["n"], "recall": r["recall"],
                   "lower_95_one_sided": r["lower_95_one_sided"], "gate": r.get("gate", False), "pooled": True}
                  for r in pooled if r["n"]]),
              ("Critical defect classes", [r for r in rows if r["group"] == "main" and r["severity"] == "critical"]),
              ("Major / company-policy classes", [r for r in rows if r["group"] == "main" and r["severity"] == "major"]),
              ("Hold-out classes (excluded from development runs; same check families as D02 / D05)",
               [r for r in rows if r["group"] == "holdout"])]
    items, y = [], 0.0
    for title, rs in groups:
        if not rs:
            continue
        items.append(("header", title, y))
        y += 0.9
        for r in rs:
            items.append(("row", r, y))
            y += 1.0
        y += 0.35
    row_in = 0.30
    top_in, tiles_in, gap_in, axis_in, foot_in = 0.25, 1.05, 0.55, 0.62, 0.48
    H = top_in + tiles_in + gap_in + y * row_in + axis_in + foot_in
    fig = plt.figure(figsize=(12.8, H), dpi=200)
    tiles = fig.add_axes([0.03, 1 - (top_in + tiles_in) / H, 0.94, tiles_in / H])
    tiles.axis("off")
    art = summary.get("artwork_level", {})
    acm, acl = art.get("critical_main", {}), art.get("clean", {})
    stats = [("\u2265 " + _pct(cm["lower_95_one_sided"], 2), "critical recall, one-sided 95% lower bound",
              f"{cm['caught']:,} / {cm['n']:,} critical defects caught (labels)"),
             (f"{cl['false_alarms']} / {cl['n_clean']}", "false alarms on clean labels",
              f"95% upper bound {_pct(cl['upper_95_one_sided'], 2)} (gate \u2264 5.00%)"),
             ("\u2265 " + _pct(acm.get("lower_95_one_sided", 0), 2), "artwork-level (clustered) lower bound",
              f"{acm.get('n_units', 0)} units; clean artworks: UB {_pct(acl.get('upper_95_one_sided', 1), 2)}"),
             (f"{ho['caught']} / {ho['n']}" if ho["n"] else "n/a", "hold-out defects caught",
              f"lower bound {_pct(ho['lower_95_one_sided'], 2)} (not used in development runs)")]
    for i, (big, l1, l2) in enumerate(stats):
        x = 0.0 + i * 0.25
        tiles.text(x, 0.66, big, fontsize=25, color=NAVY, fontweight="bold", transform=tiles.transAxes)
        tiles.text(x, 0.30, l1, fontsize=9.8, color=INK, transform=tiles.transAxes)
        tiles.text(x, 0.08, l2, fontsize=9.8, color=INK2, transform=tiles.transAxes)
    ax_l, ax_w = 0.40, 0.42
    ax_b = (axis_in + foot_in) / H
    ax_h = (y * row_in) / H
    ax = fig.add_axes([ax_l, ax_b, ax_w, ax_h])
    lab_x = (0.03 - ax_l) / ax_w
    c1_x, c2_x = 1.03, 1.215
    lo_axis = min(0.90, min((r["lower_95_one_sided"] for r in rows), default=0.9) - 0.01)
    for kind, r, yy in items:
        if kind == "header":
            ax.text(lab_x, yy, r, transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=10.6,
                    fontweight="bold", color=NAVY)
            if yy == 0:
                ax.text(c1_x, yy, "caught", transform=ax.get_yaxis_transform(), ha="left", va="center",
                        fontsize=9, color=INK2)
                ax.text(c2_x, yy, "lower 95%", transform=ax.get_yaxis_transform(), ha="left", va="center",
                        fontsize=9, color=INK2)
            continue
        pooled_row = r.get("pooled", False)
        col = NAVY if pooled_row else SLOT1
        ax.plot([r["lower_95_one_sided"], r["recall"]], [yy, yy], color=col, lw=2.6 if pooled_row else 2.0,
                solid_capstyle="round")
        ax.plot([r["lower_95_one_sided"]], [yy], marker="|", ms=10, mew=2.2, color=col)
        ax.plot([r["recall"]], [yy], marker="o", ms=8, color=col, mec="white", mew=1.5, zorder=3)
        if r.get("gate"):
            ax.plot([0.995, 0.995], [yy - 0.42, yy + 0.42], color=SLOT2, lw=2.2, zorder=4)
            ax.text(0.995, yy - 0.5, "gate 99.5%", ha="center", va="bottom", fontsize=8.8, color=INK)
        label = r["label"] if pooled_row else f"{r['class']}  {r['title'].replace('HOLD-OUT: ', '')}"
        ax.text(lab_x, yy, label, transform=ax.get_yaxis_transform(), ha="left", va="center",
                fontsize=9.8, color=INK, fontweight="bold" if pooled_row else "normal")
        ax.text(c1_x, yy, f"{r['caught']:,}/{r['n']:,}", transform=ax.get_yaxis_transform(), ha="left",
                va="center", fontsize=9.8, color=INK)
        ax.text(c2_x, yy, _pct(r["lower_95_one_sided"], 2 if pooled_row else 1), transform=ax.get_yaxis_transform(),
                ha="left", va="center", fontsize=9.8, color=INK if pooled_row else INK2,
                fontweight="bold" if pooled_row else "normal")
    ax.set_ylim(y - 0.2, -0.6)
    ax.set_xlim(lo_axis, 1.003)
    ax.set_yticks([])
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{100 * v:.0f}%"))
    ax.tick_params(axis="x", colors=INK2, labelsize=9.5, length=0)
    ax.grid(axis="x", color=GRID, lw=0.8)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.set_xlabel(f"dot = observed recall, bar = exact one-sided 95% Clopper-Pearson interval "
                  f"(axis starts at {round(100 * lo_axis)}%)", color=INK2, fontsize=9.3, labelpad=6)
    ts = summary["protocol"]["ts"].replace("T", " ").replace("Z", " UTC")
    fig.text(0.03, 0.30 / H, "Blind Verify agent, seeded-defect evaluation on synthetic demo labels: "
                            f"{summary['cases']['total']:,} rendered labels, final run {ts} (seed {summary['protocol']['seed']}). "
                            "Caught = release blocked AND the defect localised by an expected check.",
             fontsize=8.8, color=INK2)
    fig.text(0.03, 0.12 / H, "In-distribution test (labels rendered by LabelTwin itself). Label-level bounds treat labels "
                            "as independent; artwork-level bounds count one trial per artwork / (class, variant).",
             fontsize=8.8, color=INK2)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path


def throughput(summary: dict, path: Path) -> Path | None:
    tp = summary.get("throughput")
    if not tp:
        return None
    plt.rcParams.update({"font.family": _font(), "font.size": 10.5})
    fig = plt.figure(figsize=(9.6, 4.1), dpi=200)
    ax = fig.add_axes([0.25, 0.2, 0.66, 0.52])
    cats = ["Compile\n(layout + PDF + PNG)", "Blind verify\n(PDF text + 300 dpi PNG)"]
    one = [tp["compile_s_per_label_1_worker"], tp["verify_s_per_label_1_worker"]]
    pool = [tp["compile_wall_s_per_label_pool"], tp["verify_wall_s_per_label_pool"]]
    h, ys = 0.26, [0.0, 1.0]
    ax.barh([v - h / 2 - 0.03 for v in ys], one, height=h, color=SLOT1, label="1 worker (sequential)")
    ax.barh([v + h / 2 + 0.03 for v in ys], pool, height=h, color=SLOT2,
            label=f"{tp['pool_workers']}-worker pool (wall time per label)")
    rg = tp.get("range", {})
    keys = [("compile_s_per_label_1_worker", "compile_wall_s_per_label_pool"),
            ("verify_s_per_label_1_worker", "verify_wall_s_per_label_pool")]
    for (k1, k2), v, a, b in zip(keys, ys, one, pool):
        for key, val, yy in ((k1, a, v - h / 2 - 0.03), (k2, b, v + h / 2 + 0.03)):
            lo, hi = rg.get(key, [val, val])
            if hi > lo:
                ax.plot([lo, hi], [yy, yy], color=INK, lw=1.2, zorder=4)
                ax.plot([lo, lo], [yy - 0.06, yy + 0.06], color=INK, lw=1.2, zorder=4)
                ax.plot([hi, hi], [yy - 0.06, yy + 0.06], color=INK, lw=1.2, zorder=4)
            txt = f"{val:.3f} s" + (f"  ({lo:.3f}-{hi:.3f})" if hi > lo else "")
            ax.text(max(val, hi) + 0.006, yy, txt, va="center", fontsize=9.2, color=INK)
    ax.set_yticks(ys, cats, color=INK)
    ax.invert_yaxis()
    hi_all = max([max(one)] + [rg[k][1] for pair in keys for k in pair if k in rg])
    ax.set_xlim(0, hi_all * 1.42)
    ax.set_xlabel("seconds per label (lower is better)", color=INK2, fontsize=9.5)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="both", length=0, labelsize=9.5)
    ax.legend(loc="lower right", frameon=False, fontsize=9.2)
    pj = tp["projection"]
    fig.text(0.03, 0.90, f"Throughput on one laptop ({summary['protocol']['machine']['cpu_threads']} threads)",
             fontsize=12.5, color=NAVY, fontweight="bold")
    pr = pj.get("range", {})
    rv = pr.get("reverify_minutes", [pj["reverify_minutes"]] * 2)
    rc = pr.get("recompile_and_reverify_minutes", [pj["recompile_and_reverify_minutes"]] * 2)
    n = tp.get("repetitions", 1)
    fig.text(0.03, 0.82, f"Projected for {pj['variants']:,} label variants on {pj['workers']} workers: re-verify "
                         f"{pj['reverify_minutes']} min ({rv[0]}-{rv[1]})  -  recompile + re-verify "
                         f"{pj['recompile_and_reverify_minutes']} min ({rc[0]}-{rc[1]}); linear extrapolation",
             fontsize=9.6, color=INK2)
    ts = summary["protocol"]["ts"].replace("T", " ").replace("Z", " UTC")
    fig.text(0.03, 0.035, f"Median of {n} benchmark repetitions (bars), whiskers = min-max; measured {ts}. Machine "
                          "time varies by up to +/- 40 % between runs on this laptop.", fontsize=8.6, color=INK2)
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)
    return path


def make_all(summary: dict) -> dict:
    out = {"per_class": str(per_class(summary, DOCS / "eval_per_class.png").relative_to(C.ROOT)).replace("\\", "/")}
    t = throughput(summary, DOCS / "eval_throughput.png")
    if t:
        out["throughput"] = str(t.relative_to(C.ROOT)).replace("\\", "/")
    return out

"""All charts. Uses Figure objects directly (no pyplot) so it is thread-safe."""
import io
import math
from collections import Counter

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Wedge, Circle, FancyBboxPatch, Patch

import skin
from skin import tr

# European (single-zero) wheel, clockwise from 0
WHEEL = [0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5,
         24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26]
POS = {num: i for i, num in enumerate(WHEEL)}
N = 37
STEP = 360 / N
GREY = skin.ZERO


def _png(fig, dpi=150):
    buf = io.BytesIO()
    FigureCanvasAgg(fig)
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    buf.seek(0)
    return buf.getvalue()


def _unit(i):
    """Unit vector of pocket i (0 at the top, clockwise)."""
    a = math.radians(90 - i * STEP)
    return np.array([math.cos(a), math.sin(a)])


def _ring(ax, labels, label_colors=None):
    for i, lab in enumerate(labels):
        c = 90 - i * STEP
        ax.add_patch(Wedge((0, 0), 1.0, c - STEP * 0.4, c + STEP * 0.4, width=0.08,
                           color=GREY if i == 0 else skin.INK, lw=0))
        u = _unit(i) * 1.1
        ax.text(u[0], u[1], str(lab), ha="center", va="center", fontsize=8,
                color=GREY if i == 0 else skin.INK)


def _setup(title, h=7.6):
    fig = Figure(figsize=(7, h))
    ax = fig.add_axes([0, 0, 1, 0.93])
    ax.set_aspect("equal")
    ax.set_xlim(-1.3, 1.3)
    ax.set_ylim(-1.3, 1.3)
    ax.axis("off")
    fig.text(0.03, 0.96, title, fontsize=15, ha="left", va="center")
    return fig, ax


# 1) chord diagram: ring in wheel order, one chord per consecutive pair of spins
def chord_wheel(spins):
    fig, ax = _setup(tr(f"Roulette: {len(spins)} spins (wheel order)"))
    _ring(ax, skin.ring_labels(WHEEL))
    r = 0.9
    for a, b in zip(spins, spins[1:]):
        pa, pb = POS[a], POS[b]
        if pa == pb:                                   # repeat number -> small loop
            c = _unit(pa) * 0.84
            ax.add_patch(Circle(c, 0.05, fill=False, ec=skin.INK, lw=0.8, alpha=0.35))
            continue
        p0, p2 = _unit(pa) * r, _unit(pb) * r
        ax.plot([p0[0], p2[0]], [p0[1], p2[1]], color=skin.INK, lw=0.7, alpha=0.18,
                solid_capstyle="round")
    return _png(fig)


# 2) rotating view: clockwise steps from the previous number, all from the 0 point
def chord_steps(spins):
    pos = [POS[s] for s in spins]
    cnt = Counter((b - a) % N for a, b in zip(pos, pos[1:]))
    top = max([cnt.get(k, 0) for k in range(1, N)] + [1])
    fig, ax = _setup("Steps clockwise from the previous reading")
    _ring(ax, list(range(N)))
    o = _unit(0) * 0.9
    for k in range(1, N):
        c = cnt.get(k, 0)
        if not c:
            continue
        t = c / top
        e = _unit(k) * 0.9
        ax.plot([o[0], e[0]], [o[1], e[1]], color=str(0.72 * (1 - t)),
                lw=0.8 + 4.5 * t, solid_capstyle="butt")
    fig.text(0.5, 0.03, f"Thicker / darker = more frequent (max {top}x)",
             ha="center", fontsize=11, color="#666666")
    return _png(fig)


# 3) distribution of signed steps, centred on 0
def steps_distribution(spins):
    pos = [POS[s] for s in spins]
    half = N // 2
    signed = lambda k: k if k <= half else k - N
    steps = [signed((b - a) % N) for a, b in zip(pos, pos[1:])]
    cnt = Counter(steps)
    xs = list(range(-half, half + 1))
    fig = Figure(figsize=(10, 5))
    ax = fig.add_subplot()
    ax.bar(xs, [cnt.get(k, 0) for k in xs], color=[GREY if k == 0 else skin.INK for k in xs])
    ax.axhline(len(steps) / N, color=skin.INK, ls="--", lw=0.8, alpha=0.5)
    ax.set_xlim(-half - 3, half + 3)
    ax.text(half + 2.8, len(steps) / N, "uniform", alpha=0.6, va="bottom", ha="right", fontsize=9)
    ax.set_xticks(xs)
    ax.set_xticklabels([abs(k) for k in xs], fontsize=7)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_xlabel("\u2190 anticlockwise          steps from the previous number          clockwise \u2192")
    ax.set_ylabel("Count")
    ax.set_title(f"Distribution of steps ({len(steps)} transitions)")
    return _png(fig, 130)


# b) histogram: how many of the 70 combinations ended in profit vs loss
def profit_distribution(results, title="Profit vs loss across all 70 double-street combinations"):
    profits = np.array([r.profit for r in results])
    win, lose, even = int((profits > 0).sum()), int((profits < 0).sum()), int((profits == 0).sum())
    # signed-log axis: martingale losses are orders of magnitude bigger than wins
    t = np.sign(profits) * np.log10(1 + np.abs(profits))
    step = 0.2
    m = max(np.abs(t).max(), step)
    k = int(np.ceil(m / step)) + 1
    edges = (np.arange(-k, k + 1) - 0.5) * step      # bin 0 is centred on 0
    counts, edges = np.histogram(t, bins=edges)
    centers = (edges[:-1] + edges[1:]) / 2
    fig = Figure(figsize=(10, 5))
    ax = fig.add_subplot()
    ax.bar(centers, counts, width=step * 0.9,
           color=[skin.POS if c > step / 2 else skin.NEG if c < -step / 2 else GREY
                  for c in centers])
    ax.axvline(0, color=skin.INK, lw=1)
    ticks = [v for v in (-10000, -1000, -100, -10, 0, 10, 100, 1000, 10000) if abs(v) <= 10 ** m * 1.5]
    ax.set_xticks([np.sign(v) * np.log10(1 + abs(v)) for v in ticks])
    ax.set_xticklabels([f"{v:+,}" if v else "0" for v in ticks])
    ax.yaxis.get_major_locator().set_params(integer=True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_xlabel(tr("Final profit (units, signed-log scale)"))
    ax.set_ylabel(tr("Number of combinations"))
    ax.set_title(tr(f"{title}\n{win} profit   |   {lose} loss   |   {even} break-even"), fontsize=12)
    return _png(fig, 130)


# c) cumulative profit per round for all 70, top 5 / last 5 highlighted
def profit_curves(results, top, bottom):
    rounds = len(results[0].history) - 1
    fig = Figure(figsize=(11, 6))
    ax = fig.add_subplot()
    xs = range(rounds + 1)
    hi = {r.index for r in top} | {r.index for r in bottom}
    for r in results:
        if r.index not in hi:
            ax.plot(xs, r.history, color="#c8c8c8", lw=0.8, zorder=1)
    greens = skin.GOOD
    reds = skin.BAD
    for r, c in zip(top, greens):
        ax.plot(xs, r.history, color=c, lw=1.8, zorder=3, label=f"#{r.index}  ({r.profit:+d})")
    for r, c in zip(bottom, reds):
        ax.plot(xs, r.history, color=c, lw=1.8, zorder=3, label=f"#{r.index}  ({r.profit:+d})")
    ax.plot([], [], color="#c8c8c8", label=f"other {70 - len(hi)}")
    ax.axhline(0, color=skin.INK, lw=0.8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_xlim(0, rounds)
    # martingale drawdowns are huge next to the +2 wins, so use a symmetric log scale
    ax.set_yscale("symlog", linthresh=50)
    ax.grid(axis="y", alpha=0.2)
    ax.set_xlabel(tr("Round"))
    ax.set_ylabel(tr("Cumulative profit (units, symlog scale)"))
    ax.set_title(tr("Profit vs rounds: all 70 combinations (top 5 / last 5 highlighted)"))
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=9)
    return _png(fig, 130)


# follow-up: curves that stop at the target / stop loss
def profit_curves_stops(results, n_spins, target, stop_loss):
    fig = Figure(figsize=(11, 6))
    ax = fig.add_subplot()
    style = {"target": (skin.POS, tr("hit target")), "stop": (skin.NEG, tr("hit stop loss")),
             None: ("#777777", tr("ran out of spins"))}
    for r in results:
        col = style[r.exit_reason][0]
        ax.plot(range(len(r.history)), r.history, color=col, lw=0.9, alpha=0.55, zorder=2)
        ax.plot(len(r.history) - 1, r.history[-1], "o", color=col, ms=4, zorder=3)
    ax.axhline(target, color=skin.POS, ls="--", lw=1)
    ax.axhline(-stop_loss, color=skin.NEG, ls="--", lw=1)
    ax.axhline(0, color=skin.INK, lw=0.8)
    for k, (col, lab) in style.items():
        n = sum(r.exit_reason == k for r in results)
        ax.plot([], [], "o-", color=col, label=f"{lab}: {n}")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_xlim(0, n_spins)
    ax.set_yscale("symlog", linthresh=50)
    ax.grid(axis="y", alpha=0.2)
    ax.set_xlabel(tr("Round"))
    ax.set_ylabel(tr("Cumulative profit (units, symlog scale)"))
    ax.set_title(tr(f"Target +{target} / stop loss -{stop_loss}: each line ends where its session ends"))
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=9)
    return _png(fig, 130)


# ---------------------------------------------------------------------------------
# Section 2 / 3 charts (dozens, columns)
# ---------------------------------------------------------------------------------
GROUP_COLORS = {1: "#EF767A", 2: "#456990", 3: "#49BEAA"}   # 1st / 2nd / 3rd dozen or column
ZERO_COLOR = "#8f9399"
WIN_COLOR, LOSS_COLOR = "#2e9e5b", "#d64545"
COMBO_COLORS = ["#3b6ea5", "#8e5ea2", "#e08a1e"]


def number_grid(numbers, colors, legend, title, cols=20):
    """Tiles like the casino screen: numbers[0] (latest) top-left, last (oldest) bottom-right."""
    rows = math.ceil(len(numbers) / cols)
    fig = Figure(figsize=(cols * 0.62 + 0.3, rows * 0.62 + 1.9))
    ax = fig.add_axes([0.01, 0.2, 0.98, 0.62])
    ax.set_xlim(0, cols)
    ax.set_ylim(rows + 0.45, -0.55)
    ax.set_aspect("equal")
    ax.axis("off")
    for i, (n, col) in enumerate(zip(numbers, colors)):
        r, k = divmod(i, cols)
        ax.add_patch(FancyBboxPatch((k + 0.06, r + 0.06), 0.88, 0.88,
                                    boxstyle="round,pad=0,rounding_size=0.14", fc=col, ec="none"))
        ax.text(k + 0.5, r + 0.5, str(n), ha="center", va="center", color="white",
                fontsize=12, fontweight="bold")
    ax.text(0.05, -0.3, "\u25b6 latest", fontsize=9, color="#555555", va="center")
    ax.text(cols - 0.05, rows + 0.25, "oldest \u25c0", fontsize=9, color="#555555",
            va="center", ha="right")
    fig.text(0.015, 0.93, title, fontsize=15, ha="left", va="center")
    fig.legend(handles=[Patch(color=col, label=lab) for lab, col in legend],
               loc="lower center", ncol=len(legend), frameon=False, fontsize=10,
               bbox_to_anchor=(0.5, 0.02))
    return _png(fig, 130)


def group_grid(numbers, kind, group_of, names, title):
    colors = [ZERO_COLOR if n == 0 else GROUP_COLORS[group_of(kind, n)] for n in numbers]
    legend = [(names[g], GROUP_COLORS[g]) for g in (1, 2, 3)] + [("0 (zero)", ZERO_COLOR)]
    return number_grid(numbers, colors, [(tr(a), b) for a, b in legend], tr(title))


def winloss_grid(numbers, flags, title):
    colors = [WIN_COLOR if f else LOSS_COLOR for f in flags]
    legend = [("Win", WIN_COLOR), ("Loss (zero counts as a loss)", LOSS_COLOR)]
    return number_grid(numbers, colors, legend, tr(title))


def band_profit_bars(results, labels, title, target=None, stop_loss=None):
    """Final profit of each combination as bars (green = profit, red = loss)."""
    fig = Figure(figsize=(9, 5))
    ax = fig.add_subplot()
    xs = range(len(results))
    vals = [r.profit for r in results]
    ax.bar(xs, vals, color=[WIN_COLOR if v > 0 else LOSS_COLOR if v < 0 else GREY for v in vals],
           width=0.55)
    ax.axhline(0, color="black", lw=1)
    if target is not None:
        ax.axhline(target, color=WIN_COLOR, ls="--", lw=1)
        ax.axhline(-stop_loss, color=LOSS_COLOR, ls="--", lw=1)
    span = max(max(map(abs, vals + [target or 0, stop_loss or 0])), 1)
    for x, r in zip(xs, results):
        extra = {"target": f"\ntarget @ round {r.rounds_played}",
                 "stop": f"\nstop loss @ round {r.rounds_played}", None: ""}[r.exit_reason] \
            if target is not None else ""
        ax.text(x, r.profit + (0.02 * span if r.profit >= 0 else -0.02 * span),
                tr(f"{r.profit:+d}{extra}"), ha="center",
                va="bottom" if r.profit >= 0 else "top", fontsize=10)
    ax.set_xticks(list(xs))
    ax.set_xticklabels([tr(labels[r.index]) for r in results])
    if max(abs(v) for v in vals) > 20 * 50:
        ax.set_yscale("symlog", linthresh=50)
        ax.margins(y=0.25)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_ylabel(tr("Final profit (units)"))
    ax.set_title(tr(title))
    return _png(fig, 130)


def band_curves(results, labels, n_spins, title, target=None, stop_loss=None):
    fig = Figure(figsize=(11, 5.5))
    ax = fig.add_subplot()
    for r, col in zip(results, COMBO_COLORS):
        h = r.history
        ax.plot(range(len(h)), h, color=col, lw=1.6, label=tr(f"{labels[r.index]}  ({r.profit:+d})"))
        ax.plot(len(h) - 1, h[-1], "o", color=col, ms=6)
    ax.axhline(0, color="black", lw=0.8)
    if target is not None:
        ax.axhline(target, color=WIN_COLOR, ls="--", lw=1)
        ax.axhline(-stop_loss, color=LOSS_COLOR, ls="--", lw=1)
        ax.text(n_spins, target, tr(f" target +{target}"), color=WIN_COLOR, va="bottom", ha="right", fontsize=9)
        ax.text(n_spins, -stop_loss, tr(f" stop loss -{stop_loss}"), color=LOSS_COLOR, va="top", ha="right", fontsize=9)
    ax.set_xlim(0, n_spins)
    ax.set_yscale("symlog", linthresh=50)
    ax.margins(y=0.12)
    ax.grid(axis="y", alpha=0.2)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.set_xlabel(tr("Round (1 = oldest number)"))
    ax.set_ylabel(tr("Cumulative profit (units, symlog scale)"))
    ax.set_title(tr(title))
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False, fontsize=10)
    return _png(fig, 130)

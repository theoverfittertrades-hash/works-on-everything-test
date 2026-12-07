"""Draw every chart in the report from the results folder."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates                                    # noqa: E402
import matplotlib.pyplot as plt                                      # noqa: E402
import numpy as np                                                   # noqa: E402
import pandas as pd                                                  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap                # noqa: E402
from matplotlib.patches import Rectangle                             # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_data as md                                             # noqa: E402
import stats                                                         # noqa: E402
import strategy as st                                                # noqa: E402
from experiments import ROOT                                         # noqa: E402

OUT = os.path.join(ROOT, "report", "charts")
RED, BLUE, OCHRE = "#c9302c", "#2a6fb5", "#b08d3c"       # strategy / comparison / buy and hold
INK, INK2, GRID, AXIS, PALE = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#b9b4aa"
IS, OOS = "in_sample", "out_of_sample"

plt.rcParams.update({
    "font.family": ["Arial", "Helvetica", "DejaVu Sans"], "font.size": 9, "text.color": INK,
    "axes.edgecolor": AXIS, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": False, "axes.linewidth": .8,
    "grid.color": GRID, "grid.linewidth": .8, "axes.axisbelow": True, "lines.solid_capstyle": "round",
    "axes.titlesize": 9.5, "axes.titleweight": "bold", "axes.titlelocation": "left", "legend.frameon": False})


def csv(phase, name, **kw):
    return pd.read_csv(os.path.join(ROOT, "results", phase, name + ".csv"), **kw)


def trades(phase):
    return csv(phase, "trades_base", parse_dates=["entry_time", "exit_time"])


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=220, facecolor="white")
    plt.close(fig)


def averages():
    """Average result per trade with its 95% range, both periods."""
    fig, ax = plt.subplots(figsize=(7, 2.55), layout="constrained")
    a, b = csv(IS, "summary").set_index("market"), csv(OOS, "summary").set_index("market")
    for y, m in enumerate(reversed(md.MARKETS)):
        for s, col, dy in ((a, PALE, .16), (b, RED, -.16)):
            ax.plot([s.ci_low[m], s.ci_high[m]], [y + dy] * 2, color=col, lw=2)
            ax.plot(s.avg_R[m], y + dy, "o", ms=7, color=col, mec="white", mew=1.2)
    ax.axvline(0, color=INK, lw=1)
    ax.set_yticks(range(5), [md.LABEL[m] for m in reversed(md.MARKETS)], color=INK)
    ax.set_ylim(-.6, 4.6)
    ax.tick_params(length=0)
    ax.grid(axis="x")
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Average result per trade after costs, in R (line = 95% range)")
    ax.text(.012, 4.66, "makes money", ha="left", va="bottom", fontsize=8, color=INK2)
    ax.text(-.012, 4.66, "loses money", ha="right", va="bottom", fontsize=8, color=INK2)
    h = [plt.Line2D([], [], color=c, marker="o", ms=6, lw=2, mec="white") for c in (PALE, RED)]
    ax.legend(h, ["2018-2023 (in-sample)", "2024-2026 (out-of-sample)"], loc="lower right", fontsize=8)
    save(fig, "averages")


def candles(ax, b, lo, hi, x0=0):
    for j, q in enumerate(range(lo, hi)):
        col = BLUE if b.c[q] >= b.o[q] else "#777777"
        ax.plot([x0 + j] * 2, [b.l[q], b.h[q]], color=col, lw=.8, solid_capstyle="butt")
        bot, top = sorted((b.o[q], b.c[q]))
        ax.add_patch(Rectangle((x0 + j - .32, bot), .64, max(top - bot, (b.h[q] - b.l[q]) * .01), color=col, lw=0))


def zone_check():
    """Gold, 15-minute, 31 Aug 2026: the chart at 5:26 in the video."""
    m = md.load("XAUUSD", "2026-09-01")
    b = m.tf("15m")
    t = m.time[b.first].tz_convert("Australia/Brisbane")          # his chart runs on UTC+10
    lo = int(np.searchsorted(t, pd.Timestamp("2026-08-29 01:00", tz="Australia/Brisbane")))
    hi = int(np.searchsorted(t, pd.Timestamp("2026-08-31 14:15", tz="Australia/Brisbane")))
    ev, _ = st.structure(b, st.BASE.swing, st.BASE.strong_body)
    brk = [e for e in ev if t[e[0]] == pd.Timestamp("2026-08-31 12:00", tz="Australia/Brisbane")][0]
    org, n = brk[2], hi - lo
    fig, ax = plt.subplots(figsize=(7, 3.3), layout="constrained")
    ax.add_patch(Rectangle((org - lo - .5, b.l[org]), n + 10 - (org - lo), b.h[org] - b.l[org], color=RED, alpha=.13, lw=0))
    candles(ax, b, lo, hi)
    ax.add_patch(Rectangle((30, 4461), n - 20, 8, fill=False, ec=INK, lw=1.2))
    ax.annotate("Our zone: 4,456.5 to 4,471.8\n(the high that made the new low)", (org - lo, b.h[org]),
                (org - lo - 4, 4507), fontsize=8.5, ha="left", va="bottom",
                arrowprops=dict(arrowstyle="-", color=INK2, lw=.8))
    ax.annotate("The box he keeps at 5:26:\nabout 4,461 to 4,469", (32, 4469), (18, 4530), fontsize=8.5, ha="left",
                arrowprops=dict(arrowstyle="-", color=INK2, lw=.8))
    ax.annotate("Break of structure\n12:00", (brk[0] - lo, b.l[brk[0]]), (brk[0] - lo - 20, 4402), fontsize=8.5, ha="left",
                arrowprops=dict(arrowstyle="-", color=INK2, lw=.8))
    ticks = [j for j in range(n) if t[lo + j].minute == 0 and t[lo + j].hour % 3 == 0]
    ax.set_xticks(ticks, [t[lo + j].strftime("%a %H:%M") for j in ticks], fontsize=8)
    ax.set_xlim(-1, n + 10)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    ax.grid(axis="y")
    ax.set_title("Gold, 15-minute candles, 29 to 31 August 2026 (times as on his chart, UTC+10)", fontweight="normal", color=INK2, fontsize=8.5)
    save(fig, "zone_check")


def equity_curves():
    tr = pd.concat([trades(IS), trades(OOS)])
    h_is, h_oos = (csv(p, "buy_and_hold_curves", parse_dates=["time"]) for p in (IS, OOS))
    fig, axes = plt.subplots(3, 2, figsize=(7, 5.2), layout="constrained", sharex=True)
    for ax, m in zip(axes.ravel(), md.MARKETS):
        d = tr[tr.market == m].sort_values("exit_time")
        h1, h2 = h_is[h_is.market == m].set_index("time").growth, h_oos[h_oos.market == m].set_index("time").growth
        hold = pd.concat([h1, h2 * h1.iloc[-1]])
        ax.axvspan(pd.Timestamp("2024-01-01"), pd.Timestamp("2026-12-01"), color="#f4f2ee", lw=0)
        ax.axhline(1e4, color=AXIS, lw=.8)
        ax.plot(hold.index.tz_localize(None), hold * 1e4, color=OCHRE, lw=1.3)
        x = d.exit_time.dt.tz_localize(None)
        ax.plot(x, stats.equity(d.gross_R) * 1e4, color=BLUE, lw=1.3)
        ax.plot(x, stats.equity(d.R) * 1e4, color=RED, lw=1.6)
        ax.set_yscale("log")
        ax.set_ylim(max(1, min(stats.equity(d.R).min() * 1e4 * .6, 3000)), max(hold.max() * 1e4 * 1.6, 20000))
        ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(numticks=6))
        ax.yaxis.set_major_formatter(lambda v, _: f"£{v:,.0f}")
        ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.grid(axis="y")
        ax.set_title(md.LABEL[m])
        ax.xaxis.set_major_locator(mdates.YearLocator(2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.tick_params(labelbottom=True, length=0)
    ax = axes.ravel()[5]
    ax.axis("off")
    h = [plt.Line2D([], [], color=c, lw=2) for c in (RED, BLUE, OCHRE)] + [Rectangle((0, 0), 1, 1, color="#f0ede7")]
    ax.legend(h, ["The model, after costs", "The model, if trading were free", "Buy and hold",
                  "2024-2026: out-of-sample"], loc="center left", fontsize=9.5, labelspacing=.9)
    save(fig, "equity")


def win_rates():
    a, b = csv(IS, "summary").set_index("market"), csv(OOS, "summary").set_index("market")
    fig, ax = plt.subplots(figsize=(7, 2.5), layout="constrained")
    for y, m in enumerate(reversed(md.MARKETS)):
        need = (1 + b.cost_R[m]) / 3 * 100
        got = b.gross_win_rate[m] * 100
        ax.plot([got, need], [y, y], color=AXIS, lw=2, zorder=1)
        ax.plot(got, y, "o", ms=8, color=RED, mec="white", mew=1.2)
        ax.plot(need, y, "D", ms=7, color=BLUE, mec="white", mew=1.2)
        ax.text(min(got, need) - .5, y, f"{min(got, need):.0f}%", ha="right", va="center", fontsize=8.5,
                bbox=dict(fc="white", ec="none", pad=1))
        ax.text(max(got, need) + .6, y, f"{max(got, need):.0f}%", ha="left", va="center", fontsize=8.5)
    ax.axvline(100 / 3, color=INK, lw=1)
    ax.text(100 / 3 + .2, 4.62, "33.3%: break-even at 2:1 if trading were free", fontsize=8, color=INK2, va="bottom")
    ax.set_yticks(range(5), [md.LABEL[m] for m in reversed(md.MARKETS)], color=INK)
    ax.set_ylim(-.6, 4.6)
    ax.set_xlim(24, 50)
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.grid(axis="x")
    ax.tick_params(length=0)
    ax.spines["left"].set_visible(False)
    h = [plt.Line2D([], [], color=RED, marker="o", lw=0, ms=7), plt.Line2D([], [], color=BLUE, marker="D", lw=0, ms=6)]
    fig.legend(h, ["Win rate it got", "Win rate it needed, after costs"], loc="outside upper left", ncol=2, fontsize=8)
    save(fig, "win_rates")


def random_hist():
    s = csv(OOS, "summary").set_index("market")
    z = np.load(os.path.join(ROOT, "results", OOS, "random_runs.npz"))
    fig, axes = plt.subplots(1, 5, figsize=(7, 1.9), layout="constrained", sharey=True)
    for ax, m in zip(axes, md.MARKETS):
        ax.hist(z[m], bins=40, color=PALE, lw=0)
        ax.axvline(s.avg_R[m], color=RED, lw=2)
        ax.axvline(np.percentile(z[m], 95), color=INK, lw=1)
        ax.set_title(md.LABEL[m], fontsize=9)
        ax.set_xlabel(f"beats {s.beats_random[m] * 100:.0f}%", fontsize=8.5, color=INK)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(3))
        ax.tick_params(labelsize=7.5, length=0)
    h = [Rectangle((0, 0), 1, 1, color=PALE), plt.Line2D([], [], color=RED, lw=2), plt.Line2D([], [], color=INK, lw=1)]
    fig.legend(h, ["5,000 random traders", "The model", "Pass mark (beats 95%)"], loc="outside upper left", ncol=3, fontsize=8)
    save(fig, "random")


def version_heat():
    cm = LinearSegmentedColormap.from_list("d", ["#c9302c", "#e9a5a2", "#efefef", "#a9c6e4", "#2a6fb5"])
    fig, axes = plt.subplots(1, 2, figsize=(7, 5.5), layout="constrained", sharey=True)
    names = [f"swing {c.swing}, {c.entry}, {c.rr:g}:1" for c in st.GRID]
    for ax, p, lab in zip(axes, (IS, OOS), ("2018-2023 (in-sample)", "2024-2026 (out-of-sample)")):
        g = csv(p, "grid")
        v = g.pivot(index="version", columns="market", values="avg_R").loc[names, md.MARKETS].to_numpy()
        n = g.pivot(index="version", columns="market", values="trades").loc[names, md.MARKETS].to_numpy()
        ax.imshow(v, cmap=cm, vmin=-.7, vmax=.7, aspect="auto")
        for (i, j), x in np.ndenumerate(v):
            ax.text(j, i, f"{x:+.2f}" + ("*" if n[i, j] < 100 else ""), ha="center", va="center", fontsize=8,
                    color="white" if abs(x) > .5 else INK)
        ax.set_xticks(range(5), [md.LABEL[m] for m in md.MARKETS], fontsize=8)
        ax.set_yticks(range(18), [x + ("  (base)" if c == st.BASE else "") for x, c in zip(names, st.GRID)], fontsize=8)
        ax.set_xticks(np.arange(-.5, 5), minor=True)
        ax.set_yticks(np.arange(-.5, 18), minor=True)
        ax.grid(which="minor", color="white", lw=2)
        ax.tick_params(which="both", length=0)
        ax.set_title(lab)
        for sp in ax.spines.values():
            sp.set_visible(False)
    save(fig, "versions")


def sensitivity():
    s = csv(IS, "sweeps")
    panels = [("swing", "Swing size (candles)"), ("rr", "Reward : risk"), ("stop_buffer", "Stop room (ATR)"),
              ("strong_body", "Strong-close body"), ("leg_min", "Size of break (ATR)"), ("expiry", "Zone life (candles)")]
    fig, axes = plt.subplots(2, 3, figsize=(7, 4), layout="constrained", sharey=True)
    for ax, (k, lab) in zip(axes.ravel(), panels):
        g = s[s.setting == k]
        vals = list(dict.fromkeys(g.value))
        base = g[g.is_base].value.iloc[0]
        ax.axvspan(vals.index(base) - .4, vals.index(base) + .4, color="#f4f2ee", lw=0)
        ax.axhline(0, color=INK, lw=1)
        for m in md.MARKETS:
            y = [g[(g.market == m) & (g.value == v)].avg_R.iloc[0] for v in vals]
            ax.plot(range(len(vals)), y, "o", ms=5.5, color=BLUE if m == "AAPL" else RED, mec="white", mew=.8)
        ax.set_xticks(range(len(vals)), [f"{float(v):g}" for v in vals], fontsize=8)
        ax.set_title(lab, fontsize=9)
        ax.grid(axis="y")
        ax.tick_params(length=0)
    for ax in axes[:, 0]:
        ax.set_ylabel("Average R per trade")
    h = [plt.Line2D([], [], color=RED, marker="o", lw=0, ms=6), plt.Line2D([], [], color=BLUE, marker="o", lw=0, ms=6),
         Rectangle((0, 0), 1, 1, color="#ece8e0")]
    fig.legend(h, ["Gold, S&P 500, bitcoin, EUR/USD", "Apple", "Base setting"], loc="outside upper left", ncol=3, fontsize=8)
    save(fig, "sensitivity")


def cost_lines():
    a = csv(OOS, "costs")
    fig, ax = plt.subplots(figsize=(7, 2.5), layout="constrained")
    order = [0, 0.5, 1, 1.5, 2, 3]
    ax.axhline(0, color=INK, lw=1)
    ends = {}
    for m in md.MARKETS:
        g = a[a.market == m].set_index("mult").avg_R.loc[order]
        ax.plot(order, g, color=BLUE if m == "AAPL" else RED, lw=1.8, marker="o", ms=5, mec="white")
        ends[m] = g.iloc[-1]
    ys = dict(ends)
    for m, n in ((x, y) for x in ys for y in ys if x < y):          # keep end labels apart
        if abs(ys[m] - ys[n]) < .11:
            mid = (ys[m] + ys[n]) / 2
            hi, lo = (m, n) if ys[m] >= ys[n] else (n, m)
            ys[hi], ys[lo] = mid + .06, mid - .06
    for m, y in ys.items():
        ax.text(3.06, y, md.LABEL[m], fontsize=8.5, va="center")
    ax.set_xticks(order, ["free", "half", "our\nestimate", "1.5x", "double", "triple"])
    ax.set_xlim(-.1, 3.45)
    ax.set_xlabel("Trading costs")
    ax.set_ylabel("Average R per trade")
    ax.grid(axis="y")
    ax.tick_params(length=0)
    save(fig, "costs")


def walk_forward():
    w = pd.concat([csv(IS, "walk_forward"), csv(OOS, "walk_forward")])
    g = w.groupby("test_from").apply(lambda x: pd.Series({"avg": x.test_total_R.sum() / x.test_trades.sum(),
                                                          "n": x.test_trades.sum()}), include_groups=False)
    fig, ax = plt.subplots(figsize=(7, 2.3), layout="constrained")
    x = np.arange(len(g))
    first = list(g.index).index("2024-01-01")
    ax.axvspan(first - .5, len(g) - .5, color="#f4f2ee", lw=0)
    ax.bar(x, g.avg, width=.55, color=[BLUE if v > 0 else RED for v in g.avg])
    for i, v in enumerate(g.avg):
        ax.text(i, v + (.012 if v > 0 else -.012), f"{v:+.2f}", ha="center", va="bottom" if v > 0 else "top", fontsize=8)
    ax.axhline(0, color=INK, lw=1)
    ax.set_xticks(x, [f"{d[:4]}\n{'Jan-Jun' if d[5:7] == '01' else 'Jul-Dec'}" for d in g.index], fontsize=7.5)
    lo, hi = min(g.avg.min(), 0), max(g.avg.max(), 0)
    ax.set_ylim(lo - .1, hi + .1)
    ax.text(first - .4, hi + .09, "out-of-sample", fontsize=8, color=INK2, va="top")
    ax.set_ylabel("Average R per trade")
    ax.grid(axis="y")
    ax.tick_params(length=0)
    save(fig, "walk_forward")


def monte_carlo():
    d = trades(OOS)
    R = d[d.market == "XAUUSD"].sort_values("exit_time").R.to_numpy()
    P = np.c_[np.ones(300), stats.paths(R, 300)] * 1e4
    fig, ax = plt.subplots(figsize=(7, 2.5), layout="constrained")
    ax.plot(P.T, color=PALE, lw=.4, alpha=.5)
    ax.plot(np.r_[1, stats.equity(R)] * 1e4, color=RED, lw=1.8)
    ax.axhline(1e4, color=INK, lw=1)
    ax.set_xlim(0, len(R))
    ax.set_ylim(0, 13000)
    ax.yaxis.set_major_formatter(lambda v, _: f"£{v:,.0f}")
    ax.set_xlabel("Trade number (gold, 2024-2026)")
    ax.grid(axis="y")
    ax.tick_params(length=0)
    h = [plt.Line2D([], [], color=RED, lw=2), plt.Line2D([], [], color=PALE, lw=2)]
    ax.legend(h, ["What happened", "300 alternative histories"], loc="upper right", fontsize=8)
    save(fig, "monte_carlo")


ALL = [averages, zone_check, equity_curves, win_rates, random_hist, version_heat, sensitivity, cost_lines,
       walk_forward, monte_carlo]

if __name__ == "__main__":
    for f in ALL:
        f()
        print("drew", f.__name__)

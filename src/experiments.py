"""Every test in the report, for one period.

  python3 src/experiments.py in_sample        2018-2023 (2024+ is never loaded)
  python3 src/experiments.py out_of_sample    2024-2026 (run once, at the end)
"""
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from multiprocessing import Pool

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_data as md                                             # noqa: E402
import stats                                                         # noqa: E402
import strategy as st                                                # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
PERIOD = {"in_sample": (md.IS_START, md.OOS_START), "out_of_sample": (md.OOS_START, "2026-12-01")}

# One setting changed at a time, everything else left at base.
SWEEPS = {
    "swing": [2, 3, 4, 5, 6, 8, 10, 12],
    "rr": [1.0, 1.5, 2.0, 2.5, 3.0, 4.0],
    "stop_buffer": [0.0, 0.25, 0.5, 1.0, 2.0],
    "strong_body": [0.0, 0.25, 0.5, 0.75],
    "leg_min": [0.0, 1.0, 2.0, 3.0, 4.0],
    "expiry": [24, 48, 96, 192, 384],
    "mid_swing": [2, 3, 5],
    "bias": ["close", "beyond", "off"],
    "trend_filter": [True, False],
    "target_filter": [True, False],
    "hours": ["all", "london_ny"],
    "flat_eod": [False, True],
    "tie": ["stop", "target"],
}

PERIODS = {
    "in_sample": [("2018 (Mar-Dec)", "2018-03-01", "2019-01-01"),
                  ("2019", "2019-01-01", "2020-01-01"),
                  ("Covid crash (20 Feb-30 Apr 2020)", "2020-02-20", "2020-05-01"),
                  ("Covid rebound (May 2020-Dec 2021)", "2020-05-01", "2022-01-01"),
                  ("2022 (rate rises, bear market)", "2022-01-01", "2023-01-01"),
                  ("2023", "2023-01-01", "2024-01-01")],
    "out_of_sample": [("2024", "2024-01-01", "2025-01-01"),
                      ("2025", "2025-01-01", "2026-01-01"),
                      ("2026 (Jan-Nov)", "2026-01-01", "2026-12-01")],
}


def regimes(mkt):
    """Label every day using only finished days: trending or ranging (20-day
    efficiency ratio), and calm, normal or wild (14-day ATR against its past year)."""
    d = mkt.tf("D")
    c = pd.Series(d.c)
    er = c.diff(20).abs() / c.diff().abs().rolling(20).sum()
    atr = pd.Series(d.atr()) / c
    rank = atr.rolling(252, min_periods=40).rank(pct=True)
    trend = np.where(er >= 0.3, "trending", "ranging")
    vol = np.where(rank >= 2 / 3, "wild", np.where(rank <= 1 / 3, "calm", "normal"))
    ok = er.notna() & rank.notna()
    return np.where(ok, trend, "n/a"), np.where(ok, vol, "n/a")


def label(cfg):
    return f"swing {cfg.swing}, {cfg.entry}, {cfg.rr:g}:1"


def one_market(args):
    name, phase = args
    start, end = PERIOD[phase]
    mkt = md.load(name, None if phase == "out_of_sample" else md.OOS_START)
    if phase == "out_of_sample":
        # Trades still open on the last day of data are dropped.
        pass
    out = {"market": name}
    t0 = time.time()

    # 1. Base case and what each rule threw away
    fun = {}
    base = st.run(mkt, st.BASE, start, end, fun)
    tr, vol = regimes(mkt)
    J = mkt.tf("D").inside[base["i"].to_numpy(int)] - 1
    base["trend_type"], base["vol_type"] = tr[J], vol[J]
    out["base"], out["funnel"] = base, fun
    out["base_summary"] = stats.summary(base, start, end)
    out["ci"] = stats.bootstrap_ci(base["R"]) if len(base) > 1 else (np.nan, np.nan)

    # 2. Same trades against random entries
    pool = stats.random_pool(mkt, st.BASE, base, start, end)
    rnd = stats.random_runs(pool, len(base))
    out["random_runs"] = rnd
    out["beats_random"] = float((rnd < base["R"].mean()).mean())
    out["random_pool_gross"] = float(pool[:, 0].mean())
    out["random_pool_net"] = float(pool[:, 1].mean())

    # 3. The 18 versions
    grid = []
    for cfg in st.GRID:
        df = st.run(mkt, cfg, start, end)
        s = stats.summary(df, start, end)
        p = stats.random_pool(mkt, cfg, df, start, end, size=6000) if len(df) >= 10 else None
        s["beats_random"] = float((stats.random_runs(p, len(df), 2000) < df["R"].mean()).mean()) if p is not None else np.nan
        s.update(market=name, version=label(cfg), swing=cfg.swing, entry=cfg.entry, rr=cfg.rr,
                 is_base=cfg == st.BASE)
        grid.append(s)
        df["version"] = label(cfg)
        out.setdefault("grid_trades", []).append(df[["market", "version", "entry_time", "exit_time", "R", "gross_R"]])
    out["grid"] = grid

    # 4. Timeframes
    out["frames"] = []
    for fr in st.FRAMES:
        cfg = st.BASE.but(frames=fr)
        df = st.run(mkt, cfg, start, end)
        s = stats.summary(df, start, end)
        p = stats.random_pool(mkt, cfg, df, start, end, size=6000) if len(df) >= 10 else None
        s["beats_random"] = float((stats.random_runs(p, len(df), 2000) < df["R"].mean()).mean()) if p is not None else np.nan
        s.update(market=name, frames=fr)
        out["frames"].append(s)

    # 5. Costs
    out["costs"] = []
    for mult in (0, 0.5, 1, 1.5, 2, 3):
        d2 = base.copy()
        d2["R"] = st.recost(base, mult)
        s = stats.summary(d2, start, end)
        s.update(market=name, mult=mult)
        out["costs"].append(s)

    if phase == "in_sample":
        # 6. One setting at a time
        out["sweeps"] = []
        for key, values in SWEEPS.items():
            for v in values:
                df = st.run(mkt, st.BASE.but(**{key: v}), start, end)
                s = stats.summary(df, start, end)
                s.update(market=name, setting=key, value=str(v), is_base=getattr(st.BASE, key) == v)
                out["sweeps"].append(s)
        # 7. Coin-flip market: the test of the test
        out["coinflip"] = []
        for k in range(20):
            fake = stats.coin_flip_market(mkt, 1000 + k)
            df = st.run(fake, st.BASE, start, end)
            out["coinflip"].append(dict(market=name, seed=1000 + k, trades=len(df),
                                        gross_avg_R=float(df["gross_R"].mean()), avg_R=float(df["R"].mean())))
    out["seconds"] = time.time() - t0
    return out


def walk_forward(grid_trades, windows):
    """Every six months: pick the version that did best over the previous two
    years in that market, then trade it for the next six months."""
    rows, kept = [], []
    for mkt, g in grid_trades.groupby("market"):
        for a, b, c in windows:
            ts = lambda x: pd.Timestamp(x, tz="UTC")                 # noqa: E731
            train = g[(g.entry_time >= ts(a)) & (g.exit_time < ts(b))]
            test = g[(g.entry_time >= ts(b)) & (g.entry_time < ts(c))]
            score = train.groupby("version")["R"].agg(["sum", "mean", "size"])
            score = score[score["size"] >= 20]
            if score.empty:
                continue
            best = score["sum"].idxmax()
            t = test[test.version == best]
            rows.append(dict(market=mkt, train_from=a, test_from=b, test_to=c, version=best,
                             train_avg_R=score.loc[best, "mean"], train_trades=int(score.loc[best, "size"]),
                             test_avg_R=t["R"].mean() if len(t) else np.nan, test_trades=len(t),
                             test_total_R=t["R"].sum()))
            kept.append(t)
    return pd.DataFrame(rows), pd.concat(kept).sort_values("exit_time") if kept else pd.DataFrame()


def halves(first_test, last):
    edges = pd.date_range(first_test, last, freq="6MS")
    out = []
    for b in edges:
        c = min(b + pd.DateOffset(months=6), pd.Timestamp(last))
        if b < pd.Timestamp(last):
            out.append((str((b - pd.DateOffset(years=2)).date()), str(b.date()), str(c.date())))
    return out


def rules_hash():
    return hashlib.sha256(open(os.path.join(ROOT, "RULES.md"), "rb").read()).hexdigest()


def main(phase):
    start, end = PERIOD[phase]
    res_dir = os.path.join(ROOT, "results", phase)
    os.makedirs(res_dir, exist_ok=True)
    save = lambda df, n: df.to_csv(os.path.join(res_dir, n + ".csv"), index=False, float_format="%.5f")  # noqa: E731

    with Pool(min(5, os.cpu_count())) as pool:
        results = pool.map(one_market, [(m, phase) for m in md.MARKETS], chunksize=1)

    base = pd.concat([r["base"] for r in results]).sort_values("exit_time")
    save(base.drop(columns=["i", "x"]), "trades_base")
    rows = []
    for r in results:
        s = dict(market=r["market"], **r["base_summary"])
        s.update(ci_low=r["ci"][0], ci_high=r["ci"][1], beats_random=r["beats_random"],
                 random_gross=r["random_pool_gross"], random_net=r["random_pool_net"])
        s["passes"] = bool(s["avg_R"] > 0 and s["beats_random"] >= 0.95 and s["trades"] >= 100)
        rows.append(s)
    pooled = stats.summary(base, start, end)
    pooled.update(market="ALL", ci_low=stats.bootstrap_ci(base["R"])[0], ci_high=stats.bootstrap_ci(base["R"])[1])
    rows.append(pooled)
    save(pd.DataFrame(rows), "summary")
    save(pd.DataFrame([dict(market=r["market"], **r["funnel"]) for r in results]), "funnel")
    save(pd.DataFrame([g for r in results for g in r["grid"]]), "grid")
    save(pd.DataFrame([g for r in results for g in r["frames"]]), "timeframes")
    save(pd.DataFrame([g for r in results for g in r["costs"]]), "costs")
    np.savez_compressed(os.path.join(res_dir, "random_runs.npz"), **{r["market"]: r["random_runs"] for r in results})
    if phase == "in_sample":
        save(pd.DataFrame([g for r in results for g in r["sweeps"]]), "sweeps")
        save(pd.DataFrame([g for r in results for g in r["coinflip"]]), "coinflip")

    per = []
    for lab, a, b in PERIODS[phase]:
        w = base[(base.entry_time >= pd.Timestamp(a, tz="UTC")) & (base.entry_time < pd.Timestamp(b, tz="UTC"))]
        for m in md.MARKETS + ["ALL"]:
            x = w if m == "ALL" else w[w.market == m]
            per.append(dict(period=lab, market=m, **stats.summary(x, a, b)))
    save(pd.DataFrame(per), "periods")

    reg = []
    for col in ("trend_type", "vol_type"):
        for v in sorted(set(base[col]) - {"n/a"}):
            for m in md.MARKETS + ["ALL"]:
                x = base[base[col] == v]
                x = x if m == "ALL" else x[x.market == m]
                reg.append(dict(split=col, value=v, market=m, **stats.summary(x, start, end)))
    save(pd.DataFrame(reg), "regimes")

    gt = pd.concat([t for r in results for t in r["grid_trades"]])
    gt.to_csv(os.path.join(res_dir, "trades_grid.csv.gz"), index=False, float_format="%.5f",
              compression={"method": "gzip", "mtime": 1})
    if phase == "in_sample":
        wf, wft = walk_forward(gt, halves("2020-01-01", "2024-01-01"))
    else:
        prev = pd.read_csv(os.path.join(ROOT, "results", "in_sample", "trades_grid.csv.gz"),
                           parse_dates=["entry_time", "exit_time"])
        wf, wft = walk_forward(pd.concat([prev, gt]), halves("2024-01-01", end))
    save(wf, "walk_forward")
    save(wft, "walk_forward_trades")

    mc = {}
    for m in md.MARKETS + ["ALL"]:
        R = base["R"] if m == "ALL" else base.loc[base.market == m, "R"]
        d = stats.monte_carlo(R, runs=5000)
        mc[m] = dict(final_p5=np.percentile(d["final"], 5), final_p50=np.percentile(d["final"], 50),
                     final_p95=np.percentile(d["final"], 95), prob_profit=float((d["final"] > 1).mean()),
                     dd_p50=np.percentile(d["dd"], 50), dd_p95=np.percentile(d["dd"], 95),
                     dd_shuffle_p50=np.percentile(d["dd_shuffle"], 50),
                     dd_shuffle_p95=np.percentile(d["dd_shuffle"], 95), market=m)
    save(pd.DataFrame(mc.values()), "monte_carlo")

    json.dump(dict(phase=phase, start=start, end=end, rules_sha256=rules_hash(),
                   run_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   seconds={r["market"]: round(r["seconds"]) for r in results}),
              open(os.path.join(res_dir, "run_info.json"), "w"), indent=1)
    print("done", {r["market"]: round(r["seconds"]) for r in results})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "in_sample")

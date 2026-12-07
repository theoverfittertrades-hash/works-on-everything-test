"""Scorekeeping: performance numbers, random-entry benchmark, Monte Carlo."""
import numpy as np
import pandas as pd

import strategy as st

RISK = 0.01            # 1% of the account risked on every trade
SEED = 20261207


def equity(R, risk=RISK):
    return np.cumprod(1 + risk * np.asarray(R, float))


def max_drawdown(eq):
    eq = np.concatenate([[1.0], eq])
    peak = np.maximum.accumulate(eq)
    return float((1 - eq / peak).max())


def sharpe(df, start, end, col="R"):
    """Annualised, from daily account changes, counting days with no trade as zero."""
    if len(df) < 2:
        return np.nan
    crypto = set(df["market"]) == {"BTCUSD"}
    days = pd.date_range(start, end, freq="D" if crypto else "B", inclusive="left")
    ex = df["exit_time"].dt.tz_localize(None).dt.normalize()
    if not crypto:                                   # weekend exits count on the Friday
        ex = ex - pd.to_timedelta(np.maximum(ex.dt.dayofweek - 4, 0), unit="D")
    pnl = (df[col].groupby(ex.values).sum() * RISK).reindex(days, fill_value=0.0)
    return float(pnl.mean() / pnl.std() * np.sqrt(365 if crypto else 252)) if pnl.std() > 0 else np.nan


def summary(df, start, end, col="R"):
    n = len(df)
    if n == 0:
        return dict(trades=0)
    d = df.sort_values("exit_time")
    R = d[col].to_numpy()
    win, loss = R[R > 0], R[R <= 0]
    eq = equity(R)
    se = R.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    return dict(
        trades=n, win_rate=len(win) / n,
        avg_win=win.mean() if len(win) else 0.0, avg_loss=loss.mean() if len(loss) else 0.0,
        payoff=(win.mean() / -loss.mean()) if len(win) and len(loss) and loss.mean() < 0 else np.nan,
        profit_factor=win.sum() / -loss.sum() if loss.sum() < 0 else np.nan,
        avg_R=R.mean(), se_R=se, t_stat=R.mean() / se if se else np.nan, total_R=R.sum(),
        gross_avg_R=d["gross_R"].mean(), cost_R=(d["spread_R"] + d["slip_R"]).mean(),
        gross_win_rate=float((d["gross_R"] > 0).mean()),
        sharpe=sharpe(d, start, end, col), max_dd=max_drawdown(eq), final=float(eq[-1]),
        ambiguous=float(d["ambiguous"].mean()), long_share=float((d["side"] > 0).mean()),
        hold_hours=float(((d["exit_time"] - d["entry_time"]).dt.total_seconds() / 3600).median()))


def bootstrap_ci(R, n=10000, seed=SEED):
    rng = np.random.default_rng(seed)
    R = np.asarray(R)
    m = np.array([R[rng.integers(0, len(R), len(R))].mean() for _ in range(n)])
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


# ---------------------------------------------------------- random entries
def random_pool(mkt, cfg, trades, start, end, size=20000, seed=SEED):
    """Thousands of trades from zones drawn at random moments, but otherwise
    identical to the strategy's own: same mix of buys and sells, same hours of the
    day, zones the same distance from price, same stop sizes (both in ATRs), same
    reward:risk, same order type, same costs. Only WHERE the zone came from differs."""
    rng = np.random.default_rng(seed)
    ex, *_, atr = st.prepare(mkt, cfg)
    i0 = int(mkt.time.searchsorted(pd.Timestamp(start, tz="UTC")))
    i1 = int(mkt.time.searchsorted(pd.Timestamp(end, tz="UTC")))
    t_all = np.arange(60, ex.n - 1)
    t_all = t_all[(ex.last[t_all] + 1 >= i0) & (ex.last[t_all] + 1 < i1)]
    hour = mkt.ny_hour[ex.last[t_all] + 1]
    by_hour = {h: t_all[hour == h] for h in range(24)}
    src = trades[["i", "side", "risk_atr", "dist_atr"]].to_numpy()
    confirm = cfg.entry == "confirm"
    out, tries = [], 0
    while len(out) < size and tries < size * 20:
        tries += 1
        i, side, ra, dist = src[rng.integers(len(src))]
        pool = by_hour[mkt.ny_hour[int(i)]]
        if len(pool) == 0:
            continue
        t = int(pool[rng.integers(len(pool))])
        d, risk, f = int(side), ra * atr[t], int(ex.last[t]) + 1
        if confirm:                                    # market order, straight in
            level = mkt.o[f]
        else:                                          # limit order, wait for the touch
            level = ex.c[t] - d * dist * atr[t]
            stop_at = int(ex.last[min(t + cfg.expiry, ex.n - 1)]) + 1
            if d < 0:
                f = st._first(lambda x, y: mkt.h[x:y] >= level, f, stop_at, 128)
            else:
                f = st._first(lambda x, y: mkt.l[x:y] <= level, f, stop_at, 128)
            if f >= stop_at or f >= i1 or (mkt.o[f] - (level - d * risk)) * d <= 0:
                continue
        res = st.walk(mkt, f, d, level - d * risk, level + d * cfg.rr * risk, confirm, cfg.tie)
        if res is None:
            continue
        _, px, why, _ = res
        filled = level if confirm else (max(level, mkt.o[f]) if d < 0 else min(level, mkt.o[f]))
        bp = level * 1e-4 / risk
        gross = (px - filled) * d / risk
        spread = st.spread_bp(mkt.name, mkt.time[f].year)
        slip = st.SLIP[mkt.name] * ((why != "target") + confirm)
        out.append((gross, gross - (spread + slip) * bp))
    return np.array(out)


def random_runs(pool, n_trades, runs=5000, seed=SEED):
    """Average net R of `runs` random traders, each taking n_trades."""
    rng = np.random.default_rng(seed)
    net = pool[:, 1]
    return np.array([net[rng.integers(0, len(net), n_trades)].mean() for _ in range(runs)])


# -------------------------------------------------------------- Monte Carlo
def monte_carlo(R, runs=10000, seed=SEED, risk=RISK):
    """Two questions. Resample: what if we'd drawn a different set of trades like
    these? Shuffle: same trades, different order - how bad could the drawdown be?"""
    rng = np.random.default_rng(seed)
    R = np.asarray(R, float)
    n = len(R)
    final, dd, dd_sh = np.empty(runs), np.empty(runs), np.empty(runs)
    for k in range(runs):
        eq = np.cumprod(1 + risk * R[rng.integers(0, n, n)])
        final[k] = eq[-1]
        dd[k] = max_drawdown(eq)
        dd_sh[k] = max_drawdown(np.cumprod(1 + risk * rng.permutation(R)))
    return dict(final=final, dd=dd, dd_shuffle=dd_sh)


def paths(R, runs=200, seed=SEED, risk=RISK):
    rng = np.random.default_rng(seed)
    R = np.asarray(R, float)
    return np.array([np.cumprod(1 + risk * R[rng.integers(0, len(R), len(R))]) for _ in range(runs)])


# ------------------------------------------------------------- coin-flip market
def coin_flip_market(mkt, seed):
    """A fake market: every real 5-minute candle keeps its size, time and wicks,
    but whether it points up or down is decided by a coin. Nothing can have an
    edge here, so a fair test must score about zero before costs."""
    rng = np.random.default_rng(seed)
    flip = rng.random(mkt.n) < 0.5
    lo = np.log(mkt.o)
    up, dn, body = np.log(mkt.h) - lo, np.log(mkt.l) - lo, np.log(mkt.c) - lo
    gap = np.r_[0.0, lo[1:] - np.log(mkt.c[:-1])]
    gflip = np.where(rng.random(mkt.n) < 0.5, -1.0, 1.0)
    up, dn, body = np.where(flip, -dn, up), np.where(flip, -up, dn), np.where(flip, -body, body)
    start = lo[0] + np.cumsum(gap * gflip) + np.r_[0.0, np.cumsum(body)[:-1]]
    df = pd.DataFrame({"open": np.exp(start), "high": np.exp(start + up),
                       "low": np.exp(start + dn), "close": np.exp(start + body)}, index=mkt.time)
    return type(mkt)(mkt.name, df)

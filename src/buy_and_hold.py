"""Buy on the first day, do nothing, look again on the last day.

  python3 src/buy_and_hold.py in_sample
  python3 src/buy_and_hold.py out_of_sample

All money in, no leverage, no costs. Dividends (Apple, S&P 500) are not included,
so for those two the real figure would be a little better than shown.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_data as md                                             # noqa: E402
import stats                                                         # noqa: E402
from experiments import PERIOD, ROOT                                 # noqa: E402


def daily_closes(mkt, start, end):
    d = mkt.tf("D")
    s = pd.Series(d.c, index=mkt.time[d.last])
    return s[(s.index >= pd.Timestamp(start, tz="UTC")) & (s.index < pd.Timestamp(end, tz="UTC"))]


def measure(s, periods=None):
    r = s.pct_change().dropna()
    years = (s.index[-1] - s.index[0]).days / 365.25
    per_year = periods or len(r) / years
    return dict(total=s.iloc[-1] / s.iloc[0] - 1, cagr=(s.iloc[-1] / s.iloc[0]) ** (1 / years) - 1,
                sharpe=r.mean() / r.std() * np.sqrt(per_year),
                max_dd=float((1 - s / s.cummax()).max()), years=years)


def main(phase):
    start, end = PERIOD[phase]
    out = os.path.join(ROOT, "results", phase)
    trades = pd.read_csv(os.path.join(out, "trades_base.csv"), parse_dates=["entry_time", "exit_time"])
    rows, curves, norm = [], {}, {}
    for m in md.MARKETS:
        s = daily_closes(md.load(m, None if phase == "out_of_sample" else md.OOS_START), start, end)
        curves[m] = s
        day = s.copy()
        day.index = day.index.normalize()
        norm[m] = day[~day.index.duplicated(keep="last")]
        t = trades[trades.market == m].sort_values("exit_time")
        ss = stats.summary(t, start, end)
        yrs = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
        rows.append(dict(market=m, **{f"hold_{k}": v for k, v in measure(s).items()},
                         strat_total=ss["final"] - 1, strat_cagr=ss["final"] ** (1 / yrs) - 1,
                         strat_sharpe=ss["sharpe"], strat_max_dd=ss["max_dd"]))
    # Equal money in all five on day one, never touched again.
    px = pd.DataFrame(norm).sort_index().ffill().dropna()
    basket = (px / px.iloc[0]).mean(axis=1)
    ss = stats.summary(trades, start, end)
    yrs = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    rows.append(dict(market="ALL", **{f"hold_{k}": v for k, v in measure(basket[basket.index.dayofweek < 5], 252).items()},
                     strat_total=ss["final"] - 1, strat_cagr=ss["final"] ** (1 / yrs) - 1,
                     strat_sharpe=ss["sharpe"], strat_max_dd=ss["max_dd"]))
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(out, "buy_and_hold.csv"), index=False, float_format="%.5f")
    pd.concat({m: c / c.iloc[0] for m, c in curves.items()}, names=["market", "time"]).rename("growth").reset_index() \
        .to_csv(os.path.join(out, "buy_and_hold_curves.csv"), index=False, float_format="%.5f")
    print(df.round(3).to_string())


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "in_sample")

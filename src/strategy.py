"""The support-and-resistance zone model, written as rules a computer can follow.

RULES.md explains every rule and where in the video it comes from.
All prices are Dukascopy BID candles. Entries and exits are walked through on
5-minute candles, whatever timeframe the signal came from.
"""
import heapq
import json
import os
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

# Trading costs in basis points (1 bp = 0.01% of price). See RULES.md.
# SPREAD is paid once on every trade: Dukascopy's measured median spread for that
# market and year, or the low-cost retail cap below if that is cheaper. EUR/USD is
# fixed at its cap, because the raw feed spread leaves out the broker's commission.
# SLIP is extra, and only on market orders: stop-losses, and confirmation entries.
SPREAD_CAP = {"XAUUSD": 2.0, "SPX500": 1.5, "BTCUSD": 8.0, "AAPL": 1.5, "EURUSD": 0.8}
SLIP = {"XAUUSD": 0.5, "SPX500": 0.5, "BTCUSD": 1.0, "AAPL": 0.5, "EURUSD": 0.2}
_SPREADS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "measured_spreads.json")
_measured = json.load(open(_SPREADS)) if os.path.exists(_SPREADS) else {}


def spread_bp(market, year):
    if market == "EURUSD":
        return SPREAD_CAP[market]
    return min(SPREAD_CAP[market], _measured.get(market, {}).get(str(year), 1e9))


# bias chart / structure-and-target chart / execution chart
FRAMES = {
    "Intraday D-1H-15m": ("D", "1H", "15m"),     # the main one in the video
    "Intraday D-1H-5m":  ("D", "1H", "5m"),      # his alternative execution chart
    "Between D-4H-1H":   ("D", "4H", "1H"),      # in between (ours, not his)
    "Swing W-D-4H":      ("W", "D", "4H"),       # his swing version
}


@dataclass(frozen=True)
class Config:
    frames: str = "Intraday D-1H-15m"
    swing: int = 5             # candles each side that make a swing high/low
    rr: float = 2.0            # reward : risk
    entry: str = "mid"         # mid | edge | confirm
    stop_buffer: float = 0.25  # stop beyond the high/low, in ATRs
    zone_min: float = 0.5      # thinnest zone, in ATRs
    zone_max: float = 1.5      # fattest zone, in ATRs
    strong_body: float = 0.5   # "strong close": body / range of the breaking candle
    leg_min: float = 2.0       # "significant move": size of the break, in ATRs
    expiry: int = 96           # zone is forgotten after this many candles
    bias: str = "close"        # close | beyond | off
    trend_filter: bool = True  # structure chart must agree
    target_filter: bool = True # must have room to the next structure-chart level
    mid_swing: int = 3         # swing size on the structure chart
    hours: str = "all"         # all | london_ny
    flat_eod: bool = False     # close at the end of the trading day
    tie: str = "stop"          # if one 5-minute candle hits both: stop | target

    def but(self, **kw):
        return replace(self, **kw)


BASE = Config()

# The 18 versions fixed in advance: 3 swing sizes x 3 entries x 2 targets.
# (Swings of 4 to 8 candles all reproduce the zone drawn at 5:26 in the video.)
GRID = [BASE.but(swing=s, entry=e, rr=r)
        for s in (4, 5, 8) for e in ("mid", "edge", "confirm") for r in (2.0, 3.0)]


# --------------------------------------------------------------- structure
def pivots(high, low, k):
    """A swing high is higher than the k candles before it and at least as high
    as the k after it. It is only KNOWN k candles later."""
    n = len(high)
    ph, pl = np.zeros(n, bool), np.zeros(n, bool)
    if n <= 2 * k:
        return ph, pl
    win = np.lib.stride_tricks.sliding_window_view
    left_h, left_l = win(high, k).max(1), win(low, k).min(1)
    i = np.arange(k, n - k)
    ph[i] = (high[i] > left_h[i - k]) & (high[i] >= left_h[i + 1])
    pl[i] = (low[i] < left_l[i - k]) & (low[i] <= left_l[i + 1])
    return ph, pl


def structure(bars, k, strong_body):
    """Walk the candles once. Returns break-of-structure events and, for every
    candle, the direction of the most recent break (the 'trend')."""
    ph, pl = pivots(bars.h, bars.l, k)
    o, h, l, c = bars.o, bars.h, bars.l, bars.c
    rng = h - l
    body_ok = np.abs(c - o) >= strong_body * rng
    trend = np.zeros(bars.n, np.int8)
    events = []                                # (t, direction, origin index)
    hi = lo = np.nan
    hi_i = lo_i = -1
    cur = 0
    for t in range(bars.n):
        p = t - k
        if p >= k:
            if ph[p]:
                hi, hi_i = h[p], p
            if pl[p]:
                lo, lo_i = l[p], p
        if body_ok[t] and rng[t] > 0:
            if lo_i >= 0 and c[t] < lo and c[t] < o[t]:
                seg = h[lo_i + 1: t + 1]
                events.append((t, -1, lo_i + 1 + int(seg.argmax())))
                lo_i, cur = -1, -1
            elif hi_i >= 0 and c[t] > hi and c[t] > o[t]:
                seg = l[hi_i + 1: t + 1]
                events.append((t, 1, hi_i + 1 + int(seg.argmin())))
                hi_i, cur = -1, 1
        trend[t] = cur
    return events, trend


class Levels:
    """Swing highs/lows on the structure chart that price has not yet traded
    through. These are the 'look left' targets."""

    def __init__(self, mkt, bars, k):
        ph, pl = pivots(bars.h, bars.l, k)
        self.side = {}
        for sign, flags, price, test in ((-1, pl, bars.l, mkt.l), (1, ph, bars.h, mkt.h)):
            idx = np.flatnonzero(flags)
            idx = idx[idx + k < bars.n]
            known = bars.last[idx + k] + 1             # usable from this 5m candle
            lvl = price[idx] * sign                    # flip so 'broken' = test exceeds
            broken = np.full(len(idx), mkt.n)
            heap, j = [], 0
            t5 = test * sign
            for i in range(mkt.n):
                while j < len(idx) and known[j] <= i:
                    heapq.heappush(heap, (lvl[j], j))
                    j += 1
                while heap and heap[0][0] < t5[i]:
                    broken[heapq.heappop(heap)[1]] = i
            self.side[sign] = (price[idx], known, broken)

    def nearest(self, sign, i, entry):
        """Closest live level beyond `entry` in the trade's direction, as known
        just before 5-minute candle i."""
        price, known, broken = self.side[sign]
        ok = (known <= i) & (broken >= i) & ((price - entry) * sign > 0)
        if not ok.any():
            return None
        return price[ok].min() if sign > 0 else price[ok].max()


# --------------------------------------------------------------- trade walk
def _first(mask_fn, start, stop, chunk=512):
    i = start
    while i < stop:
        j = min(stop, i + chunk)
        hit = np.flatnonzero(mask_fn(i, j))
        if len(hit):
            return i + int(hit[0])
        i, chunk = j, chunk * 2
    return stop


def walk(mkt, i, sign, stop, target, market_order, tie="stop", last=None):
    """Follow one trade from 5-minute candle i. Returns (exit index, exit price,
    reason, ambiguous) or None if the data runs out first."""
    h, l, o = mkt.h, mkt.l, mkt.o
    # A limit order fills part-way through candle i, so the far end of that candle
    # may have printed before we were in. Like TradingView, assume price went to
    # whichever end was nearer the open first; only count a target hit after that.
    tp_on_entry_bar = market_order or (
        (h[i] - o[i] <= o[i] - l[i]) if sign < 0 else (o[i] - l[i] <= h[i] - o[i]))
    end = mkt.n if last is None else min(mkt.n, last + 1)
    if sign > 0:
        s = _first(lambda a, b: l[a:b] <= stop, i, end)
        t = _first(lambda a, b: h[a:b] >= target, i if tp_on_entry_bar else i + 1, min(end, s + 1))
    else:
        s = _first(lambda a, b: h[a:b] >= stop, i, end)
        t = _first(lambda a, b: l[a:b] <= target, i if tp_on_entry_bar else i + 1, min(end, s + 1))
    t_hit = t < min(end, s + 1)
    if s == end and not t_hit:
        if last is None or last >= mkt.n:
            return None
        return end - 1, mkt.c[end - 1], "time", False
    both = t_hit and t == s
    if t_hit and (t < s or (both and tie == "target")):
        px = target
        if t > i and (o[t] - target) * sign > 0:       # gapped past the target: better fill
            px = o[t]
        return t, px, "target", both
    px = stop
    if s > i and (o[s] - stop) * sign < 0:             # gapped through the stop
        px = o[s]
    return s, px, "stop", both


# --------------------------------------------------------------- backtest
def prepare(mkt, cfg):
    """Everything that does not depend on the entry/target settings (cached)."""
    key = (cfg.frames, cfg.swing, cfg.strong_body, cfg.mid_swing)
    store = mkt.__dict__.setdefault("_prep", {})
    if key not in store:
        bias_tf, mid_tf, exec_tf = FRAMES[cfg.frames]
        ex, mid, hi = mkt.tf(exec_tf), mkt.tf(mid_tf), mkt.tf(bias_tf)
        events, _ = structure(ex, cfg.swing, cfg.strong_body)
        _, trend = structure(mid, cfg.mid_swing, cfg.strong_body)
        lk = ("levels", mid_tf, cfg.mid_swing)
        if lk not in store:
            store[lk] = Levels(mkt, mid, cfg.mid_swing)
        store[key] = (ex, mid, hi, events, trend, store[lk], ex.atr())
    return store[key]


def bias_array(hi, mode):
    """+1 look for buys, -1 look for sells, decided by the last finished candle."""
    out = np.zeros(hi.n, np.int8)
    if mode == "close":
        out[1:] = np.sign(hi.c[1:] - hi.c[:-1])
    elif mode == "beyond":
        out[1:] = np.where(hi.c[1:] < hi.l[:-1], -1, np.where(hi.c[1:] > hi.h[:-1], 1, 0))
    return out


def run(mkt, cfg=BASE, start=None, end=None, funnel=None):
    """Return a table of trades, one row each."""
    ex, mid, hi, events, trend, levels, atr = prepare(mkt, cfg)
    bias = bias_array(hi, cfg.bias)
    i0 = 0 if start is None else int(mkt.time.searchsorted(pd.Timestamp(start, tz="UTC")))
    i1 = mkt.n if end is None else int(mkt.time.searchsorted(pd.Timestamp(end, tz="UTC")))
    fun = dict(breaks=0, significant=0, touched=0, bias=0, trend=0, target=0, trades=0)

    # A newer zone in the same direction replaces the old one.
    nxt = {}
    following = {-1: None, 1: None}
    for n in range(len(events) - 1, -1, -1):
        t, d, _ = events[n]
        nxt[n] = following[d]
        following[d] = t

    cands = []
    for n, (t, d, org) in enumerate(events):
        a = atr[t]
        if t < 50 or a <= 0:
            continue
        begin = ex.last[t] + 1
        if begin >= mkt.n or begin < i0 or begin >= i1:
            continue
        fun["breaks"] += 1
        # d = -1: short from the high that made the new low. d = +1: mirror image.
        far = ex.h[org] if d < 0 else ex.l[org]
        raw = ex.h[org] - ex.l[org]
        leg = abs(far - ex.c[t])
        if cfg.entry != "confirm" and leg < cfg.leg_min * a:
            continue
        height = min(max(raw, cfg.zone_min * a), cfg.zone_max * a)
        edge = far + d * height
        level = far + d * height / 2 if cfg.entry == "mid" else edge
        stop = far - d * cfg.stop_buffer * a
        if (ex.c[t] - level) * d <= 0:                # price is already inside the zone
            continue
        fun["significant"] += 1
        tmax = min(t + cfg.expiry, ex.n - 1)
        if nxt[n] is not None:
            tmax = min(tmax, nxt[n])
        stop_at = ex.last[tmax] + 1
        if d < 0:
            f = _first(lambda x, y: mkt.h[x:y] >= level, begin, stop_at, 128)
        else:
            f = _first(lambda x, y: mkt.l[x:y] <= level, begin, stop_at, 128)
        if f >= stop_at or f >= i1:
            continue
        if (mkt.o[f] - stop) * d <= 0:                 # opened beyond the stop: zone is gone
            continue
        fun["touched"] += 1
        market_order = False
        if cfg.entry == "confirm":
            # Wait for a candle that pokes into the zone and closes back out.
            got = None
            worst = far
            for j in range(ex.inside[f], tmax + 1):
                worst = max(worst, ex.h[j]) if d < 0 else min(worst, ex.l[j])
                if (ex.c[j] - far) * d < 0:            # closed beyond the level: idea is dead
                    break
                poked = (ex.h[j] >= edge) if d < 0 else (ex.l[j] <= edge)
                if j > t and poked and (ex.c[j] - edge) * d > 0 and (ex.c[j] - ex.o[j]) * d > 0:
                    got = j
                    break
            if got is None or ex.last[got] + 1 >= i1:
                continue
            f = ex.last[got] + 1
            level = mkt.o[f]
            stop = worst - d * cfg.stop_buffer * a
            market_order = True
            if (level - stop) * d <= 0:
                continue
        if cfg.hours == "london_ny" and not (3 <= mkt.ny_hour[f] < 16):
            continue
        risk = abs(level - stop)
        target = level + d * cfg.rr * risk
        cands.append((f, t, d, level, stop, target, risk, a, market_order, begin, abs(ex.c[t] - level) / a))

    trades, busy = [], -1
    for f, t, d, level, stop, target, risk, a, mo, begin, dist in sorted(cands, key=lambda z: (z[0], z[1])):
        if f <= busy:                                   # one position at a time
            continue
        J = hi.inside[f]
        if cfg.bias != "off" and (J < 2 or bias[J - 1] != d):
            fun["bias"] += 1
            continue
        M = mid.inside[f]
        if cfg.trend_filter and (M < 1 or trend[M - 1] != d):
            fun["trend"] += 1
            continue
        if cfg.target_filter:
            lv = levels.nearest(d, f, level)
            if lv is None:                              # nothing to the left: use the leg's own extreme
                lv = mkt.l[begin - 1: f].min() if d < 0 else mkt.h[begin - 1: f].max()
            if (lv - level) * d < cfg.rr * risk - 1e-12:
                fun["target"] += 1
                continue
        last = hi.last[J] if cfg.flat_eod else None
        res = walk(mkt, f, d, stop, target, mo, cfg.tie, last)
        if res is None:
            continue
        x, px, why, amb = res
        # A limit order gets the better price if the market gaps past it.
        filled = level if mo else (max(level, mkt.o[f]) if d < 0 else min(level, mkt.o[f]))
        gross = (px - filled) * d / risk
        bp = level * 1e-4 / risk                        # one basis point, in R
        spread = spread_bp(mkt.name, mkt.time[f].year)
        slip = SLIP[mkt.name] * ((why != "target") + mo)
        trades.append((mkt.time[f], mkt.time[x], d, filled, stop, target, px, why, amb,
                       risk / a, bp, gross, spread * bp, slip * bp, dist, f, x))
        busy = x
        fun["trades"] += 1
    if funnel is not None:
        funnel.update(fun)
    df = pd.DataFrame(trades, columns=[
        "entry_time", "exit_time", "side", "entry", "stop", "target", "exit", "reason",
        "ambiguous", "risk_atr", "bp_in_R", "gross_R", "spread_R", "slip_R", "dist_atr", "i", "x"])
    df["R"] = df["gross_R"] - df["spread_R"] - df["slip_R"]
    df["market"] = mkt.name
    return df


def recost(df, mult):
    """Same trades, costs multiplied by `mult`."""
    return df["gross_R"] - mult * (df["spread_R"] + df["slip_R"])

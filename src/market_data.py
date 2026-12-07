"""Load the 5-minute files and build every other timeframe from them.

Each higher-timeframe candle remembers which 5-minute candles it is made of
(`first` and `last`). A candle is only ever used AFTER its `last` 5-minute
candle has closed, which is what stops the test peeking into the future.
"""
import os

import numpy as np
import pandas as pd

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
MARKETS = ["XAUUSD", "SPX500", "BTCUSD", "AAPL", "EURUSD"]
LABEL = {"XAUUSD": "Gold", "SPX500": "S&P 500", "BTCUSD": "Bitcoin",
         "AAPL": "Apple", "EURUSD": "EUR/USD"}

IS_START = "2018-03-01"     # two months of warm-up before the first trade
OOS_START = "2024-01-01"    # nothing on or after this date is used in-sample
MINUTES = {"5m": 5, "15m": 15, "30m": 30, "1H": 60, "4H": 240}


class Bars:
    """Open/high/low/close arrays for one timeframe."""

    def __init__(self, o, h, l, c, first, last):
        self.o, self.h, self.l, self.c = o, h, l, c
        self.first, self.last = first, last          # 5-minute index range
        self.n = len(o)

    def atr(self, n=14):
        prev = np.concatenate([[self.c[0]], self.c[:-1]])
        tr = np.maximum(self.h - self.l, np.maximum(abs(self.h - prev), abs(self.l - prev)))
        return pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


class Market:
    def __init__(self, name, df):
        self.name = name
        self.time = df.index
        self.o, self.h, self.l, self.c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))
        self.n = len(df)
        # Local clock used to cut candles, matching how charts draw them:
        #   gold, index, FX : day starts 17:00 New York
        #   bitcoin         : day starts 00:00 UTC
        #   Apple           : day starts 09:30 New York
        ny = df.index.tz_convert("America/New_York")
        self.ny_hour = ny.hour.to_numpy()
        if name == "BTCUSD":
            local = df.index.tz_localize(None)
        elif name == "AAPL":
            local = ny.tz_localize(None) - pd.Timedelta(hours=9, minutes=30)
        else:
            local = ny.tz_localize(None) + pd.Timedelta(hours=7)
        self._local = local
        self.day = local.normalize()
        self._cache = {}

    def tf(self, name):
        if name in self._cache:
            return self._cache[name]
        if name == "5m":
            i = np.arange(self.n)
            b = Bars(self.o, self.h, self.l, self.c, i, i)
        else:
            if name == "D":
                key = self.day
            elif name == "W":
                key = self.day - pd.to_timedelta(self.day.dayofweek, unit="D")
            else:
                key = self._local.floor(f"{MINUTES[name]}min")
            k = key.asi8
            first = np.flatnonzero(np.r_[True, k[1:] != k[:-1]])
            last = np.r_[first[1:] - 1, self.n - 1]
            b = Bars(self.o[first], np.maximum.reduceat(self.h, first),
                     np.minimum.reduceat(self.l, first), self.c[last], first, last)
        # Which candle of this timeframe each 5-minute candle sits inside.
        b.inside = np.repeat(np.arange(b.n), b.last - b.first + 1)
        self._cache[name] = b
        return b


def load(name, end=OOS_START):
    """Load one market. By default everything from 2024 onwards is thrown away
    on load, so the in-sample work physically cannot see it."""
    df = pd.read_csv(os.path.join(DATA, f"{name}_5m.csv.gz"), index_col="time", parse_dates=["time"])
    df = df[df["volume"] > 0]                                # closed-market filler
    df = df[(df["high"] >= df["low"]) & (df["low"] > 0)]
    if end is not None:
        df = df[df.index < pd.Timestamp(end, tz="UTC")]
    return Market(name, df)

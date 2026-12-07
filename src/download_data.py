"""Download 5-minute BID candles from Dukascopy's free public chart feed.

Five files, one per market, saved to data/<market>_5m.csv.gz. Every other
timeframe used in the test (15m, 1H, 4H, daily, weekly) is built from these.
Also reads hourly ASK candles so the spread is measured, not guessed.

Usage:  python3 src/download_data.py            (all five markets)
        python3 src/download_data.py XAUUSD     (just one)
"""
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")

MARKETS = {                     # our name -> Dukascopy's name
    "XAUUSD": "XAU/USD",        # gold
    "SPX500": "USA500.IDX/USD", # S&P 500 index CFD
    "BTCUSD": "BTC/USD",        # bitcoin
    "AAPL":   "AAPL.US/USD",    # Apple (feed is already split-adjusted)
    "EURUSD": "EUR/USD",
}
START = datetime(2018, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 12, 1, tzinfo=timezone.utc)      # exclusive
URL = "https://freeserv.dukascopy.com/2.0/index.php"


def fetch(instrument, start_ms, interval="5MIN", side="B"):
    """One page (a few thousand candles) starting at start_ms."""
    query = urllib.parse.urlencode({
        "path": "chart/json3", "splits": "true", "stocks": "true",
        "time_direction": "N", "jsonp": "cb", "last_update": start_ms,
        "offer_side": side, "instrument": instrument,
        "interval": interval, "limit": 30000})
    headers = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip",
               "Referer": "https://freeserv.dukascopy.com/2.0/?path=chart/index"}
    for attempt in range(8):
        try:
            req = urllib.request.Request(f"{URL}?{query}", headers=headers)
            with urllib.request.urlopen(req, timeout=40) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
            text = raw.decode()
            return json.loads(text[text.index("(") + 1: text.rindex(")")])
        except Exception as e:                                # noqa: BLE001
            print(f"    retry {attempt + 1}: {e}", flush=True)
            time.sleep(2 + 3 * attempt)
    raise RuntimeError(f"gave up on {instrument} at {start_ms}")


def fetch_range(instrument, start, end, interval, side):
    cur, stop = int(start.timestamp() * 1000), int(end.timestamp() * 1000)
    rows = []
    while cur < stop:
        page = [p for p in fetch(instrument, cur, interval, side) if p[0] >= cur]
        if not page:
            break
        rows += [p for p in page if p[0] < stop]
        cur = page[-1][0] + 1
        time.sleep(0.15)                                      # be polite
    df = pd.DataFrame(rows, columns=["t", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates("t").sort_values("t")
    df["time"] = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    return df.set_index("time")


def main(names):
    os.makedirs(DATA, exist_ok=True)
    sp_path = os.path.join(DATA, "measured_spreads.json")
    for name in names:
        out = os.path.join(DATA, f"{name}_5m.csv.gz")
        t0 = time.time()
        df = fetch_range(MARKETS[name], START, END, "5MIN", "B")
        df.to_csv(out, compression={"method": "gzip", "mtime": 1})
        print(f"{name}: {len(df):,} bars {df.index[0]} -> {df.index[-1]} "
              f"{os.path.getsize(out) / 1e6:.1f} MB in {time.time() - t0:.0f}s", flush=True)
        # Median spread in basis points, by year, from hourly bid and ask closes.
        bid = df["close"].resample("1h").last().dropna()
        ask = fetch_range(MARKETS[name], START, END, "1HOUR", "A")["close"]
        s = ((ask - bid) / bid * 1e4).dropna()
        s = s[s > 0]
        spreads = json.load(open(sp_path)) if os.path.exists(sp_path) else {}
        spreads[name] = {str(y): round(float(v), 3)
                         for y, v in s.groupby(s.index.year).median().items()}
        json.dump(spreads, open(sp_path, "w"), indent=1)
        print(f"   median spread (bp) {spreads[name]}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or list(MARKETS))

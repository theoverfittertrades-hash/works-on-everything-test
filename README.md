# Does it "work on absolutely everything"?

A test of the support-and-resistance model taught in [this YouTube video](https://youtu.be/R5K-BFbzs3Q). At 14:53, Leyton Robinson says it "works on absolutely everything". We turned his rules into code and tested them on five markets.

**Verdict: not supported. None of the five markets passed.**

The final test, January 2024 to November 2026:

| Market | Trades | Win rate | Profit factor | Average per trade | Random traders beaten (95% to pass) | Passed? |
|---|---|---|---|---|---|---|
| Gold | 576 | 29% | 0.62 | -0.32R | 10% | No |
| S&P 500 | 533 | 30% | 0.65 | -0.30R | 16% | No |
| Bitcoin | 832 | 32% | 0.57 | -0.40R | 56% | No |
| Apple | 150 | 35% | 1.07 | +0.05R | 82% | No |
| EUR/USD | 594 | 29% | 0.53 | -0.44R | 1% | No |

R is the amount risked on a trade. The [full report](report/works-on-everything-test-report.pdf) has the charts, the stress tests and the limits of the test.

This tests rules taught in one video. It does not test, or say anything about, Leyton Robinson's own trading.

## Check it yourself

You need Python 3.9 or newer. Run these from this folder.

Install the packages:

```bash
python3 -m pip install -r requirements.txt
```

Download the prices (about 50 MB, free, from Dukascopy):

```bash
python3 src/download_data.py
```

Check the engine (13 tests, about a minute):

```bash
python3 -m unittest discover -s tests -v
```

Run 2018-2023, then 2024-2026:

```bash
python3 src/experiments.py in_sample
python3 src/buy_and_hold.py in_sample
python3 src/experiments.py out_of_sample
python3 src/buy_and_hold.py out_of_sample
```

Rebuild the charts and the PDF:

```bash
python3 src/make_report.py
```

If Dukascopy has corrected any old prices since December 2026, your numbers may differ slightly from ours.

## What's where

| File | What it is |
|---|---|
| `RULES.md` | The rules and the pass mark, written before any result existed |
| `src/strategy.py` | The trading rules. Start here to check our reading of the video |
| `src/market_data.py` | Builds every chart timeframe from 5-minute candles |
| `src/stats.py` | Win rate, profit factor, Sharpe, drawdown, random traders, Monte Carlo |
| `src/experiments.py` | Runs every test |
| `tests/test_engine.py` | Checks that the engine can't see the future and isn't rigged |
| `results/` | Every number in the report, and every trade (`trades_base.csv`) |

## Proof that nothing changed

The code and rules were fingerprinted before the 2024-2026 run. To check that they still match:

```bash
shasum -a 256 -c results/frozen_before_out_of_sample.sha256
```

The fingerprints are our own record. They show that the files match that list, not when the list was made.

## Found a mistake?

Open an issue. If we misread a rule, send us the timestamp and we will re-run the test and publish the result, whichever way it goes.

Education and commentary only, not financial advice. Code and report produced with the help of AI.

# The rules, locked before testing

Written on 7 December 2026, before any backtest result existed. Every results folder stores this file's SHA-256 fingerprint (`results/*/run_info.json`), so a later edit would show.

What had been looked at before locking: the price files (for quality), the engine on fake coin-flip markets (to check it is not rigged), and one gold chart from 31 August 2026 (to check the code draws the same zone he does). No profit or loss on a real market.

## The claim

Leyton Robinson, YouTube, https://youtu.be/R5K-BFbzs3Q, at 14:53: the strategy "works on absolutely everything". He lists stocks, futures and crypto as well as gold.

We test the claim, not the person. We have not tested, and say nothing about, his own trading results.

## The pass mark

The claim is tested on five markets: gold, the S&P 500, bitcoin, Apple and EUR/USD. A market **passes** only if all three are true:

1. It makes money after costs (average result per trade above zero).
2. It beats at least 95% of 5,000 random traders. Each takes the same number of trades, with the same stop sizes, targets, order type, hours, buy/sell mix and costs, but from zones placed at random moments.
3. It has at least 100 trades.

"Absolutely everything" means **all five must pass**. The headline verdict uses the out-of-sample years, because nobody can have tuned anything to them.

| Period | Dates | Use |
|---|---|---|
| In-sample | Mar 2018 to Dec 2023 (includes the Covid crash and 2022) | Build, stress-test |
| Out-of-sample | Jan 2024 to Nov 2026 | Run once, at the end, nothing changed |

## His method as rules

Shorts are described; longs are the exact mirror image. "ATR" is the average size of the last 14 candles on the execution chart, so one rule fits every market.

| # | Where | What he teaches (paraphrased) | Our rule | Exact or our reading? |
|---|---|---|---|---|
| 1 | 0:51-1:12 | If yesterday closed below the day before, look for shorts | Yesterday's close below the previous day's close: shorts only today. Above: longs only | Exact |
| 2 | 18:20-20:25 | Wait until the 1-hour chart's structure agrees with the trade | The most recent 1-hour break of structure must be in the trade's direction | Exact idea; swing size is ours (3 candles each side) |
| 3 | 21:14-21:48 | A break needs a strong close, not a wick | A candle closes beyond the last swing low, and its body is at least half its range | Exact idea; "half" is ours |
| 4 | 5:23-6:09, 13:10, 17:12 | Draw the zone on the 15-minute chart, at the high that created the new low, not at the broken support | The highest candle between the broken swing low and the breaking candle | Exact. Swing = 5 candles each side: checked against 5:26 in the video |
| 5 | 6:42-7:20 | Zone width is not important: not massive, not pencil-thin | That candle's high to low, held between 0.5 and 1.5 ATR | Our reading |
| 6 | 10:10-10:26 | A limit order is fine only if the level caused a significant move | The drop from the zone to the breaking close is at least 2 ATR | Exact idea; "2" is ours |
| 7 | 23:21 | Enter somewhere in the middle of the zone | Limit order at the midpoint | Exact |
| 8 | 10:35-11:07, 14:13 | Stop above the high, with breathing room for wicks | 0.25 ATR beyond the high | Exact idea; "0.25" is ours |
| 9 | 7:56, 24:03, 27:10 | Minimum 2:1, or 3:1. Pick one and never change it | 2:1 on every trade | Exact |
| 10 | 2:15, 22:06-22:42, 24:10 | Look left on the 1-hour for the nearest high or low. If your 2:1 doesn't fit before it, skip the trade | The nearest 1-hour swing low that price has not yet traded through must be at least 2R away. If there is none, use the low of the current move | Exact |
| 11 | 13:26-14:08 | The more a level is touched the weaker it gets; only trade the current leg | First touch only. A newer zone replaces the old one | Exact |
| 12 | 16:28-16:45 | Don't get attached to old zones | A zone is forgotten after 96 candles (one day on the 15-minute) | Exact idea; "96" is ours |
| 13 | 8:42 | Exit at the stop or the target | Same. No other exit | Exact |
| 14 | 27:27 | Same risk every time | 1% of the account per trade, one trade at a time per market | Exact idea; "1%" is ours |

His daily-trend limit (2:24, 8:21: don't target past the low that made the high) needs no extra rule. That daily low is also a 1-hour low, so rule 10 always stops at or before it.

**Does the code draw his zone?** Yes. At 5:26 (gold, 15-minute, 31 August 2026) he keeps a box at about 4,461-4,469 and deletes one at about 4,443-4,451. With swings of 4 to 8 candles, our code picks the candle spanning 4,456.5-4,471.8, which is the box he keeps. With swings of 2 or 3 it picks the box he deletes, so those settings appear only in the sensitivity test.

## The 18 versions

Where he leaves room, we run every combination and show all of them, good and bad:

- swing size 4, **5** or 8 candles
- entry at the **middle** of the zone, at its near edge, or after confirmation (9:04-9:45: a candle pokes into the zone and closes back out; enter at the next open; no "significant move" needed)
- target **2:1** or 3:1

**Bold** is the base version. With 18 versions on 5 markets there are 90 results, so four or five would beat 95% of random traders by luck alone.

## Timeframes

| Set | Bias / structure / execution | Whose? |
|---|---|---|
| Intraday (base) | Daily / 1-hour / 15-minute | His (0:28) |
| Intraday, faster | Daily / 1-hour / 5-minute | His (15:38, 28:04) |
| Swing | Weekly / daily / 4-hour | His (0:36) |
| In between | Daily / 4-hour / 1-hour | Ours |

## Costs

In basis points (1 bp = 0.01% of price). Deliberately on the kind side.

| Market | Spread, once per trade | Slippage, on stops and market entries |
|---|---|---|
| Gold | up to 2.0 | 0.5 |
| S&P 500 | up to 1.5 | 0.5 |
| Bitcoin | up to 8.0 | 1.0 |
| Apple | up to 1.5 | 0.5 |
| EUR/USD | 0.8 | 0.2 |

"Up to": we use Dukascopy's measured median spread for that market and year when it is cheaper. EUR/USD is fixed, because the raw feed spread leaves out the broker's commission. Overnight financing is ignored. Costs are also run at 0x, 0.5x, 1.5x, 2x and 3x.

## How fills work

Every trade is followed on 5-minute candles. If one candle hits both stop and target, it counts as a loss (and is also run the other way). A stop that is gapped through fills at the worse price; a limit that is gapped through fills at the better one.

## Stress tests

Out-of-sample; named periods; trending or ranging and calm or wild markets; one-setting-at-a-time sensitivity; 18 versions; timeframes; cost multiples; Monte Carlo (5,000 resamples and shuffles); walk-forward (pick the best version on two years, trade the next six months, repeat).

**Test of the test:** the same code on 20 fake copies of each market, where every candle keeps its size but a coin decides its direction. Nothing can have an edge there, so a fair test must not find one.

**Buy and hold** is shown alongside for context. It is not part of the pass mark.

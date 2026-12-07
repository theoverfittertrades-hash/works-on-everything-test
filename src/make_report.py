"""Build the PDF report from the results folder.   python3 src/make_report.py"""
import os
import sys

import numpy as np
import pandas as pd
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_charts                                                   # noqa: E402
import market_data as md                                             # noqa: E402
from experiments import ROOT                                         # noqa: E402

GITHUB_URL = "https://github.com/theoverfittertrades-hash/works-on-everything-test"
VIDEO = "https://youtu.be/R5K-BFbzs3Q"
PDF = os.path.join(ROOT, "report", "works-on-everything-test-report.pdf")
IS, OOS = "in_sample", "out_of_sample"
csv = make_charts.csv

# ------------------------------------------------------------------ styling
SUP = "/System/Library/Fonts/Supplemental/"
try:
    for n, f in (("Body", "Arial.ttf"), ("Body-B", "Arial Bold.ttf"), ("Body-I", "Arial Italic.ttf"),
                 ("Head", "Georgia Bold.ttf")):
        pdfmetrics.registerFont(TTFont(n, SUP + f))
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-B", italic="Body-I", boldItalic="Body-B")
    BODY, BOLD, HEAD = "Body", "Body-B", "Head"
except Exception:                                                    # not on a Mac
    BODY, BOLD, HEAD = "Helvetica", "Helvetica-Bold", "Times-Bold"
INK, INK2, RED = colors.HexColor("#191919"), colors.HexColor("#5c5c5c"), colors.HexColor("#c9302c")
LINE, WASH = colors.HexColor("#d9d5cc"), colors.HexColor("#f6f4f0")
W = A4[0] - 40 * mm

P = ParagraphStyle("p", fontName=BODY, fontSize=9.6, leading=13.8, textColor=INK, spaceAfter=6)
PK = ParagraphStyle("pk", parent=P, keepWithNext=1)
SMALL = ParagraphStyle("s", parent=P, fontSize=8.2, leading=11, textColor=INK2, spaceAfter=8)
H1 = ParagraphStyle("h1", parent=P, fontName=HEAD, fontSize=17, leading=21, spaceBefore=16, spaceAfter=8, keepWithNext=1)
H2 = ParagraphStyle("h2", parent=P, fontName=BOLD, fontSize=10.6, leading=14, spaceBefore=8, spaceAfter=4, keepWithNext=1)
CELL = ParagraphStyle("c", parent=P, fontSize=8.2, leading=10.6, spaceAfter=0)
CELLB = ParagraphStyle("cb", parent=CELL, fontName=BOLD)
HEADC = ParagraphStyle("hc", parent=CELL, fontName=BOLD, fontSize=7.8, leading=9.6, textColor=INK2)
NUM = ParagraphStyle("n", parent=CELL, alignment=2)
NUMB = ParagraphStyle("nb", parent=NUM, fontName=BOLD)
HEADN = ParagraphStyle("hn", parent=HEADC, alignment=2)


def R(x, unit="R"):
    return f"{x:+.2f}{unit}".replace("-", "−")


def num(x, d=2):
    return f"{x:.{d}f}".replace("-", "−")


def pct(x, d=0):
    return f"{x * 100:.{d}f}%".replace("-", "−")


def money(x):
    v = x * 10000
    return "under £1" if v < 1 else f"£{v:,.0f}"


def bullets(items):
    return [Paragraph(f"•&nbsp;&nbsp;{t}", ParagraphStyle("b", parent=P, leftIndent=11, firstLineIndent=-11, spaceAfter=4))
            for t in items]


def table(head, rows, widths, left=1, bold_last=False, extra=()):
    """First `left` columns are text, the rest are right-aligned numbers."""
    data = [[Paragraph(h, HEADC if i < left else HEADN) for i, h in enumerate(head)]]
    for k, r in enumerate(rows):
        b = bold_last and k == len(rows) - 1
        data.append([Paragraph(str(c), (CELLB if b else CELL) if i < left else (NUMB if b else NUM)) for i, c in enumerate(r)])
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), .8, INK2), ("LINEBELOW", (0, 1), (-1, -1), .4, LINE),
                           ("VALIGN", (0, 0), (-1, 0), "BOTTOM"), ("VALIGN", (0, 1), (-1, -1), "TOP"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5), *extra]))
    return t


def chart(name, width=W):
    path = os.path.join(make_charts.OUT, name + ".png")
    w, h = PILImage.open(path).size
    return Image(path, width=width, height=width * h / w)


def box(flow, colour=WASH, bar=RED):
    t = Table([[flow]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colour), ("LINEBEFORE", (0, 0), (0, -1), 3, bar),
                           ("LEFTPADDING", (0, 0), (-1, -1), 11), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return t


def footer(c, doc):
    c.saveState()
    c.setFont(BODY, 7.5)
    c.setFillColor(INK2)
    c.drawString(20 * mm, 11 * mm, "The Overfitter. Education, not financial advice.")
    c.drawRightString(A4[0] - 20 * mm, 11 * mm, str(doc.page))
    c.restoreState()


# ------------------------------------------------------------------ content
def build():
    si, so = csv(IS, "summary").set_index("market"), csv(OOS, "summary").set_index("market")
    ti, to = make_charts.trades(IS), make_charts.trades(OOS)
    gi, go = csv(IS, "grid"), csv(OOS, "grid")
    hi, ho = csv(IS, "buy_and_hold").set_index("market"), csv(OOS, "buy_and_hold").set_index("market")
    cf = csv(IS, "coinflip").groupby("market").gross_avg_R.mean()
    sw = csv(IS, "sweeps")
    M, L = md.MARKETS, {k: v.replace("&", "&amp;") for k, v in md.LABEL.items()}
    n_is, n_oos = len(ti), len(to)
    S = []

    # ---- 1. Summary
    S += [Paragraph("THE OVERFITTER &nbsp;|&nbsp; TEST REPORT &nbsp;|&nbsp; DECEMBER 2026",
                    ParagraphStyle("k", parent=SMALL, fontName=BOLD, fontSize=7.6, spaceAfter=7)),
          Paragraph("“This works on absolutely everything”",
                    ParagraphStyle("t", parent=H1, fontSize=25, leading=29, spaceBefore=0, spaceAfter=5)),
          Paragraph("A YouTube support-and-resistance model, turned into rules and tested",
                    ParagraphStyle("st", parent=P, fontSize=11.5, leading=15, textColor=INK2, spaceAfter=11)),
          box([Paragraph("Verdict: not supported. None of the five markets passed.",
                         ParagraphStyle("v", parent=H2, fontSize=13, leading=17, spaceBefore=0, spaceAfter=5)),
               Paragraph(f"In 2024-2026, the years kept back for the final test, four of the five markets lost money. Apple made "
                         f"a little ({R(so.avg_R['AAPL'])} a trade), but {100 - round(so.beats_random['AAPL'] * 100)}% of random "
                         f"traders did better. To pass, that had to be 5% or less.", P),
               Paragraph(f"The model wins about {pct(so.gross_win_rate['ALL'])} of its trades. At 2:1 it needs 33% to break even if "
                         f"trading is free, and more like 36% to 46% once costs are paid.", P),
               Paragraph("No setting rescued it. We tried 18 versions on five markets, and none of the 90 combinations passed "
                         "in either period.", ParagraphStyle("x", parent=P, spaceAfter=2))]),
          Spacer(1, 9), Paragraph("The final test: January 2024 to November 2026", H2)]
    rows = [[L[m], f"{so.trades[m]:,.0f}", pct(so.win_rate[m]), R(so.avg_R[m]), num(so.profit_factor[m]), pct(so.max_dd[m]),
             pct(so.beats_random[m]), "No"] for m in M]
    S += [table(["Market", "Trades", "Win rate", "Average per trade", "Profit factor", "Worst drawdown",
                 "Random traders beaten (95% to pass)", "Passed?"], rows,
                [.15, .1, .1, .13, .12, .13, .17, .1]),
          Spacer(1, 5),
          Paragraph("<b>R</b> is the amount risked on a trade: lose and you are down 1R plus costs, hit a 2:1 target and you are up 2R "
                    "less costs. <b>Profit factor</b> is money won divided by money lost; below 1 is a loser. "
                    "<b>Drawdown</b> is the biggest fall from a peak, risking 1% of the account each time.", SMALL),
          chart("averages"),
          Paragraph("This tests rules taught in one video. It does not test, or say anything about, Leyton Robinson's own trading.", SMALL),
          PageBreak()]

    # ---- 2. Claim and test
    link = f'<a href="{VIDEO}" color="#2a6fb5">{VIDEO}</a>'
    S += [Paragraph("The claim, and what would count as a pass", H1),
          Paragraph(f"The claim comes from Leyton Robinson's video on YouTube ({link}), at 14:53, where he names stocks, futures "
                    f"and crypto as well as gold. The method: take the day's direction from the daily chart, find a target on the "
                    f"1-hour, then draw a zone on the 15-minute and wait for price to come back to it.", P),
          Paragraph("We wrote the rules and the pass mark down before seeing a single result. A market passes only if all three are true:", P),
          *bullets(["It <b>makes money after costs</b>.",
                    "It <b>beats 95% of 5,000 random traders</b>, who take the same number of trades with the same stops, targets, "
                    "hours and costs, but from zones placed at random moments.",
                    "It has <b>at least 100 trades</b>."]),
          Paragraph("“Absolutely everything” means all five markets must pass.", P),
          Paragraph("How we kept it honest", H2),
          table(["Risk", "What we did"], [
              ["Fitting the past", "Everything from 2024 onwards was left out until the code was finished, then run once"],
              ["Seeing the future", "Cut the data short and re-ran it: every earlier trade came out identical"],
              ["A test rigged to fail", "Ran it on fake markets where a coin decides every candle. It scored at or just below zero before costs, "
               "as a fair test should"],
              ["Picking the bad version", "All 18 versions are shown, good and bad"],
              ["Harsh costs", "Used low-cost broker prices, and also ran it with no costs at all"],
              ["Misreading his rules", "Checked our code draws the same zone he draws on screen"]],
                [.26, .74], left=2),
          Paragraph("The markets and dates", H2),
          table(["Period", "Dates", "Trades", "Purpose"], [
              ["In-sample", "March 2018 to December 2023, including the Covid crash and 2022", f"{n_is:,}", "Build and stress-test"],
              ["Out-of-sample", "January 2024 to November 2026", f"{n_oos:,}", "Final test, run once"]],
                [.17, .45, .12, .26], left=4),
          Spacer(1, 5),
          Paragraph("Markets: gold, the S&amp;P 500, bitcoin, Apple and EUR/USD. Prices: Dukascopy 5-minute candles.", SMALL)]

    # ---- 3. Rules
    S += [Paragraph("His method, as rules a computer can follow", H1),
          Paragraph("Shorts are shown; longs are the mirror image. Where he leaves it to judgement, we had to choose a number. Those "
                    "are marked, and tested later on. <b>ATR</b> is the average size of the last 14 candles.", PK),
          table(["Video", "What he teaches", "Our rule", "Our number?"], [
              ["0:51", "If yesterday closed below the day before, look for shorts", "Same", ""],
              ["18:20", "Wait for the 1-hour chart to agree", "The latest 1-hour break of structure is downwards", "Swing of 3 candles"],
              ["21:14", "A break needs a strong close, not a wick", "Candle closes below the last swing low, with a body at least half its range", "Half"],
              ["5:23", "On the 15-minute, draw the zone at the high that made the new low", "The highest candle between the broken low and the break", "Swing of 5 candles"],
              ["6:42", "Zone not massive, not pencil-thin", "That candle's high to low, kept between 0.5 and 1.5 ATR", "0.5 and 1.5"],
              ["10:10", "A limit order is fine if the level caused a significant move", "The move away is at least 2 ATR", "2 ATR"],
              ["23:21", "Enter around the middle of the zone", "Limit order at the midpoint", ""],
              ["10:35", "Stop above the high, with room for wicks", "0.25 ATR above the high", "0.25 ATR"],
              ["7:56", "2:1 or 3:1, and never change it", "2:1 every time (3:1 also tested)", ""],
              ["22:06", "If the nearest 1-hour low is too close to fit your target, skip it", "Same", ""],
              ["13:26", "The more touches, the weaker the level", "First touch only; newer zones replace older ones", ""],
              ["16:28", "Don't get attached to old zones", "Forgotten after 96 candles, one day", "96 candles"],
              ["27:27", "Same risk every time", "1% of the account, one trade at a time per market", "1%"]],
                [.08, .35, .39, .18], left=4),
          Spacer(1, 6),
          Paragraph("The full rules, with more timestamps, are in RULES.md alongside the code. Its fingerprint is saved with every set "
                    "of results, so any later edit would show.", SMALL)]

    # ---- 4. Zone check
    S += [Paragraph("Does our code draw his zone?", H1),
          Paragraph("Yes. At 5:26 he shows two possible boxes on gold, keeps the upper one and deletes the lower. Our code picks the "
                    "same area, from the same part of the chart.", PK),
          chart("zone_check"),
          Paragraph("Set to look for smaller swings (2 or 3 candles), the code picks the box he deletes instead. That is why the base "
                    "version uses 5.", P),
          box([Paragraph("In fairness: his example worked", ParagraphStyle("f", parent=H2, spaceBefore=0)),
               Paragraph("Seven hours after the chart in the video, gold came back up to 4,463.86, inside his box, then fell about $48. "
                         "Our entry was at 4,464.12, so we missed that winner by 26 cents. One good example can't tell you whether a method "
                         f"works, though. That is what the {n_is + n_oos:,} trades in this test are for.", ParagraphStyle("x", parent=P, spaceAfter=2))],
              bar=colors.HexColor("#2a6fb5")),
          Paragraph("The 18 versions", H2),
          Paragraph("Because zones are partly a matter of judgement, we ran every combination of three swing sizes (4, 5 or 8 candles), "
                    "three entries (middle of the zone, near edge, or waiting for a rejection candle) and two targets (2:1 or 3:1). The "
                    "base version, fixed in advance, is 5 candles, middle, 2:1.", P)]

    # ---- 5. Results
    def full(s):
        return [[L[m], f"{s.trades[m]:,.0f}", pct(s.win_rate[m], 1), num(s.payoff[m]), num(s.profit_factor[m]), R(s.avg_R[m]),
                 R(s.gross_avg_R[m]), num(s.sharpe[m], 1), pct(s.max_dd[m], 0) if s.max_dd[m] < .995 else "over 99%",
                 money(s.final[m])] for m in M]
    head = ["Market", "Trades", "Win rate", "Reward: risk achieved", "Profit factor", "Average per trade", "Before costs",
            "Sharpe ratio", "Worst drawdown", "£10,000 became"]
    wid = [.125, .08, .085, .1, .085, .1, .1, .085, .12, .12]
    S += [Paragraph("The results", H1), Paragraph("Out-of-sample: January 2024 to November 2026", H2), table(head, full(so), wid),
          Paragraph("In-sample: March 2018 to December 2023", H2), table(head, full(si), wid), Spacer(1, 6),
          *bullets([
              "<b>Reward:risk achieved</b> is the average win divided by the average loss. The plan is 2:1; costs shrink every win and "
              "stretch every loss.",
              "<b>£10,000 became</b> assumes 1% of what's left is risked each time. Nobody would keep going this long; it shows the "
              "direction, not a forecast.",
              f"<b>Apple's in-sample loss is one trade.</b> On 2 January 2019 the model held Apple overnight, the shares opened down "
              f"sharply, and it lost {abs(ti.R.min()):.0f} times its planned risk. Without that trade Apple breaks even."]),
          Paragraph("Half of all trades were over within 15 minutes. The stops are that tight.", P)]

    # ---- 7. Buy and hold
    def bh(h):
        return [[L[m], pct(h.hold_total[m]), pct(h.strat_total[m]) if h.strat_total[m] > -.995 else "−100%", num(h.hold_sharpe[m], 1),
                 num(h.strat_sharpe[m], 1), pct(h.hold_max_dd[m]), pct(h.strat_max_dd[m]) if h.strat_max_dd[m] < .995 else "over 99%"] for m in M]
    hb = ["Market", "Return: hold", "Return: model", "Sharpe: hold", "Sharpe: model", "Drawdown: hold", "Drawdown: model"]
    wb = [.16, .14, .14, .14, .14, .14, .14]
    S += [KeepTogether([Paragraph("Why it loses", H1),
          Paragraph("<b>First, it doesn't win often enough.</b> A 2:1 target breaks even at 33.3%, which is also how often a coin-flip "
                    "entry would hit it. Four of the five markets came in below that.", PK),
          chart("win_rates"),
          Paragraph("Out-of-sample, 2024-2026.", SMALL)]),
          Paragraph(f"<b>Second, the stops are so tight that costs bite.</b> The typical gold stop in 2024-2026 was "
                    f"${abs(to[to.market == 'XAUUSD'].entry - to[to.market == 'XAUUSD'].stop).median():.2f}. Pay a normal spread and you have "
                    f"spent {pct(so.cost_R['XAUUSD'])} of your risk before the trade has done anything. On bitcoin it is "
                    f"{pct(so.cost_R['BTCUSD'])}.", P)]

    # ---- 8. Costs + random
    S += [Paragraph("Would cheaper trading save it?", H1),
          Paragraph("No. Before costs the model is close to a coin flip, and slightly worse. Even with trading completely free, four of the five markets "
                    "lost money in 2024-2026, and all five did in 2018-2023.", PK),
          chart("costs"), Paragraph("Out-of-sample, 2024-2026. Costs include spread, commission and slippage on stops.", SMALL)]

    # ---- 7b. Equity, buy and hold
    S += [PageBreak(), Paragraph("Equity curves, against buy and hold", H1),
          Paragraph("£10,000 in each market from March 2018, risking 1% per trade. Each step up the side is ten times the one below.", PK),
          chart("equity", W * .985),
          Paragraph("Buying on the first day and holding gave a better return in all five markets, in both periods. Even EUR/USD, "
                    "which went nowhere, lost far less.", P),
          Paragraph("Out-of-sample: 2024 to 2026", H2), table(hb, bh(ho), wb),
          Paragraph("In-sample: 2018 to 2023", H2), table(hb, bh(hi), wb), Spacer(1, 5),
          Paragraph("Buy and hold is fully invested with no leverage, no costs and no dividends. The two take different risks, so treat "
                    "this as context; it is not part of the pass mark.", SMALL)]

    # ---- 8b. Random
    S += [Paragraph("Is it better than random?", H1),
          Paragraph("Not reliably. Each grey hump is 5,000 traders with the same stops, targets, hours and costs, entering from random "
                    "zones. To pass, the red line must sit to the right of the black one.", PK),
          chart("random"), Paragraph("Average R per trade, out-of-sample.", SMALL),
          Paragraph("The test of the test", H2),
          Paragraph("We made 20 fake copies of each market from 2018-2023, keeping every candle's size but letting a coin decide its direction. "
                    "Nothing can have an edge there, so this shows what “no edge” looks like in our test, before costs:", PK),
          table(["Before costs, 2018-2023"] + [L[m] for m in M],
                [["Coin-flip market"] + [R(cf[m]) for m in M], ["Real market"] + [R(si.gross_avg_R[m]) for m in M]],
                [.3, .14, .14, .14, .14, .14]), Spacer(1, 5),
          Paragraph("The coin-flip scores sit slightly below zero because a waiting limit order tends to be filled just as price runs "
                    "through it. The random traders above face the same handicap.", SMALL)]

    # ---- 9. Versions
    both = go[(go.avg_R > 0) & (go.beats_random >= .95)]
    S += [Paragraph("All 18 versions", H1),
          Paragraph("Average result per trade after costs, in R. Red loses, blue makes money. A star means fewer than 100 trades.", PK),
          chart("versions", W * .97),
          Paragraph(f"<b>What about Apple's blue patch?</b> Out-of-sample, {len(both)} of the 90 combinations made money and beat 95% of "
                    f"random traders. All {len(both)} are Apple, waiting for confirmation, with only {both.trades.min():.0f} to "
                    f"{both.trades.max():.0f} trades each. The same versions lost money in 2018-2023. With 90 tries, four or five would "
                    f"beat 95% of random traders by luck alone.", P)]

    # ---- 10. Sensitivity
    off = lambda k, v, m: sw[(sw.setting == k) & (sw.value == v) & (sw.market == m)].avg_R.iloc[0]       # noqa: E731
    alt = sw[~sw.is_base]
    npos, nset = int((alt.avg_R > 0).sum()), len(alt) // 5
    S += [Paragraph("Did we just pick bad settings?", H1),
          Paragraph(f"We changed one setting at a time: {nset} changes on five markets, {len(alt)} results. Only {npos} made money, all on "
                    f"Apple. Wider stops lose less on gold, the S&amp;P, bitcoin and EUR/USD, because costs matter less, but they still lose.", PK),
          chart("sensitivity"), Paragraph("In-sample, 2018-2023.", SMALL),
          Paragraph("Switching his rules on and off", H2),
          table(["Average per trade, 2018-2023"] + [L[m] for m in M], [
              ["Base version"] + [R(off("bias", "close", m)) for m in M],
              ["Ignore the daily direction"] + [R(off("bias", "off", m)) for m in M],
              ["Stricter daily: close beyond yesterday's range"] + [R(off("bias", "beyond", m)) for m in M],
              ["Ignore the 1-hour trend"] + [R(off("trend_filter", "False", m)) for m in M],
              ["Ignore the 1-hour target"] + [R(off("target_filter", "False", m)) for m in M],
              ["London and New York hours only"] + [R(off("hours", "london_ny", m)) for m in M],
              ["Close every trade by the end of the day"] + [R(off("flat_eod", "True", m)) for m in M],
              ["If a candle hits both stop and target, call it a win"] + [R(off("tie", "target", m)) for m in M]],
                [.4, .12, .12, .12, .12, .12]), Spacer(1, 5),
          Paragraph("Removing his filters barely changes the result, which suggests they aren't picking out better trades. Closing by the "
                    "end of the day helps Apple, mostly by avoiding that one overnight gap.", P)]

    # ---- 11. Timeframes, periods
    tfi, tfo = csv(IS, "timeframes"), csv(OOS, "timeframes")
    fr = [("Intraday D-1H-15m", "Daily / 1-hour / 15-minute (base)"), ("Intraday D-1H-5m", "Daily / 1-hour / 5-minute"),
          ("Between D-4H-1H", "Daily / 4-hour / 1-hour"), ("Swing W-D-4H", "Weekly / daily / 4-hour (swing)")]

    def tf_rows(d):
        out = []
        for k, lab in fr:
            x = d[d.frames == k].set_index("market")
            out.append([lab] + [R(x.avg_R[m]) + ("*" if x.trades[m] < 100 else "") for m in M])
        return out

    def per_rows(p):
        d = csv(p, "periods")
        return [[lab] + [R(d[(d.period == lab) & (d.market == m)].avg_R.iloc[0]) +
                         ("*" if d[(d.period == lab) & (d.market == m)].trades.iloc[0] < 100 else "") for m in M]
                for lab in dict.fromkeys(d.period)]
    hd = [L[m] for m in M]
    w6 = [.4, .12, .12, .12, .12, .12]
    S += [KeepTogether([Paragraph("Other timeframes", H1),
          Paragraph("He says timeframes are fractal, so it shouldn't matter which you use. Faster charts did worse, because stops get "
                    "tighter and costs bigger. Slower charts were mixed, with too few trades to say much.", PK),
          table(["Average per trade, 2024-2026"] + hd, tf_rows(tfo), w6), Spacer(1, 7),
          table(["Average per trade, 2018-2023"] + hd, tf_rows(tfi), w6), Spacer(1, 4),
          Paragraph("* fewer than 100 trades.", SMALL)]),
          Paragraph("Different market periods", H1),
          Paragraph("No year was good across the board. Gold broke even in the Covid crash, on 32 trades.", PK),
          table(["Average per trade"] + hd, per_rows(IS) + per_rows(OOS), w6), Spacer(1, 4),
          Paragraph("* fewer than 100 trades. 1 January to 19 February 2020 is in the overall results but not in this table.", SMALL)]

    # ---- 12. Types
    def reg_rows(p):
        d = csv(p, "regimes")
        names = [("trend_type", "trending", "Trending"), ("trend_type", "ranging", "Ranging"),
                 ("vol_type", "calm", "Calm"), ("vol_type", "normal", "Normal"), ("vol_type", "wild", "Wild")]
        g = lambda s, v, m: d[(d.split == s) & (d.value == v) & (d.market == m)].iloc[0]                  # noqa: E731
        return [[lab] + [R(g(s, v, m).avg_R) + ("*" if g(s, v, m).trades < 100 else "") for m in M] for s, v, lab in names]
    S += [Paragraph("Different market types", H1),
          Paragraph("Each day is labelled using only what was known by the day before: trending or ranging (20-day efficiency "
                    "ratio, cut at 0.3), and calm, normal or wild (volatility against its own past year).", PK),
          table(["Average per trade, 2024-2026"] + hd, reg_rows(OOS), w6), Spacer(1, 7),
          KeepTogether([table(["Average per trade, 2018-2023"] + hd, reg_rows(IS), w6), Spacer(1, 4),
                        Paragraph("* fewer than 100 trades.", SMALL)]),
          Paragraph("Walk-forward: what if you kept adapting?", H1)]
    w = pd.concat([csv(IS, "walk_forward"), csv(OOS, "walk_forward")])
    win = w.groupby("test_from").test_total_R.sum()
    S += [Paragraph(f"Every six months, pick whichever of the 18 versions did best over the last two years in each market, then trade "
                    f"it for the next six. It lost in {(win < 0).sum()} of {len(win)} half-years.", PK),
          chart("walk_forward"), Paragraph("All five markets together.", SMALL)]

    # ---- 13. Monte Carlo
    def mc(p):
        d = csv(p, "monte_carlo").set_index("market")
        f = lambda v: "over 99%" if v >= .995 else pct(v)                                                # noqa: E731
        return [[L[m], money(d.final_p5[m]), money(d.final_p50[m]), money(d.final_p95[m]),
                 pct(d.prob_profit[m]) if d.prob_profit[m] >= .005 else "under 1%",
                 f(d.dd_p50[m]), f(d.dd_p95[m])] for m in M]
    hm = ["£10,000 after", "Unlucky (worst 5%)", "Typical", "Lucky (best 5%)", "Chance of a profit", "Typical drawdown", "Bad drawdown (worst 5%)"]
    wm = [.16, .14, .13, .14, .14, .14, .15]
    S += [Paragraph("Monte Carlo: was it just bad luck?", H1),
          Paragraph("We redrew the model's own trades at random into 5,000 alternative histories. If the loss were down to bad luck, plenty of them "
                    "would end in profit. Outside Apple, hardly any did.", PK),
          chart("monte_carlo"),
          Paragraph("Out-of-sample: 2024 to 2026", H2), table(hm, mc(OOS), wm),
          Paragraph("In-sample: 2018 to 2023", H2), table(hm, mc(IS), wm), Spacer(1, 4),
          Paragraph("Trades drawn at random with replacement, 1% risk each.", SMALL)]

    # ---- 14. Limits
    S += [Paragraph("What this test can't tell you", H1),
          *bullets([
              "<b>It's our reading of his rules.</b> He says himself that drawing zones takes some discretion (6:42). A trader reading "
              "charts by eye might do something these rules miss, and that can't be tested from a video.",
              "<b>His on-screen example was an unusually wild day.</b> By our rules its stop would have been $11, against a typical $3.54. "
              "Wider stops make costs matter less. Wild days still lost on every market but Apple in 2024-2026.",
              "<b>Bitcoin's early prices are rough.</b> Dukascopy's bitcoin feed was thin before 2021. On Binance prices, the 2018-2023 "
              "result was −0.52R a trade, not −0.62R. Same conclusion.",
              "<b>Costs are estimates.</b> Yours may differ. The cost chart covers everything from free to triple.",
              "<b>The final years weren't completely unseen.</b> We looked at one gold chart from August 2026, to check the zone, before testing. "
              "No results were involved."]),
          Paragraph("What would change our mind", H2),
          Paragraph("Exact rules we can code, or a full list of timestamped trades including the losers. If Leyton Robinson would "
                    "like to send either, we will re-run the test and publish the result, whichever way it goes.", P),
          Paragraph("Method in detail", H1),
          table(["Item", "How it works"], [
              ["Data", "Dukascopy 5-minute bid candles, January 2018 to November 2026. Larger candles are built from these. Days start at "
               "17:00 New York for gold, the S&amp;P and EUR/USD, 00:00 UTC for bitcoin and 09:30 New York for Apple"],
              ["Entries and exits", "Followed on 5-minute candles. If one candle hits both stop and target, it counts as a loss "
               f"(under {np.ceil(so.ambiguous['ALL'] * 100):.0f}% of trades). Gaps fill at the opening price, for better or worse"],
              ["Spread, per trade", "Gold up to 2.0 basis points, S&amp;P 1.5, bitcoin 8.0, Apple 1.5; the measured Dukascopy spread where cheaper. "
               "EUR/USD fixed at 0.8. One basis point is 0.01% of price"],
              ["Slippage", "On stops and market orders: 0.2 to 1.0 basis points. Overnight financing is ignored"],
              ["Sharpe ratio", "Daily account change at 1% risk, average divided by standard deviation, annualised. Days without a trade count as zero"],
              ["95% range", "10,000 bootstrap resamples of the trades"],
              ["Random traders", "20,000 random-zone trades per market, matched on direction, hour, distance, stop size, target and cost. "
               "5,000 traders each draw as many trades as the model took"]],
                [.2, .8], left=2),
          Spacer(1, 6),
          Paragraph("Check it yourself", H2),
          Paragraph((f'All the code is at <a href="{GITHUB_URL}" color="#2a6fb5">{GITHUB_URL}</a>. ' if GITHUB_URL else
                     "All the code is published with this report. ") +
                    "It downloads the free price data, re-runs every test and rebuilds this PDF. The README has the steps.", P),
          Paragraph("Education and commentary only, not financial advice or a recommendation to trade. Past results, good or bad, don't predict "
                    "future ones. Code and report produced with the help of AI.", SMALL)]

    os.makedirs(os.path.dirname(PDF), exist_ok=True)
    doc = BaseDocTemplate(PDF, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=19 * mm,
                          title="“This works on absolutely everything”: test report", author="The Overfitter")
    doc.addPageTemplates(PageTemplate(id="p", frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, 0, 0, 0, 0)],
                                      onPage=footer))
    doc.build(S)
    print("wrote", os.path.relpath(PDF, ROOT), f"{os.path.getsize(PDF) / 1e6:.1f} MB")


if __name__ == "__main__":
    for f in make_charts.ALL:
        f()
    build()

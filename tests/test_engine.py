"""Checks that the test itself is honest.   python3 -m unittest discover -s tests -v"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import market_data as md                                             # noqa: E402
import stats                                                         # noqa: E402
import strategy as st                                                # noqa: E402

HAVE_DATA = os.path.exists(os.path.join(md.DATA, "XAUUSD_5m.csv.gz"))


def market(rows, name="BTCUSD"):
    idx = pd.date_range("2020-01-01", periods=len(rows), freq="5min", tz="UTC")
    return md.Market(name, pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx))


class Walk(unittest.TestCase):
    """Following one trade candle by candle."""

    def test_short_hits_target(self):
        m = market([(100, 100, 99, 99), (99, 99, 97, 97), (97, 97, 94, 95)])
        self.assertEqual(st.walk(m, 0, -1, 102, 96, True)[1:3], (96, "target"))

    def test_short_hits_stop(self):
        m = market([(100, 101, 99, 100), (100, 103, 100, 103)])
        self.assertEqual(st.walk(m, 0, -1, 102, 96, True)[1:3], (102, "stop"))

    def test_both_in_one_candle_counts_as_a_loss(self):
        m = market([(100, 100, 100, 100), (100, 103, 95, 99)])
        x, px, why, both = st.walk(m, 0, -1, 102, 96, True)
        self.assertEqual((px, why, both), (102, "stop", True))
        self.assertEqual(st.walk(m, 0, -1, 102, 96, True, tie="target")[2], "target")

    def test_gap_through_stop_fills_at_the_worse_price(self):
        m = market([(100, 100, 100, 100), (105, 106, 104, 105)])
        self.assertEqual(st.walk(m, 0, -1, 102, 96, True)[1], 105)

    def test_limit_entry_ignores_a_low_printed_before_the_fill(self):
        m = market([(97, 100, 95, 99), (99, 103, 99, 103)])
        self.assertEqual(st.walk(m, 0, -1, 102, 96, False)[2], "stop")

    def test_long_is_the_mirror_image(self):
        m = market([(100, 101, 99, 100), (100, 105, 100, 104)])
        self.assertEqual(st.walk(m, 0, 1, 98, 104, True)[1:3], (104, "target"))

    def test_open_trade_at_the_end_of_data_is_dropped(self):
        self.assertIsNone(st.walk(market([(100, 101, 99, 100)]), 0, 1, 98, 104, True))


class Structure(unittest.TestCase):
    def test_break_needs_a_close_not_a_wick(self):
        # Swing low at 95 (index 4), rally to 99, then a wick to 94 that closes back at 96.
        c = [100, 99, 98, 97, 96, 97, 98, 99, 98, 96]
        rows = [(x + .5, x + 1, x - 1, x) for x in c]
        rows[-1] = (96.5, 97, 94, 96)
        m = market(rows)
        ev, _ = st.structure(m.tf("5m"), 2, 0.5)
        self.assertFalse([e for e in ev if e[1] == -1 and e[0] == 9])

    def test_zone_is_the_high_that_made_the_new_low(self):
        c = [100, 99, 98, 97, 96, 97, 98, 99, 98, 96, 93]
        rows = [(x + .5, x + 1, x - 1, x) for x in c]
        rows[-1] = (96, 96, 92.5, 93)                     # strong close under the 95 swing low
        ev, trend = st.structure(market(rows).tf("5m"), 2, 0.5)
        down = [e for e in ev if e[1] == -1]
        self.assertEqual((down[-1][0], down[-1][2]), (10, 7))   # breaks at 10, origin is the 99 high
        self.assertEqual(trend[10], -1)


@unittest.skipUnless(HAVE_DATA, "run src/download_data.py first")
class RealData(unittest.TestCase):
    def test_draws_the_same_zone_as_the_video(self):
        """5:26 in the video: gold, 15m, 31 Aug 2026. He keeps the box at roughly
        4,461-4,469 and deletes the lower one at roughly 4,443-4,451."""
        m = md.load("XAUUSD", end="2026-09-01")
        b = m.tf("15m")
        want = pd.Timestamp("2026-08-31 00:30", tz="UTC")         # 10:30 on his chart (UTC+10)
        for k in (4, 5, 8):
            ev, _ = st.structure(b, k, 0.5)
            t, d, org = [e for e in ev if m.time[b.first[e[0]]] == pd.Timestamp("2026-08-31 02:00", tz="UTC")][0]
            self.assertEqual((d, m.time[b.first[org]]), (-1, want))
            self.assertTrue(b.l[org] < 4461 and b.h[org] > 4469)

    def test_cannot_see_the_future(self):
        """Cut the data off early. Every trade finished before the cut must be
        identical: if any rule peeked ahead, this fails."""
        for name, cfg in (("XAUUSD", st.BASE), ("EURUSD", st.BASE.but(entry="confirm", rr=3.0)),
                          ("AAPL", st.BASE.but(frames="Between D-4H-1H"))):
            full = st.run(md.load(name, "2021-01-01"), cfg)
            cut = st.run(md.load(name, "2020-03-12"), cfg)
            a = full[full.exit_time < pd.Timestamp("2020-03-01", tz="UTC")]
            b = cut[cut.exit_time < pd.Timestamp("2020-03-01", tz="UTC")]
            cols = ["entry_time", "exit_time", "side", "entry", "stop", "target", "exit"]
            self.assertGreater(len(a), 5)
            pd.testing.assert_frame_equal(a[cols].reset_index(drop=True), b[cols].reset_index(drop=True))

    def test_in_sample_loader_never_returns_2024(self):
        for name in md.MARKETS:
            self.assertLess(md.load(name).time[-1], pd.Timestamp("2024-01-01", tz="UTC"))

    def test_no_edge_on_a_coin_flip_market(self):
        """On fake markets with no edge by construction, the average trade before
        costs must not be positive. (It lands a few hundredths of an R below zero: a
        resting limit order tends to be filled just as price runs through it.)"""
        R = np.concatenate([st.run(stats.coin_flip_market(md.load(n), s), st.BASE)["gross_R"]
                            for n in ("EURUSD", "XAUUSD") for s in (1, 2, 3)])
        se = R.std() / np.sqrt(len(R))
        print(f"\n   coin-flip market: {len(R)} trades, {R.mean():+.3f}R +/- {1.96 * se:.3f}")
        self.assertLess(R.mean(), 3 * se)


if __name__ == "__main__":
    unittest.main()

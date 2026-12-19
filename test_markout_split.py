import math
from types import SimpleNamespace
import unittest

from participation import HORIZON, metrics


class MarkoutSplit(unittest.TestCase):
    def score(self, fills, mids):
        policy = SimpleNamespace(fills=fills, peak=0, pos=0, cash=0)
        times = [0, HORIZON - 1, HORIZON]
        return metrics(policy, times, mids, 1)

    def test_buy_and_sell_sign_and_use_strict_horizon(self):
        for side in (1, -1):
            with self.subTest(side=side):
                m = self.score([(0, side, 3, 10000, 10000 + side*100)],
                               [10000, 10000 - side*200, 10000])
                self.assertAlmostEqual(m['entry'], 1)
                self.assertAlmostEqual(m['mid_move'], -3)
                self.assertAlmostEqual(m['markout'], -2)
                self.assertEqual(m['decomposed'], 3)

    def test_missing_pre_mid_keeps_original_denominator(self):
        m = self.score([(0, 1, 3, 10000, None), (0, 1, 1, 10000, 10000)],
                       [10000, 9900, 10000])
        self.assertEqual((m['scored'], m['decomposed']), (4, 1))
        self.assertAlmostEqual(m['markout'], -1)

    def test_missing_horizon_mid_is_not_scored(self):
        m = self.score([(0, 1, 3, 10000, 10000)], [10000, None, 9900])
        self.assertEqual((m['scored'], m['decomposed']), (0, 0))
        self.assertTrue(math.isnan(m['mid_move']))

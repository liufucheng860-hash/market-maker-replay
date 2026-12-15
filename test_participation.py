import unittest
from participation import BlindWiden, choose
from replay import run

class ParticipationTest(unittest.TestCase):
    def test_nearest_calibration_volume_and_tie(self):
        self.assertEqual(choose(100, [(1, 90), (.3, 105), (.2, 95)]), .2)

    def test_blind_control_ignores_flow(self):
        a, b = BlindWiden(.5), BlindWiden(.5)
        levels = {1: {10000: 12}, -1: {10200: 25}}
        for t in range(0, 2_000_000_000, 50_000_000):
            a.decide(t, levels, -1)
            b.decide(t, levels, 1)
            self.assertEqual(a.pending, b.pending)

    def test_warmup_does_not_trade(self):
        levels = (10200,100,10000,100,10300,100,9900,100)
        events = [(0,1,1,100,10000,1,levels),(2000000,4,1,100,10000,1,levels)]
        p, _, _ = run(events, policies=[BlindWiden(0)], quote_from=3000000)
        self.assertEqual(p[0].fills, [])
        self.assertIsNone(p[0].pending)

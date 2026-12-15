import unittest
from pilot import *

class PilotTests(unittest.TestCase):
    def test_queue(self):
        self.assertFalse(order_fills(3,1)); self.assertTrue(order_fills(4,1))
        self.assertFalse(order_fills(8,2)); self.assertTrue(order_fills(9,2))
    def test_deterministic_and_limits(self):
        t=replay(12,True,500);self.assertEqual(t,replay(12,True,500))
        for p in POLICIES:
            x=run(t,p);self.assertLessEqual(x['cap'],CAP);self.assertTrue(0<=x['fill_rate']<=1)
    def test_inventory_shift(self):
        flat=quotes(0,0,"inventory"); long=quotes(6,0,"inventory")
        self.assertGreater(long[0],flat[0]);self.assertLess(long[1],flat[1])
    def test_signal_shift(self):
        self.assertEqual(quotes(0,1,"inventory+flow"),(1,5))
    def test_one_fill_accounting(self):
        t=[Event(100,-1,20)]+[Event(104,1,0)]*H
        x=run(t,"fixed")
        self.assertEqual(x['fills'],1);self.assertEqual(x['markout'],6)
        self.assertAlmostEqual(x['pnl'],5.92)

if __name__=="__main__":unittest.main()

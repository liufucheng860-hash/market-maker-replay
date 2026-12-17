"""Deterministic unit checks for the persistent blind comparison."""
import unittest

from itch_persistent_check import PersistentBlind, TrackedPolicy, persistence
from replay import Book, LATENCY, PERIOD, TICK


LEVELS = {1: {10000: 100, 9900: 100}, -1: {10200: 100, 10300: 100}}


class PersistenceTest(unittest.TestCase):
    def test_calibration_matches_lag_corrected_stickiness(self):
        self.assertAlmostEqual(persistence([0, 0, 0, 1, 1, 1]), .6)
        self.assertEqual(persistence([0, 1, 0, 1]), 0.)
        self.assertEqual(persistence([0, 0, 0, 0]), 0.)
        with self.assertRaises(ValueError):
            persistence([1, None, 1])

    def test_one_means_keep_state(self):
        policy = PersistentBlind(1., 1.)
        state = policy.draw()
        self.assertIn(state, [-1, 1])
        self.assertEqual([policy.draw() for _ in range(10)], [state] * 10)

    def test_zero_widening_and_inventory_controls(self):
        policy = PersistentBlind(0., .9)
        policy.pos = 30
        policy.decide(0, LEVELS, 1)
        self.assertEqual(policy.pending, (LATENCY, {1: 10000 - TICK, -1: 10200}))

    def test_flow_is_never_consumed_and_invalid_levels_reset_state(self):
        a, b = PersistentBlind(.8, .6), PersistentBlind(.8, .6)
        for i in range(20):
            a.decide(i*PERIOD, LEVELS, 1.)
            b.decide(i*PERIOD, LEVELS, -1.)
            self.assertEqual(a.pending, b.pending)
        a.decide(20*PERIOD, None, 0.)
        self.assertIsNone(a.state)

    def test_placements_only_count_effective_insertions_and_replacements(self):
        q, book = TrackedPolicy("inventory"), Book()
        q.pending = LATENCY, {1: 10000, -1: 10200}
        q.arrive(0, LEVELS, book)
        self.assertEqual(q.placements, 0)
        q.arrive(LATENCY, LEVELS, book)
        self.assertEqual(q.placements, 2)
        q.pending = 2*LATENCY, {1: 10000, -1: 10200}
        q.arrive(2*LATENCY, LEVELS, book)
        self.assertEqual(q.placements, 2)
        q.pending = 3*LATENCY, {1: 9900}
        q.arrive(3*LATENCY, LEVELS, book)
        self.assertEqual(q.placements, 3)

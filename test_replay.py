import unittest
from replay import Book, Policy, Quote, run, snapshot, stamp, CAP

class QueueTests(unittest.TestCase):
    def test_cancel_ahead_and_later_partial_fills(self):
        q=Quote(10000,10,{1:40},0)
        self.assertEqual(q.event(2,1,10,True),0)
        self.assertEqual(q.event(4,1,30,True),0)
        self.assertEqual(q.event(4,2,6,True),6)
        self.assertEqual(q.event(4,2,9,True),4)
        self.assertEqual(q.left,0)

    def test_cancel_behind_and_hidden_execution_do_not_advance(self):
        q=Quote(10000,10,{1:3},0)
        self.assertEqual(q.event(3,2,30,True),0)
        self.assertEqual(q.event(5,0,30,False),0)
        self.assertEqual(q.event(4,2,30,True),0)
        self.assertEqual(q.total,3)

    def test_anonymous_opening_queue(self):
        q=Quote(10000,10,{},35)
        self.assertEqual(q.event(3,99,15,False),0)
        self.assertEqual(q.event(4,999,25,False),5)
        self.assertEqual(q.total,0)

    def test_named_book_tracks_partial_reduction(self):
        b=Book()
        for typ,n in ((1,30),(2,10),(4,5)):
            b.apply(typ,1,n,10000,1)
        self.assertEqual(b.by_price[(1,10000)][1],15)
        b.apply(3,1,15,10000,1)
        self.assertNotIn(1,b.ids)

    def test_quote_activation_latency_and_cap(self):
        p,b=Policy('fixed',1000),Book()
        levels=snapshot((10200,5,10000,5,10400,7,9900,7))
        p.pos=CAP
        p.decide(0,levels,0)
        p.arrive(999,levels,b)
        self.assertEqual(p.quotes,{})
        p.arrive(1000,levels,b)
        self.assertNotIn(1,p.quotes)
        self.assertEqual(p.quotes[-1].price,10200)

    def test_replay_executes_only_after_ahead_volume(self):
        pre=(10200,100,10000,5,10300,100,9900,100)
        post=(10200,100,9900,100,10300,100,9800,100)
        events=[
            (0,1,1,5,10000,1,pre),
            (1000,4,1,5,10000,1,pre),
            (2000,4,2,4,10000,1,post),
        ]
        p,t,m=run(events,1000)
        self.assertEqual(p[0].pos,4)
        self.assertEqual(p[0].fills[0][0],2000)
        self.assertEqual(p[0].fills[0][-1],10100)

    def test_exact_timestamp(self):
        self.assertEqual(stamp('34200.123456789'),34200123456789)

from unittest import TestCase
from marsops.system.controller20 import LightingQueue, RollingMPC
from marsops.system.controller19 import AdaptiveMPC
from scripts.compare20 import dispatch
from scripts.stress20 import inputs
from scripts.inputs18 import history, load


class RollingTests(TestCase):
    def test_energy_balance_deadlines_and_limits(self):
        queue = LightingQueue()
        queue.defer(0,9.)
        queue.defer(18,8.)
        self.assertEqual(queue.serve(19,10.),0)
        self.assertEqual(queue.serve(20,8.),7)
        self.assertEqual(queue.serve(21,1.5),1.5)
        self.assertEqual(queue.serve(22,4.),0)
        self.assertEqual(queue.serve(44,0.),0)
        self.assertEqual(queue.serve(68,10.),0)
        self.assertEqual(queue.expired,8.5)
        self.assertEqual(queue.deferred,queue.served+queue.expired)
        with self.assertRaises(ValueError):
            queue.serve(99,-1)

    def test_late_signal(self):
        sc, stream, event = inputs(90,0)
        self.assertEqual(event.gap,29)
        _,new = dispatch(sc,stream,event,RollingMPC)
        _,old = dispatch(sc,stream,event,AdaptiveMPC)
        j = sc.duration+24
        self.assertIsNone(old[j]["probability"])
        self.assertIsNotNone(new[j]["probability"])
        self.assertIsNone(new[sc.duration+29]["probability"])

    def test_no_terminal_configuration(self):
        a = history()
        self.addCleanup(a.close)
        with self.assertRaises(ValueError):
            RollingMPC(load(),a,exposure_hours=24)

    def test_conditional_tree(self):
        a = history()
        self.addCleanup(a.close)
        agent = RollingMPC(load(),a,enabled=True)
        agent.reading = (2.,3.,4.)
        agent._update(.75)
        tree = agent.branches(agent.posterior)
        self.assertAlmostEqual(sum(x[0] for x in tree),1)
        q = 1-tree[0][0]
        self.assertAlmostEqual(sum(w*t for w,t,_,_ in tree[1:])/q,agent.horizon.lead)
        self.assertNotEqual(tree[1][0],tree[-1][0])

    def test_delivered_energy_matches_credit(self):
        delivered = 0.
        for i in range(10):
            args = inputs(90,i)
            shifted,_ = dispatch(*args,RollingMPC)
            plain,_ = dispatch(*args,RollingMPC,shift=False)
            self.assertAlmostEqual(shifted["flex_gap"]+shifted["shifted"],plain["flex_gap"])
            self.assertAlmostEqual(shifted["unmet"],plain["unmet"])
            self.assertLessEqual(shifted["shifted"],shifted["deferred"])
            delivered += shifted["shifted"]
        self.assertGreater(delivered,0.)


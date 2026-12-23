import unittest
from functools import partial
from scripts.inputs18 import inputs, run
from scripts.compare18 import evaluate
from marsops.system.controller18 import PhysicsMPC, UncalibratedMPC
from marsops.system.robust16 import RobustMPC


class ControllerTests(unittest.TestCase):
    def test_disabled_identical(self):
        sample = inputs(90,120106,"demo")
        self.assertEqual(run(*sample,PhysicsMPC,active=False),
                         run(*sample,RobustMPC,active=False))

    def test_scenario_weights_and_clock(self):
        observed = []

        class Probe(PhysicsMPC):
            def _score(self, state, options):
                tree = list(self._scenarios(self.audit["failure_probability"]))
                observed.append((state,tree))
                return super()._score(state,options)

        sample = inputs(90,120106,"demo")
        sc = sample[0]
        _,trace = run(*sample,partial(Probe,clock_offset=sc.start-26))
        self.assertTrue(observed)
        for state,tree in observed:
            self.assertAlmostEqual(sum(x[0] for x in tree),1.)
            self.assertEqual(len(tree),98)
            for w,profile,_,_,_ in tree:
                self.assertGreaterEqual(w,0)
                self.assertEqual(len(profile),30)
                self.assertEqual(profile[0][:2],(state.solar,state.critical))
        self.assertTrue(all(r["worst_relative"]<=1e-9 for r in trace))

    def test_repeated_pair(self):
        job = (90,120106,"demo")
        a = evaluate(job)
        self.assertTrue(a["changes"])
        self.assertEqual(a,evaluate(job))

    def test_bad_clock(self):
        from scripts.inputs18 import load, history
        archive = history()
        try:
            with self.assertRaises(ValueError):
                UncalibratedMPC(load(),archive,clock_offset=-1)
        finally:
            archive.close()


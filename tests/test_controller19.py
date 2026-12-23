from functools import partial
from unittest import TestCase
from scripts.inputs18 import inputs, run, load, history
from marsops.system.controller18 import PhysicsMPC
from marsops.system.controller19 import AdaptiveMPC


class AdaptiveTests(TestCase):
    def test_advisory(self):
        args = inputs(90,120106,"demo")
        self.assertEqual(run(*args,PhysicsMPC,False),run(*args,AdaptiveMPC,False))

    def test_evidence_gate(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        a = history()
        try:
            agent = AdaptiveMPC(load(),a,enabled=True)
            agent.audit = dict(failure_probability=.85)
            agent.reading = (2.,3.,4.)
            agent._physics_request = Mock(return_value=.5)
            state = SimpleNamespace(hour=5)
            self.assertEqual(agent._reserve_request(state,None,.1,0.),0.)
            agent._physics_request.assert_not_called()
            self.assertEqual(agent._reserve_request(state,None,.1,1.),1.)
            agent.previous_alert = True
            self.assertEqual(agent._reserve_request(state,None,.1,0.),.5)
            agent.exposure_hours = 6
            agent.restored = 0
            self.assertEqual(agent._reserve_request(state,None,.1,1.),0.)
        finally:
            a.close()

    def test_window_validation(self):
        a = history()
        try:
            for h in (True,0,-1,1.5):
                with self.assertRaises(ValueError):
                    AdaptiveMPC(load(),a,exposure_hours=h)
            self.assertIsNone(AdaptiveMPC(load(),a).exposure_hours)
        finally:
            a.close()

    def test_history_and_weights(self):
        seen = []
        class Check(AdaptiveMPC):
            def decide(inner,state,health):
                choice = super(Check,inner).decide(state,health)
                if inner.audit["failure_probability"] is None:
                    self.assertEqual(inner.risk_history,[])
                    self.assertIsNone(inner.posterior)
                else:
                    self.assertTrue(1 <= len(inner.risk_history) <= 4)
                    self.assertTrue(0 <= inner.posterior <= 1)
                    if inner.profiles:
                        tree = list(inner._scenarios(inner.audit["failure_probability"]))
                        self.assertAlmostEqual(sum(t[0] for t in tree),1.)
                        self.assertAlmostEqual(sum(t[0] for t in tree if t[2]<30),inner.posterior)
                        seen.append(state.hour)
                return choice
        run(*inputs(90,120106,"demo"),Check)
        self.assertTrue(seen)

    def test_terminal_rule_preserves_prior_commands(self):
        args = inputs(90,120106,"demo")
        _,before = run(*args,AdaptiveMPC)
        _,after = run(*args,partial(AdaptiveMPC,exposure_hours=4))
        self.assertEqual(before[:3],after[:3])
        self.assertTrue(all(r["risk_reason"]!="boost" for r in after[3:]))


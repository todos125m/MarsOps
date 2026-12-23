from dataclasses import FrozenInstanceError, replace
from unittest import TestCase
from unittest.mock import patch

from marsops.system import physics18
from marsops.system.autonomy import State
from marsops.system.physics18 import SITES, forecast
from scripts.battery17 import evaluate

S = State(0,6,75,20,9,5,4,8,1,400,400,5,8,150,.8,2)


class Physics18Test(TestCase):
    def test_generic_and_capacity(self):
        neutral = forecast(S,'generic',current_a=.5)
        self.assertEqual(neutral.pv_factor,(1.,)*30)
        self.assertEqual(neutral.critical_delta,(0.,)*30)
        self.assertEqual(neutral.capacity_factor,1.)
        high = forecast(S,'generic',current_a=7.5)
        self.assertLess(high.capacity_factor,forecast(S,'VL2').capacity_factor)
        self.assertGreater(high.capacity_factor,.9)
        with self.assertRaises(FrozenInstanceError):
            high.capacity_factor = 5

    def test_battery_parameters_match_m17(self):
        summary = evaluate()
        self.assertEqual(physics18._CELL.__dict__,summary['model'])

    def test_sites_are_exclusive(self):
        with patch.object(physics18,'_model',wraps=physics18._model) as model:
            heat = forecast(S,'VL2')
            model.assert_called_once_with('weather')
            self.assertEqual(heat.pv_factor,(1.,)*30)
            self.assertGreater(max(map(abs,heat.critical_delta)),.01)
            model.reset_mock()
            dust = forecast(S,'Opportunity')
            model.assert_called_once_with('dust')
            self.assertEqual(dust.critical_delta,(0.,)*30)
            self.assertEqual(dust.pv_factor[:25],(1.,)*25)
            self.assertGreater(dust.pv_factor[25],1.)
            model.reset_mock()
            forecast(S,'generic')
            model.assert_not_called()

    def test_prefix_and_absolute_clock(self):
        for site in SITES:
            short = forecast(S,site,hour=113,horizon=15,ls0_deg=80)
            long = forecast(replace(S,hour=113),site,horizon=720,ls0_deg=80)
            self.assertEqual(short.pv_factor,long.pv_factor[:15])
            self.assertEqual(short.critical_delta,long.critical_delta[:15])
            self.assertEqual(short.pv_factor[0],1.)
            self.assertEqual(short.critical_delta[0],0.)
            self.assertTrue(all(.75 <= value <= 1.25 for value in long.pv_factor))
            self.assertTrue(all(abs(value) <= .75 for value in long.critical_delta))

    def test_reject_invalid_parameters(self):
        for kw in (dict(site='both'),dict(horizon=0),dict(horizon=True),dict(hour=-2),
                   dict(current_a=8),dict(current_a=float('nan')),dict(ls0_deg=361)):
            with self.assertRaises(ValueError):
                forecast(S,**kw)

    def test_unchanged_observation_and_separate_inputs(self):
        dusty = replace(S,tau=8)
        self.assertEqual(forecast(S,'VL2'),forecast(dusty,'VL2'))
        self.assertNotEqual(forecast(S,'Opportunity'),forecast(dusty,'Opportunity'))
        self.assertEqual(S.tau,2)


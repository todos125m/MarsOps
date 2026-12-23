from unittest import TestCase
from marsops.system.battery17 import fit
from scripts.battery17 import evaluate


class BatteryValidation(TestCase):
    def test_interpolation(self):
        m = fit([(1.,19.),(2.,18.),(3.,17.)])
        self.assertAlmostEqual(m.predict(2.5),17.5)
        self.assertAlmostEqual(m.loss_wh_per_a,1.)
        for x in (0.,4.,float('nan')):
            with self.assertRaises(ValueError):
                m.predict(x)

    def test_physical_sign(self):
        m = fit([(1.,18.),(2.,19.)])
        self.assertEqual(m.predict(1.),m.predict(2.))

    def test_reject_bad_data(self):
        for rows in ([],[(0.,1.)],[(1.,2.),(1.,3.)],[(1.,1.),(2.,float('inf'))]):
            with self.assertRaises(ValueError):
                fit(rows)

    def test_split_and_measurements(self):
        r = evaluate()
        self.assertEqual({x['cell'] for x in r['training']},{'02','03'})
        self.assertEqual({x['cell'] for x in r['heldout']},{'04'})
        self.assertEqual([x['current_a'] for x in r['heldout']],[.5,2.5,5.,7.5])
        self.assertEqual(len(r['training']),8)
        self.assertAlmostEqual(r['mae_wh']['nominal'],.518425)
        self.assertAlmostEqual(r['mae_wh']['rate'],.0893665632)


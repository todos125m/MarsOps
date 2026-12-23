import json
import unittest
from marsops.system.dust17 import forecast, seasonal, m16_background
from scripts.dust17 import ROOT, evaluate, group, observations, predict, train


class Dust17Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.meta = observations()
        cls.model, cls.summary, cls.rows = evaluate(cls.data)

    def test_archive(self):
        self.assertEqual(self.meta['records'],8639)
        self.assertEqual(len(self.data),4674)
        self.assertEqual(self.model,json.loads((ROOT/'model.json').read_text()))
        self.assertEqual(self.summary['test']['n'],923)
        self.assertAlmostEqual(self.summary['test']['forecast']['mae'],
                               json.loads((ROOT/'results.json').read_text())['test']['forecast']['mae'])

    def test_pds_sol_and_missing(self):
        records = [['id',ls,1,t,1,1,v,.04] for ls,t,v in
                   [(359,1.4,.2),(1,1.8,.6),(2,2.1,-1)]]
        self.assertEqual(group(records),([(2,0.,.4)],2))

    def test_no_test_in_training_or_current_value_in_lag(self):
        self.assertEqual(train([r for r in self.data if r[0]<=4000])[0],self.model)
        prev = (100,40,.8)
        a,b = [next(predict(prev,[(101,41,tau)],self.model)) for tau in (0,9)]
        self.assertEqual(a['forecast'],b['forecast'])

    def test_bounds_and_half_life(self):
        self.assertAlmostEqual(m16_background(251),.6)
        self.assertAlmostEqual(m16_background(71),.3)
        y = seasonal(10,self.model)
        self.assertEqual(y,forecast(370,None,None,self.model))
        self.assertAlmostEqual(forecast(10,.7,self.model['half_life'],self.model),(y+.7)/2)
        for age in (-1,0,None):
            with self.assertRaises(ValueError):
                forecast(10,.5,age,self.model)


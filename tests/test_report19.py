import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.report19 import COHORTS,GAPS,build,summarize


def mission(key,a,b,c):
    row = dict(key=key,days=90,onset=None,changes=[5] if b!=c else [])
    for label,loss in zip(('base','m17','m18','m19'),(0.,a,b,c)):
        row[label] = dict(dict.fromkeys(GAPS,0.),unmet=loss)
    return row


class Report19Tests(unittest.TestCase):
    def test_fixed_and_rolling_references(self):
        data = [mission('a',2,4,2),mission('b',1,4,3),mission('c',2,1,4),mission('d',4,1,2)]
        s = summarize(data)
        self.assertEqual(s['critical_vs_m17'],
            dict(before=2,after=2,resolved=['a'],persistent=['b'],new=['c']))
        self.assertEqual(s['critical_cases']['worse'],['c','d'])
        self.assertEqual(s['critical_cases']['sum_excess'],4.)
        self.assertEqual(s['paired']['unmet']['delta'],1.)
        self.assertEqual(s['m19']['unmet'],11.)
        self.assertEqual(s['m17']['unmet'],9.)

    def test_tradeoff_not_costly(self):
        r = mission('a',1,2,3)
        r['base']['water_gap']=r['m18']['water_gap']=1
        result = summarize([r])
        self.assertEqual(result['costly']['removed'],['a'])
        self.assertEqual(result['vs_m13']['joint'],{'tradeoff':1})
        self.assertEqual(result['bootstrap']['unmet'],[1.,1.])
        self.assertEqual(result['bootstrap']['costly'],[-1.,-1.])

    def test_independent_not_pooled(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            for key in COHORTS:
                (root/f'{key}.json').write_text(json.dumps([mission(key,1,2,1)]))
            s = build(root)
            self.assertEqual(s['historical']['n'],3)
            self.assertEqual(s['independent']['n'],1)
            self.assertEqual(s,json.loads((root/'summary.json').read_text()))
            with (root/'cases.csv').open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
                self.assertEqual(len(rows),4)
                self.assertEqual(sum(int(r['original_20']) for r in rows),3)
            (root/'independent.json').write_text((root/'replay.json').read_text())
            with self.assertRaises(ValueError):
                build(root)

    def test_invalid_pair(self):
        r = mission('a',0,0,0)
        r['m19']['key']='b'
        with self.assertRaises(ValueError):
            summarize([r])


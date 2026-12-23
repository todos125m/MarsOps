import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.report18 import GAPS,COHORTS,build,summarize,tail90


def row(i,a=0,b=0,c=0,d=0):
    return dict(key=f'test-{i}',days=90 if i%2 else 180,onset=None,changes=[],
                base=dict.fromkeys(GAPS,0.),
                m17=dict(dict.fromkeys(GAPS,0.),unmet=a,flex_gap=b),
                m18=dict(dict.fromkeys(GAPS,0.),unmet=c,flex_gap=d))


class Report18Tests(unittest.TestCase):
    def test_worsening_not_hidden_by_net_improvement(self):
        rows = [row(1,5,0,1,0),row(2,0,0,2,0),row(3)]
        r = summarize(rows,False)
        self.assertEqual(r['paired']['unmet']['delta'],-2)
        self.assertEqual(r['critical_cases']['improved'],['test-1'])
        self.assertEqual(r['critical_cases']['worse'],['test-2'])
        self.assertEqual(r['critical_cases']['sum_excess'],2)
        self.assertEqual(r['m18']['critical_count'],2)
        self.assertEqual(r['costly']['introduced'],['test-2'])

    def test_costly_uses_m13_and_all_gaps(self):
        r = row(1,0,1,0,1)
        r['base']['water_gap'] = r['m17']['water_gap'] = 1
        result = summarize([r],False)
        self.assertEqual(result['costly']['removed'],['test-1'])
        self.assertEqual(result['m18']['costly'],0)

    def test_tail_and_tolerance(self):
        self.assertEqual(tail90([1]*14+[7]),5)
        r = summarize([row(1,0,0,1e-9,0)],False)
        self.assertEqual(r['critical_cases']['ties'],1)

    def test_duplicate_and_mismatched_rows(self):
        invalid = row(1)
        invalid['m18']['key']='other'
        for rows in ([],[row(1),row(1)],[invalid],[row(1,float('nan'))]):
            with self.assertRaises(ValueError):
                summarize(rows)

    def test_files_and_stratified_intervals(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in COHORTS:
                (root/f'{name}.json').write_text(json.dumps([row(1,4),row(2,0,0,1)]))
            out = build(root)
            # One mission per stratum fixes the aggregate in all resamples.
            self.assertEqual(out['fresh']['bootstrap']['unmet'],[-3.,-3.])
            self.assertEqual(json.loads((root/'summary.json').read_text()),out)
            self.assertIn('M18',(root/'report.md').read_text(encoding='utf8'))
            with (root/'cases.csv').open(encoding='utf-8-sig') as f:
                self.assertEqual(len(list(csv.DictReader(f))),6)


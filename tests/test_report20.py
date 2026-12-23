import unittest
from scripts.report20 import GAPS, summarize, case_rows, verify_history


def mission(key,a,b,c,d):
    row = dict(key=key,days=180,onset=5,changes=[])
    for policy,value in zip(('base','m17','m18','m19','m20'),(0.,a,b,c,d)):
        row[policy] = dict(dict.fromkeys(GAPS,0.),unmet=value)
    return row


class M20Report(unittest.TestCase):
    def test_all_three_references(self):
        rows = [mission('a',0,1,2,1),mission('b',4,0,1,1),mission('c',0,0,0,2)]
        result = summarize(rows)
        self.assertEqual(result['vs_m17']['unmet']['increases'],{'a':1,'c':2})
        self.assertEqual(result['vs_m18']['unmet']['increases'],{'b':1,'c':2})
        self.assertEqual(result['paired']['unmet']['increases'],{'c':2})
        self.assertEqual(result['regressions']['m19']['total_excess'],2)
        self.assertEqual(result['paired']['unmet']['delta'],1)
        self.assertEqual(result['m20']['critical_count'],3)

    def test_high_cost_tradeoff(self):
        r = mission('a',2,1,1,2)
        r['base']['food_gap']=r['m19']['food_gap']=1
        s = summarize([r])
        self.assertEqual(s['costly']['removed'],['a'])
        self.assertEqual(s['bootstrap']['costly'],[-1.,-1.])
        self.assertEqual(s['bootstrap']['unmet'],[1.,1.])
        self.assertEqual(s['vs_m13']['joint'],{'tradeoff':1})

    def test_original_ids_exclude_new_samples(self):
        r = mission('a',0,1,1,0)
        rows = list(case_rows({'replay':[r],'independent':[r],'unseen':[r],'extended':[r]}))
        self.assertEqual([x['original_95'] for x in rows],[1,1,0,0])

    def test_lighting_ablation_and_late_boundary(self):
        rows = [mission(str(i),0,0,0,0) for i in range(3)]
        for r,t,v in zip(rows,(23,24,None),(0,2,1)):
            r['onset'] = t
            r['m20'].update(shifted=v,deferred=v+1)
            r['plain'] = dict(r['m19'],unmet=v,flex_gap=v*2)
        s = summarize(rows)
        self.assertEqual(s['late_events'],1)
        self.assertEqual(s['changed'],0)
        self.assertEqual(s['lighting'],dict(shifted_jobs=2,shifted=3,deferred=6))
        self.assertEqual(s['plain']['higher_vs_m19'],2)
        self.assertEqual(s['plain']['costly'],2)
        self.assertEqual(s['plain']['flex_gap'],6)
        self.assertEqual(list(case_rows({'extended':rows}))[1]['late_event'],1)

    def test_bad_inputs(self):
        r = mission('a',0,0,0,0)
        with self.assertRaises(ValueError):
            verify_history({'replay':[r]},None)
        r['m20']['key']='other'
        with self.assertRaises(ValueError):
            summarize([r])


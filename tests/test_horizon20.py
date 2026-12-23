from unittest import TestCase
from marsops.system.horizon20 import estimate, features
from marsops.system.forecast13 import load_model
from marsops.system.sensors13 import generate
from scripts.train20 import continuous, windows


class TimingTests(TestCase):
    def test_same_generator_prefix(self):
        for j in range(50):
            key = f'dev20-horizon-unit-{j}'
            rows,event = continuous(key)
            short,first = generate(key)
            self.assertEqual(short,rows[:24])
            self.assertEqual(first,event if event is not None and event<24 else None)

    def test_boundary_and_terminal(self):
        rows = [(0.,0.,0.)]*52
        labels = [y for _,y,_ in windows(rows,26,load_model())]
        self.assertEqual(labels[22:],[4,3,2,1])
        self.assertEqual(len(list(windows(rows,None,load_model()))),48)
        self.assertEqual(list(windows(rows,51,load_model()))[-1][1],4)

    def test_ignores_failure_and_after(self):
        rows = [(0.,0.,0.)]*52
        broken = rows[:25]+[None]*27
        self.assertEqual(list(windows(rows,25,load_model())),
                         list(windows(broken,25,load_model())))

    def test_distribution_and_clock_independence(self):
        h = [(.6,(1.,2.,3.))]
        f = estimate(h)
        self.assertEqual(f,estimate(h*50))
        self.assertEqual(features(h),features(h*25))
        self.assertEqual(len(f.weights),4)
        self.assertAlmostEqual(sum(f.weights),1.)
        self.assertTrue(all(0<=p<=1 for p in f.weights))
        self.assertTrue(0<=f.probability<=1)
        self.assertAlmostEqual(f.lead,sum(i*p for i,p in enumerate(f.weights,1)))
        self.assertNotEqual(f,estimate(h+[(.96,(4.,5.,4.))]))

    def test_validate(self):
        for h in ([],[(.1,(1.,2.))],[(.9,(1.,float('nan'),3.))],[(1.1,(0.,0.,0.))]):
            with self.assertRaises(ValueError):
                estimate(h)


import unittest
from marsops.system.calibration19 import calibrated, features
from scripts.calibrate19 import reliability, dataset


class CalibrationTests(unittest.TestCase):
    def test_window(self):
        h = [(.6,(2.,2.,2.))]*4
        self.assertEqual(calibrated(h),calibrated([(.01,(0.,0.,0.))]+h))
        self.assertNotEqual(calibrated(h), calibrated([(.05,(0.,0.,0.))]*3+h[-1:]))
        self.assertEqual(h,[(.6,(2.,2.,2.))]*4)

    def test_transient(self):
        a = features([(.4,(0.,0.,0.)),(.7,(3.,3.,3.))])
        b = features([(.4,(3.,3.,3.)),(.7,(3.,3.,3.))])
        self.assertLess(a[2],b[2])
        self.assertGreater(a[3],b[3])

    def test_invalid_and_boundary(self):
        for malformed in ([],[(1.1,(1.,2.,3.))],[(.3,(1.,2.))],[(0.,(0.,0.,float('nan')))]):
            with self.assertRaises(ValueError):
                calibrated(malformed)
        for p in (0.,1.):
            self.assertTrue(0<=calibrated([(p,(0.,0.,0.))])<=1)

    def test_metrics(self):
        result = reliability([.25,.75],[0,1])
        self.assertAlmostEqual(result['brier'],.0625)
        self.assertAlmostEqual(result['ece'],.25)
        self.assertEqual(list(dataset('dev19-cal-test',2)),list(dataset('dev19-cal-test',2)))


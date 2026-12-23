import unittest
import json
from math import tau, pi
from scripts.weather17 import ROOT, rows, parse, score, fit, CUT
from marsops.system.weather17 import VikingEnvironment


class WeatherTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = rows()
        cls.model = json.loads((ROOT / "model.json").read_text())

    def test_flags_units_phase(self):
        line = (ROOT / "raw/vl_tbin.dat").read_text().splitlines()[1]
        self.assertIsNone(parse(line))
        line = line.replace("VL1", "VL2")
        _, _, angle, t, p = parse(line)
        self.assertAlmostEqual(t, 192.06-273.15)
        self.assertEqual(p, 770)
        self.assertAlmostEqual(angle, tau*1.5/25-pi)
        self.assertEqual(parse(line[:82]+" S "+line[85:99]+" I "+line[102:])[3:], (None,None))

    def test_no_future_fit(self):
        changed = [r if r[0]<=CUT else (*r[:3], 10000., 1.) for r in self.data]
        for i,key in enumerate(("temp_c","pressure_pa")):
            for a,b in zip(fit(changed,3+i), self.model[key], strict=True):
                self.assertAlmostEqual(a,b,places=7)

    def test_site_and_exchange(self):
        with self.assertRaises(ValueError):
            VikingEnvironment(dict(self.model,site="VL1"))
        env = VikingEnvironment(self.model)
        with self.assertRaises(ValueError):
            env.climate(0,0,.2)
        for h in range(16500):
            w = env.step(h)
            self.assertTrue(-160 < w.temp_c < 30 and 300 < w.pressure_pa < 1300)

    def test_heldout(self):
        stats = score(self.data,self.model)
        for key,n in (("temp_c",7510),("pressure_pa",4127)):
            s = stats[key]
            self.assertEqual(s["test_bins"],n)
            self.assertLess(s["m17"]["mae"],s["m16"]["mae"])
            a = s["annual_matched"]
            self.assertLess(a["m17_mae"],a["repeat_mae"])


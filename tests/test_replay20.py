import json
from pathlib import Path
import unittest

from scripts.replay20 import FIELDS, read, replay


class ConsoleTest(unittest.TestCase):
    def test_published_frames(self):
        text = Path("docs/console/data.js").read_text(encoding="utf8")
        data = json.loads(text.removeprefix("const missionData=").strip().removesuffix(";"))
        self.assertEqual(data["fields"],FIELDS)
        rows = {r["key"]:r for g in ("extended","replay","unseen") for r in read(g)}
        self.assertEqual(len(data["runs"]),9)
        for i,item in enumerate(data["runs"]):
            self.assertEqual(item["days"],(90,180,500)[i%3])
            group = ("extended","replay","unseen")[i//3]
            self.assertEqual(item["group"],group)
            ref = rows[item["key"]]
            fresh = replay(group,ref)
            self.assertEqual(len(item["frames"]),item["days"]*24)
            for key,value in fresh.items():
                if key!="frames":
                    self.assertEqual(item[key],value)
            for h,(saved,new) in enumerate(zip(item["frames"],fresh["frames"],strict=True)):
                for a,b in zip(saved,new,strict=True):
                    if b is None:
                        self.assertIsNone(a)
                    else:
                        self.assertAlmostEqual(a,b,delta=1.1e-5,msg=f"{item['key']} hour {h}")
            for field,metric in (("shortage","unmet"),("shifted","shifted")):
                total = sum(f[FIELDS.index(field)] for f in item["frames"])
                self.assertAlmostEqual(total,ref["m20"][metric],delta=.002)
        self.assertEqual(sum(g["n"] for g in data["groups"]),3600)

"""Generate controlled, paired six-crew scenarios."""

import json
from pathlib import Path

from lxml import etree as ET

from marsops.habitat.build import build, read_profile

OUT = Path("evidence/m13")


def configuration(stock, stagger):
    c = read_profile()
    if not stock:
        c.update(food_kg=4000, water_L=8000)
    raw = build(c)
    if stock:
        return raw
    root = ET.fromstring(raw)
    for k, n in [("Carbon", 200000), ("Hydrogen", 400000)]:
        root.find(f'.//*[@moduleName="{k}"]').set("capacity", str(n))
    if stagger:
        for i, s in enumerate(root.findall(".//{*}schedule")):
            tasks = [
                (task, j)
                for task, h, j in c["schedule"]
                if task != "exercise"
                for _ in range(h)
            ]
            tasks[8 + i * 2 : 8 + i * 2] = [("exercise", 4)] * 2
            tag = s[0].tag
            s.clear()
            for task, j in tasks:
                if len(s) and s[-1].get("name") == task:
                    s[-1].set("length", str(int(s[-1].get("length")) + 1))
                else:
                    ET.SubElement(s, tag, name=task, length="1", intensity=str(j))
    return ET.tostring(root, pretty_print=True, encoding="UTF-8", xml_declaration=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = []
    for kind in ["stock", "expanded", "stagger"]:
        xml = kind + ".biosim"
        (OUT / xml).write_bytes(configuration(kind == "stock", kind == "stagger"))
        for gas in ["native", "short", "long"]:
            for days in [30, 90, 180, 500]:
                if days == 30:
                    if kind != "stock":
                        continue
                elif gas == "short" or (kind == "stagger" and gas == "native"):
                    continue
                jobs.append(
                    dict(name=f"{kind}_{gas}_{days}", gas=gas, days=days, xml=xml)
                )
    (OUT / "manifest.json").write_text(json.dumps(dict(runs=jobs), indent=2))


if __name__ == "__main__":
    main()

"""Build the static console from complete, checked M20 rollouts."""
import json
from pathlib import Path
from math import isclose
from scripts.inputs18 import history, load, inputs
from scripts.stress20 import inputs as stress
from marsops.system.campaign import simulate
from marsops.system.controller20 import RollingMPC

SRC = Path("evidence/adaptive20")
DEST = Path("docs/console")
FIELDS = "soc water food oxygen nuclear solar capacity crop shifted shortage local lead recovery".split()


def read(group):
    return json.loads((SRC/(group+".json")).read_text(encoding="utf8"))


def replay(group, row):
    i = int(row["key"].split("-")[-1])
    d = row["days"]
    sc, readings, event = stress(d,i) if group=="extended" else inputs(d,i,"mixed")
    frames = []
    def record(hour, **values):
        if hour != len(frames):
            raise ValueError("Nonconsecutive frames")
        frames.append([None if values[k] is None else round(values[k],5) for k in FIELDS])

    archive = history()
    try:
        agent = RollingMPC(load(),archive,sc.key,enabled=True,clock_offset=sc.start-26)
        _,out = simulate(sc,controller=agent,repeat=event,telemetry=readings,
                         telemetry_hours=len(readings),observer=record)
        out.update(shifted=agent.lighting.served,deferred=agent.lighting.deferred,
                   recharges=agent.recharges)
    finally:
        archive.close()
    for k,v in out.items():
        expected = row["m20"][k]
        if not (v==expected or isinstance(v,float) and isclose(v,expected,abs_tol=1e-8)):
            raise ValueError((sc.key,k,v,expected))
    if len(frames)!=24*d or row["key"]!=sc.key:
        raise ValueError("Invalid replay")
    restore = sc.start+sc.duration
    markers = {"First fault":sc.start, "Repair":restore}
    if event:
        markers["Repeat fault"] = restore+event.gap
        markers["Restored"] = restore+event.gap+event.duration
    for key,label in (("shifted","Shifted light"),("shortage","Shortfall")):
        t = next((t for t,f in enumerate(frames) if f[FIELDS.index(key)]>0),None)
        if t is not None:
            markers[label]=t
    return dict(key=sc.key,days=d,asset=sc.asset,markers=markers,
                before=row["m19"]["unmet"],after=out["unmet"],frames=frames)


def build():
    examples = []
    for group in ("extended","replay","unseen"):
        rows = read(group)
        for days in (90,180,500):
            subset = [r for r in rows if r["days"]==days]
            if group=="extended":
                score = lambda r: r["m19"]["unmet"]-r["m20"]["unmet"]
            elif group=="replay":
                score = lambda r: r["m20"]["shifted"]
            else:
                subset = [r for r in subset if r["onset"] is None]
                score = lambda r: r["m20"]["unmet"]
            item = replay(group,max(subset,key=score))
            item["group"]=group
            print(item["key"],item["asset"],item["markers"])
            examples.append(item)
    totals = read("summary")
    data = dict(fields=FIELDS,runs=examples,groups=[
        dict(name=title,n=totals[k]["n"],old=totals[k]["m19"]["costly"],
             new=totals[k]["m20"]["costly"],worse=totals[k]["regressions"]["m19"]["worse"],
             saved=round(totals[k]["m19"]["unmet"]-totals[k]["m20"]["unmet"],2))
        for k,title in [("historical","Historical replay"),("unseen","New scenarios"),
                        ("extended","Extended monitoring")]])
    (DEST/"data.js").write_text("const missionData="+json.dumps(data,allow_nan=False,
        separators=(",",":"))+";\n",encoding="utf8")


if __name__=="__main__":
    build()

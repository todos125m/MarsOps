"""Matched controller rollouts, same plant, inputs and observed history."""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
from scripts.inputs18 import inputs, jobs, run
from marsops.system.forecast13 import Predictive
from marsops.system.robust16 import RobustMPC
from marsops.system.controller18 import PhysicsMPC, UncalibratedMPC

ROOT = Path("evidence/integration18")


def evaluate(job):
    sc, samples, event = inputs(*job)
    def simulate(cls):
        return run(sc, samples, event, cls)
    base, _ = simulate(Predictive)
    old, before = simulate(RobustMPC)
    offset = sc.start-sc.lead-26
    new, after = simulate(partial(PhysicsMPC,clock_offset=offset))
    neutral, _ = simulate(partial(UncalibratedMPC,clock_offset=offset))
    changes = []
    for a,b in zip(before,after,strict=True):
        if (a["hour"],a["alert"],a["probability"]) != (b["hour"],b["alert"],b["probability"]):
            raise ValueError("unmatched telemetry")
        if b["worst_relative"] > 1e-9:
            raise ValueError("scenario guard failed")
        if any(abs(a[k]-b[k])>1e-8 for k in ("farm_frac","isru_frac","recovery_frac")):
            changes.append(a["hour"])
    return dict(key=sc.key, days=sc.days, onset=event.gap if event else None,
                base=base, m17=old, m18=new, neutral=neutral, changes=changes)


def main():
    ROOT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(7) as pool:
        for group in ("replay","fresh","holdout"):
            rows = list(pool.map(evaluate, jobs(group), chunksize=3))
            archive = Path("evidence/risk16")/(group+".json")
            if group != "holdout" and archive.exists():
                refs = json.loads(archive.read_text(encoding="utf8"))
                if any(a["m17"]!=b["strict"] or a["base"]!=b["base"]
                       for a,b in zip(rows,refs,strict=True)):
                    raise ValueError("archived reference mismatch")
            (ROOT/(group+".json")).write_text(json.dumps(rows,allow_nan=False),encoding="utf8")
            print(group,len(rows),flush=True)


if __name__ == "__main__":
    main()


"""Reproduce historical controls and run one independent paired cohort."""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
from scripts.inputs18 import jobs, inputs, run
from marsops.system.forecast13 import Predictive
from marsops.system.robust16 import RobustMPC
from marsops.system.controller18 import PhysicsMPC
from marsops.system.controller19 import AdaptiveMPC

ROOT = Path('evidence/adaptive19')


def evaluate(job):
    sc, samples, event = inputs(*job)
    kw = dict(clock_offset=sc.start-sc.lead-26)
    base,_ = run(sc,samples,event,Predictive)
    m17,_ = run(sc,samples,event,RobustMPC)
    m18,x = run(sc,samples,event,partial(PhysicsMPC,**kw))
    open_risk,_ = run(sc,samples,event,partial(AdaptiveMPC,**kw))
    m19,y = run(sc,samples,event,partial(AdaptiveMPC,exposure_hours=24,**kw))
    changes = []
    for a,b in zip(x,y,strict=True):
        if any(a[k]!=b[k] for k in ('hour','alert','probability')):
            raise ValueError('telemetry mismatch')
        if b['worst_relative']>1e-9:
            raise ValueError('branch guard violated')
        if any(abs(a[k]-b[k])>1e-8 for k in ('farm_frac','isru_frac','recovery_frac')):
            changes.append(a['hour'])
    return dict(key=sc.key,days=sc.days,onset=event.gap if event else None,
                base=base,m17=m17,m18=m18,m19=m19,open_risk=open_risk,changes=changes)


def main():
    with ProcessPoolExecutor(7) as pool:
        for group in ('replay','fresh','holdout','independent'):
            batch = (jobs(group) if group!='independent' else
                     [(d,i,'mixed') for d in (90,180,500) for i in range(141000,141200)])
            rows = list(pool.map(evaluate,batch,chunksize=3))
            if group!='independent':
                archive = Path('evidence/integration18')/(group+'.json')
                refs = json.loads(archive.read_text(encoding='utf8'))
                for a,b in zip(rows,refs,strict=True):
                    if any(a[k]!=b[k] for k in ('key','onset','base','m17','m18')):
                        raise ValueError('archived reference mismatch')
            (ROOT/(group+'.json')).write_text(json.dumps(rows,allow_nan=False),encoding='utf8')
            print(group,len(rows),flush=True)


if __name__=='__main__':
    main()


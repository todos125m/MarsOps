"""Paired replay, unseen missions and a continuous 48-hour stress stream."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
from scripts.inputs18 import history, load, inputs, jobs
from scripts.stress20 import inputs as extended_inputs
from marsops.system.campaign import simulate
from marsops.system.forecast13 import Predictive
from marsops.system.robust16 import RobustMPC
from marsops.system.controller18 import PhysicsMPC
from marsops.system.controller19 import AdaptiveMPC
from marsops.system.controller20 import RollingMPC

ROOT = Path('evidence/adaptive20')
OLD = ('replay','fresh','holdout','independent')


def dispatch(sc,samples,event,cls,**kwargs):
    archive = history()
    try:
        if issubclass(cls,PhysicsMPC):
            kwargs['clock_offset'] = sc.start-26
        agent = cls(load(),archive,sc.key,enabled=True,**kwargs)
        trace = []
        _,out = simulate(sc,controller=agent,trace=trace,repeat=event,
                         telemetry=samples,telemetry_hours=len(samples))
        out['recharges'] = agent.recharges
        after = trace[sc.duration:]
        if event:
            out['entry_soc'] = after[event.gap-1]['soc']
            out['second_shortage'] = sum(x['shortage'] for x in after[event.gap:])
        if getattr(agent,'lighting',None) is not None:
            out.update(shifted=agent.lighting.served,deferred=agent.lighting.deferred)
        return out,trace
    finally:
        archive.close()


def evaluate(item):
    job,ref = item
    d,i,mode = job
    args = extended_inputs(d,i) if mode=='extended' else inputs(*job)
    sc,stream,event = args
    old,x = dispatch(*args,AdaptiveMPC)
    if ref is not None:
        if ref['key']!=sc.key or old!=ref['open_risk']:
            raise ValueError('open M19 replay mismatch')
        base,m17,m18 = (ref[k] for k in ('base','m17','m18'))
    else:
        base,m17,m18 = (dispatch(*args,c)[0] for c in (Predictive,RobustMPC,PhysicsMPC))
    new,y = dispatch(*args,RollingMPC)
    plain,_ = dispatch(*args,RollingMPC,shift=False)
    changes = []
    for a,b in zip(x,y,strict=True):
        if a['hour']!=b['hour'] or b['worst_relative']>1e-9:
            raise ValueError('unaligned trace or failed MPC guard')
        if a['probability'] is not None and a['probability']!=b['probability']:
            raise ValueError('sensor mismatch')
        if any(abs(a[k]-b[k])>1e-8 for k in ('farm_frac','isru_frac','recovery_frac')):
            changes.append(a['hour'])
    return dict(key=sc.key,days=d,onset=event.gap if event else None,
                base=base,m17=m17,m18=m18,m19=old,m20=new,plain=plain,changes=changes)


def main():
    with ProcessPoolExecutor(7) as pool:
        for g in (*OLD,'unseen','extended'):
            lo = dict(independent=141000,unseen=151000,extended=161000).get(g)
            batch = (jobs(g) if lo is None else [(d,i,'extended' if g=='extended' else 'mixed')
                     for d in (90,180,500) for i in range(lo,lo+200)])
            refs = (json.loads((Path('evidence/adaptive19')/(g+'.json')).read_text(encoding='utf8'))
                    if g in OLD else [None]*len(batch))
            rows = list(pool.map(evaluate,zip(batch,refs,strict=True),chunksize=3))
            (ROOT/(g+'.json')).write_text(json.dumps(rows,allow_nan=False),encoding='utf8')
            print(g,len(rows),flush=True)


if __name__=='__main__':
    main()


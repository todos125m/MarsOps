"""Fit and audit M19 on disjoint synthetic development episodes."""
import json
from statistics import mean
from marsops.system.calibration19 import PATH, features, infer
from marsops.system.forecast13 import load_model
from marsops.system.predict13 import Forecaster
from marsops.system.sensors13 import generate
from scripts.train13 import fit


def dataset(prefix, count):
    model = load_model()
    for i in range(count):
        rows,onset = generate(f'{prefix}-{i}')
        predictor = Forecaster(model)
        history = []
        for t in range(min(len(rows)-4,onset if onset is not None else len(rows))):
            p,_ = predictor.observe(rows[t])
            history.append((p,rows[t]))
            yield features(history), int(onset is not None and 0 < onset-t <= 4), p


def reliability(predictions,labels):
    bins = []
    for k in range(10):
        pairs = [(p,y) for p,y in zip(predictions,labels) if min(int(10*p),9)==k]
        if pairs:
            bins.append(dict(bin=k,n=len(pairs),predicted=mean(p for p,_ in pairs),
                             observed=mean(y for _,y in pairs)))
    return dict(brier=mean((p-y)**2 for p,y in zip(predictions,labels)),
                ece=sum(b['n']*abs(b['predicted']-b['observed']) for b in bins)/len(labels),
                bins=bins)


if __name__=='__main__':
    train = [(x,y) for x,y,_ in dataset('dev19-cal-fit',800)]
    model = fit(train)
    model['schema'] = 'calibration19-v1'
    hold = list(dataset('dev19-cal-audit',400))
    ys = [y for _,y,_ in hold]
    report = dict(model=model, fit_episodes=800,audit_episodes=400,
                  fit_windows=len(train),audit_windows=len(hold),
                  raw=reliability([p for _,_,p in hold],ys),
                  calibrated=reliability([infer(x,model) for x,_,_ in hold],ys))
    PATH.parent.mkdir(parents=True,exist_ok=True)
    PATH.write_text(json.dumps(report,allow_nan=False,indent=2)+'\n',encoding='utf8')
    for k in ('raw','calibrated'):
        print(k,report[k]['brier'],report[k]['ece'])


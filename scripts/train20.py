"""Fit continuous mixed episodes, with independent four-hour follow-up."""
from random import Random
from statistics import mean
import json

from marsops.system.horizon20 import PATH, features, predict
from marsops.system.forecast13 import load_model
from marsops.system.predict13 import Forecaster
from scripts.train13 import fit
from scripts.calibrate19 import reliability


def continuous(key, hours=52):
    """M13 mixed recurrence extended without a reset at the 24 h boundary."""
    plant = Random('m13/plant/'+key)
    sensor = Random('m13/sensor/'+key)
    damage = rate = flare = 0.
    onset = None
    remaining = 0
    rows = []
    for hour in range(hours):
        if onset is None:
            if not rate and plant.random()<.034:
                rate = plant.uniform(.095,.155)
            if rate:
                damage += max(.025,plant.gauss(rate,.034))
            if hour >= 3:
                if plant.random()<.008:
                    damage = 1.
                if damage >= 1:
                    onset = hour
                    damage = 1.
        if remaining==0 and sensor.random()<.038:
            remaining = sensor.choice((1,2))
            flare = sensor.uniform(1.8,3.8)
        common = sensor.gauss(0,.24)+(flare if remaining else 0)
        remaining = max(0,remaining-1)
        rows.append(tuple(damage*v+common+sensor.gauss(0,.97) for v in (5.,4.5,4.)))
    return rows,onset


def windows(rows,onset,parameters):
    sensor = Forecaster(parameters)
    history = []
    for t in range(len(rows)-4):
        if onset is not None and t>=onset:
            break
        p,_ = sensor.observe(rows[t])
        history.append((p,rows[t]))
        lead = onset-t if onset is not None and onset-t<=4 else 0
        yield features(history),lead,p


def dataset(prefix,count):
    parameters = load_model()
    for i in range(count):
        yield from windows(*continuous(f'{prefix}-{i}'),parameters)


def train(rows):
    sets = [[(x,int(y>0)) for x,y,_ in rows]]
    for j in (1,2,3):
        sets.append([(x,int(y==j)) for x,y,_ in rows if y>=j])
    models = []
    for i,pairs in enumerate(sets):
        model = fit(pairs)
        model.update(schema='horizon20-v1',conditional_tick=i,samples=len(pairs))
        models.append(model)
    return models


if __name__=='__main__':
    models = train(list(dataset('dev20-horizon-fit',700)))
    audit = list(dataset('dev20-horizon-audit',350))
    predictions = [predict(x,models) for x,_,_ in audit]
    labels = [int(y>0) for _,y,_ in audit]
    positives = [(d,y) for d,(_,y,_) in zip(predictions,audit) if y>0]
    result = dict(models=models,fit_episodes=700,audit_episodes=350,
                  audit_windows=len(audit),positive_windows=len(positives),
                  raw=reliability([p for _,_,p in audit],labels),
                  calibrated=reliability([d.probability for d in predictions],labels),
                  uniform_mae=mean(abs(y-2.5) for d,y in positives),
                  conditional_mae=mean(abs(y-d.lead) for d,y in positives),
                  uniform_multiclass_brier=.75,
                  conditional_multiclass_brier=mean(sum((v-(j==y))**2 for j,v in enumerate(d.weights,1))
                                                    for d,y in positives))
    PATH.parent.mkdir(parents=True,exist_ok=True)
    PATH.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(result['raw']['brier'], result['calibrated']['brier'])
    print({k:v for k,v in result.items() if k not in ('models','raw','calibrated')})


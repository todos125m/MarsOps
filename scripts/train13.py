"""Train only on mixed synthetic trajectories and freeze the alert cutoff on validation."""
import json
from pathlib import Path
from math import sqrt
from marsops.system.predict13 import features, logistic, standardize, sumprod
from marsops.system.sensors13 import generate

ROOT = Path('evidence/m13')
TRAIN, VALID = 900, 300


def examples(rows, onset):
    history = []
    for t in range(len(rows) if onset is None else onset):
        positive = onset is not None and 0 < onset-t <= 4
        if not positive and t+4 >= len(rows):
            break  # right-censored, outcome unknown
        history = [rows[t], *history[:3]]
        yield features(history), int(positive)


def data(prefix, count):
    return [pair for i in range(count)
            for pair in examples(*generate(f'{prefix}-{i}'))]


def fit(pairs):
    raw, labels = zip(*pairs)
    n = len(labels)
    center = [sum(col)/n for col in zip(*raw)]
    scale = [max(1e-6, sqrt(sum((v-m)**2 for v in col)/n))
             for col,m in zip(zip(*raw),center)]
    x = [standardize(r,center,scale) for r in raw]
    columns = list(zip(*x))
    weights = extrapolated = [0.] * len(columns)
    # Accelerated full-batch gradient on regularized Bernoulli log loss.
    penalty = .001
    step = 1/(.25*len(columns) + penalty)
    for k in range(90):
        residual = [logistic(sumprod(row,extrapolated))-y for row,y in zip(x, labels)]
        updated = [w-step*(sumprod(column,residual)/n + (penalty*w if j else 0))
                   for j,(w,column) in enumerate(zip(extrapolated,columns))]
        extrapolated = [u + k/(k+3)*(u-w) for u,w in zip(updated,weights)]
        weights = updated
    return dict(schema='sensors13-v1', horizon=4, weights=weights, center=center, scale=scale)


def cutoff(scores, labels):
    """Maximize validation F1, preferring the higher threshold on ties."""
    positives = sum(labels)
    hits = 0
    best = (-1., 0.)
    order = sorted(zip(scores,labels),reverse=True)
    for i,(score,y) in enumerate(order,1):
        hits += y
        if i == len(order) or score != order[i][0]:
            best = max(best, (2*hits/(i+positives),score))
    return best[1]


def stats(scores, labels, threshold):
    hits = sum(y for s,y in zip(scores,labels) if s >= threshold)
    n = sum(s >= threshold for s in scores)
    return dict(threshold=threshold, true_positive=hits, false_positive=n-hits,
                false_negative=sum(labels)-hits, f1=2*hits/max(1,n+sum(labels)))


if __name__ == '__main__':
    train = data('train13', TRAIN)
    validation = data('val13', VALID)
    model = fit(train)
    p = [logistic(sumprod(model['weights'],standardize(row,model['center'],model['scale'])))
         for row,_ in validation]
    y = [label for _,label in validation]
    model['threshold'] = cutoff(p,y)
    instantaneous = [r[3] for r,_ in validation]
    prevalence = sum(label for _,label in train)/len(train)
    report = dict(train_episodes=TRAIN, validation_episodes=VALID, train_windows=len(train),
                  validation_windows=len(y), train_prevalence=prevalence, validation_events=sum(y),
                  learned=stats(p,y,model['threshold']),
                  instantaneous=stats(instantaneous,y,cutoff(instantaneous,y)),
                  no_warning=stats([0.]*len(y),y,1.),
                  prior_brier=sum((prevalence-label)**2 for label in y)/len(y),
                  model_brier=sum((s-label)**2 for s,label in zip(p,y))/len(y))
    ROOT.mkdir(parents=True,exist_ok=True)
    for name,obj in [('model',model),('training',report)]:
        (ROOT/f'{name}.json').write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(report)


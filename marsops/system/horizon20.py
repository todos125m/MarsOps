"""Forecast first-failure probability and lead from causal sensor history."""
import json
from dataclasses import dataclass
from functools import lru_cache
from math import isfinite,log
from pathlib import Path
from .calibration19 import infer

PATH = Path(__file__).resolve().parents[2]/'evidence/adaptive20/horizon.json'


@dataclass(frozen=True)
class Horizon:
    probability: float
    lead: float
    weights: tuple[float,float,float,float]


def features(history):
    if not history:
        raise ValueError('a current sensor observation is required')
    levels = []
    for p,raw in history[-4:]:
        if (type(p) not in (float,int) or not 0 <= p <= 1 or len(raw)!=3
                or any(type(v) not in (float,int) or not isfinite(v) for v in raw)):
            raise ValueError('invalid probability or reading')
        levels.append(sum(raw)/3)
    # Replicate the oldest available sample instead of supplying elapsed time.
    a,b,c,d = [levels[0]]*(4-len(levels))+levels
    q = max(1e-8,min(1-1e-8,p))
    return (q,log(q/(1-q)),a,b,c,d,min(b,c,d),max(b,c,d)-min(b,c,d),
            d-(a+b+c)/3,abs(c-b),max(raw)-min(raw))


def predict(row,models):
    p = infer(row,models[0])
    weights = []
    remaining = 1.
    for model in models[1:]:
        portion = remaining*infer(row,model)
        weights.append(portion)
        remaining -= portion
    weights.append(remaining)
    return Horizon(p,sum(i*w for i,w in enumerate(weights,1)),tuple(weights))


@lru_cache(maxsize=1)
def _models():
    return json.loads(PATH.read_text(encoding='utf8'))['models']


def estimate(history):
    """Use contiguous pairs of M13 probability and sensor triple, current last."""
    return predict(features(history),_models())


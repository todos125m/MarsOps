"""Causal four-hour recalibration of the frozen M13 probability."""
from functools import lru_cache
from math import isfinite, log
from pathlib import Path
import json

from .predict13 import logistic, standardize, sumprod

PATH = Path(__file__).resolve().parents[2]/'evidence/adaptive19/calibration.json'


def features(history):
    if not history:
        raise ValueError('current observation required')
    levels = []
    for p, raw in history[-4:]:
        if (type(p) not in (int,float) or not 0 <= p <= 1 or len(raw)!=3
                or any(type(x) not in (int,float) or not isfinite(x) for x in raw)):
            raise ValueError('invalid probability or reading')
        levels.append(sum(raw)/3)
    q = max(1e-6,min(1-1e-6,p))
    sustained = min(levels[-3:])
    spike = max(0.,levels[-1]-sum(levels[:-1])/(len(levels)-1)) if len(levels)>1 else 0.
    slope = (levels[-1]-levels[0])/max(1,len(levels)-1)
    return (log(q/(1-q)),q,sustained,spike,slope,
            max(0.,spike-1.5),float(len(levels)<3))


def infer(row,model):
    x = standardize(row,model['center'],model['scale'])
    return logistic(sumprod(x,model['weights']))


@lru_cache(maxsize=1)
def _load():
    return json.loads(PATH.read_text(encoding='utf8'))['model']


def calibrated(history):
    """Pass contiguous (M13 probability, sensor triple) pairs, current last."""
    return infer(features(history), _load())


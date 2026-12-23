"""Four-tick reactor risk using only observed post-recovery sensor readings."""
from math import exp, isfinite, sqrt
from operator import mul

try:
    from math import sumprod
except ImportError:  # Python 3.11
    def sumprod(a, b):
        return sum(map(mul, a, b))


def features(history):
    """Newest first, with a mask distinguishing missing lags from measured zero."""
    means = [sum(r)/3 for r in history]
    level = means[0]
    prev, older, oldest = (means[1:] + [0.] * 3)[:3]
    return (*history[0], level, prev, older, oldest, min(level, prev),
            min(level, prev, older), level - prev, prev - older,
            max(history[0])-min(history[0]), float(len(history)<3))


def logistic(x):
    return 1. / (1. + exp(-max(-40., min(40., x))))


def standardize(row, center, scale):
    return (1., *((v-m)/s for v,m,s in zip(row,center,scale)))


class Forecaster:
    """Create one instance per recovery. A call consumes exactly one tick."""
    def __init__(self, model_dict):
        self.history = []
        self.weights = tuple(model_dict['weights'])
        self.center = tuple(model_dict['center'])
        self.scale = tuple(model_dict['scale'])
        self.threshold = model_dict['threshold']
        n = len(features([(0., 0., 0.)]))
        if (model_dict['horizon'] != 4 or model_dict['schema'] != 'sensors13-v1'
                or len(self.weights) != n+1 or len(self.center) != n or len(self.scale) != n
                or not all(map(isfinite, self.weights+self.center+self.scale))
                or min(self.scale) <= 0 or not 0 <= self.threshold <= 1):
            raise ValueError('invalid M13 model')

    def observe(self, reading):
        if (not isinstance(reading,tuple) or len(reading) != 3
                or any(type(v) not in (int,float) or not isfinite(v) for v in reading)):
            raise ValueError('expected three finite channels')
        self.history = [reading, *self.history[:3]]
        x = standardize(features(self.history), self.center, self.scale)
        p = logistic(sumprod(self.weights,x))
        return p, p >= self.threshold


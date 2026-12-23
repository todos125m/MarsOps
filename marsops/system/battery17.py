"""LG M50 bench model, full discharge at constant current to 2.5 V."""
from dataclasses import dataclass
from math import isfinite
from statistics import mean


@dataclass(frozen=True)
class UsableEnergy:
    intercept_wh: float
    loss_wh_per_a: float
    min_a: float
    max_a: float

    def predict(self, current_a):
        if not self.min_a <= current_a <= self.max_a:
            raise ValueError('current outside calibrated range')
        return self.intercept_wh - self.loss_wh_per_a*current_a


def fit(samples):
    """Fit E = E0 - k I, constrained to non-increasing delivered energy."""
    pairs = list(samples)
    if not pairs or any(not isfinite(v) or v <= 0 for row in pairs for v in row):
        raise ValueError('positive finite currents and energies required')
    currents, energies = zip(*pairs, strict=True)
    i0, e0 = mean(currents), mean(energies)
    norm = sum((i-i0)**2 for i in currents)
    if not norm:
        raise ValueError('at least two distinct currents required')
    coefficient = max(0., -sum((i-i0)*(e-e0) for i,e in pairs)/norm)
    model = UsableEnergy(e0 + coefficient*i0, coefficient, min(currents), max(currents))
    if model.predict(model.max_a) <= 0:
        raise ValueError('nonphysical fit')
    return model


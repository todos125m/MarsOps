"""M08.5 causal trend scores for normalized asset health. No actuator access."""

from collections import deque
from statistics import median

from marsops.system.faults import ASSETS


class Predictor:
    """Relative risks, not probabilities. Failure means zero observed health."""

    def __init__(self):
        self._hour = 0
        self._history = {k: deque(maxlen=9) for k in ASSETS}
        self.warnings = ()
        self.eta_hours = dict.fromkeys(ASSETS)

    @staticmethod
    def _estimate(values):
        if values[-1] == 0:
            return 0.0, 1.0
        if len(values) < 4 or min(values) == max(values):
            return None, 0.0
        # Robust median of pairwise decline rates, in health units/hour.
        decline = median(
            (values[i] - values[j]) / (j - i)
            for j in range(1, len(values))
            for i in range(j)
        )
        if decline < 1e-5:
            return None, 0.0
        eta = values[-1] / decline
        if abs(eta - 24) < 1e-9:
            eta = 24.0
        return eta, 1.0 / (1.0 + (eta / 24.0) ** 4)

    def observe(self, hour, health):
        if type(hour) is not int or hour != self._hour:
            raise ValueError("clock mismatch")
        if not isinstance(health, dict) or health.keys() != set(ASSETS):
            raise ValueError("one observation required for every asset")
        if any(type(x) not in (int, float) or not 0 <= x <= 1 for x in health.values()):
            raise ValueError("invalid health")
        risk = {}
        for name, history in self._history.items():
            value = float(health[name])
            if history and (
                value - history[-1] >= 0.2
                or history[-1] == 0 < value
                or history[-1] < value == 1
            ):
                history.clear()
            history.append(value)
            self.eta_hours[name], risk[name] = self._estimate(history)
        self.warnings = tuple(k for k in ASSETS if health[k] > 0 and risk[k] >= 0.5)
        self._hour += 1
        return risk

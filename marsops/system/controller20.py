"""Rolling conditional onset forecasts and surplus-only lighting dispatch."""
from collections import deque
from math import isfinite
from .controller19 import AdaptiveMPC
from .horizon20 import estimate


class LightingQueue:
    """Serve oldest work first. Keep the last two hours of each day dim."""
    def __init__(self):
        self.pending = deque()
        self.served = self.deferred = self.expired = 0.

    def defer(self,hour,kwh):
        if not isfinite(kwh) or kwh < 0:
            raise ValueError("invalid deferred energy")
        if kwh > 1e-9:
            self.pending.append((hour+48,kwh))
            self.deferred += kwh

    def serve(self,hour,spill):
        if not isfinite(spill) or spill < 0:
            raise ValueError("invalid surplus")
        while self.pending and self.pending[0][0] < hour:
            self.expired += self.pending.popleft()[1]
        if hour%24 not in (20,21):
            return 0.
        budget = min(7.,spill)
        used = 0.
        while self.pending and budget>1e-9:
            deadline,amount = self.pending.popleft()
            take = min(budget,amount)
            used += take
            budget -= take
            if amount>take:
                self.pending.appendleft((deadline,amount-take))
        self.served += used
        return used


class RollingMPC(AdaptiveMPC):
    def __init__(self,*args,shift=True,**kwargs):
        super().__init__(*args,**kwargs)
        if self.exposure_hours is not None:
            raise ValueError("rolling policy does not use a terminal exposure tick")
        self.lighting = LightingQueue() if shift and self.model.enabled else None
        self.horizon = None

    def _monitoring(self,state):
        return self.restored is not None

    def _update(self,p):
        super()._update(p)
        self.horizon = estimate(self.risk_history)

    def decide(self,state,health):
        self.horizon = None
        result = super().decide(state,health)
        self.audit.update(expected_lead=self.horizon.lead if self.horizon else None)
        return result

    def branches(self,p):
        # Preserve the calibrated reserve floor. Replace uniform event timing
        # by the learned distribution across the next four candidate onsets.
        q = .5*(p+self.horizon.probability)
        return [(1-q,24,0.,20)] + [
            (q*w/8,t,kw,duration) for t,w in enumerate(self.horizon.weights,1)
            for kw in (0.,1.,2.4,4.) for duration in (12,26)]


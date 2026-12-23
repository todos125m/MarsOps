"""M10.2. Conditional reactor history, frozen at mission reset."""
from dataclasses import astuple
from math import ceil
from .longterm import Learning, Recall


def loss(actual, prediction):
    # Quantile loss at 0.8, scaled by five.
    return max(4 * (actual - prediction), prediction - actual)


class TrustedRecall(Recall):
    def remaining(self, elapsed):
        base = self.original = self.base.remaining(elapsed)
        self.estimate = base
        runs, signatures, times = set(), set(), []
        for run, cap, duration, demand, signature in self.history:
            if run in runs or signature in signatures:
                continue
            if abs(cap - self.capacity) > .101 or abs(demand - self.load) > .8:
                continue
            runs.add(run)
            signatures.add(signature)
            if duration > elapsed:
                times.append(duration - elapsed)
            if len(runs) == 128:
                break
        times.sort()
        n = self.support = len(times)
        self.reason = 'insufficient'
        if n < 5:
            return base
        q = self.estimate = times[ceil(.8*n)-1]
        # Leave each completed repair out when scoring its reconstruction.
        k = ceil(.8*(n-1))-1
        error = sum(loss(t, times[k + (i <= k)]) for i,t in enumerate(times))
        baseline = sum(loss(t, base) for t in times)
        if self.covered:
            self.reason = 'covered'
        elif q <= base:
            self.reason = 'no_extension'
        elif times[ceil(.75*n)-1] - times[ceil(.25*n)-1] > 36:
            self.reason = 'dispersed'
        elif error >= baseline:
            self.reason = 'poor_fit'
        else:
            self.reason = 'accepted' if self.enabled else 'advisory'
            if self.enabled:
                return q
        return base


class Trusted(Learning):
    def __init__(self, base, archive, run=None, *, enabled=False):
        super().__init__(base, archive=archive, run=run, enabled=enabled)
        self.model = TrustedRecall(base, archive.snapshot())
        self.model.history = archive.contextual()
        self.model.enabled = enabled

    def decide(self, state, health):
        m = self.model
        m.reason = 'normal'
        if state.nuclear < 19.99 and not self.elapsed:
            # Identical deterministic restarts must not multiply support.
            self.context = (state.critical, repr(astuple(state)))
            m.load = state.critical
        m.covered = state.nuclear >= state.critical
        decision = super().decide(state, health)
        self.audit.update(memory_reason=m.reason,
                          memory_choice='memory' if m.reason == 'accepted' else 'base',
                          applied_hours=self.audit['prior'])
        return decision


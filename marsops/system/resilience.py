"""M10.3: context-aware repair selection and warning-triggered reserve recovery."""
from ast import literal_eval
from dataclasses import astuple
from math import isfinite

from .autonomy import Action, Choice, State
from .trust import Trusted


def _onset(row):
    """Read the numeric v2 State tuple without evaluating arbitrary expressions."""
    run, capacity, duration, demand, text = row
    if (not run or not isinstance(text, str) or len(text) > 1024
            or type(duration) is not int or not 1 <= duration <= 12000
            or type(demand) not in (float, int) or not isfinite(demand)
            or type(capacity) not in (float, int) or not 0 <= capacity < 1):
        return None
    try:
        numbers = literal_eval(text)
        if type(numbers) is not tuple:
            return None
        state = State(*numbers)
    except (SyntaxError, TypeError, ValueError, OverflowError, RecursionError):
        return None
    if (state.soc > 240 or state.alive > 6 or state.critical != demand
            or abs(state.nuclear / 20 - capacity) > 1e-8):
        return None
    return state


class Resilient(Trusted):
    def _monitoring(self, state):
        return self.restored is not None and state.hour-self.restored < 24

    """Same dispatch and repair estimator as Trusted, with observable gates."""
    def __init__(self, base, archive, run=None, *, enabled=False):
        super().__init__(base, archive, run, enabled=enabled)
        m = self.model
        self.incomplete = sum(r[0] == 'nuclear' for r in m.records) - len(m.history)
        self.duplicates = self.recharges = 0
        self.restored = None
        self._tau = None
        self._episodes = []
        seen = set()
        for row in m.history:
            onset = _onset(row)
            if onset is None:
                self.incomplete += 1
                continue
            # A shifted clock alone does not make a replay independent.
            key = astuple(onset)[1:]
            if key in seen or row[0] == self.run:
                self.duplicates += 1
                continue
            seen.add(key)
            self._episodes.append((onset.tau, row))
        m.history = ()

    def _warning(self, health):
        return health['nuclear'] < 1

    def _select(self, state):
        if state.tau != self._tau:
            self._tau = state.tau
            self.model.history = tuple(row for tau, row in self._episodes
                                       if abs(tau - state.tau) <= 3.0)

    def _reason(self, elapsed):
        m = self.model
        if m.reason != 'insufficient':
            return m.reason
        # Attribute lack of support to dust only if other criteria were met.
        if any(abs(tau - self._tau) > 3.0 and abs(row[1]-m.capacity) <= .101
               and abs(row[3]-m.load) <= .8 and row[2] > elapsed
               for tau, row in self._episodes):
            return 'environment_shift'
        if self.duplicates:
            return 'duplicate'
        return 'incomplete' if self.incomplete else 'insufficient'

    def decide(self, state, health):
        impaired = state.nuclear < 19.99
        elapsed = self.elapsed
        if impaired:
            self._select(state)
        choice = super().decide(state, health)
        self.audit.update(memory_reason=self._reason(elapsed), reserve_kwh=0.0,
                          incomplete=self.incomplete, duplicates=self.duplicates)
        if impaired:
            return choice
        if elapsed:
            self.restored = state.hour

        # No simulator schedule or repair end times. A warning must be visible
        # while the reactor is still delivering full power.
        if (not self._monitoring(state)
                or not self._warning(health) or state.food < 200
                or state.farm <= 0 or not choice.reason.startswith('pass:')):
            return choice

        # Recover toward 12 h of critical load at up to one critical hour per
        # tick. Credit the already forecast next SOC, leave ISRU intact.
        target = min(240.0, 12 * state.critical / .95)
        natural = choice.forecast.next_soc
        extra = min(target, state.soc + state.critical) - natural
        if extra <= 1e-8:
            return choice
        action = choice.action
        shift = min(action.farm_frac * .5, extra / (.95 * state.farm))
        if shift <= 1e-8:
            return choice
        if not self.model.enabled:
            self.audit['memory_reason'] = 'recharge_advisory'
            return choice
        plan = Action(action.farm_frac - shift, action.isru_frac, action.recovery_frac)
        proposal = Choice(plan, self.world.forecast(plan), 'recharge', 1)
        reviewed = self.shield.verify(state, proposal, self.world, restrict=True)
        if reviewed.action != plan or not reviewed.reason.startswith('pass:'):
            return choice
        self.recharges += 1
        self.audit.update(memory_reason='recharge', proposed='recharge',
                          reserve_kwh=shift * state.farm)
        return reviewed


class AdvisoryDust(Resilient):
    """Release policy. Report dust mismatch without discarding valid repairs."""
    def _select(self, state):
        self._tau = state.tau
        self.model.history = tuple(row for _, row in self._episodes)

    def decide(self, state, health):
        choice = super().decide(state, health)
        self.audit['dust_outside_history'] = bool(
            state.nuclear < 19.99 and self._episodes and
            all(abs(tau-state.tau)>3 for tau,_ in self._episodes))
        return choice


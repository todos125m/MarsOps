"""M14. Price only the incremental post-repair reserve above M13."""
from .autonomy import Action, Choice
from .forecast13 import Predictive


class RiskAware(Predictive):
    """Use the frozen probability. Keep the reviewed M13 command as fallback."""
    def _reserve_request(self, state, choice, score, extra):
        return extra

    def decide(self, state, health):
        choice = super().decide(state, health)
        a = self.audit
        a.update(risk_reason='no_signal', risk_score=0.0)
        p = a['failure_probability']
        if p is None:
            return choice
        if not self.alert:
            a['risk_reason'] = 'low_probability'
            return choice
        if (state.working + state.reserve < 11.2 or state.food < 200
                or state.water < 120 or state.farm <= 0):
            a['risk_reason'] = 'preserve_resources'
            return choice
        if not choice.reason.startswith('pass:'):
            a['risk_reason'] = 'shield'
            return choice

        # Round-trip deliverable energy per diverted kWh, less crop and
        # false-alarm costs. Cost coefficients are experimental preferences.
        food_penalty = .10 * max(0., 1 - state.food/500.)
        water_penalty = .05 * max(0., 1 - state.water/300.)
        cost = .55 + food_penalty + water_penalty + .30*(1-p)
        score = p * .95**2 - cost
        a['risk_score'] = float(score)
        if score <= 0:
            a['risk_reason'] = 'limited_gain'
            return choice

        # At most 75% total curtailment, including any already ordered by M13.
        # Never trim ISRU or recycling. Credit both natural and M13 recharge.
        current = choice.action
        target = min(240., 18 * state.critical/.95)
        gap = max(0., target-choice.forecast.next_soc)
        extra = min(gap/.95, max(0., current.farm_frac-.25)*state.farm,
                    min(1., score/.25)*state.critical)
        extra = self._reserve_request(state, choice, score, extra)
        if extra <= 1e-8:
            a['risk_reason'] = 'sufficient'
            return choice
        if not self.model.enabled:
            a['risk_reason'] = 'advisory'
            return choice

        plan = Action(current.farm_frac-extra/state.farm,
                      current.isru_frac, current.recovery_frac)
        proposal = Choice(plan, self.world.forecast(plan), 'recharge', 1)
        checked = self.shield.verify(state, proposal, self.world, restrict=True)
        if (checked.action != plan or not checked.reason.startswith('pass:')
                or checked.forecast.next_soc <= choice.forecast.next_soc + 1e-8
                or checked.forecast.min_o2 < choice.forecast.min_o2 - 1e-8):
            a['risk_reason'] = 'shield'
            return choice
        if a['reserve_kwh'] == 0:
            self.recharges += 1
        a.update(risk_reason='boost', memory_reason='recharge', proposed='recharge',
                 reserve_kwh=a['reserve_kwh'] + extra)
        return checked


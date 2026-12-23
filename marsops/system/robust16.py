"""M16. Scenario-wise critical guard and weighted conditional tail loss."""
from math import fsum, isfinite

from .autonomy import Action, Choice
from .mpc15 import BalancedMPC, rollout
from .risk14 import RiskAware

EPS = 1e-9


def weighted_cvar(losses, weights, alpha=.90):
    """Mean upper-tail loss, splitting the threshold atom when necessary."""
    values = list(zip(losses, weights, strict=True))
    if not 0 <= alpha < 1 or any(
            not isfinite(v) or not isfinite(w) or w < 0 for v,w in values):
        raise ValueError('invalid loss, weight or confidence')
    mass = (1-alpha)*fsum(w for _,w in values)
    if not mass:
        raise ValueError('tail must have positive mass')
    remaining, cost = mass, 0.
    for loss, weight in sorted(values, reverse=True):
        used = min(remaining, weight)
        cost += loss * used
        remaining -= used
        if remaining <= 0:
            break
    return cost/mass


def robust_front(rows, tolerance):
    """Only retain admissible plans, then minimize mean, tail, flex and resource."""
    feasible = [r for r in rows if r['worst_relative'] <= tolerance+EPS]
    metrics = ('critical', 'cvar', 'flex', 'resource')

    def dominates(a,b):
        return (all(a[k] <= b[k]+EPS for k in metrics)
                and any(a[k] < b[k]-EPS for k in metrics))

    return [r for r in feasible if not any(dominates(x,r) for x in feasible)]


class RobustMPC(BalancedMPC):
    tolerance = 0.

    def __init__(self, base, archive, run=None, *, enabled=False, model=None):
        super().__init__(base,archive,run,enabled=enabled,model=model)
        self.candidates = []

    def _scenarios(self, p):
        self.world._project(30)
        typical = self.world._profile[:30]
        # The first observation is immutable. Include a blackout of future PV.
        dark = [(0. if t else solar,*loads)
                for t,(solar,*loads) in enumerate(typical)]
        for weight,onset,kw,duration in self.branches(p):
            if onset == 24:  # M15's no-event sentinel must span all 30 h.
                yield weight,typical,30,0.,0
            else:
                yield .8*weight,typical,onset,kw,duration
                yield .2*weight,dark,onset,kw,duration

    def _score(self,state,options):
        tree = list(self._scenarios(self.audit['failure_probability']))
        weights = [w for w,*_ in tree]
        results = {}
        for name,(_,schedule) in options.items():
            results[name] = [rollout(state,profile,schedule,t,kw,duration)
                             for _,profile,t,kw,duration in tree]
        reference = results['full']
        rows = []
        for name,outcomes in results.items():
            critical,flex,resource = zip(*outcomes)
            u,l,r = [fsum(w*v for w,v in zip(weights,values))
                     for values in (critical,flex,resource)]
            rows.append(dict(plan=name,critical=u,flex=l,resource=r,
                             first_kwh=(1-options[name][0].action.farm_frac)*state.farm,
                             cvar=weighted_cvar(critical,weights),
                             worst_relative=max(x[0]-y[0] for x,y in zip(outcomes,reference)),
                             selected=False))
        return rows

    def decide(self,state,health):
        # Start from the approved M14 command once. M15's selection is replaced,
        # preserving its review recorder, model and branch weights.
        self.front, self.candidates = [], []
        self.shield.approved.clear()
        full = RiskAware.decide(self,state,health)
        a = self.audit
        reason = a['risk_reason']
        a.update(cvar=0.,worst_relative=0.,guard_rejected=0,pareto_count=0,
                 mpc_reason=reason if reason in ('advisory','sufficient','shield') else 'inactive')
        if reason != 'boost':
            return full
        base = self.shield.approved[-2]
        f,g = base.action.farm_frac,full.action.farm_frac
        options = dict(baseline=(base,(f,)*4), full=(full,(g,)*4),
                       defer=(base,(f,g,g,g)), pulse=(full,(g,f,f,f)))
        mid = Action((f+g)/2,base.action.isru_frac,base.action.recovery_frac)
        proposal = Choice(mid,self.world.forecast(mid),'recharge',1)
        checked = self.shield.verify(state,proposal,self.world,restrict=True)
        if (checked.action == mid and checked.reason.startswith('pass:')
                and checked.forecast.min_o2 >= base.forecast.min_o2 - 1e-8):
            options['partial'] = (checked,(mid.farm_frac,)*4)

        self.candidates = self._score(state, options)
        self.front = robust_front(self.candidates,self.tolerance)
        winner = min(self.front,key=lambda r: (
            self.critical_weight*(.65*r['critical']+.35*r['cvar'])
            + r['flex'] + 6*r['resource'], r['first_kwh']))
        winner['selected'] = True
        a.update(mpc_reason=winner['plan'],pareto_count=len(self.front),
                 guard_rejected=sum(r['worst_relative'] > self.tolerance+EPS
                                    for r in self.candidates),
                 reserve_kwh=winner['first_kwh'],cvar=winner['cvar'],
                 worst_relative=winner['worst_relative'])
        if winner['first_kwh'] <= 1e-10:
            self.recharges -= 1
            a.update(memory_reason='normal', proposed='normal')
        return options[winner['plan']][0]


class RelaxedMPC(RobustMPC):
    """Exploratory counterfactual, allowing 2 kWh excess in a branch."""
    tolerance = 2.


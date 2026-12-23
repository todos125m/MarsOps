"""M15. Replan a four-hour preventive schedule over a 24 h scenario tree."""
from .autonomy import Action, Choice
from .risk14 import RiskAware
from .safety import Shield


class _Review(Shield):
    """Retain actual approved proposals for this tick, including M13's fallback."""
    def __init__(self):
        super().__init__()
        self.approved = []

    def verify(self, state, choice, world, *, restrict=False):
        result = super().verify(state, choice, world, restrict=restrict)
        if result.action == choice.action and result.reason.startswith('pass:'):
            self.approved.append(result)
        return result


def pareto(rows):
    """Minimize all three objectives. Keep equal-valued distinct policies."""
    keys = ('critical','flex','resource')
    def dominates(a,b):
        return (all(a[k] <= b[k]+1e-9 for k in keys)
                and any(a[k] < b[k]-1e-9 for k in keys))
    return [r for r in rows if not any(dominates(other,r) for other in rows)]


def rollout(state, profile, schedule, onset, damaged_kw, duration=20):
    soc, water, food = state.soc, state.water, state.food
    oxygen = state.working + state.reserve
    unmet = flex = risk = 0.
    crew = state.alive / 6
    for t,(pv,critical,recovery,farm,isru) in enumerate(profile):
        down = onset <= t < onset + duration
        # After a failure prioritize critical and recovery; otherwise execute
        # the first four scheduled fractions and return to nominal consumption.
        f = 0. if down else schedule[t] if t < 4 else 1.
        supply = (damaged_kw if down else state.nuclear) + pv*(1 if not t else .5)
        request = critical + recovery + (0 if down else isru) + f*farm
        soc *= .9999
        discharge = min(30., max(0.,request-supply),soc*.95)
        soc = min(240.,soc + .95*min(30.,max(0.,supply-request))-discharge/.95)
        available = supply + discharge
        unmet += max(0.,critical-available)
        available = max(0.,available-critical)
        process = min(available,recovery)
        local = 0. if down else min(isru,available-process)
        crop = min(f*farm,max(0.,available-process-local))
        flex += farm + isru - crop - local

        fraction = process/recovery if recovery else 1.
        light = min(1.,crop/8.5) if farm > 1.5 else 0.
        made = min(.27*fraction,water/.564,max(0.,17.28+.2241*crew-oxygen))
        water = max(0.,water-1.1*crew*(1-.931*fraction)+.14*local-.06*light-.564*made)
        oxygen = min(17.28,max(0.,oxygen+made+.006*local+.04*light-.2241*crew))
        food = max(0.,food+.011*light-.266*crew)
        risk += (max(0.,1-oxygen/5.76) + max(0.,1-water/120.)
                 + max(0.,1-food/200.))
    return unmet, flex, risk


class MPC(RiskAware):
    critical_weight = 8.

    def branches(self, p):
        return [(1-p,24,0.,20)] + [(p/8,t,kw,20) for t in range(1,5) for kw in (0.,2.4)]

    def __init__(self, base, archive, run=None, *, enabled=False, model=None):
        super().__init__(base, archive, run, enabled=enabled, model=model)
        self.front = []
        self.shield = _Review()

    def decide(self, state, health):
        self.front = []
        self.shield.approved.clear()
        boosted = super().decide(state, health)
        a = self.audit
        status = a['risk_reason']
        a.update(mpc_reason=status if status in ('advisory','sufficient','shield')
                 else 'inactive', pareto_count=0)
        if status != 'boost':
            return boosted

        # Only approved, current-hour commands can be an executable first step.
        base = self.shield.approved[-2]
        f, g = base.action.farm_frac, boosted.action.farm_frac
        mid = Action((f+g)/2, base.action.isru_frac, base.action.recovery_frac)
        proposal = Choice(mid,self.world.forecast(mid),'recharge',1)
        checked = self.shield.verify(state,proposal,self.world,restrict=True)
        options = {
            'baseline': (base, (f,f,f,f)),
            'full': (boosted, (g,g,g,g)),
            'defer': (base, (f,g,g,g)),
            'pulse': (boosted, (g,f,f,f)),
        }
        if (checked.action == mid and checked.reason.startswith('pass:')
                and checked.forecast.min_o2 >= base.forecast.min_o2 - 1e-8):
            options['partial'] = (checked, (mid.farm_frac,)*4)

        # World has already observed this tick. Its daily lag uses only the
        # last 26 observations. No actual future events enter this tree.
        self.world._project(24)
        profile = self.world._profile[:24]
        p = a['failure_probability']
        branches = self.branches(p)
        rows = []
        for name,(command,schedule) in options.items():
            critical = flex = resource = 0.
            for w,onset,kw,duration in branches:
                u,l,r = rollout(state,profile,schedule,onset,kw,duration)
                critical += w*u
                flex += w*l
                resource += w*r
            rows.append(dict(plan=name,critical=critical,flex=flex,resource=resource,
                             first_kwh=(1-command.action.farm_frac)*state.farm,
                             selected=False))
        self.front = pareto(rows)
        winner = min(self.front,key=lambda r: (
            self.critical_weight*r['critical'] + r['flex'] + 6*r['resource'], r['first_kwh']))
        winner['selected'] = True
        chosen = options[winner['plan']][0]
        reserve = winner['first_kwh']
        a.update(mpc_reason=winner['plan'], pareto_count=len(self.front), reserve_kwh=reserve)
        if reserve <= 1e-10:
            self.recharges -= 1
            a.update(memory_reason='normal',proposed='normal')
        return chosen



class BalancedMPC(MPC):
    """Alternative preference and more varied assumptions about restoration."""
    critical_weight = 3.5

    def branches(self,p):
        return [(1-p,24,0.,20)] + [
            (p/32,t,kw,duration) for t in range(1,5)
            for kw in (0.,1.,2.4,4.) for duration in (12,26)]

"""Physics-informed stress scenarios for the strict receding-horizon controller."""
from dataclasses import replace
from math import fsum

from .physics18 import forecast
from .robust16 import RobustMPC


class PhysicsMPC(RobustMPC):
    """M18. Only change supplemental charging after an observed restoration."""
    calibrated = True

    def __init__(self, *args, clock_offset=0, **kwargs):
        super().__init__(*args, **kwargs)
        if type(clock_offset) is not int or clock_offset < 0:
            raise ValueError("invalid mission clock offset")
        self.clock_offset = clock_offset
        self.previous_alert = False
        self.profiles = ()

    def decide(self, state, health):
        self.profiles = ()
        choice = super().decide(state, health)
        self.previous_alert = self.alert
        self.audit.update(physics_profiles=len(self.profiles))
        return choice

    def _reserve_request(self, state, choice, score, extra):
        if not self.model.enabled:
            return extra
        # Require corroboration for incremental crop cuts. The M13 fallback
        # and its own alert-triggered charging remain available immediately.
        p = self.audit["failure_probability"]
        if not self.previous_alert and p < .95:
            return 0.
        return self._physics_request(state, choice, score)

    def _physics_request(self, state, choice, score):
        self.world._project(30)
        hour = self.clock_offset + state.hour
        sites = ("VL2", "Opportunity") if self.calibrated else ("generic",)
        adjustments = [forecast(state, site, hour=hour,
                                current_a=5. if self.calibrated else .5)
                       for site in sites]
        self.capacity = adjustments[0].capacity_factor
        self.profiles = tuple([
            (pv*a.pv_factor[j], critical+a.critical_delta[j], recovery, farm, isru)
            for j,(pv,critical,recovery,farm,isru) in enumerate(self.world._profile[:30])
        ] for a in adjustments)
        # Twenty hours of critical load, with half the projected PV credited.
        # Plan against either site individually, then use the larger deficit.
        deficit = max(fsum(max(0.,c-.5*pv) for pv,c,*_ in profile[1:21])
                      for profile in self.profiles)
        target = min(240., deficit/(.95*self.capacity))
        gap = max(0., target-choice.forecast.next_soc)
        spare = max(0., choice.action.farm_frac-.25)*state.farm
        return min(gap/.95, spare, state.critical*min(1.,score/.15))

    def _scenarios(self, p):
        dark = [(0. if j else pv,*loads)
                for j,(pv,*loads) in enumerate(self.profiles[0])]
        for weight,onset,kw,duration in self.branches(p):
            normal = onset == 24
            for profile in self.profiles:
                yield (weight*(1 if normal else .8)/len(self.profiles), profile,
                       30 if normal else onset, kw, 0 if normal else duration)
            if not normal:
                yield .2*weight,dark,onset,kw,duration

    def _score(self, state, options):
        # Stress initial deliverable energy once. Never edit the plant state.
        return super()._score(replace(state,soc=state.soc*self.capacity),options)


class UncalibratedMPC(PhysicsMPC):
    """Ablation using the same policy with the original profile and nominal SOC."""
    calibrated = False


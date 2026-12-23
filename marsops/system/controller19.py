"""M19. Condition reserve sizing on the last four contiguous sensor samples."""
from .calibration19 import calibrated
from .controller18 import PhysicsMPC


class AdaptiveMPC(PhysicsMPC):
    def __init__(self,*args,exposure_hours=None,**kwargs):
        super().__init__(*args,**kwargs)
        if exposure_hours is not None and (type(exposure_hours) is not int or exposure_hours < 1):
            raise ValueError("invalid exposure window")
        self.exposure_hours = exposure_hours
        self.risk_history = []
        self.posterior = None

    def decide(self,state,health):
        self.reading = self.sensor
        self.posterior = None
        choice = super().decide(state,health)
        p = self.audit['failure_probability']
        if p is None:
            self.risk_history.clear()
        elif self.posterior is None:
            self._update(p)
        self.audit.update(calibrated_probability=self.posterior)
        return choice

    def _update(self,p):
        self.risk_history = (self.risk_history+[(p,self.reading)])[-4:]
        self.posterior = calibrated(self.risk_history)

    def _reserve_request(self,state,choice,score,extra):
        if not self.model.enabled:
            return extra
        p = self.audit['failure_probability']
        self._update(p)
        # Only use a finite hazard horizon if explicitly specified by the plant.
        # Current telemetry excludes a current failure. No future exposure
        # remains on the last tick of a bounded disturbance process.
        if (self.exposure_hours is not None and self.restored is not None
                and state.hour-self.restored+1 >= self.exposure_hours):
            return 0.
        # Above the nominal target retain the original M18 evidence gate.
        # An isolated moderate alert alone cannot initiate a new top-up.
        if extra <= 1e-8 and not self.previous_alert and p < .95:
            return 0.
        # Preserve M17's nominal request even when M18 lacks corroboration.
        # Reprice expected yield and false-alert cost at the updated risk.
        adjusted_score = score + (.95**2+.30)*(self.posterior-p)
        physics = self._physics_request(state,choice,max(score,adjusted_score))
        return max(extra,physics)

    def _scenarios(self,p):
        yield from super()._scenarios(self.posterior)


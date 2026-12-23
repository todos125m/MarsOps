"""M13. Consume at most one current sensor reading, never a fault schedule."""
import json
from pathlib import Path

from .predict13 import Forecaster
from .resilience import AdvisoryDust


def load_model():
    return json.loads(Path('evidence/m13/model.json').read_text(encoding='utf-8-sig'))


class Predictive(AdvisoryDust):
    def __init__(self,base,archive,run=None,*,enabled=False,model=None):
        super().__init__(base,archive,run,enabled=enabled)
        self.parameters = load_model() if model is None else model
        self.sensor = None
        self.predictor13 = None
        self.alert = False

    def feed(self, reading):
        if self.sensor is not None:
            raise ValueError('one reading per tick')
        self.sensor = tuple(reading)

    def _warning(self, health):
        return self.alert

    def decide(self,state,health):
        if state.hour != self.predictor._hour:
            raise ValueError('clock')
        reading,self.sensor = self.sensor,None
        probability,self.alert = None,False
        in_window = self.elapsed or (self.restored is not None and state.hour-self.restored<24)
        if reading is None or state.nuclear < 19.99 or not in_window:
            self.predictor13 = None
        else:
            if self.predictor13 is None:
                self.predictor13 = Forecaster(self.parameters)
            probability,self.alert = self.predictor13.observe(reading)
        choice = super().decide(state,health)
        self.audit.update(failure_probability=probability,predicted_alert=self.alert)
        return choice


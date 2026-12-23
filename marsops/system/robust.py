"""M08.10–12. Conditional repair-time estimates and reserve-aware dispatch."""

from dataclasses import dataclass
from math import ceil

from .adaptive import Controller
from .autonomy import Action, Choice
from .failure import Predictor
from .prediction import World
from .safety import Shield


@dataclass(frozen=True)
class Model:
    durations: tuple
    quantile: float
    buffer: float

    def __post_init__(self):
        if not self.durations or any(type(d) != int or d <= 0 for d in self.durations):
            raise ValueError("invalid completed durations")
        if not 0 < self.quantile <= 1 or not 0 <= self.buffer <= 24:
            raise ValueError("invalid policy")

    def remaining(self, elapsed):
        if type(elapsed) != int or elapsed < 0:
            raise ValueError("elapsed")
        times = sorted(d - elapsed for d in self.durations if d > elapsed)
        return times[ceil(self.quantile * len(times)) - 1] if times else 24


class Robust(Controller):
    def __init__(self, model):
        self.model = model
        self.world = World()
        self.shield = Shield()
        self.predictor = Predictor()
        self.elapsed = 0
        self.audit = {}

    def decide(self, state, health):
        if state.hour != self.predictor._hour or state.soc > 240:
            raise ValueError("state")
        risks = self.predictor.observe(state.hour, health)
        self.world.observe(state)
        impaired = state.nuclear < 19.99
        hours = self.model.remaining(self.elapsed) if impaired else 0
        self.elapsed = self.elapsed + 1 if impaired else 0
        u = Action()
        n = 1
        if impaired:
            # Robust against no PV and half PV. Limit battery draw to cover
            # residual demand through the conditional duration plus reserve.
            need = state.critical + state.recovery
            floor = self.model.buffer * state.critical
            allowed = max(0.0, state.soc * 0.95 - floor) / hours
            free = state.nuclear - need
            cap = max(
                0.0, min(free + allowed, free + state.solar * 0.5 + allowed * 0.85)
            )
            if cap < state.farm + state.isru:
                actions = [
                    Action(f, i)
                    for f in (0.0, 0.25, 0.5, 0.75, 1.0)
                    for i in (0.0, 0.5, 1.0)
                    if f * state.farm + i * state.isru <= cap + 1e-10
                ]
                n = len(actions)
                food = 1 + max(0.0, 1 - state.food / 200) * 4 + risks["farm"]
                ice = 1 + max(0.0, 1 - state.water / 200) * 5 + risks["isru"]
                u = max(
                    actions,
                    key=lambda a: (
                        a.farm_frac * state.farm * food
                        + a.isru_frac * state.isru * ice,
                        a.isru_frac,
                        a.farm_frac,
                    ),
                )
        proposal = Choice(
            u, self.world.forecast(u), "duration_budget" if impaired else "normal", n
        )
        final = self.shield.verify(state, proposal, self.world, restrict=impaired)
        self.audit = dict(
            risk=max(risks.values()),
            prior=hours,
            neighbors="duration" if impaired else "",
            veto=int(final.action != u),
            proposed=proposal.reason,
            advance=int(bool(self.predictor.warnings)),
        )
        return final

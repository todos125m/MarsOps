"""Observe, recall, propose, verify and keep the final decision auditable."""

from .failure import Predictor
from .multi import Multi
from .safety import Shield


class Controller:
    def __init__(self, memory):
        self.memory = memory
        self.predictor = Predictor()
        self.planner = Multi()
        self.shield = Shield()
        self.audit = {}

    def decide(self, state, health):
        risks = self.predictor.observe(state.hour, health)
        prior, keys = self.memory.recall(state)
        p = self.planner.propose(state, risks, prior)
        final = self.shield.verify(state, p, self.planner.world)
        self.audit = dict(
            risk=max(risks.values()),
            prior=prior,
            neighbors="|".join(keys),
            veto=int(final.action != p.action),
            proposed=p.reason,
            advance=int(bool(self.predictor.warnings)),
        )
        return final

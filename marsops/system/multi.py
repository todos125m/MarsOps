"""M08.6. Prioritize critical service, then balance four resource objectives."""

from collections.abc import Mapping

from marsops.system.autonomy import Action, Choice, State
from marsops.system.faults import ASSETS
from marsops.system.prediction import World

FULL = Action()


def _shortfall(level, target):
    return max(0.0, 1 - level / target) if target > 0 else 0.0


class Multi:
    def __init__(self):
        self.world = World()
        self.last_costs = {}

    def propose(self, state: State, risks, experience) -> Choice:
        if (
            not isinstance(risks, Mapping)
            or set(risks) != set(ASSETS)
            or any(
                type(v) not in (int, float) or not 0 <= v <= 1
                for v in (*risks.values(), experience)
            )
        ):
            raise ValueError("expected asset risks and memory severity in [0,1]")
        self.world.observe(state)
        energy_risk = max(risks["nuclear"], experience)
        scale = 0.65 - 0.35 * energy_risk
        reserve = min(state.soc, (10 + 10 * energy_risk) * state.critical)
        oxygen = 0.8964 * state.alive * (1 + max(risks["ogs"], risks["scrubber"]))
        water = 5 * state.alive * (1 + max(risks["recycler"], risks["isru"]))
        food = 30 * 1.064 * state.alive * (1 + risks["farm"])
        base = self.world.forecast(FULL, solar_scale=scale)
        # World predicts food withdrawals only. Weight farm continuity by
        # remaining food instead of crediting a harvest before it occurs.
        scarcity = _shortfall(base.end_food, food)
        oxygen_need = _shortfall(base.min_o2, oxygen)
        water_need = _shortfall(base.end_water, water)

        def costs(a, p):
            return dict(
                power=12 * _shortfall(p.min_soc, reserve),
                oxygen=10 * _shortfall(p.min_o2, oxygen),
                water=6 * _shortfall(p.end_water, water),
                food=(0.30 + 1.50 * scarcity) * (1 - a.farm_frac),
                local=(0.12 + water_need + oxygen_need) * (1 - a.isru_frac),
                service=0.25
                * p.curtailed_kwh
                / max(1.0, 24 * (state.recovery + state.isru + state.farm)),
            )

        def choice(a, reason, count):
            return Choice(a, self.world.forecast(a), reason, count)

        # Every term is nonnegative. At zero loss no alternative can improve.
        self.last_costs = costs(FULL, base)
        if base.unmet_kwh < 1e-8 and sum(self.last_costs.values()) < 1e-8:
            return choice(FULL, "multi_margin", 1)
        options = []
        for f in (1.0, 0.75, 0.5, 0.25, 0.0) if state.farm else (1.0,):
            for i in (1.0, 0.5, 0.0) if state.isru else (1.0,):
                a = Action(f, i)
                p = base if a == FULL else self.world.forecast(a, solar_scale=scale)
                terms = costs(a, p)
                key = (round(p.unmet_kwh, 7), sum(terms.values()), -p.next_soc, -i, -f)
                options.append((key, a, terms))
        rank, winner, self.last_costs = min(options, key=lambda row: row[0])
        if rank[0] > 0:
            reason = "multi_deficit"
        elif winner == FULL:
            reason = "multi_review"
        elif winner.farm_frac > winner.isru_frac:
            reason = "multi_keep_farm"
        elif winner.farm_frac < winner.isru_frac:
            reason = "multi_keep_isru"
        else:
            reason = "multi_conserve"
        return choice(winner, reason, len(options))

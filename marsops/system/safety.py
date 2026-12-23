"""M08.7 dispatch monitor for the simulator. No control of real hardware."""

from marsops.system.autonomy import Action, Choice, State
from marsops.system.prediction import World


def _risk(s, action, f):
    # Current telemetry is immutable. A fallback can limit further damage,
    # but cannot retroactively repair a measured gas excursion.
    limits = {
        "recovery_disabled": float(action.recovery_frac != 1),
        "no_crew": float(s.alive == 0),
        "pio2": float(not 145 <= s.pio2 <= 155),
        "ppco2": float(s.ppco2 > 3),
        "critical": f.unmet_kwh,
        "oxygen": 0.8964 * s.alive - f.min_o2,
        "water": 5 * s.alive - f.end_water,
        "food": 0.266 * 24 * s.alive / 6 - f.end_food,
        "soc": min(s.soc, 4 * s.critical) - f.min_soc,
    }
    score = tuple(round(max(0.0, x), 8) for x in limits.values())
    flags = "+".join(k for k, v in zip(limits, score) if v)
    return score, flags


class Shield:
    """Rescore each command using current observed World, never its claimed forecast."""

    def __init__(self):
        self.checks = self.vetoes = self.infeasible = 0
        self.last_reason = ""

    def verify(
        self, state: State, choice: Choice, world: World, *, restrict=False
    ) -> Choice:
        if (
            not isinstance(state, State)
            or state.alive > 6
            or not isinstance(world, World)
        ):
            raise ValueError("state/world mismatch")
        if not world._history or world._history[-1] != state:
            raise ValueError("shield requires current observation")
        if not isinstance(choice, Choice) or not isinstance(choice.action, Action):
            raise ValueError("invalid command")
        proposed = choice.action

        def assess(a):
            p = world.forecast(a, solar_scale=0.5)
            score, flags = _risk(state, a, p)
            return (
                *score,
                round(p.curtailed_kwh, 8),
                -a.isru_frac,
                -a.farm_frac,
            ), flags

        score, flags = assess(proposed)
        winner = proposed
        count = 1
        status = "pass"
        explanation = choice.reason if isinstance(choice.reason, str) else "reviewed"
        if flags:
            plans = {proposed: (score, flags)}
            for farm in (0.0, 0.5, 1.0):
                for isru in (0.0, 0.5, 1.0):
                    a = Action(farm, isru)
                    if restrict and (
                        farm > proposed.farm_frac or isru > proposed.isru_frac
                    ):
                        continue
                    if a not in plans:
                        plans[a] = assess(a)
            count = len(plans)
            winner = min(plans, key=lambda a: plans[a][0])
            remaining = plans[winner][1]
            status = "infeasible" if remaining else "veto"
            explanation = flags + ("->" + remaining if remaining else "")
        result = Choice(
            winner, world.forecast(winner), status + ":" + explanation, count
        )
        self.checks += 1
        self.vetoes += bool(flags)
        self.infeasible += status == "infeasible"
        self.last_reason = result.reason
        return result

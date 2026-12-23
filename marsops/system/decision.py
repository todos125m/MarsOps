"""M08. Receding-horizon dispatch with a conservative solar sensitivity case."""

from marsops.system.autonomy import Action, Choice, State
from marsops.system.prediction import World

FULL = Action()
LEVELS = (1.0, 0.75, 0.5, 0.25, 0.0)
EPS = 1e-8


class Agent:
    """One observation per hour. Candidate forecasts hold an action for a day."""

    def __init__(self):
        self.world = World()

    def decide(self, state: State) -> Choice:
        self.world.observe(state)
        base = self.world.forecast(FULL)
        # Aim for ten critical hours. When already below target, avoid
        # worsening the opening charge where a feasible alternative exists.
        buffer = min(state.soc, 10 * state.critical)
        oxygen = state.alive * 0.8964
        water = state.alive * 5.0
        stress = self.world.forecast(FULL, solar_scale=0.6)
        if (
            stress.min_soc >= buffer
            and stress.unmet_kwh < EPS
            and stress.min_o2 >= oxygen
            and stress.end_water >= water
            and stress.curtailed_kwh < EPS
        ):
            return Choice(FULL, base, "full_margin", 1)

        # Only the forecast sees a low-sun perturbation. Never change current telemetry.
        def score(action):
            pred = (
                stress
                if action == FULL
                else self.world.forecast(action, solar_scale=0.6)
            )
            # Round tiny energy errors so they cannot dominate tie-breaking.
            risk = (
                round(pred.unmet_kwh, 7),
                round(max(0.0, oxygen - pred.min_o2), 7),
                round(max(0.0, water - pred.end_water), 7),
                round(max(0.0, buffer - pred.min_soc), 7),
            )
            return (
                *risk,
                round(pred.curtailed_kwh, 7),
                -action.isru_frac,
                -action.farm_frac,
            )

        # A zero current demand may recur during the projection. Keep those
        # fractions enabled rather than letting an idle asset bias the choice.
        actions = [
            Action(f, i)
            for f in (LEVELS if state.farm else (1.0,))
            for i in ((1.0, 0.5, 0.0) if state.isru else (1.0,))
        ]
        winner = min(actions, key=score)
        pred = base if winner == FULL else self.world.forecast(winner)
        if pred.unmet_kwh > EPS:
            reason = "critical_deficit_forecast"
        elif pred.min_o2 < oxygen or pred.end_water < water:
            reason = "low_inventory_forecast"
        elif winner != FULL:
            reason = "preserve_energy"
        else:
            reason = "full_after_review"
        return Choice(winner, pred, reason, len(actions))

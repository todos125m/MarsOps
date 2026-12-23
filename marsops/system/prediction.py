"""M08 receding resource projection from pre-dispatch observations only."""

from collections import deque
from math import ceil, fsum, isfinite

from marsops.system.autonomy import Action, Forecast, State
from marsops.system.environment import SOL_HOURS


class World:
    def __init__(self):
        self._history = deque(maxlen=26)
        self._profile = []

    def observe(self, state: State):
        if (
            not isinstance(state, State)
            or state.hour != (self._history[-1].hour + 1 if self._history else 0)
            or state.soc > 240
        ):
            raise ValueError("invalid state sequence or SOC")
        self._history.append(state)
        self._profile.clear()

    def _project(self, horizon):
        s = self._history[-1]
        for j in range(len(self._profile), horizon):
            if j == 0:
                solar = s.solar
                loads = s
            else:
                lag = ceil(j / SOL_HOURS) * SOL_HOURS - j
                n = int(lag)
                solar = 0.0
                if n + 2 <= len(self._history):
                    a, b = self._history[-1 - n], self._history[-2 - n]
                    solar = a.solar + (b.solar - a.solar) * (lag - n)
                    prev_tau = a.tau + (b.tau - a.tau) * (lag - n)
                    solar *= min(1.0, (1 + prev_tau) / (1 + s.tau))
                loads = self._history[-1 - (-j % 24)] if len(self._history) >= 24 else s
            self._profile.append(
                (solar, loads.critical, loads.recovery, loads.farm, s.isru)
            )

    def forecast(self, action: Action, horizon=24, solar_scale=1.0) -> Forecast:
        if (
            not self._history
            or not isinstance(action, Action)
            or type(horizon) is not int
            or not 1 <= horizon <= 720
        ):
            raise ValueError("invalid action or horizon, or no observations")
        if (
            type(solar_scale) not in (int, float)
            or not isfinite(solar_scale)
            or solar_scale < 0
        ):
            raise ValueError("invalid solar scale")
        s = self._history[-1]
        self._project(horizon)
        soc = minimum = s.soc
        water = s.water
        oxygen = low = s.working + s.reserve
        unmet = curtailed = 0.0
        crew = s.alive / 6.0
        for j in range(horizon):
            pv, critical, recovery, farm, isru = self._profile[j]
            available = s.nuclear + (pv * solar_scale if j else pv)
            rq = recovery * action.recovery_frac
            iq = isru * action.isru_frac
            fq = farm * action.farm_frac
            gap = fsum((critical, rq, iq + fq)) - available
            soc -= soc * 0.0001
            if gap > 0:
                delivered = min(gap, 30.0, soc * 0.95)
                soc -= min(soc, delivered / 0.95)
                available += delivered
            c = min(available, critical)
            available -= c
            r = min(available, rq)
            available -= r
            minor = min(available, iq + fq)
            available -= minor
            if gap < 0:
                soc = min(
                    240.0, soc + 0.95 * min(available, 30.0, (240.0 - soc) / 0.95)
                )
            if j == 0:
                first = soc
            minimum = min(minimum, soc)
            unmet += critical - c
            curtailed += max(0.0, recovery + farm + isru - r - minor)
            local = min(iq, minor)
            made = min(0.36, water / 1.126, max(0.0, r - 0.62 * crew) / 16)
            oxygen = max(0.0, oxygen + made + 0.02 * min(0.3, local) - 0.2241 * crew)
            low = min(low, oxygen)
            recycled = min(1.0, r / recovery) if recovery else 0.0
            water = max(
                0.0,
                water
                - 1.10 * crew
                + 1.12 * crew * recycled
                - 1.126 * made
                + 0.29 * max(0.0, local - 0.3),
            )
        return Forecast(
            minimum,
            unmet,
            water,
            max(0.0, s.food - 0.266 * crew * horizon),
            low,
            first,
            curtailed,
        )

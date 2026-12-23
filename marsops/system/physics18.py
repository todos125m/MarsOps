"""Planning-only, site-separated stress adjustments from the M17 calibrations."""
import json
from dataclasses import dataclass
from functools import lru_cache
from math import degrees, floor, isfinite, tau
from pathlib import Path

from .autonomy import State
from .battery17 import UsableEnergy
from .dust17 import forecast as optical_depth
from .environment import Environment, PERIHELION, SOL_HOURS, YEAR_HOURS, _center
from .weather17 import VikingEnvironment

_ROOT = Path(__file__).resolve().parents[2] / 'evidence' / 'physics17'
# Frozen training coefficients from cells 02/03. No held-out CSV is read here.
_CELL = UsableEnergy(18.270175959367947, .22433250564334087, .5, 7.5)
SITES = ('generic', 'VL2', 'Opportunity')


@dataclass(frozen=True)
class Adjustments:
    pv_factor: tuple[float, ...]
    critical_delta: tuple[float, ...]
    capacity_factor: float


@lru_cache(maxsize=2)
def _model(name):
    return json.loads((_ROOT/name/'model.json').read_text(encoding='utf-8-sig'))


def _longitude(clock, hour):
    # Same seasonal clock as Environment._sample, with no prescribed storms.
    m = clock._m0 + tau*(hour+.5)/YEAR_HOURS
    return degrees(PERIHELION + m + _center(m)) % 360


def forecast(state, site='VL2', horizon=30, current_a=5.0, hour=None, ls0_deg=0.0):
    """Return relative PV, additive critical kW and a usable-energy multiplier.

    Hour zero in both profiles is the current measured state. Supply the
    absolute mission hour when observations use a window-relative clock.
    """
    if not isinstance(state, State) or site not in SITES:
        raise ValueError('expected a validated State and one calibration site')
    if hour is None:
        hour = state.hour
    if (type(hour) is not int or hour < 0 or type(horizon) is not int
            or not 1 <= horizon <= 720 or type(current_a) not in (float,int)
            or not isfinite(current_a) or type(ls0_deg) not in (float,int)
            or not 0 <= ls0_deg <= 360):
        raise ValueError('invalid clock, horizon, season or cell current')
    capacity = _CELL.predict(current_a) / _CELL.predict(_CELL.min_a)
    pv = [1.] * horizon
    critical = [0.] * horizon
    if site == 'VL2':
        env = VikingEnvironment(_model('weather'),ls0_deg=ls0_deg)
        # Hourly midpoint climatology. Only the heating anomaly is transferred.
        now = max(0.,20.-env._sample(hour+.5)[1])
        for j in range(1,horizon):
            later = max(0.,20.-env._sample(hour+j+.5)[1])
            critical[j] = max(-min(.75,.2*state.critical), min(.75,.012*(later-now)))
    elif site == 'Opportunity':
        clock = Environment(ls0_deg=ls0_deg)
        model = _model('dust')
        current_sol = floor((hour+.5)/SOL_HOURS)
        for j in range(1,horizon):
            age = floor((hour+j+.5)/SOL_HOURS)-current_sol
            if age < 1:
                continue
            opacity = optical_depth(_longitude(clock,hour+j), state.tau, age, model)
            # Relative to persistence, preserving the caller's night-time zeros.
            ratio = (1.+.6*state.tau)/(1.+.6*opacity)
            pv[j] = max(.75,min(1.25,ratio))
    return Adjustments(tuple(pv),tuple(critical),capacity)


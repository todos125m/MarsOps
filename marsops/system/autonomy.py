"""M08 decisions observe pre-dispatch data only. Units per one-hour tick."""

from dataclasses import dataclass, fields
from math import isfinite


@dataclass(frozen=True, slots=True)
class Record:
    def __post_init__(self):
        for f in fields(self):
            x = getattr(self, f.name)
            if type(x) not in (int, float) or not isfinite(x) or x < 0:
                raise ValueError(f.name)
            if f.name.endswith("_frac") and x > 1:
                raise ValueError(f.name)
            if f.name in ("hour", "alive") and type(x) != int:
                raise ValueError(f.name)


@dataclass(frozen=True, slots=True)
class State(Record):
    hour: int
    alive: int
    soc: float
    nuclear: float
    solar: float
    critical: float
    recovery: float
    farm: float
    isru: float
    water: float
    food: float
    working: float
    reserve: float
    pio2: float
    ppco2: float
    tau: float


@dataclass(frozen=True, slots=True)
class Action(Record):
    farm_frac: float = 1.0
    isru_frac: float = 1.0
    recovery_frac: float = 1.0


@dataclass(frozen=True, slots=True)
class Forecast(Record):
    min_soc: float
    unmet_kwh: float
    end_water: float
    end_food: float
    min_o2: float
    next_soc: float
    curtailed_kwh: float


@dataclass(frozen=True, slots=True)
class Choice:
    action: Action
    forecast: Forecast
    reason: str
    candidates: int

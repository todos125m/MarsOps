"""MarsOps synchronous exchange v1. All quantities are per one Earth hour."""

from dataclasses import dataclass, fields
from math import isfinite

VERSION = "1.0"


@dataclass(frozen=True, slots=True)
class Packet:
    hour: int  # zero based

    def __post_init__(self):
        if type(self.hour) is not int or self.hour < 0:
            raise ValueError("invalid clock")
        for f in fields(self):
            x = getattr(self, f.name)
            if (
                type(x) not in (int, float)
                or not isfinite(x)
                or (x < 0 and f.name != "temp_c")
            ):
                raise ValueError(f.name)
            if f.name.endswith("_frac") and x > 1:
                raise ValueError(f.name)


@dataclass(frozen=True, slots=True)
class Weather(Packet):
    solar_w_m2: float  # horizontal surface irradiance AFTER atmospheric attenuation
    temp_c: float
    pressure_pa: float
    tau: float
    dust_loss_frac: float  # PV surface loss only


@dataclass(frozen=True, slots=True)
class Demand(Packet):
    critical_kwh: float
    recovery_kwh: float
    farm_kwh: float


@dataclass(frozen=True, slots=True)
class Supply(Packet):
    critical_kwh: float
    recovery_kwh: float
    farm_kwh: float
    nuclear_kwh: float
    solar_kwh: float
    battery_kwh: float  # end SOC
    spill_kwh: float
    loss_kwh: float  # charge/discharge and standing losses


@dataclass(frozen=True, slots=True)
class Harvest(Packet):
    edible_kg: float  # dry harvest only
    food_kcal: float
    water_kg: float  # net withdrawal after internal recycling
    co2_kg: float  # net uptake
    o2_kg: float  # net output
    used_kwh: float


@dataclass(frozen=True, slots=True)
class Recovery(Packet):
    oxygen_kg: float
    methane_kg: float
    water_return_kg: float  # processed wastewater plus Sabatier
    water_taken_kg: float  # electrolysis
    used_kwh: float


def sync(hour, *packets):
    if any(not isinstance(p, Packet) or p.hour != hour for p in packets):
        raise ValueError("clock mismatch")

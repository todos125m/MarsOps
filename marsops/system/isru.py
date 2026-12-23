"""M05 hourly ISRU resource budgets. Research scenario, not device performance."""

from dataclasses import dataclass
from math import isfinite

from marsops.system.contract import Packet, Weather, sync


@dataclass(frozen=True, slots=True)
class Yield(Packet):
    water_kg: float
    oxygen_kg: float
    used_kwh: float
    ice_taken_kg: float
    water_loss_kg: float
    atmospheric_co2_kg: float
    exhaust_kg: float


def _check(x):
    if type(x) not in (int, float) or not isfinite(x) or x < 0:
        raise ValueError("expected finite nonnegative number")


class ISRU:
    """Continuous potential with finite assumed feedstock, oxygen priority."""

    def __init__(self, *, ice_kg=2000.0):
        _check(ice_kg)
        self.ice_kg = ice_kg
        self._hour = 0
        self._startup_kwh = 0.6

    def _plan(self, hour, weather):
        if (
            type(hour) is not int
            or hour != self._hour
            or not isinstance(weather, Weather)
        ):
            raise ValueError("wrong hour or weather")
        sync(hour, weather)
        oxygen = 0.30 if weather.pressure_pa > 0 else 0.0
        dust = min(1.0, max(0.0, (weather.tau - 0.6) / 7.9))
        # kWh per kg of ice withdrawn, lumped extraction and supply
        specific = 3.0 + max(0.0, -55 - weather.temp_c) * 0.01
        water = min(0.70 * (1 - 0.5 * dust), self.ice_kg * specific)
        return oxygen, water, specific

    def request(self, hour: int, weather: Weather) -> float:
        air, ice, _ = self._plan(hour, weather)
        return air + ice

    def step(
        self, hour: int, weather: Weather, energy_kwh: float, availability: float = 1.0
    ) -> Yield:
        air, ice, specific = self._plan(hour, weather)
        _check(energy_kwh)
        _check(availability)
        if availability > 1:
            raise ValueError("invalid availability")
        gas_power = min(air * availability, energy_kwh)
        ice_power = min(ice * availability, energy_kwh - gas_power)
        processed = min(self.ice_kg, ice_power / specific)
        warmup = min(gas_power, self._startup_kwh)
        remaining = self._startup_kwh - warmup if gas_power else 0.6
        oxygen = 0.020 * (gas_power - warmup) * min(1.0, weather.pressure_pa / 635.0)
        air_taken = oxygen * 88 / 32
        water = processed * 0.90
        out = Yield(
            hour,
            water,
            oxygen,
            gas_power + ice_power,
            processed,
            processed - water,
            air_taken,
            air_taken - oxygen,
        )
        self.ice_kg -= processed
        self._startup_kwh = remaining
        self._hour += 1
        return out

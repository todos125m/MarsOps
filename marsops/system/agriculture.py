"""M04. Hourly, closed-chamber wheat accounting. See docs/agriculture.md."""

from math import isfinite

from marsops.system.contract import Harvest, Weather, sync

# NASA BPC pooled wheat observations and mixed-crop net gas coefficients.
DRY_PER_M2_DAY = 236 / (20 * 417)
GRAIN_FRAC = 71 / 236
CO2_PER_DRY = 739 / 481
O2_PER_DRY = 540 / 481
BOUND_WATER = 1 + O2_PER_DRY - CO2_PER_DRY
GROSS_WATER = 33427 / 236
CYCLE_DAYS = 81
LIGHT_H = 20
LIGHT_KW_M2 = 700 / 2.5 / 1000
BASE_KW_M2 = 0.050
USABLE = 0.92
KCAL_KG = 3400


def _check(x):
    if type(x) not in (float, int) or not isfinite(x) or x < 0:
        raise ValueError("invalid farm resource")


class Farm:
    """Three staggered beds. Harvest packets report usable dry grain only."""

    def __init__(self, area_m2=30.0, reclaim_frac=0.99):
        _check(area_m2)
        _check(reclaim_frac)
        if reclaim_frac > 1:
            raise ValueError("invalid reclamation fraction")
        self.area_m2 = area_m2
        self.reclaim_frac = reclaim_frac
        self.hour = 0
        self.biomass = [0.0] * 3
        self.waste_kg = 0.0
        self.harvest_count = 0
        self.failed_beds = 0

    def _active(self):
        return min(3, 1 + self.hour // (27 * 24))

    def request(self, hour: int, weather: Weather) -> float:
        if (
            type(hour) is not int
            or hour != self.hour
            or not isinstance(weather, Weather)
        ):
            raise ValueError("farm clock or weather")
        sync(hour, weather)
        lamps = LIGHT_KW_M2 if hour % 24 < LIGHT_H else 0.0
        return (self.area_m2 / 3) * self._active() * (lamps + BASE_KW_M2)

    def step(
        self, weather: Weather, energy_kwh: float, water_kg: float, co2_kg: float
    ) -> Harvest:
        for x in (energy_kwh, water_kg, co2_kg):
            _check(x)
        h = self.hour
        request = self.request(h, weather)
        n = self._active()
        base = BASE_KW_M2 * (self.area_m2 / 3) * n
        # The dark interval contributes no net growth. Dark respiration is
        # already in the cycle-averaged coefficients. Auxiliary power runs 24 h.
        potential = DRY_PER_M2_DAY * (self.area_m2 / 3) * n / LIGHT_H
        water_cost = BOUND_WATER + (GROSS_WATER - BOUND_WATER) * (1 - self.reclaim_frac)
        light = request - base
        if h % 24 < LIGHT_H and light > 0 and potential > 0:
            dry = min(
                potential,
                potential * (max(0.0, min(request, energy_kwh) - base) / light),
                water_kg / water_cost,
                co2_kg / CO2_PER_DRY,
            )
            used = min(energy_kwh, request, base + light * (dry / potential))
        else:
            dry = 0.0
            used = min(energy_kwh, request)
        edible = 0.0
        for i in range(n):
            self.biomass[i] += dry / n
            age = h + 1 - i * 27 * 24
            if age % (24 * CYCLE_DAYS) == 0 and self.area_m2:
                target = CYCLE_DAYS * DRY_PER_M2_DAY * (self.area_m2 / 3)
                # Failed stands are discarded. No unearned calories on restart.
                if self.biomass[i] >= 0.5 * target:
                    grain = self.biomass[i] * GRAIN_FRAC * USABLE
                    edible += grain
                    self.harvest_count += 1
                else:
                    grain = 0.0
                    self.failed_beds += 1
                self.waste_kg += self.biomass[i] - grain
                self.biomass[i] = 0.0
        packet = Harvest(
            h,
            edible,
            edible * KCAL_KG,
            min(water_kg, dry * water_cost),
            min(co2_kg, dry * CO2_PER_DRY),
            dry * O2_PER_DRY,
            used,
        )
        self.hour += 1
        return packet

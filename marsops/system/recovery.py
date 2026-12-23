"""M01.4 finite throughput mass ledger. All flows are kg per Earth hour."""

from math import isfinite

from .contract import Recovery

H2, O2, C = 0.002016, 0.031998, 0.012011  # kg/mol
WATER, CO2, CH4 = H2 + O2 / 2, C + O2, C + 2 * H2


def check(*values):
    if any(type(x) not in (int, float) or not isfinite(x) or x < 0 for x in values):
        raise ValueError("expected nonnegative finite quantities")


class Loop:
    def __init__(
        self,
        *,
        yield_frac=0.98,
        sabatier=True,
        max_o2=0.36,
        max_dirty=2.0,
        max_co2=0.22,
        electrolysis=16.0,
        processor=0.35,
        reduction=1.2,
        h2_capacity=0.5,
    ):
        check(
            yield_frac,
            max_o2,
            max_dirty,
            max_co2,
            electrolysis,
            processor,
            reduction,
            h2_capacity,
        )
        if (
            yield_frac > 1
            or min(electrolysis, processor, reduction) <= 0
            or type(sabatier) != bool
        ):
            raise ValueError("invalid process parameters")
        self.yield_frac = yield_frac
        self.max_o2 = max_o2
        self.max_dirty = max_dirty
        self.max_co2 = max_co2 if sabatier else 0
        self.electrolysis = electrolysis
        self.processor = processor
        self.reduction = reduction
        self.h2_capacity = h2_capacity
        self.hour = 0
        self.h2 = self.dirty = self.brine = self.h2_vent = self.co2_used = (
            self.processed
        ) = self.sab_water = 0.0

    def request(self, hour, oxygen_kg, dirty_kg):
        if type(hour) != int or hour != self.hour:
            raise ValueError("clock mismatch")
        check(oxygen_kg, dirty_kg)
        o = min(self.max_o2, oxygen_kg)
        h = self.h2 + o * 2 * H2 / O2
        return (
            o * self.electrolysis
            + min(self.max_dirty, self.dirty + dirty_kg) * self.processor
            + min(self.max_co2, h * CO2 / (4 * H2)) * self.reduction
        )

    def step(self, hour, oxygen_kg, dirty_kg, co2_kg, water_kg, energy_kwh):
        self.request(hour, oxygen_kg, dirty_kg)
        check(co2_kg, water_kg, energy_kwh)
        o = min(
            oxygen_kg,
            self.max_o2,
            energy_kwh / self.electrolysis,
            water_kg * O2 / (2 * WATER),
        )
        h = self.h2 + o * 2 * H2 / O2
        used = o * self.electrolysis
        treated = min(
            self.max_dirty,
            self.dirty + dirty_kg,
            max(0, energy_kwh - used) / self.processor,
        )
        used += treated * self.processor
        co2 = min(
            self.max_co2,
            co2_kg,
            h * CO2 / (4 * H2),
            max(0, energy_kwh - used) / self.reduction,
        )
        used += co2 * self.reduction
        h = max(0, h - 4 * H2 * co2 / CO2)
        sab_water = co2 * 2 * WATER / CO2
        packet = Recovery(
            hour,
            o,
            co2 * CH4 / CO2,
            treated * self.yield_frac + sab_water,
            o * 2 * WATER / O2,
            used,
        )
        self.h2_vent = max(0, h - self.h2_capacity)
        self.h2 = min(h, self.h2_capacity)
        self.co2_used = co2
        self.sab_water = sab_water
        self.processed = treated
        self.brine = treated * (1 - self.yield_frac)
        self.dirty = self.dirty + dirty_kg - treated
        self.hour += 1
        return packet

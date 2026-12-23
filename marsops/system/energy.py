"""M02. Electrical dispatch on a single bus over one-hour intervals."""

from math import fsum, isclose, isfinite

from marsops.system.contract import Demand, Supply, Weather, sync


class Grid:
    """Net electrical generation and usable storage. Nuclear outages are [start,end)."""

    def __init__(
        self,
        *,
        nuclear_kw=20.0,
        pv_area_m2=180.0,
        capacity_kwh=240.0,
        initial_kwh=None,
        outages=(),
        pv_efficiency=0.22,
        charge_kw=30.0,
        discharge_kw=30.0,
        charge_efficiency=0.95,
        discharge_efficiency=0.95,
        standing_loss_frac=0.0001,
    ):
        for v in (
            nuclear_kw,
            pv_area_m2,
            capacity_kwh,
            pv_efficiency,
            charge_kw,
            discharge_kw,
            charge_efficiency,
            discharge_efficiency,
            standing_loss_frac,
        ):
            if type(v) not in (float, int) or not isfinite(v) or v < 0:
                raise ValueError("Invalid grid parameter")
        if not (
            0 < charge_efficiency <= 1
            and 0 < discharge_efficiency <= 1
            and pv_efficiency <= 1
            and standing_loss_frac <= 1
        ):
            raise ValueError("Invalid grid fraction")
        if initial_kwh is None:
            initial_kwh = 0.8 * capacity_kwh
        if (
            type(initial_kwh) not in (float, int)
            or not 0 <= initial_kwh <= capacity_kwh
        ):
            raise ValueError("Invalid starting charge")
        windows = []
        for start, end in outages:
            if type(start) is not int or type(end) is not int or not 0 <= start < end:
                raise ValueError("Invalid outage window")
            windows.append((start, end))
        self.outages = tuple(windows)
        self.nuclear_kw = nuclear_kw
        self.pv_area_m2 = pv_area_m2
        self.pv_efficiency = pv_efficiency
        self.capacity_kwh = capacity_kwh
        self.battery_kwh = initial_kwh
        self.charge_kw = charge_kw
        self.discharge_kw = discharge_kw
        self.charge_efficiency = charge_efficiency
        self.discharge_efficiency = discharge_efficiency
        self.standing_loss_frac = standing_loss_frac
        self.hour = 0

    def step(self, weather: Weather, demand: Demand) -> Supply:
        if not isinstance(weather, Weather) or not isinstance(demand, Demand):
            raise TypeError("Expected Weather, Demand")
        h = self.hour
        sync(h, weather, demand)
        nuclear = 0.0 if any(a <= h < b for a, b in self.outages) else self.nuclear_kw
        solar = (
            weather.solar_w_m2
            / 1000
            * self.pv_area_m2
            * self.pv_efficiency
            * (1 - weather.dust_loss_frac)
        )
        available = nuclear + solar
        before = self.battery_kwh
        loss = before * self.standing_loss_frac
        stored = before - loss
        loads = (demand.critical_kwh, demand.recovery_kwh, demand.farm_kwh)
        deficit = fsum(loads) - available
        if deficit > 0:
            delivered = min(
                deficit, self.discharge_kw, stored * self.discharge_efficiency
            )
            withdrawal = min(stored, delivered / self.discharge_efficiency)
            loss += max(0, withdrawal - delivered)
            stored -= withdrawal
            available += delivered
        grants = []
        for load in loads:
            grant = min(available, load)
            grants.append(grant)
            available -= grant
        if deficit < 0:
            charge = min(
                available,
                self.charge_kw,
                (self.capacity_kwh - stored) / self.charge_efficiency,
            )
            stored = min(self.capacity_kwh, stored + charge * self.charge_efficiency)
            loss += charge * (1 - self.charge_efficiency)
            available -= charge
        packet = Supply(h, *grants, nuclear, solar, stored, available, loss)
        if not isclose(
            fsum([before, solar, nuclear]),
            fsum([stored, available, loss, *grants]),
            abs_tol=1e-10,
            rel_tol=1e-12,
        ):
            raise ArithmeticError("Unbalanced dispatch")
        self.battery_kwh = stored
        self.hour += 1
        return packet

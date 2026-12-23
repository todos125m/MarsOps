"""One-way BioSim demand replay with synchronous resource dispatch."""

import csv
import json
from math import isfinite
from pathlib import Path

from .agriculture import Farm
from .contract import VERSION, Demand, sync
from .energy import Grid
from .environment import Environment
from .recovery import Loop

OUT = Path("evidence/system")
CASES = (
    "nominal",
    "storm",
    "blackout",
    "no_sabatier",
    "lower_recovery",
    "stock",
    "no_farm",
    "rationed",
)
HORIZONS = (90, 180, 500)
TRACE = Path("evidence/m13/stagger_long_500.csv")


def crew(path=TRACE):
    with path.open() as f:
        for i, row in enumerate(csv.DictReader(f)):
            if int(row["hour"]) != i + 1 or int(row["alive"]) != 6:
                raise ValueError("bad BioSim timeline")
            v = [
                float(row[k])
                for k in ("drink", "hygiene", "crew_o2", "crew_co2", "kcal")
            ]
            if not all(isfinite(x) and x >= 0 for x in v):
                raise ValueError("invalid demand")
            yield v[0] + v[1], v[2] * 0.031998, v[3] * 0.0440095, v[4]


def simulate(days, case, trace, writer=None):
    if case not in CASES or days not in HORIZONS or len(trace) < days * 24:
        raise ValueError("invalid experiment")
    env = Environment(
        **(
            dict(storm_start_hour=720, storm_hours=720, storm_tau=8.5)
            if case in ("storm", "blackout", "rationed")
            else {}
        )
    )
    grid = Grid(outages=((1056, 1104),) if case in ("blackout", "rationed") else ())
    farm = Farm() if case != "no_farm" else None
    loop = Loop(
        yield_frac=0.94 if case == "lower_recovery" else 0.98,
        sabatier=case != "no_sabatier",
    )
    water = initial_water = 2400.0 if case == "stock" else 8000.0
    food = initial_food = (300.0 if case == "stock" else 4000.0) * 3300
    oxygen = 180 * 0.031998
    reserve = 360 * 0.031998
    carbon = 0.0
    failed = {}
    totals = {}
    peak_mass = peak_power = 0.0
    lowest = grid.battery_kwh
    for h in range(days * 24):
        demand_water, oxygen_need, exhale, kcal = trace[h]
        w = env.step(h)
        # Issue crew water first. Collected fraction is a scenario choice.
        draw = min(water, demand_water)
        water -= draw
        dirty = 0.95 * draw
        carbon += exhale
        target = max(0, oxygen_need + 180 * 0.031998 - oxygen)
        d = Demand(
            h,
            4.5 + 0.012 * max(0, 20 - w.temp_c),
            loop.request(h, target, dirty),
            farm.request(h, w) if farm else 0.0,
        )
        # Reactive load shedding only while the main source is down.
        if case == "rationed" and 1056 <= h < 1104:
            d = Demand(h, d.critical_kwh, 0.0, 0.0)
        before = grid.battery_kwh
        power = grid.step(w, d)
        mass = loop.h2 + loop.dirty + dirty
        r = loop.step(h, target, dirty, carbon, water, power.recovery_kwh)
        sync(h, w, d, power, r)
        residual = (
            mass
            + loop.co2_used
            + r.water_taken_kg
            - (
                r.oxygen_kg
                + r.methane_kg
                + r.water_return_kg
                + loop.h2
                + loop.h2_vent
                + loop.brine
                + loop.dirty
            )
        )
        peak_mass = max(peak_mass, abs(residual))
        water += r.water_return_kg - r.water_taken_kg
        carbon -= loop.co2_used
        oxygen += r.oxygen_kg
        edible = crop_kcal = farm_water = farm_o2 = farm_co2 = farm_used = 0.0
        if farm:
            a = farm.step(w, power.farm_kwh, water, carbon)
            sync(h, a)
            edible, crop_kcal, farm_water, farm_o2, farm_co2, farm_used = (
                a.edible_kg,
                a.food_kcal,
                a.water_kg,
                a.o2_kg,
                a.co2_kg,
                a.used_kwh,
            )
            if farm_water > water + 1e-9 or farm_co2 > carbon + 1e-9:
                raise ArithmeticError("farm overdraft")
            water -= farm_water
            carbon -= farm_co2
            food += crop_kcal
            oxygen += farm_o2
        if r.used_kwh > power.recovery_kwh + 1e-9 or farm_used > power.farm_kwh + 1e-9:
            raise ArithmeticError("grant exceeded")
        dumped = (
            power.spill_kwh
            + (power.recovery_kwh - r.used_kwh)
            + (power.farm_kwh - farm_used)
        )
        energy = (
            before
            + power.solar_kwh
            + power.nuclear_kwh
            - (
                power.critical_kwh
                + r.used_kwh
                + farm_used
                + dumped
                + power.battery_kwh
                + power.loss_kwh
            )
        )
        peak_power = max(peak_power, abs(energy))
        if max(peak_power, peak_mass) > 1e-8:
            raise ArithmeticError("ledger imbalance")
        lowest = min(lowest, power.battery_kwh)
        backup = min(reserve, max(0, oxygen_need - oxygen))
        oxygen += backup
        reserve -= backup
        missing_o2 = max(0, oxygen_need - oxygen)
        oxygen = max(0, oxygen - oxygen_need)
        missing_food = max(0, kcal - food)
        food = max(0, food - kcal)
        # Post-capture CO2 storage, vent any excess.
        vent = max(0, carbon - 200000 * 0.0440095)
        carbon -= vent
        deficits = dict(
            critical_kwh=d.critical_kwh - power.critical_kwh,
            water_kg=demand_water - draw,
            oxygen_kg=missing_o2,
            food_kcal=missing_food,
        )
        for k, x in deficits.items():
            if x > 1e-8:
                failed.setdefault(k, h)
        flows = dict(
            crew_water_kg=draw,
            crew_o2_kg=oxygen_need,
            crew_kcal=kcal,
            crew_co2_kg=exhale,
            solar_kwh=power.solar_kwh,
            nuclear_kwh=power.nuclear_kwh,
            critical_kwh=power.critical_kwh,
            farm_kwh=farm_used,
            recovery_kwh=r.used_kwh,
            spill_kwh=dumped,
            battery_loss_kwh=power.loss_kwh,
            oxygen_made_kg=r.oxygen_kg,
            backup_kg=backup,
            methane_kg=r.methane_kg,
            sab_water_kg=loop.sab_water,
            co2_processed_kg=loop.co2_used,
            vent_co2_kg=vent,
            vent_h2_kg=loop.h2_vent,
            water_return_kg=r.water_return_kg,
            electrolysis_water_kg=r.water_taken_kg,
            brine_kg=loop.brine,
            edible_kg=edible,
            crop_kcal=crop_kcal,
            farm_water_kg=farm_water,
            farm_o2_kg=farm_o2,
            farm_co2_kg=farm_co2,
            **{"unmet_" + k: v for k, v in deficits.items()},
        )
        for k, v in flows.items():
            totals[k] = totals.get(k, 0.0) + v
        levels = dict(
            water_kg=water,
            food_kcal=food,
            oxygen_kg=oxygen,
            reserve_kg=reserve,
            carbon_kg=carbon,
            battery_kwh=power.battery_kwh,
            h2_kg=loop.h2,
            dirty_kg=loop.dirty,
        )
        if not all(isfinite(x) and x >= -1e-8 for x in levels.values()):
            raise ArithmeticError("invalid inventory")
        if writer:
            row = dict(
                hour=h,
                tau=w.tau,
                temp_c=w.temp_c,
                pressure_pa=w.pressure_pa,
                solar_w_m2=w.solar_w_m2,
                dust_loss_frac=w.dust_loss_frac,
                **levels,
                **flows,
            )
            if h == 0:
                writer.writerow(row.keys())
            writer.writerow(row.values())
    return dict(
        case=case,
        days=days,
        hours=days * 24,
        initial_water_kg=initial_water,
        initial_kcal=initial_food,
        first_unmet_hour=failed,
        minimum_soc_kwh=lowest,
        peak_loop_error_kg=peak_mass,
        peak_grid_error_kwh=peak_power,
        final=levels,
        total=totals,
    )


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    trace = list(crew())
    records = []
    for case in CASES:
        for days in HORIZONS:
            with (OUT / f"{case}_{days}.csv").open("w", newline="") as f:
                run = simulate(days, case, trace, csv.writer(f))
            records.append(run)
            print(
                case,
                days,
                run["first_unmet_hour"],
                round(run["final"]["water_kg"]),
                round(run["total"]["crop_kcal"]),
            )
    (OUT / "integrated.json").write_text(
        json.dumps(dict(contract=VERSION, runs=records), indent=2, allow_nan=False)
    )


if __name__ == "__main__":
    main()

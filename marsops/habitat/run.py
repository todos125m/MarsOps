"""MarsOps M01.2. Hourly screening of a mixed cabin, not flight assurance."""

import csv
import json
import math
import os
import sys
from pathlib import Path

from marsops.integrations.biosim import BioSimAdapter, parse_scenario, validate_state

from .build import build, read_profile

CASES = {
    "nominal": 720,
    "single": 120,
    "double": 144,
    "scrubber": 48,
    "water": 48,
    "power": 24,
    "dust": 48,
}
FAULTS = {
    "single": ["OGS_A"],
    "double": ["OGS_A", "OGS_B"],
    "scrubber": ["Scrubber"],
    "water": ["Recycler"],
    "power": ["Source"],
}
DEST = Path("evidence/m12")


def atmosphere(p):
    total = p["totalMoles"]
    dry = total - p["vaporMoles"]
    pressure = p["totalPressure"]
    gases = [
        p[key]
        for key in ("o2Moles", "co2Moles", "nitrogenMoles", "vaporMoles", "otherMoles")
    ]
    if not (
        0 < dry <= total
        and pressure > 0
        and math.isfinite(pressure)
        and all(math.isfinite(v) and v >= 0 for v in gases)
        and math.isclose(sum(gases), total, rel_tol=1e-5)
    ):
        raise ValueError("Invalid atmosphere")
    mm = pressure * 760 / 101.325
    return {
        "kPa": pressure,
        "pio2": (mm - 47) * p["o2Moles"] / dry,
        "co2": mm * p["co2Moles"] / total,
        "n2": p["nitrogenMoles"] / total,
        "model_rh": p["relativeHumidity"],
        "temperature_C": p["temperature"],
    }


def flags(a):
    limits = {
        "pressure": 34.5 < a["kPa"] <= 103,
        "oxygen_target": 145 <= a["pio2"] <= 155,
        "co2_hour_proxy": a["co2_avg"] <= 3,
        "diluent": a["n2"] >= 0.30,
        "water_inventory": a["potable_L"] >= 15 + 2.4 + 3 + 5,
        "crew": a["alive"] == 6,
        "loads": a["unserved_W"] < 0.01,
        "power_buffer": a["bus"] > 0,
        "food_inventory": a["food_kg"] > 0,
        "dust_twa": a["dust_avg"] < 0.1,
        "crop": not a["crop_lost"],
        "source_output": a["power"] > 0,
        "humidity_model": 0.25 <= a["model_rh"] <= 0.75,
    }
    return [k for k, v in limits.items() if not v]


def level(m, key):
    return m[key].properties["currentLevel"]


def setpoint(run, m, name, kind, value):
    rate = m[name].flow("consumers", kind).rates
    target = round(max(0, min(value, rate.maxFlowRates[0])), 3)
    if abs(rate.desiredFlowRates[0] - target) > 0.01:
        run.set_flow_rate(name, "consumers", kind, [target])


def regulate(run, m):
    """Feedback operates on observed storage, never predicts success from an HTTP ACK."""
    gens = [
        k
        for k in ("OGS_A", "OGS_B")
        if not m[k].malfunctions
        and m[k].flow("consumers", "Power").rates.maxFlowRates[0] > 0
    ]
    stock = level(m, "working")
    # Hysteresis applied to total requested power; redistribute across available units.
    if gens:
        watts = 0 if stock > 210 else 600 if stock < 150 else 365
        for key in gens:
            setpoint(run, m, key, "Power", watts / len(gens))
    if not m["Scrubber"].malfunctions:
        # Keep a low concentration available to the shared experimental crop.
        co2 = m["Cabin"].properties["co2Moles"]
        setpoint(run, m, "Scrubber", "Power", 0 if co2 < 10 else 1350)
    pio = atmosphere(m["Cabin"].properties)["pio2"]
    feed = 0 if pio >= 151 else 12 if pio < 149 else 5.7
    main = min(feed, stock)
    setpoint(run, m, "Feed_working", "O2", main)
    setpoint(run, m, "Feed_reserve", "O2", feed - main)


def flow(m, name, kind, side="producers"):
    return sum(m[name].flow(side, kind).rates.actualFlowRates)


def simulate(api, c, case, hours):
    if case not in CASES or not 1 <= hours <= 720:
        raise ValueError("Duration outside 1..720 hours")
    run = api.create_simulation(parse_scenario(build(c)))
    state = run.get_state()
    last = atmosphere(state.modules["Cabin"].properties)
    dust = c["dust"]["assumed_initial_mg_m3"]
    integral = 0
    rows = []
    for h in range(1, hours + 1):
        if h == 13:
            for device in FAULTS.get(case, []):
                run.inject_failure(device, "SEVERE_MALF")
            state = run.get_state()
            if case == "dust":
                dust += 2.0
            if case == "power":
                # Source's nuclear generator has a hard-coded 1 MW gross output.
                # A rated-output cap hides a 50% derating. Test a bus disconnect explicitly.
                run.set_flow_rate("Source", "producers", "Power", [0])
        regulate(run, state.modules)
        state = run.advance_tick()
        m = state.modules
        ext = (
            api.client.http.get(api.client.url + "/mars/" + str(run.id))
            .raise_for_status()
            .json()
        )
        if ext["tick"] != h or state.tick != h:
            raise RuntimeError("Counter mismatch")
        if validate_state(state):
            raise ValueError(validate_state(state))
        p = m["Cabin"].properties
        air = atmosphere(p)
        crew = m["Crew"].properties["crewPeople"]
        if {person["name"] for person in crew} != {x[0] for x in c["crew"]}:
            raise ValueError("Crew mismatch")
        integral += dust
        row = dict(
            **ext,
            **air,
            co2_avg=(last["co2"] + air["co2"]) / 2,
            dust=dust,
            dust_avg=integral / h,
            cabin_mol=p["o2Moles"],
            working=level(m, "working"),
            reserve=level(m, "reserve"),
            gen_a=flow(m, "OGS_A", "O2"),
            gen_b=flow(m, "OGS_B", "O2"),
            main=flow(m, "Feed_working", "O2"),
            backup=flow(m, "Feed_reserve", "O2"),
            scrubbed=flow(m, "Scrubber", "CO2"),
            power=flow(m, "Source", "Power"),
            bus=level(m, "Bus"),
            potable_L=level(m, "Potable"),
            food_kg=level(m, "Food"),
            recycled_L=flow(m, "Recycler", "PotableWater"),
            biomass_kg=level(m, "Biomass"),
            crop_water_L=flow(m, "Soy", "PotableWater", "consumers"),
            crew_water_L=sum(x["potableWaterConsumed"] for x in crew),
            crew_kcal=sum(x["caloriesConsumed"] for x in crew),
            crew_o2_mol=sum(x["O2Consumed"] for x in crew),
            crew_co2_mol=sum(x["CO2Produced"] for x in crew),
        )
        for person in crew:
            for field in ("potableWaterConsumed", "caloriesConsumed", "O2Consumed"):
                row[person["name"] + "_" + field] = person[field]
        row["active_faults"] = sum(len(unit.malfunctions) for unit in m.values())
        if not all(math.isfinite(value) for value in row.values()):
            raise ValueError("Nonfinite telemetry")
        row["flags"] = "|".join(flags(row))
        rows.append(row)
        last = air
        dust *= 1 - c["dust"]["removal_fraction_per_h"]
    return rows


def summary(rows):
    first = {}
    for row in rows:
        for reason in flags(row):
            first.setdefault(reason, row["tick"])
    stats = {
        k: [round(fn(r[k] for r in rows), 5) for fn in (min, max)]
        for k in [
            "pio2",
            "kPa",
            "co2_avg",
            "model_rh",
            "alive",
            "reserve",
            "working",
            "dust_avg",
            "bus",
            "food_kg",
            "potable_L",
        ]
    }
    days = []
    for start in range(0, len(rows) - 23, 24):
        daily = rows[start : start + 24]

        def individual(field, daily=daily):
            return [sum(r[f"C{i:02d}_" + field] for r in daily) for i in range(1, 7)]

        days.append(
            {
                "day": start // 24 + 1,
                "minimum_drink_L": min(individual("potableWaterConsumed")),
                "minimum_kcal": min(individual("caloriesConsumed")),
                "kcal": sum(individual("caloriesConsumed")),
                "hygiene_L": sum(r["hygiene_L"] for r in daily),
                "o2_kg": sum(r["crew_o2_mol"] for r in daily) * 0.031998,
            }
        )
    return {
        "daily": days,
        "hours": len(rows),
        "first_flags": first,
        "ranges": stats,
        "totals": {
            k: round(sum(r[k] for r in rows), 4)
            for k in [
                "condensate_L",
                "recycled_L",
                "hygiene_L",
                "crew_water_L",
                "crew_kcal",
                "crew_o2_mol",
                "crew_co2_mol",
                "backup",
                "crop_water_L",
            ]
        },
    }


def main():
    c = read_profile()
    DEST.mkdir(parents=True, exist_ok=True)
    stats = {}
    with BioSimAdapter(
        "http://127.0.0.1:" + os.environ.get("BIOSIM_PORT", "18039"),
        revision=os.environ.get("BIOSIM_REV", "unverified"),
    ) as api:
        for case in sys.argv[1:] or CASES:
            rows = simulate(api, c, case, CASES[case])
            stats[case] = summary(rows)
            print(case, stats[case]["first_flags"], stats[case]["ranges"], flush=True)
            with (DEST / (case + ".csv")).open("w", newline="") as out:
                writer = csv.DictWriter(out, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        (DEST / "summary.json").write_text(
            json.dumps(
                {
                    "engine": api.revision,
                    "scenario": parse_scenario(build(c)).digest,
                    "cases": stats,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()

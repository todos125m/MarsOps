"""Experimental diagnostics for the pinned MarsOps six-person profile."""

import csv
import json
import math
from pathlib import Path

from .plan import OUT, read_profile


def native(i):
    if i < 0:
        return 0
    return (0.223804 + 5.64e-7 * (15 + 30 * i) ** 3 * 60) / 22.4


def attribution():
    schedule = [i for _, h, i in read_profile()["schedule"] for _ in range(h)]
    groups = {
        str(i): schedule.count(i) * native(i) * 31.998 for i in sorted(set(schedule))
    }
    grams = sum(groups.values())
    result = dict(
        native_g=groups,
        person_g=grams,
        short_g={"0": 177.6, "1": 212.4, "3": 283.2, "4": 172.8},
        long_g={"0": 177.6, "1": 212.4, "3": 283.2, "4": 223.2},
        deficit_pct={str(v): 100 * (1 - grams / v) for v in [840, 846, 896.4, 900]},
    )
    for name, length, plan in [
        ("nominal", 720, schedule),
        ("higher_workload", 144, schedule[:-2] + [3, 3]),
    ]:
        errors = []
        with Path("evidence/m12", name + ".csv").open() as f:
            for n, row in enumerate(csv.DictReader(f)):
                if int(row["tick"]) != n + 1:
                    raise ValueError(name)
                for i in range(1, 7):
                    observed = float(row[f"C{i:02}_O2Consumed"])
                    if not math.isfinite(observed):
                        raise ValueError(name)
                    errors.append(abs(observed - native(plan[n % 24])))
        if len(errors) != length * 6 or max(errors) > 1e-5:
            raise ValueError((name, len(errors), max(errors)))
        result[name] = dict(
            person_hours=len(errors),
            max_abs_error_mol=max(errors),
            kg_day=6 * 0.031998 * sum(map(native, plan)),
        )
    return result


TERMS = {
    "working": "generated -injected",
    "reserve": "-backup",
    "cabin_o2": "injected backup -crew_o2 plant_o2",
    "co2": "crew_co2 -captured -plant_co2",
    "h2": "generated generated",
    "carbon": "captured",
    "food_kg": "-food_eaten",
    "water_L": "recycled -drink -water_ogs -plant_water -hygiene",
    "bus": "gross -loads -spill",
}
FLOWS = {
    k: [(-1 if t.startswith("-") else 1, t.strip("-")) for t in s.split()]
    for k, s in TERMS.items()
}


def analyze(job, folder=OUT):
    name = job["name"]
    prev = json.loads((folder / (name + ".initial.json")).read_text())
    first = {}
    sums = dict.fromkeys(TERMS, 0.0)
    peaks = sums.copy()
    valid = 0
    totals = dict.fromkeys(
        ["crew_o2", "generated", "backup", "crew_co2", "plant_o2", "water_ogs"], 0.0
    )
    low = math.inf
    high = co2 = peak = 0
    n = 0
    with (folder / (name + ".csv")).open() as f:
        for n, line in enumerate(csv.DictReader(f), 1):
            r = {k: float(v) for k, v in line.items()}
            if (
                r["hour"] != n
                or not all(map(math.isfinite, r.values()))
                or min(r[k] for k in TERMS) < 0
            ):
                raise ValueError((name, n))
            avg = (prev["ppco2"] + r["ppco2"]) / 2
            checks = {
                "food": r["food_kg"] <= 0,
                "water": r["water_L"] < 25.4,
                "crew": r["alive"] != 6,
                "pio2": not 145 <= r["pio2"] <= 155,
                "ppco2_proxy": avg > 3,
                "pressure": not 34.5 < r["pressure"] <= 103,
                "power": r["unserved"] >= 0.01 or r["bus"] <= 0,
                "shortfall": r["oxygen_shortfall"] > 0,
            }
            for k, failed in checks.items():
                if failed:
                    first.setdefault(k, n)
            if not first:
                valid += 1
                low = min(low, r["pio2"])
                high = max(high, r["pio2"])
                co2 = max(co2, avg)
                peak = max(peak, r["crew_o2"] * 0.031998)
                for k in totals:
                    totals[k] += r[k]
                for k, flows in FLOWS.items():
                    delta = r[k] - prev[k] - sum(sign * r[key] for sign, key in flows)
                    sums[k] += delta
                    peaks[k] = max(peaks[k], abs(delta))
            prev = r
    if n != job["days"] * 24 or valid == 0:
        raise ValueError(name)
    return dict(
        name=name,
        hours=n,
        valid_hours=valid,
        first_flags=first,
        final_crew=prev["alive"],
        food_left=prev["food_kg"],
        water_left=prev["water_L"],
        pio2_min=low,
        pio2_max=high,
        co2_max_proxy=co2,
        peak_kg_h=peak,
        crew_kg=totals["crew_o2"] * 0.031998,
        co2_kg=totals["crew_co2"] * 0.0440095,
        produced_kg=totals["generated"] * 0.031998,
        reserve_used_kg=totals["backup"] * 0.031998,
        plant_kg=totals["plant_o2"] * 0.031998,
        ogs_water_L=totals["water_ogs"],
        residual_sum=sums,
        residual_abs_peak=peaks,
    )


def main():
    report = {
        "attribution": attribution(),
        "runs": [
            analyze(job)
            for job in json.loads((OUT / "manifest.json").read_text())["runs"]
        ],
    }
    (OUT / "summary.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    with (OUT / "summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            [k for k in report["runs"][0] if not k.startswith("residual")],
            extrasaction="ignore",
        )
        writer.writeheader()
        for row in report["runs"]:
            writer.writerow({**row, "first_flags": json.dumps(row["first_flags"])})


if __name__ == "__main__":
    main()

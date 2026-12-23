"""MarsOps v0.5. Stateful hourly BioSim co-simulation via local JSON lines."""

import csv
import json
import os
import select
from concurrent.futures import ThreadPoolExecutor, TimeoutError as ReadTimeout
import subprocess
from math import isfinite
from pathlib import Path

from .agriculture import Farm
from .contract import Demand, sync
from .crew import Planner
from .energy import Grid
from .environment import Environment
from .faults import ASSETS, Faults
from .isru import ISRU
from .maintenance import Maintenance
from .recovery import Loop

OUT = Path("evidence/live")
EVENTS = (
    (1056, "nuclear", 0),
    (1106, "ogs", 0),
    (1170, "scrubber", 0),
    (1260, "recycler", 0),
    (1320, "farm", 0),
    (1440, "isru", 0),
)
CASES = ("nominal", "ice", "repair", "no_spares", "no_ice", "protected")


class Bridge:
    def __init__(self):
        self.p = subprocess.Popen(
            ["java", "-Xmx512m", "-cp", os.environ["LIVE_CP"], "LiveBridge"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.reader = ThreadPoolExecutor(1) if os.name == "nt" else None
        self.active = False
        self.runs = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.p.stdin.close()
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        if self.reader:
            self.reader.shutdown()
        self.p.stdout.close()
        if self.p.returncode and not args[0]:
            raise RuntimeError("BioSim process failed")

    def send(self, x):
        self.p.stdin.write(json.dumps(x, allow_nan=False) + "\n")
        self.p.stdin.flush()

    def read(self):
        if self.reader:  # Windows select only supports sockets.
            try:
                line = self.reader.submit(self.p.stdout.readline).result(30)
            except ReadTimeout:
                self.p.kill()
                raise TimeoutError("BioSim") from None
        else:
            if not select.select([self.p.stdout], [], [], 30)[0]:
                raise TimeoutError("BioSim")
            line = self.p.stdout.readline()
        if not line:
            raise RuntimeError("BioSim exited")
        return json.loads(line)

    def start(self, water=8000, food=4000):
        if self.active:
            self.send({"end": True})
        if not (0 <= water <= 10000 and 0 <= food <= 4000):
            raise ValueError("inventory")
        self.send(dict(water=water, food=food))
        self.runs += 1
        if self.read() != {"ready": self.runs}:
            raise RuntimeError("boot")
        self.active = True
        self.hour = 0

    def step(self, h, tasks, feed=0, capture=0, water_in=0, water_out=0, food=0):
        if not self.active or type(h) != int or h != self.hour or len(tasks) != 6:
            raise ValueError("sequence")
        if any(
            t not in ("nominal", "repair", "sleep", "aerobic", "resistance", "off")
            for t in tasks
        ):
            raise ValueError("task")
        if not all(
            isfinite(x) and x >= 0 for x in (feed, capture, water_in, water_out, food)
        ):
            raise ValueError("flows")
        self.send(
            dict(
                hour=h,
                tasks=tasks,
                feed=feed,
                capture=capture,
                water_in=water_in,
                water_out=water_out,
                food=food,
            )
        )
        r = self.read()
        if r["tick"] != h + 1 or not all(
            isfinite(v) for k, v in r.items() if k != "alive"
        ):
            raise RuntimeError("invalid reply")
        self.hour += 1
        return r


def run(b, case, days, *, policy=None, destination=OUT, events=None):
    stream = steps(b, case, days, policy=policy, destination=destination, events=events)
    while True:
        try:
            next(stream)
        except StopIteration as result:
            return result.value


def steps(b, case, days, *, policy=None, destination=OUT, events=None, inbox=None):
    """Yield completed hours. Pending faults apply before the next dispatch."""
    if case not in CASES or days not in (90, 180, 500):
        raise ValueError("scenario")
    stressed = case in ("repair", "no_spares", "protected")
    env = Environment(
        **(dict(storm_start_hour=720, storm_hours=720) if stressed else {})
    )
    grid = Grid()
    faults = Faults(events if events is not None else (EVENTS if stressed else ()))
    kits = {k: 4 if case != "no_spares" else 0 for k in ASSETS}
    maintenance = Maintenance(spares=kits.copy())
    planner = Planner()
    farm = Farm()
    loop = Loop()
    local = ISRU(ice_kg=2000 if case not in ("nominal", "no_ice") else 0)
    b.start()
    alive = tuple(range(6))
    water = 8000.0
    dirty = carbon = 0.0
    o2 = 2555.562
    co2 = 6.17286
    work = 180 * 0.031998
    reserve = 360 * 0.031998
    repairs = ()
    first = {}
    totals = {}
    peak_co2 = 0.0
    min_pio = 1000.0
    previous_pp = 0.38
    previous_pio = 149.5
    prior_food = 4000.0
    residual = dict(water=0.0, food=0.0, oxygen=0.0, co2=0.0)
    with (destination / f"{case}_{days}.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        for h in range(days * 24):
            if inbox:
                for asset, fraction in inbox:
                    faults.inject(asset, fraction)
                inbox.clear()
            av = faults.step(h, repairs)
            need = any(x < 1 and maintenance.spares[k] > 0 for k, x in av.items())
            shift = planner.step(h, alive, need)
            repairs = maintenance.step(h, av, shift.repair_hours)
            w = env.step(h)
            grid.nuclear_kw = 20 * av["nuclear"]
            loop.max_dirty = 2 * av["recycler"]
            loop.max_o2 = 0.36 * av["ogs"]
            # Demand is tied to actual cabin inventory at the previous tick.
            wanted = min(0.7, max(0.0, (2555.562 - o2) * 0.031998))
            target = max(0.0, 180 * 0.031998 + wanted - work)
            rq = loop.request(h, target, dirty)
            iq = 0.0 if case == "nominal" else local.request(h, w) * av["isru"]
            fq = farm.request(h, w) * av["farm"]
            audit = {}
            if policy is not None:
                from .autonomy import Action, Choice, Forecast, State

                solar = (
                    w.solar_w_m2
                    / 1000
                    * grid.pv_area_m2
                    * grid.pv_efficiency
                    * (1 - w.dust_loss_frac)
                )
                state = State(
                    h,
                    len(alive),
                    grid.battery_kwh,
                    grid.nuclear_kw,
                    solar,
                    4.5 + 0.012 * max(0, 20 - w.temp_c),
                    rq,
                    fq,
                    iq,
                    water,
                    prior_food,
                    work,
                    reserve,
                    previous_pio,
                    previous_pp,
                    w.tau,
                )
                from .adaptive import Controller

                extended = isinstance(policy, Controller)
                choice = policy.decide(state, av) if extended else policy.decide(state)
                if (
                    not isinstance(choice, Choice)
                    or not isinstance(choice.action, Action)
                    or not isinstance(choice.forecast, Forecast)
                    or choice.candidates < 1
                ):
                    raise ValueError("invalid policy packet")
                u = choice.action
                pred = choice.forecast
                audit = dict(
                    farm_frac=u.farm_frac,
                    isru_frac=u.isru_frac,
                    recovery_frac=u.recovery_frac,
                    predicted_soc=pred.next_soc,
                    min_soc=pred.min_soc,
                    predicted_unmet=pred.unmet_kwh,
                    forecast_water=pred.end_water,
                    forecast_food=pred.end_food,
                    reason=choice.reason,
                    candidates=choice.candidates,
                    shed=fq * (1 - u.farm_frac)
                    + iq * (1 - u.isru_frac)
                    + rq * (1 - u.recovery_frac),
                )
                if extended:
                    audit.update(policy.audit)
                fq *= u.farm_frac
                iq *= u.isru_frac
                rq *= u.recovery_frac
            elif case == "protected" and av["nuclear"] == 0:
                iq = fq = 0.0
            d = Demand(h, 4.5 + 0.012 * max(0, 20 - w.temp_c), rq, fq + iq)
            power = grid.step(w, d)
            i = local.step(h, w, min(iq, power.farm_kwh), av["isru"])
            r = loop.step(
                h, target, dirty, carbon, water + i.water_kg, power.recovery_kwh
            )
            carbon = max(0.0, carbon - loop.co2_used)
            available = max(
                0.0, water + i.water_kg + r.water_return_kg - r.water_taken_kg
            )
            a = farm.step(
                w, min(fq, max(0.0, power.farm_kwh - i.used_kwh)), available, carbon
            )
            sync(h, d, power, w, i, a, r)
            carbon = max(0.0, carbon - a.co2_kg)
            work += r.oxygen_kg + i.oxygen_kg + a.o2_kg
            main = min(work, wanted)
            work -= main
            backup = min(reserve, wanted - main)
            reserve -= backup
            capture = min(
                14 * av["scrubber"] * power.critical_kwh / d.critical_kwh,
                max(0.0, co2 - 6.17286),
            )
            rx = b.step(
                h,
                shift.activities,
                (main + backup) / 0.031998,
                capture,
                i.water_kg + r.water_return_kg,
                r.water_taken_kg + a.water_kg,
                a.edible_kg,
            )
            alive = tuple(sorted(rx["alive"]))
            carbon += rx["captured"] * 0.0440095
            draw = rx["drink"] + rx["hygiene"]
            dirty = 0.95 * draw
            residual["water"] += rx["water"] - water - rx["water_delta"] + draw
            residual["food"] += (
                rx["food"] - prior_food - rx["harvest"] + rx["kcal"] / 3300
            )
            residual["oxygen"] += (
                rx["o2"] - o2 - rx["feed"] + rx["crew_o2"]
            ) * 0.031998
            residual["co2"] += (
                rx["co2"] - co2 + rx["captured"] - rx["crew_co2"]
            ) * 0.0440095
            prior_food, water, o2, co2 = rx["food"], rx["water"], rx["o2"], rx["co2"]
            avg = (previous_pp + rx["ppco2"]) / 2
            previous_pp = rx["ppco2"]
            previous_pio = rx["pio2"]
            peak_co2 = max(peak_co2, avg)
            min_pio = min(min_pio, rx["pio2"])
            deficit = d.critical_kwh - power.critical_kwh
            checks = dict(
                power=deficit > 1e-8,
                crew=len(alive) < 6,
                oxygen=not 145 <= rx["pio2"] <= 155,
                co2=avg > 3,
                food=rx["starving"],
                water=rx["thirsty"],
                breathing=rx["suffocating"],
            )
            for k, fail in checks.items():
                if fail:
                    first.setdefault(k, h)
            flows = dict(
                critical_unmet_kwh=deficit,
                repair_hours=shift.repair_hours,
                ice_water_kg=i.water_kg,
                local_o2_kg=i.oxygen_kg,
                local_kwh=i.used_kwh,
                crew_o2_kg=rx["crew_o2"] * 0.031998,
                emergency_kg=backup,
                grain_kg=rx["harvest"],
                farm_o2_kg=a.o2_kg,
                ogs_kg=r.oxygen_kg,
                draw_kg=draw,
            )
            for k, v in flows.items():
                totals[k] = totals.get(k, 0) + v
            row = dict(
                hour=h,
                **{**rx, "alive": len(alive)},
                working=work,
                reserve=reserve,
                soc=power.battery_kwh,
                worker=shift.repair_worker,
                completed="|".join(repairs),
                **audit,
                **av,
                **flows,
            )
            if h == 0:
                writer.writerow(row.keys())
            writer.writerow(row.values())
            yield dict(row, activities=shift.activities, ids=alive)
            if not alive:
                break
    return dict(
        case=case,
        days=days,
        ticks=b.hour,
        alive=len(alive),
        water_kg=water,
        food_kg=prior_food,
        first_flags=first,
        min_pio2=min_pio,
        max_ppco2_proxy=peak_co2,
        residual_kg=residual,
        totals=totals,
        events=faults.history,
        spares=maintenance.spares,
        warnings=maintenance.warnings,
    )


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    records = []
    with Bridge() as bridge:
        for case in CASES:
            for d in (90, 180, 500):
                x = run(bridge, case, d)
                records.append(x)
                print(
                    case,
                    d,
                    x["ticks"],
                    x["alive"],
                    x["first_flags"],
                    round(x["water_kg"]),
                    round(x["food_kg"]),
                    flush=True,
                )
                (OUT / "summary.json").write_text(
                    json.dumps(records, indent=2, allow_nan=False)
                )


if __name__ == "__main__":
    main()

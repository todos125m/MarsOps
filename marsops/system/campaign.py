"""Reduced 1h stress laboratory. No Java, no clinical outcomes."""

import random
from dataclasses import dataclass
from math import pi, sin
from pathlib import Path

from .autonomy import State
from .decision import Agent
from .experience import Memory
from .faults import ASSETS

ROOT = Path("evidence/m087")
DAYS = (90, 180, 500)


@dataclass(frozen=True)
class Scenario:
    key: str
    days: int
    start: int
    duration: int
    lead: int
    remaining: float
    tau: float
    asset: str
    capacity: float
    load: float
    pv: float
    water: float
    food: float


def scenario(days, index, dev=False, *, namespace=None):
    prefix = namespace if namespace is not None else ("dev" if dev else "test")
    key = f"{prefix}-{days}-{index:03}"
    rng = random.Random(key)
    start = rng.randint(96, days * 24 - 156)
    # different outage shapes and secondary faults across horizon-specific seeds
    return Scenario(
        key,
        days,
        start,
        rng.randint(8, 68),
        rng.choice((0, 0, 12, 24, 36)),
        rng.choice((0.0, 0.05, 0.12, 0.20, 0.32, 0.45)),
        round(rng.uniform(1, 8.5), 3),
        rng.choice(("farm", "isru", "ogs", "recycler", "scrubber")),
        rng.choice((0.0, 0.25, 0.5)),
        rng.uniform(4.5, 6.6),
        rng.uniform(10, 18),
        rng.uniform(4, 8) * days + 90,
        rng.uniform(6.1, 8.5) * days + 50,
    )


@dataclass(frozen=True)
class Repeat:
    gap: int
    duration: int
    capacity: float
    tau: float
    warning: int = 0

    def __post_init__(self):
        if not (0 <= self.warning <= self.gap and self.gap >= 1 and self.duration > 0
                and 0 <= self.capacity < 1 and self.tau > 0):
            raise ValueError("invalid repeat")


def simulate(sc, memory=None, *, controller=None, trace=None, repeat=None, false_warning=False,
             telemetry=None, telemetry_hours=24, observer=None):
    if type(telemetry_hours) is not int or telemetry_hours < 1:
        raise ValueError("telemetry_hours must be a positive integer")
    if telemetry is not None and (sc.lead or false_warning or (repeat and repeat.warning)):
        raise ValueError("telemetry experiments require zero scheduled warnings")
    if controller is not None:
        agent = controller
    elif memory is not None:
        from .adaptive import Controller

        agent = Controller(memory)
    else:
        agent = Agent()
    scheduler = getattr(agent, "lighting", None)
    water, food = sc.water, sc.food
    oxygen, soc = 17.28, 192.0
    lost = unmet = water_gap = food_gap = oxygen_gap = co2_gap = 0.0
    veto = recall = advance = 0
    low = 240.0
    # Both policies run continuously in the 26h warmup, stress and 48h recovery window.
    # Outside that window use the same fixed nominal dispatch, with all stores carried over.
    begin = sc.start - sc.lead - 26
    second = sc.start + sc.duration + repeat.gap if repeat else None
    stop = second + repeat.duration if repeat else sc.start + sc.duration
    trace_end = max(stop, sc.start + sc.duration + telemetry_hours) if telemetry is not None else stop
    end = max(stop + 48, trace_end)
    if repeat and false_warning:
        raise ValueError("choose one follow-up")
    if repeat and end > sc.days * 24:
        raise ValueError("recovery exceeds horizon")
    for h in range(sc.days * 24):
        t = h - sc.start
        later = repeat is not None and second <= h < stop
        fault = 0 <= t < sc.duration or later
        fraction = repeat.capacity if later else sc.remaining
        dust = -sc.lead <= t < sc.duration + 12
        tau = sc.tau if dust else 0.6
        if repeat and second <= h < stop + 12:
            tau = repeat.tau
        pv = (
            max(0.0, sin((h % 24.6597 - 6.1649) * 2 * pi / 24.6597))
            * sc.pv
            / (1 + 0.6 * tau)
        )
        nuclear = 20 * fraction if fault else 20.0
        cap = sc.capacity if fault else 1.0
        farm = (8.5 if h % 24 < 20 else 1.5) * (cap if sc.asset == "farm" else 1.0)
        iq = 0.9 * (cap if sc.asset == "isru" else 1.0)
        rq = 4.5
        critical = sc.load
        f = i = r = 1.0
        if begin <= h < end:
            state = State(
                h - begin,
                6,
                soc,
                nuclear,
                pv,
                critical,
                rq,
                farm,
                iq,
                water,
                food,
                min(oxygen, 5.76),
                max(0.0, oxygen - 5.76),
                150.0,
                0.8,
                tau,
            )
            if h == sc.start:
                opening = state
            if memory is not None or controller is not None:
                health = dict.fromkeys(ASSETS, 1.0)
                if fault:
                    health.update(nuclear=fraction, **{sc.asset: cap})
                elif repeat and second - repeat.warning <= h < second:
                    health["nuclear"] = (second-h) / (repeat.warning+1)
                elif false_warning and 1 <= t - sc.duration <= 4:
                    health["nuclear"] = (5 - (t-sc.duration)) / 5
                elif -sc.lead <= t < 0:
                    health["nuclear"] = -t / sc.lead
                if telemetry is not None and 0 <= t-sc.duration < telemetry_hours and (not repeat or h < second):
                    agent.feed(telemetry[t-sc.duration])
                choice = agent.decide(state, health)
                veto += agent.audit["veto"]
                recall += bool(agent.audit["neighbors"])
                advance += agent.audit["advance"] and t < 0
            else:
                choice = agent.decide(state)
            u = choice.action
            f, i, r = u.farm_frac, u.isru_frac, u.recovery_frac
        available = nuclear + pv
        need = critical + rq * r + farm * f + iq * i
        shifted = 0.
        if scheduler is not None and h >= begin:
            # Only energy left after normal service and maximum possible charging.
            charge = min(30., max(0., (240.-soc*.9999)/.95))
            spill = max(0., available-need-charge)
            shifted = scheduler.serve(h,spill if not fault and f==1 else 0.)
            need += shifted
        soc *= 0.9999
        if available >= need:
            soc = min(240.0, soc + 0.95 * min(30.0, available - need))
        else:
            power = min(30.0, need - available, soc * 0.95)
            soc = max(0.0, soc - power / 0.95)
            available += power
        c = min(critical, available)
        available -= c
        g = min(available, rq * r)
        available -= g
        local = min(available, iq * i)
        crop = min(available - local, farm * f + shifted)
        if scheduler is not None and begin <= h < end and h % 24 < 20:
            scheduler.defer(h,max(0.,farm-crop))
        if trace is not None and sc.start <= h < trace_end:
            trace.append(
                dict(
                    hour=h,
                    soc=soc,
                    shortage=critical - c,
                    local=local,
                    crop=crop,
                    recovery=g,
                    reason=choice.reason, farm_frac=f, isru_frac=i, recovery_frac=r,
                    memory_reason=getattr(agent, 'audit', {}).get('memory_reason'),
                    nuclear=nuclear, solar=pv,
                    **(dict(probability=agent.audit.get('failure_probability'),
                            alert=agent.audit.get('predicted_alert',False))
                       if telemetry is not None else {}),
                    **({k:agent.audit[k] for k in ('risk_reason','risk_score')}
                       if 'risk_reason' in getattr(agent,'audit',{}) else {}),
                    **(dict(mpc_reason=agent.audit['mpc_reason'],
                            pareto_count=agent.audit['pareto_count'],
                            front=[dict(p) for p in agent.front])
                       if 'mpc_reason' in getattr(agent,'audit',{}) else {}),
                    **({k:agent.audit[k] for k in ('cvar','worst_relative','guard_rejected')}
                       if 'guard_rejected' in getattr(agent,'audit',{}) else {}),
                    **(dict(candidates=[dict(p) for p in agent.candidates])
                       if 'guard_rejected' in getattr(agent,'audit',{}) else {}),
                    prior=getattr(agent, 'audit', {}).get('prior'),
                )
            )
        low = min(low, soc)
        unmet += critical - c
        lost += farm + iq - crop - local
        # Simplified resource ledger. All quantities kg per Earth hour.
        lit = crop / 8.5 if h % 24 < 20 else shifted / 8.5
        process = g / rq
        recycle = process * (cap if sc.asset == "recycler" else 1.0)
        draw = min(1.1, water)
        water_gap += 1.1 - draw
        water += 0.931 * draw * recycle - draw + 0.14 * local - 0.06 * lit
        water = max(0.0, water)
        made = min(
            0.27 * process * (cap if sc.asset == "ogs" else 1.0),
            water / 0.564,
            max(0, 17.28 + 0.2241 - oxygen),
        )
        water -= 0.564 * made
        water = max(water, 0.0)
        oxygen = min(17.28, oxygen + made + 0.006 * local + 0.04 * lit - 0.2241)
        oxygen_gap += max(0.0, -oxygen)
        oxygen = max(0.0, oxygen)
        food += 0.011 * lit - 0.266
        food_gap += max(0.0, -food)
        food = max(0.0, food)
        co2_gap += 1 - (cap if sc.asset == "scrubber" else 1.0) * c / critical
        if observer is not None:
            # End-of-tick snapshots only. The controller never reads this stream.
            audit = getattr(agent, "audit", {}) if begin <= h < end else {}
            observer(hour=h, soc=soc, water=water, food=food, oxygen=oxygen,
                     nuclear=nuclear, solar=pv, capacity=cap, crop=crop,
                     shifted=shifted, shortage=critical-c, local=local,
                     lead=audit.get("expected_lead"), recovery=g)
    return opening, dict(
        key=sc.key,
        days=sc.days,
        unmet=unmet,
        min_soc=low,
        flex_gap=lost,
        water=water,
        food=food,
        water_gap=water_gap,
        food_gap=food_gap,
        oxygen_gap=oxygen_gap,
        scrubber_loss_hours=co2_gap,
        veto=veto,
        recall=recall,
        advance=advance,
    )


def train():
    ROOT.mkdir(exist_ok=True, parents=True)
    m = Memory()
    for j in range(96):
        sc = scenario(90, j, True)
        s, x = simulate(sc)
        m.settle(sc.key, s, x["unmet"])
    m.freeze().save(ROOT / "memory.json")


if __name__ == "__main__":
    train()

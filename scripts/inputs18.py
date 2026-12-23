"""Frozen M18 paired campaign inputs. Run from the repository root.

fixtures18.json holds the selected M08 duration policy and 120 synthetic
completed reactor repairs (dev-90-51000 through 51119, newest first). Each
repair stores run, capacity, duration, load, numeric onset-state signature,
onset hour, and minimum charge. No operator archive is opened. The predictor
reads the unchanged evidence/m13/model.json through forecast13.load_model.
"""
import json
from dataclasses import replace
from pathlib import Path
from random import Random

from marsops.system.campaign import Repeat, scenario, simulate
from marsops.system.forecast13 import load_model
from marsops.system.longterm import Archive
from marsops.system.robust import Model

from marsops.system.sensors13 import generate

_FIXTURE = json.loads(Path(__file__).with_name("fixtures18.json").read_text(encoding="utf8"))
_GROUPS = {
    "replay": (111000, 111199),
    "fresh": (121000, 121199),
    "holdout": (131000, 131199),
    "shift": (121000, 121199),
    "scarcity": (122000, 122039),
    "abrupt": (123000, 123029),
    "healthy": (124000, 124029),
    "demo": (120100, 120299),
}


def jobs(group):
    lo, hi = _GROUPS[group]
    mode = "mixed" if group in ("replay", "fresh", "holdout") else group
    return [(days, i, mode) for days in (90, 180, 500) for i in range(lo, hi + 1)]


def load():
    return Model(tuple(_FIXTURE["durations"]), _FIXTURE["quantile"], _FIXTURE["buffer"])


def history(mode="complete"):
    if mode != "complete":
        raise ValueError("M18 only uses the complete synthetic repair archive")
    archive = Archive(":memory:", "lab")
    try:
        for key, cap, duration, demand, signature, onset, low in reversed(_FIXTURE["history"]):
            archive.save(key, "nuclear", onset, duration, cap, low, context=(demand, signature))
    except Exception:
        archive.close()
        raise
    return archive


def inputs(days, i, mode):
    sc = scenario(days, i, mode == "demo")
    sc = replace(sc, lead=0, start=min(sc.start, 24 * days - 170))
    if mode == "scarcity":
        options = ({"food": 55.}, {"water": 32.}, {"asset": "ogs", "capacity": 0.})
        sc = replace(sc, start=120, **options[i % 3])
    generation = mode if mode in ("shift", "healthy", "abrupt") else "mixed"
    samples, onset = generate(sc.key, generation)
    rng = Random("second13-" + sc.key)
    repeat = None if onset is None else Repeat(
        onset, rng.randint(12, 30), rng.choice((0, .05, .12, .2)), rng.uniform(1, 11)
    )
    return sc, samples, repeat


def run(sc, samples, repeat, cls, active=True):
    archive = history("complete")
    try:
        agent = cls(load(), archive, sc.key, enabled=active)
        trace = []
        _, out = simulate(sc, controller=agent, trace=trace, repeat=repeat, telemetry=samples)
        out["recharges"] = agent.recharges
        trace = trace[sc.duration:]
        if repeat:
            out["entry_soc"] = trace[repeat.gap - 1]["soc"]
            out["second_shortage"] = sum(t["shortage"] for t in trace[repeat.gap:])
        return out, trace
    finally:
        archive.close()

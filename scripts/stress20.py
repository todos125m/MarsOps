"""Continuous 48-hour post-repair stress inputs for paired M20 comparisons.

The initial event and all telemetry use a separate deterministic stress20 seed
namespace. Neither trajectory nor measurement noise resets at hour 24. A second
failure is optional and no scheduled health ramp is supplied. For dispatch use
simulate(..., telemetry=samples, repeat=event, telemetry_hours=HOURS).
"""
from dataclasses import replace
from random import Random

from marsops.system.campaign import Repeat, scenario
from marsops.system.sensors13 import generate

HOURS = 48


def inputs(days, i):
    if type(days) is not int or days < 13 or type(i) is not int or i < 0:
        raise ValueError("expected at least 13 days and a nonnegative integer index")
    sc = scenario(days, i, namespace="stress20")
    # Reserve the same worst-case space regardless of a later failure. The
    # start time must not reveal the second event or its realized duration.
    margin = 68 + HOURS + 30 + 48
    sc = replace(sc, lead=0, start=min(sc.start, 24 * days - margin))
    samples, onset = generate(sc.key, hours=HOURS)
    rng = Random("second13-" + sc.key)
    event = None if onset is None else Repeat(
        onset, rng.randint(12, 30), rng.choice((0, .05, .12, .2)), rng.uniform(1, 11)
    )
    return sc, samples, event

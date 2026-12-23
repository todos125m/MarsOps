"""M01.5 stateful hourly injection of capacity losses with explicit restoration."""

from math import expm1, isfinite
from random import Random

ASSETS = ("nuclear", "ogs", "recycler", "farm", "isru", "scrubber")


def _asset(name):
    if name not in ASSETS:
        raise ValueError(f"unknown asset {name!r}")
    return name


def _fraction(value):
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError("availability must be in [0,1]")
    return float(value)


class Faults:
    """Injected faults are immediately observable. Restoration takes an external action."""

    def __init__(self, events=(), *, hazard_per_hour=None, seed=0, random_fraction=0.0):
        self._events = {}
        for start, name, frac in events:
            if type(start) is not int or start < 0:
                raise ValueError("expected nonnegative integer start")
            self._events.setdefault(start, []).append((_asset(name), _fraction(frac)))
        if type(seed) is not int:
            raise ValueError("seed must be an integer")
        self._rng = Random(seed)
        self._fraction = _fraction(random_fraction)
        self.probability = dict.fromkeys(ASSETS, 0.0)
        for name, rate in ({} if hazard_per_hour is None else hazard_per_hour).items():
            if type(rate) not in (int, float) or not isfinite(rate) or rate < 0:
                raise ValueError("invalid hourly hazard")
            self.probability[_asset(name)] = -expm1(-rate)
        self._state = dict.fromkeys(ASSETS, 1.0)
        self._stats = {
            a: dict(
                injections=0,
                repairs=0,
                impaired_hours=0,
                equivalent_outage_hours=0.0,
                first_fault_hour=None,
            )
            for a in ASSETS
        }
        self.hour = 0
        self.history = []

    def _transition(self, name, target, reason):
        old = self._state[name]
        new = 1.0 if reason == "repair" else min(old, target)
        if new == old:
            return
        stats = self._stats[name]
        if reason == "repair":
            stats["repairs"] += 1
        else:
            stats["injections"] += 1
            if stats["first_fault_hour"] is None:
                stats["first_fault_hour"] = self.hour
        self._state[name] = new
        self.history.append(
            dict(hour=self.hour, asset=name, reason=reason, before=old, after=new)
        )

    def inject(self, asset, fraction):
        self._events.setdefault(self.hour, []).append((_asset(asset), _fraction(fraction)))

    def step(self, hour, repaired=()):
        if type(hour) is not int or hour != self.hour:
            raise ValueError("clock mismatch")
        if isinstance(repaired, str):
            raise TypeError("expected iterable of asset names")
        repairs = tuple(_asset(a) for a in repaired)
        for name in repairs:
            self._transition(name, 1.0, "repair")
        for name, target in self._events.get(hour, ()):
            self._transition(name, target, "scheduled")
        for name, p in self.probability.items():
            # Stable draw order even when a previous failure has yet to clear.
            if p and self._rng.random() < p and self._state[name] == 1:
                self._transition(name, self._fraction, "stochastic")
            frac = self._state[name]
            stats = self._stats[name]
            stats["impaired_hours"] += int(frac < 1)
            stats["equivalent_outage_hours"] += 1 - frac
        self.hour += 1
        return self._state.copy()

    def diagnostics(self):
        return {
            k: dict(**stats, remaining_fraction=self._state[k])
            for k, stats in self._stats.items()
        }

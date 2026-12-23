"""M07. Preemptive single-worker repairs with per-asset spares and service clocks."""

from collections.abc import Mapping
from types import MappingProxyType

from marsops.system.faults import ASSETS

EFFORT = MappingProxyType(
    dict(nuclear=6, scrubber=3, ogs=4, recycler=4, isru=5, farm=3)
)
INTERVAL = MappingProxyType(
    dict(nuclear=12000, scrubber=2000, ogs=4000, recycler=3000, isru=6000, farm=2500)
)
LEAD = 168


class Maintenance:
    """One kit per completed repair. Supply partial manifests to explicitly omit stock."""

    def __init__(self, spares=None):
        if spares is None:
            spares = dict.fromkeys(ASSETS, 4)
        if (
            not isinstance(spares, Mapping)
            or set(spares) - set(ASSETS)
            or any(type(n) is not int or n < 0 for n in spares.values())
        ):
            raise ValueError("invalid spare inventory")
        self.spares = {a: spares.get(a, 0) for a in ASSETS}
        self.hour = 0
        self.history = []
        self.warnings = []
        self.age = dict.fromkeys(ASSETS, 0)
        self.progress = dict.fromkeys(ASSETS, 0)
        self.blocked_hours = dict.fromkeys(ASSETS, 0)
        self.completed = dict.fromkeys(ASSETS, 0)
        self.hours_worked = 0
        self._blocked = set()
        self._open = set()

    def remaining_life(self):
        """End-of-tick hours to an assumed service threshold. Zero for unresolved faults."""
        return {
            a: 0 if a in self._open else max(0, INTERVAL[a] - self.age[a])
            for a in ASSETS
        }

    def diagnostics(self):
        return dict(
            hours_worked=self.hours_worked,
            spares=self.spares.copy(),
            progress=self.progress.copy(),
            blocked_hours=self.blocked_hours.copy(),
            completed=self.completed.copy(),
            remaining_life_h=self.remaining_life(),
            pending=[a for a in EFFORT if a in self._open],
            warnings=len(self.warnings),
        )

    def step(self, hour, availability, repair_hours):
        if type(hour) is not int or hour != self.hour:
            raise ValueError("clock mismatch")
        if type(repair_hours) not in (int, float) or repair_hours not in (0, 1):
            raise ValueError("expected 0 or 1 repair hour")
        if (
            not isinstance(availability, Mapping)
            or set(availability) != set(ASSETS)
            or any(
                type(v) not in (int, float) or not 0 <= v <= 1
                for v in availability.values()
            )
        ):
            raise ValueError("expected full availability vector")
        selected = None
        for a in EFFORT:
            if availability[a] == 1:
                if a in self._open:
                    self.history.append(
                        dict(
                            hour=hour,
                            asset=a,
                            event="external_restore",
                            discarded_hours=self.progress[a],
                        )
                    )
                    self._open.remove(a)
                    self._blocked.discard(a)
                    self.progress[a] = 0
                    self.age[a] = 0
                self.age[a] += 1
                left = INTERVAL[a] - self.age[a]
                if left in (LEAD, 0):
                    self.warnings.append(
                        dict(
                            hour=hour,
                            asset=a,
                            kind="service_due" if not left else "service_soon",
                            remaining_h=left,
                        )
                    )
                continue
            if a not in self._open:
                self._open.add(a)
                self.history.append(dict(hour=hour, asset=a, event="fault"))
            if self.spares[a] == 0:
                self.blocked_hours[a] += 1
                if a not in self._blocked:
                    self._blocked.add(a)
                    self.warnings.append(dict(hour=hour, asset=a, kind="no_spare"))
            elif selected is None and repair_hours:
                selected = a

        self.hour += 1
        if selected is None:
            return ()
        a = selected
        self.hours_worked += 1
        self.progress[a] += 1
        self.history.append(
            dict(hour=hour, asset=a, event="work", progress=self.progress[a])
        )
        if self.progress[a] < EFFORT[a]:
            return ()
        self.spares[a] -= 1
        self.completed[a] += 1
        self.progress[a] = 0
        self.age[a] = 0
        self._open.remove(a)
        self.history.append(
            dict(hour=hour, asset=a, event="completed", effective_hour=self.hour)
        )
        return (a,)

"""M06 hourly crew dispatcher. The caller owns the pending repair queue."""

from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Shift:
    hour: int
    activities: tuple[str, ...]
    repair_hours: float
    repair_worker: int | None
    deferred: bool
    eligible: tuple[int, ...]
    repair_totals: tuple[int, ...]


def _activity(clock: int, index: int) -> str:
    if clock < 8:
        return "sleep"
    start = 8 + 2 * index
    if clock == start:
        return "aerobic"
    if clock == start + 1:
        return "resistance"
    return "nominal"


class Planner:
    """Assign at most one requested repair hour. All six slots retain stable IDs."""

    def __init__(self):
        self.hour = 0
        self._recent = [deque() for _ in range(6)]
        self._totals = [0] * 6
        self._last = [-2] * 6
        self._daily = [0] * 6
        self.deferred_hours = 0

    def step(self, hour: int, alive: tuple[int, ...], repair_needed: bool) -> Shift:
        if type(hour) is not int or hour != self.hour:
            raise ValueError("crew clock mismatch")
        if type(repair_needed) is not bool:
            raise ValueError("expected boolean request")
        if (
            not isinstance(alive, tuple)
            or any(type(i) is not int or not 0 <= i < 6 for i in alive)
            or len(set(alive)) != len(alive)
        ):
            raise ValueError("expected unique crew IDs 0 through 5")
        clock = hour % 24
        if clock == 0:
            self._daily = [0] * 6
        activities = []
        eligible = []
        for i, recent in enumerate(self._recent):
            while recent and hour - recent[0] >= 168:
                recent.popleft()
            activity = _activity(clock, i) if i in alive else "off"
            activities.append(activity)
            if (
                activity == "nominal"
                and 10 <= clock < 22
                and clock != 10 + 2 * i
                and self._last[i] < hour - 1
                and self._daily[i] < 4
                and len(recent) < 24
            ):
                eligible.append(i)
        worker = None
        if repair_needed and eligible:
            worker = min(eligible, key=lambda i: (self._totals[i], self._last[i], i))
            self._totals[worker] += 1
            self._last[worker] = hour
            self._daily[worker] += 1
            self._recent[worker].append(hour)
            activities[worker] = "repair"
        deferred = repair_needed and worker is None
        self.deferred_hours += int(deferred)
        self.hour += 1
        return Shift(
            hour,
            tuple(activities),
            float(worker is not None),
            worker,
            deferred,
            tuple(eligible),
            tuple(self._totals),
        )

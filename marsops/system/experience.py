"""Small versioned case base. Only settled development runs can be admitted."""

import json
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path

from .autonomy import State


def features(s: State):
    return tuple(
        min(1.0, x)
        for x in (
            s.nuclear / 20,
            s.soc / 240,
            s.solar / 16,
            s.critical / 9,
            (s.farm + s.isru + s.recovery) / 20,
            s.tau / 8.5,
            (s.working + s.reserve) / 18,
            s.water / 500,
            s.food / 300,
        )
    )


@dataclass(frozen=True)
class Case:
    key: str
    vector: tuple
    deficit: float

    def __post_init__(self):
        if (
            not isinstance(self.key, str)
            or not self.key.startswith("dev-")
            or len(self.vector) != 9
        ):
            raise ValueError("invalid case")
        if any(type(x) not in (int, float) or not 0 <= x <= 1 for x in self.vector):
            raise ValueError("features")
        if (
            type(self.deficit) not in (int, float)
            or not isfinite(self.deficit)
            or self.deficit < 0
        ):
            raise ValueError("deficit")


class Memory:
    def __init__(self):
        self._data = {}
        self.frozen = False

    def _insert(self, c):
        if self.frozen or c.key in self._data:
            raise ValueError("frozen or duplicate case")
        self._data[c.key] = c

    def settle(self, key, state, deficit):
        self._insert(Case(key, features(state), deficit))

    def freeze(self):
        self.frozen = True
        return self

    def save(self, path):
        if not self.frozen:
            raise ValueError("freeze first")
        Path(path).write_text(
            json.dumps(
                dict(version=1, cases=[asdict(x) for x in self._data.values()]),
                allow_nan=False,
            )
        )

    @classmethod
    def load(cls, path):
        doc = json.loads(Path(path).read_text())
        if doc["version"] != 1:
            raise ValueError("incompatible case base")
        m = cls()
        for x in doc["cases"]:
            m._insert(Case(x["key"], tuple(x["vector"]), x["deficit"]))
        return m.freeze()

    def recall(self, state):
        if not self.frozen:
            raise ValueError("freeze before evaluation")
        if state.nuclear >= 19.99:
            return 0.0, ()
        q = features(state)
        weights = (5, 2, 1, 1, 1, 2, 1, 1, 1)
        near = []
        for c in self._data.values():
            dist = sum(w * (a - b) ** 2 for w, a, b in zip(weights, q, c.vector)) / sum(
                weights
            )
            if dist <= 0.08:
                near.append((dist, c.key, c.deficit))
        top = sorted(near)[:5]
        if not top:
            return 0.0, ()
        w = [1 / (0.005 + d) for d, _, _ in top]
        return sum(x * (c[2] > 1e-8) for x, c in zip(w, top)) / sum(w), tuple(
            c[1] for c in top
        )

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .exceptions import ProtocolError


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow", allow_inf_nan=False)


class Clock(Record):
    myID: int
    ticksGoneBy: int = Field(ge=0)
    tickLength: float = Field(gt=0)
    simulationIsPaused: bool
    simulationEnded: bool


class Rates(Record):
    desiredFlowRates: list[float]
    maxFlowRates: list[float]
    actualFlowRates: list[float]


class Flow(Record):
    type: str
    rates: Rates
    connections: list[str] = Field(default_factory=list)


class Fault(Record):
    id: int
    intensity: str
    length: str


class Module(Record):
    moduleName: str
    moduleType: str
    properties: dict[str, Any] = Field(default_factory=dict)
    producers: list[Flow] = Field(default_factory=list)
    consumers: list[Flow] = Field(default_factory=list)
    malfunctions: list[Fault]

    @property
    def store_unit(self) -> str | None:
        """Native BioSim labels. W on PowerStore is not an energy quantity."""
        if "currentLevel" not in self.properties:
            return None
        return STORE_UNITS.get(self.moduleType)

    def flow(self, side: str, kind: str) -> Flow:
        if side not in ("producers", "consumers"):
            raise ValueError("Invalid flow side")
        found = [f for f in getattr(self, side) if f.type.casefold() == kind.casefold()]
        if len(found) != 1:
            raise ProtocolError(f"{self.moduleName}: expected one {side}/{kind}")
        return found[0]


class State(Record):
    globals: Clock
    modules: dict[str, Module] = Field(min_length=1)

    @model_validator(mode="after")
    def check_keys(self):
        if any(name != mod.moduleName for name, mod in self.modules.items()):
            raise ValueError("Module name mismatch")
        return self

    @property
    def tick(self):
        return self.globals.ticksGoneBy

    @property
    def elapsed_hours(self):
        return self.tick * self.globals.tickLength


def decode(cls, raw):
    try:
        return cls.model_validate(raw)
    except ValidationError as exc:
        raise ProtocolError(str(exc)[:500]) from exc


def validate_state(state: State) -> list[str]:
    """Report inconsistencies without clipping or overwriting BioSim data."""
    issues = []
    for name, module in state.modules.items():
        p = module.properties
        for key, value in p.items():
            if isinstance(value, float) and not math.isfinite(value):
                issues.append(f"{name}.{key}: nonfinite")
        if "currentLevel" in p or "currentCapacity" in p:
            level, cap = p.get("currentLevel"), p.get("currentCapacity")
            if not all(
                type(v) in (float, int) and math.isfinite(v) for v in (level, cap)
            ):
                issues.append(f"{name}: invalid store data")
            elif level < 0 or cap < 0 or (not p.get("isPipe") and level > cap + 1e-5):
                issues.append(f"{name}: store out of range")
        for flow in module.producers + module.consumers:
            r = flow.rates
            if (
                len(
                    {
                        len(r.actualFlowRates),
                        len(r.maxFlowRates),
                        len(r.desiredFlowRates),
                    }
                )
                != 1
            ):
                issues.append(f"{name}.{flow.type}: rate vector mismatch")
            for target in flow.connections:
                if target not in state.modules and not valid_port(target, state):
                    issues.append(f"{name}: unknown connection {target}")
    return issues


def valid_port(target, state):
    parent, dot, port = target.rpartition(".")
    return (
        bool(dot)
        and parent in state.modules
        and state.modules[parent].moduleType == "SimEnvironment"
        and port in {"O2", "CO2", "Nitrogen", "Vapor", "Other", "H2", "Methane"}
    )


class Recovery(Record):
    tick: int
    restored: bool
    actual: float
    reason: str


STORE_UNITS = {
    **{kind + "Store": "mol" for kind in ("O2", "H2", "CO2", "Nitrogen", "Methane")},
    **{
        kind + "Store": "L"
        for kind in ("PotableWater", "DirtyWater", "GreyWater", "Water")
    },
    **{kind + "Store": "kg" for kind in ("DryWaste", "Food", "Biomass")},
    "PowerStore": "W",
}

"""One writer per paused BioSim simulation. Snapshots are observations, not restore points."""

import json
import math
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from threading import RLock
from urllib.parse import quote
from uuid import uuid4

from websockets.sync.client import connect

from .client import Client
from .exceptions import BioSimError, ProtocolError, ServerError, UncertainWrite
from .models import Clock, Module, Recovery, State, decode, validate_state
from .scenario import Scenario, load_scenario, parse_scenario


def serialized(fn):
    @wraps(fn)
    def locked(self, *args, **kwargs):
        with self._lock:
            return fn(self, *args, **kwargs)

    return locked


def segment(name):
    if (
        not isinstance(name, str)
        or not name.strip()
        or name in (".", "..")
        or "/" in name
    ):
        raise ValueError("Invalid path component")
    return quote(name, safe="")


def integer(response, key):
    if (
        not isinstance(response, dict)
        or type(response.get(key)) is not int
        or response[key] < 0
    ):
        raise ProtocolError(f"Expected nonnegative {key}")
    return response[key]


class BioSimAdapter:
    """Owns the HTTP client and optional per-run evidence directory."""

    def __init__(
        self,
        url="http://127.0.0.1:8009",
        *,
        directory=None,
        revision="unknown",
        timeout=10,
        transport=None,
    ):
        self.client = Client(url, timeout=timeout, transport=transport)
        self.directory = Path(directory) if directory is not None else None
        self.revision = revision

    load_scenario = staticmethod(load_scenario)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self.client.close()

    def list_simulations(self):
        result = self.client.request("GET")
        ids = result.get("simulations") if isinstance(result, dict) else None
        if not isinstance(ids, list) or any(type(i) is not int for i in ids):
            raise ProtocolError("Invalid simulation list")
        return ids

    def create_simulation(self, source: Scenario | Path | str):
        config = (
            parse_scenario(source.xml)
            if isinstance(source, Scenario)
            else load_scenario(source)
        )
        folder = None
        if self.directory is not None:
            folder = self.directory / uuid4().hex
            folder.mkdir(parents=True)
            (folder / "scenario.xml").write_bytes(config.xml)
        try:
            sid = integer(self.client.request("POST", "start", config.xml), "simId")
        except BioSimError as error:
            if isinstance(error, ServerError) and 400 <= error.status < 500:
                raise
            raise UncertainWrite(
                "Start unconfirmed. Inspect list_simulations before retry."
            ) from error
        run = Run(self.client, sid, config, folder, self.revision)
        run._event("start", **run.metadata)
        run._guard()
        return run


class Run:
    def __init__(self, client, sid, config, folder, revision):
        self.client = client
        self.id = sid
        self.folder = folder
        self.config = config
        self.metadata = {
            "sim_id": sid,
            "scenario_sha256": config.digest,
            "revision": revision,
            "hours_per_tick": config.hours,
        }
        self._lock = RLock()
        self._tick = 0
        self._blocked = False

    @property
    def tick(self):
        return self._tick

    def _event(self, kind, **data):
        if self.folder:
            entry = dict(
                time=datetime.now(UTC).isoformat(),
                kind=kind,
                tick=self.tick,
                **data,
            )
            with (self.folder / "events.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, allow_nan=False) + "\n")

    def _read(self, path=""):
        return self.client.request("GET", str(self.id) + path)

    def _check(self, clock):
        if (
            clock.myID != self.id
            or not clock.simulationIsPaused
            or not math.isclose(clock.tickLength, self.config.hours, rel_tol=1e-6)
        ):
            raise ProtocolError("Unexpected simulation, clock speed or unpaused engine")
        return clock

    @serialized
    def get_globals(self):
        return self._check(decode(Clock, self._read("/globals")))

    def _guard(self):
        if self._blocked:
            raise UncertainWrite(
                "Write outcome unknown. Inspect state and start a fresh run."
            )
        g = self.get_globals()
        if g.simulationEnded or g.ticksGoneBy != self.tick:
            raise ProtocolError("Simulation ended or advanced externally")

    def _write(self, method, path, body=None):
        self._guard()
        self._event("command", method=method, path=path, body=body)
        try:
            result = self.client.request(method, str(self.id) + path, body)
        except BioSimError as error:
            self._event("error", message=str(error))
            if isinstance(error, ServerError) and 400 <= error.status < 500:
                raise
            if path == "/tick":
                # Never resend the tick, even if the first read still shows the old counter.
                try:
                    current = self.get_globals().ticksGoneBy
                except BioSimError:
                    current = None
                if current == self.tick + 1:
                    self._event("reconciled", observed=current)
                    return {"ticks": current}
            self._blocked = True
            raise UncertainWrite(
                f"{path}: unconfirmed write, no automatic retry"
            ) from error
        self._event("ack", response=result)
        return result

    @serialized
    def get_state(self):
        state = decode(State, self._read())
        self._check(state.globals)
        if state.tick != self.tick:
            raise ProtocolError(
                f"Clock drift: expected {self.tick}, observed {state.tick}"
            )
        return state

    validate_state = staticmethod(validate_state)

    @serialized
    def advance_tick(self):
        result = self._write("POST", "/tick")
        try:
            if integer(result, "ticks") != self.tick + 1:
                raise ProtocolError("Unexpected tick acknowledgement")
        except ProtocolError:
            self._blocked = True
            raise
        self._tick += 1
        return self.get_state()

    @serialized
    def get_module(self, name):
        mod = decode(Module, self._read("/modules/" + segment(name)))
        if mod.moduleName != name:
            raise ProtocolError("Wrong module returned")
        return mod

    @serialized
    def get_log(self):
        """Requires server-side tick logging."""
        return self._read("/log")

    def get_resources(self):
        return {
            k: v
            for k, v in self.get_state().modules.items()
            if "currentLevel" in v.properties
        }

    def get_equipment(self):
        return {
            k: v
            for k, v in self.get_state().modules.items()
            if (v.consumers or v.producers)
            and "currentLevel" not in v.properties
            and v.moduleType not in ("CrewGroup", "SimEnvironment")
        }

    @serialized
    def set_flow_rate(self, module, side, kind, values):
        flow = self.get_module(module).flow(side, kind)
        limits = flow.rates.maxFlowRates
        if (
            not values
            or len(values) != len(limits)
            or any(
                type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= cap
                for x, cap in zip(values, limits)
            )
        ):
            raise ValueError(
                f"Expected one finite nonnegative rate per port, maxima {limits}"
            )
        path = f"/modules/{segment(module)}/{side}/{segment(flow.type)}"
        self._write("POST", path, {"desiredFlowRates": list(values)})
        updated = self.get_module(module).flow(side, kind).rates
        observed = updated.desiredFlowRates
        if len(observed) != len(values) or any(
            not math.isclose(x, y, rel_tol=1e-6) for x, y in zip(values, observed)
        ):
            raise ProtocolError("Requested rates not confirmed by readback")
        return updated

    @serialized
    def inject_failure(
        self, module, intensity="MEDIUM_MALF", length="PERMANENT_MALF", *, at_tick=None
    ):
        if intensity not in ("LOW_MALF", "MEDIUM_MALF", "SEVERE_MALF"):
            raise ValueError("Invalid intensity")
        if length not in ("PERMANENT_MALF", "TEMPORARY_MALF"):
            raise ValueError("Invalid fault length")
        payload = {"intensity": intensity, "length": length}
        if at_tick is not None:
            if type(at_tick) is not int or at_tick <= self.tick:
                raise ValueError("Expected future tick")
            # BioModule checks the zero-based tick counter before increment.
            payload["tickToOccur"] = at_tick - 1
        response = self._write(
            "POST", f"/modules/{segment(module)}/malfunctions", payload
        )
        if at_tick is not None:
            if not isinstance(response, dict) or not response.get("message"):
                raise ProtocolError("No scheduling acknowledgement")
            return None
        return integer(response, "malfunctionID")

    @serialized
    def clear_failure(self, module, fault_id):
        if type(fault_id) is not int or fault_id not in {
            f.id for f in self.get_module(module).malfunctions
        }:
            raise ValueError("Fault is not active on this module")
        self._write("DELETE", f"/modules/{segment(module)}/malfunctions/{fault_id}")
        if any(f.id == fault_id for f in self.get_module(module).malfunctions):
            raise ProtocolError("Fault still present")

    @serialized
    def verify_recovery(self, module, kind, *, after_tick, minimum):
        """Check measured producer output in a later tick. No implicit reset or advance."""
        if type(after_tick) is not int or not 0 <= after_tick < self.tick:
            raise ValueError("Advance past the intervention tick first")
        if (
            type(minimum) not in (int, float)
            or not math.isfinite(minimum)
            or minimum <= 0
        ):
            raise ValueError("Expected positive finite minimum")
        state = self.get_state()
        mod = state.modules[module]
        actual = sum(mod.flow("producers", kind).rates.actualFlowRates)
        reason = (
            "active_fault"
            if mod.malfunctions
            else "invalid_telemetry"
            if validate_state(state)
            else "below_minimum"
            if actual < minimum
            else "output_observed"
        )
        result = Recovery(
            tick=self.tick,
            restored=reason == "output_observed",
            actual=actual,
            reason=reason,
        )
        self._event(
            "verification",
            module=module,
            resource=kind,
            minimum=minimum,
            result=result.model_dump(),
        )
        return result

    @serialized
    def record_snapshot(self, directory=None):
        folder = Path(directory) if directory is not None else self.folder
        if folder is None:
            raise ValueError("Supply a snapshot directory")
        folder.mkdir(parents=True, exist_ok=True)
        state = self.get_state()
        payload = dict(
            **self.metadata,
            issues=validate_state(state),
            state=state.model_dump(),
            store_units={
                k: m.store_unit for k, m in state.modules.items() if m.store_unit
            },
        )
        target = folder / f"snapshot-{self.tick:08d}-{uuid4().hex}.json"
        tmp = target.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, allow_nan=False), encoding="utf-8")
        tmp.replace(target)
        self._event("snapshot", file=target.name)
        return target

    @contextmanager
    def telemetry(self, timeout=10):
        url = self.client.url.replace("http", "ws", 1) + f"/ws/simulation/{self.id}"
        with connect(
            url, open_timeout=timeout, close_timeout=timeout, proxy=None
        ) as socket:

            def receive():
                state = decode(State, json.loads(socket.recv(timeout=timeout)))
                self._check(state.globals)
                # BioDriver notifies listeners before incrementing its counter.
                # Treat WebSocket frames as notifications. HTTP supplies the latest committed state.
                return self.get_state()

            yield receive

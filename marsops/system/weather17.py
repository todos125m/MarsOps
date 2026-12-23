"""Local Viking 2 harmonic climatology, separate from the generic M16 default."""
from math import cos, sin, isfinite, fsum
from .environment import Environment

LATITUDE = 47.64  # planetocentric


def basis(ls, angle):
    season = [f(k * ls) for k in (1, 2, 3) for f in (cos, sin)]
    daily = [f(k * angle) for k in (1, 2) for f in (cos, sin)]
    return [1., *season, *daily, *(x*y for x in season[:4] for y in daily)]


class VikingEnvironment(Environment):
    """Use measured seasonal and diurnal cycles only at the calibration site."""
    def __init__(self, model, *, ls0_deg=0.0, cleaning_interval_hours=720):
        super().__init__(latitude_deg=LATITUDE, ls0_deg=ls0_deg,
                         cleaning_interval_hours=cleaning_interval_hours)
        if model["site"] != "VL2" or model["version"] != 1:
            raise ValueError("expected VL2 v1")
        self.coefficients = tuple(tuple(model[k]) for k in ("temp_c", "pressure_pa"))
        if any(len(c) != len(basis(0, 0)) or not all(map(isfinite, c))
               for c in self.coefficients):
            raise ValueError("invalid harmonic coefficients")

    def climate(self, ls, angle, severity=0.0):
        if severity != 0:
            raise ValueError("no calibrated storm response")
        x = basis(ls, angle)
        return tuple(fsum(a*b for a, b in zip(c, x)) for c in self.coefficients)


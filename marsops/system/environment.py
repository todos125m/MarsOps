"""M03 deterministic low-latitude Mars climate proxy, exchange version 1.0."""

from math import asin, cos, exp, isfinite, pi, radians, sin, tau

from marsops.system.contract import Weather

SOL_HOURS = 24 * 1.0274912517
YEAR_HOURS = 24 * 360 / 0.52402073
PERIHELION = radians(251)
SUBSTEPS = 6


def _center(m):
    """Truncated Mars24 equation of center in radians, fixed J2000 coefficients."""
    return radians(
        10.691 * sin(m)
        + 0.623 * sin(2 * m)
        + 0.050 * sin(3 * m)
        + 0.005 * sin(4 * m)
        + 0.0005 * sin(5 * m)
    )


def _eot(ls, center):
    return (
        radians(2.861 * sin(2 * ls) - 0.071 * sin(4 * ls) + 0.002 * sin(6 * ls))
        - center
    )


def _real(x, lower, upper):
    if type(x) not in (int, float) or not isfinite(x) or not lower <= x <= upper:
        raise ValueError(f"value must be in [{lower},{upper}]")


class Environment:
    """One local column. At model start the local apparent solar time is midnight."""

    def __init__(
        self,
        *,
        latitude_deg=0.0,
        ls0_deg=0.0,
        storm_start_hour=None,
        storm_hours=720,
        storm_tau=8.5,
        cleaning_interval_hours=720,
    ):
        _real(latitude_deg, -90, 90)
        _real(ls0_deg, 0, 360)
        _real(storm_tau, 0.6, 15)
        if storm_start_hour is not None and (
            type(storm_start_hour) is not int or storm_start_hour < 0
        ):
            raise ValueError("invalid storm start")
        if type(storm_hours) is not int or storm_hours <= 0:
            raise ValueError("storm duration must be positive hours")
        if cleaning_interval_hours is not None and (
            type(cleaning_interval_hours) is not int or cleaning_interval_hours <= 0
        ):
            raise ValueError("invalid cleaning interval")
        self._hour = 0
        self._latitude = radians(latitude_deg)
        ls = radians(ls0_deg)
        # Invert the monotone equation for initial true anomaly by fixed point.
        target = ls - PERIHELION
        m = target
        for _ in range(20):
            m = target - _center(m)
        self._m0 = m
        self._eot0 = _eot(ls, _center(m))
        self._storm = storm_start_hour
        self._duration = storm_hours
        self._tau = storm_tau
        self._cleaning = cleaning_interval_hours
        self._clean_fraction = 1.0

    def _sample(self, h):
        m = self._m0 + tau * h / YEAR_HOURS
        center = _center(m)
        ls = PERIHELION + m + center
        dec = asin(0.42565 * sin(ls)) + radians(0.25) * sin(ls)
        distance = 1.52367934 * (
            1.00436
            - 0.09309 * cos(m)
            - 0.004336 * cos(2 * m)
            - 0.00031 * cos(3 * m)
            - 0.00003 * cos(4 * m)
        )
        angle = tau * h / SOL_HOURS - pi + _eot(ls, center) - self._eot0
        mu = max(
            0.0,
            sin(self._latitude) * sin(dec)
            + cos(self._latitude) * cos(dec) * cos(angle),
        )
        warm = cos(ls - PERIHELION)
        background = 0.45 + 0.15 * warm
        envelope = 0.0
        if self._storm is not None:
            phase = (h - self._storm) / self._duration
            if 0 < phase < 1:
                envelope = min(1.0, 5 * phase, 5 * (1 - phase))
        opacity = background + (self._tau - background) * envelope
        severity = min(1.0, (opacity - background) / (8.5 - background))
        # Direct beam plus a broadband diffuse proxy. No panel losses here.
        beam = exp(-opacity / max(0.05, mu))
        scatter = 0.50 * (1 - beam) * exp(-0.30 * opacity)
        solar = 1361 * mu * (beam + scatter) / (distance**2)
        temp, pressure = self.climate(ls, angle, severity)
        return solar, temp, pressure, opacity, severity

    def climate(self, ls, angle, severity=0.0):
        """Ambient Celsius and pascals at solar longitude and hour angle in radians."""
        warm = cos(ls - PERIHELION)
        temp = (
            -55
            + 7 * warm
            + 18 * sin(ls) * sin(self._latitude)
            - 25 * sin(self._latitude) ** 2
        )
        temp += (30 - 15 * severity) * cos(self._latitude) * cos(angle - pi / 4)
        pressure = 635 * (
            1
            + 0.11 * warm
            + 0.015 * cos(angle)
            + (0.01 + 0.02 * severity) * cos(2 * angle)
        )
        return temp, pressure

    def step(self, hour: int) -> Weather:
        if type(hour) is not int or hour != self._hour:
            raise ValueError(f"expected hour {self._hour}")
        clean = self._clean_fraction
        if self._cleaning and hour % self._cleaning == 0:
            clean = 1.0
        samples = [self._sample(hour + (i + 0.5) / SUBSTEPS) for i in range(SUBSTEPS)]
        solar, temp, pressure, opacity, severity = (
            sum(values) / SUBSTEPS for values in zip(*samples)
        )
        retention = (1 - 0.002 * (1 + 4 * severity)) ** (1 / SOL_HOURS)
        result = Weather(
            hour, solar, temp, pressure, opacity, 1 - clean * retention**0.5
        )
        self._clean_fraction = clean * retention
        self._hour += 1
        return result

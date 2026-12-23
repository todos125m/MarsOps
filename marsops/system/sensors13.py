"""Forward synthetic reactor telemetry. All times are hours after restoration."""
from random import Random

MODES = ('mixed', 'healthy', 'abrupt', 'shift')


def generate(key: str, mode='mixed', *, hours=24) -> tuple[list[tuple[float, float, float]], int | None]:
    """Return hourly residual triples (24 by default) plus the first failed hour, if any.

    The sample at failure is contemporaneous and must never be credited as a
    forecast. Use only samples strictly preceding that hour when scoring lead.
    """
    if type(hours) is not int or hours < 1:
        raise ValueError("hours must be a positive integer")
    if not isinstance(key, str) or mode not in MODES:
        raise ValueError('expected string key and valid telemetry mode')
    # Keep the physical trajectory invariant under changes to measurement noise.
    plant = Random('m13/plant/' + key)
    sensor = Random('m13/sensor/' + key)
    damage = rate = 0.0
    onset = None
    remaining = 0
    flare = 0.0
    rows = []
    for hour in range(hours):
        if onset is None:
            if mode in ('mixed', 'shift'):
                if not rate and plant.random() < .034:
                    rate = plant.uniform(.095, .155)
                if rate:
                    damage += max(.025, plant.gauss(rate, .034))
            if hour >= 3:
                shock = mode == 'abrupt' and plant.random() < .10
                if mode in ('mixed', 'shift'):
                    shock = plant.random() < .008
                if shock:
                    damage = 1.0
                if damage >= 1:
                    onset = hour
                    damage = 1.0

        if remaining == 0 and sensor.random() < .038:
            remaining = sensor.choice((1, 2))
            flare = sensor.uniform(1.8, 3.8)
        common = sensor.gauss(0, .24) + (flare if remaining else 0)
        remaining = max(0, remaining - 1)
        gain, bias, noise = (.72, .45, 1.32) if mode == 'shift' else (1., 0., .97)
        rows.append(tuple(gain * damage * scale + bias + common + sensor.gauss(0, noise)
                          for scale in (5., 4.5, 4.)))
    return rows, onset


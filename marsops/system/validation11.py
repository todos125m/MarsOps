"""M11 audit of the potable store. No adjustment is fed to the controller."""
from math import fsum, isclose
from struct import Struct

_FLOAT = Struct('!f')


def binary32(x):
    return _FLOAT.unpack(_FLOAT.pack(x))[0]


def audit_water(rows, initial=8000.0):
    """Replay unsaturated, six-person LiveBridge transfers in Java operation order."""
    before = initial
    process, crew, wash, net, draws = [], [], [], [], []
    for hour, row in enumerate(rows):
        if int(row['hour']) != hour or int(row['tick']) != hour+1:
            raise ValueError('trace clock')
        delta, drink, hygiene, actual = (float(row[k]) for k in
                                         ('water_delta','drink','hygiene','water'))
        if (int(row['alive']) != 6 or drink != 6*binary32(.1667)
                or binary32(hygiene) != binary32(.1)
                or not 2 < before + delta < 10000):
            raise ValueError('outside six-person unconstrained replay')
        start = binary32(before)
        after_flow = binary32(start + binary32(delta))
        after_drink = after_flow
        for _ in range(6):
            after_drink = binary32(after_drink - binary32(.1667))
        end = binary32(after_drink - binary32(hygiene))
        if end != binary32(actual):
            raise ValueError(f'unmodeled potable flow at {hour}')
        process.append(after_flow - start - delta)
        crew.append(after_drink - after_flow + drink)
        wash.append(end - after_drink + hygiene)
        net.append(delta - drink - hygiene)
        draws.append(drink + hygiene)
        before = actual
    if not net:
        raise ValueError('empty trace')
    double = initial + fsum(net)
    split = dict(process=fsum(process), drink=fsum(crew), hygiene=fsum(wash),
                 endpoint_decimal=(before-binary32(before))-(initial-binary32(initial)))
    drift = before-double
    if not isclose(fsum(split.values()), drift, abs_tol=1e-8):
        raise ValueError('residual is not closed')
    return dict(hours=len(net), store_kg=before, ledger_kg=double, drift_kg=drift,
                terms_kg=split, percent_of_draw=100*drift/fsum(draws))


"""Rebuild and score Viking 2 climatology from the bundled NASA PDS table."""
import hashlib
import json
from collections import defaultdict
from math import radians, pi, tau, sqrt, fsum
from pathlib import Path
from statistics import fmean
from marsops.system.environment import Environment
from marsops.system.weather17 import LATITUDE, VikingEnvironment, basis

ROOT = Path(__file__).resolve().parents[1] / "evidence/physics17/weather"
SHA = "0b284e951d0a195e93999bdc81538399b2800593cfcb820f88f2ba37a126f9ff"
CUT = 669
KEYS = ("temp_c", "pressure_pa")


def parse(line):
    if line[:4] != " VL2":
        return
    sol, slot = int(line[14:19]), int(line[19:22])
    ls = radians(float(line[6:14]))
    angle = tau * (slot - .5) / 25 - pi
    temp = None if line[99:102].strip() else float(line[85:92]) - 273.15
    pressure = None if line[82:85].strip() else float(line[76:82]) * 100
    return sol, ls, angle, temp, pressure


def rows():
    raw = (ROOT / "raw/vl_tbin.dat").read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("unexpected PDS input")
    return [r for line in raw.decode("ascii").splitlines() if (r := parse(line))]


def fit(data, col):
    # Small ridge least-squares system, Gaussian elimination with row pivoting.
    samples = [basis(r[1], r[2]) + [r[col]] for r in data
               if r[0] <= CUT and r[col] is not None]
    columns = list(zip(*samples))
    matrix = [[fsum(map(float.__mul__, x, y)) for y in columns]
              for x in columns[:-1]]
    n = len(matrix)
    for i in range(1, n):
        matrix[i][i] += 1e-5
    for i in range(n):
        pivot = max(range(i, n), key=lambda j: abs(matrix[j][i]))
        matrix[i], matrix[pivot] = matrix[pivot], matrix[i]
        row = matrix[i]
        if abs(row[i]) < 1e-12:
            raise ValueError("insufficient training observations")
        matrix[i] = [v / row[i] for v in row]
        for j in range(n):
            if j != i:
                a = matrix[j][i]
                matrix[j] = [v - a*w for v, w in zip(matrix[j], matrix[i])]
    return [row[-1] for row in matrix]


def score(data, model):
    old = Environment(latitude_deg=LATITUDE)
    new = VikingEnvironment(model)
    result = {}
    for i, key in enumerate(KEYS):
        train = [r[3+i] for r in data if r[0] <= CUT and r[3+i] is not None]
        mean = fmean(train)
        prior = {(r[0], r[2]): r[3+i] for r in data if r[0] <= CUT}
        paired = []
        errors = defaultdict(list)
        daily = defaultdict(list)
        for r in data:
            sol, ls, angle = r[:3]
            value = r[3+i]
            if sol <= CUT or value is None:
                continue
            for name, prediction in (("m16", old.climate(ls, angle)[i]),
                                     ("train_mean", mean),
                                     ("m17", new.climate(ls, angle)[i])):
                errors[name].append(prediction - value)
            last_year = prior.get((sol-669, angle))
            if last_year is not None:
                paired.append((abs(last_year-value), abs(errors["m17"][-1])))
            daily[sol].append(abs(errors["m16"][-1]) - abs(errors["m17"][-1]))
        stats = {k: dict(mae=fmean(map(abs, e)), rmse=sqrt(fmean(v*v for v in e)),
                         bias=fmean(e)) for k, e in errors.items()}
        stats["annual_matched"] = dict(bins=len(paired),
                                       repeat_mae=fmean(x for x,y in paired),
                                       m17_mae=fmean(y for x,y in paired))
        result[key] = dict(train_bins=len(train), test_bins=len(errors["m17"]),
                           test_sols=len(daily), improved_sols=sum(fmean(d)>0 for d in daily.values()),
                           mae_drop_pct=100*(1-stats["m17"]["mae"]/stats["m16"]["mae"]), **stats)
    return result


def main():
    data = rows()
    model = dict(site="VL2", version=1, train_end_sol=CUT,
                 **{key: fit(data, i+3) for i, key in enumerate(KEYS)})
    report = score(data, model)
    for name, obj in (("model", model), ("summary", report)):
        (ROOT / (name + ".json")).write_text(json.dumps(obj, indent=2)+"\n", encoding="utf8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()


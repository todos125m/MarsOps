"""Recompute measured LG M50 cell validation offline. See docs/battery17.md."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from statistics import mean, median
import csv
import json

from marsops.system.battery17 import fit

ROOT = Path('evidence/physics17/battery')
URL = 'https://zenodo.org/records/4032561/files/'
HASH = {
    '02':'650e7f9ac5217b4db158047e50b6b464100b13f4859002421114edebca629b35',
    '03':'fcc13423786d6044f3ec41b1b278fb1d42ff55018666be743243f7c34b1b98cb',
    '04':'e1cbb60e79911824d5559f12db8e8ecdd4781d077a45f5b1ecbcf103aa271d9e',
}
CURRENT = {7:.5,12:2.5,17:5.,22:7.5}


def extract(cell):
    path = ROOT/f'LGM50_cell{cell}.csv'
    if sha256(path.read_bytes()).hexdigest() != HASH[cell]:
        raise ValueError('unexpected source file')
    groups = {step:[] for step in CURRENT}
    with path.open(encoding='latin1',newline='') as f:
        for _ in range(13):
            next(f)
        for row in csv.DictReader(f):
            step = int(row['Step'])
            if step in groups and row['Md']=='D':
                groups[step].append(row)
    for step,data in groups.items():
        current = CURRENT[step]
        actual = median(float(r['Current [A]']) for r in data)
        volts = float(data[-1]['Voltage [V]'])
        if abs(actual-current)>.02 or abs(volts-2.5)>.01:
            raise ValueError('unexpected discharge protocol')
        yield dict(cell=cell, step=step, current_a=current, median_a=actual,
                   samples=len(data), start_temp_c=float(data[0]['Temperature Cell [degC]']),
                   end_temp_c=float(data[-1]['Temperature Cell [degC]']),
                   cutoff_v=volts, measured_wh=float(data[-1]['Energy [Wh]']))


def evaluate():
    train = [row for cell in ('02','03') for row in extract(cell)]
    model = fit((r['current_a'],r['measured_wh']) for r in train)
    fixed = mean(r['measured_wh'] for r in train)
    test = list(extract('04'))
    for r in test:
        estimates = dict(nominal=.95*5*3.6, train_mean=fixed, rate=model.predict(r['current_a']))
        r['estimated_wh'] = estimates
        r['abs_error_wh'] = {k:abs(v-r['measured_wh']) for k,v in estimates.items()}
    errors = {k:mean(r['abs_error_wh'][k] for r in test) for k in ('nominal','train_mean','rate')}
    return dict(source='https://doi.org/10.5281/zenodo.4032561', license='CC BY 4.0',
                sha256=HASH, training=train, heldout=test, model=asdict(model), mae_wh=errors)


if __name__ == '__main__':
    result = evaluate()
    (ROOT/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(result['mae_wh'], result['model'])
    for row in result['heldout']:
        print(row)


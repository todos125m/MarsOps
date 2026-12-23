"""Replay the archived MER-B Pancam atmospheric opacity product, chronological splits."""
import csv
import json
import sys
from random import Random
from collections import defaultdict
from hashlib import sha256
from math import ceil, fsum, isfinite, sqrt
from pathlib import Path
from statistics import median
from urllib.request import urlopen
from xml.etree import ElementTree

from marsops.system.dust17 import fit, forecast, m16_background, seasonal

ROOT = Path('evidence/physics17/dust')
BASE = 'https://pds-geosciences.wustl.edu/mer/mer1_mer2-m-pancam-5-atmos-opacity-v1/merao_1xxx/data/'
STEM = '1tau880_5106_20181207a'
HASH = {'tab':'e26dc34e5d783784b5b8fc864b492f33928553ddf0fe2833984476a245f8e37b',
        'xml':'43a158f951a82e2b250b3141166124d724b14d62be3c6f02cc73bbd7d50212c5'}
PROTOCOL = dict(train_end=3300,validation_end=4000,half_lives=[2,4,8,16,32,64,128],
                primary='MAE', unit='observed sol', high_tau=1.)
METHODS = ('m16','seasonal','persistence','forecast')


def product(ext, fetch=False):
    path = ROOT/'raw'/f'{STEM}.{ext}'
    if fetch:
        with urlopen(BASE+path.name,timeout=45) as response:
            data = response.read()
    else:
        data = path.read_bytes()
    if sha256(data).hexdigest()!=HASH[ext]:
        raise ValueError(f'unexpected PDS product bytes: {ext}')
    if fetch:
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(data)
    return data


def group(records):
    daily = defaultdict(list)
    for r in records:
        if len(r)!=8:
            raise ValueError('column mismatch')
        ls,local,tau,error = (float(r[i]) for i in (1,3,6,7))
        if not all(map(isfinite,(ls,local,tau,error))):
            raise ValueError('nonfinite PDS record')
        if tau==-1. or error==-1.:
            continue
        if min(local,tau,error)<0:
            raise ValueError('unexpected invalid entry')
        daily[ceil(local)].append((ls,tau))
    result = []
    for sol,pairs in sorted(daily.items()):
        ref = pairs[0][0]
        ls = median(ref+((x-ref+180)%360-180) for x,_ in pairs)
        result.append((sol,ls%360,median(v for _,v in pairs)))
    return result,sum(map(len,daily.values()))


def observations(fetch=False):
    xml = ElementTree.fromstring(product('xml',fetch))
    tab = product('tab',fetch)
    table = xml.find('.//{*}Table_Delimited')
    offset = int(table.findtext('{*}offset'))
    records = list(csv.reader(tab[offset:].decode('ascii').splitlines()))
    if len(records)!=int(table.findtext('{*}records')):
        raise ValueError('record count mismatch')
    sols,valid = group(records)
    return sols,dict(records=len(records),valid=valid,sols=len(sols),
                     lid=xml.findtext('.//{*}logical_identifier')+'::'+xml.findtext('.//{*}version_id'),
                     doi='10.17189/1518992',author='M. Lemmon',file_sha256=HASH,
                     urls=[BASE+STEM+'.'+ext for ext in HASH],
                     rights='https://pds-geosciences.wustl.edu/faq.html')


def predict(source,targets,model):
    last,_,prev = source
    for sol,ls,actual in targets:
        age = sol-last
        yield dict(sol=sol,age=age,ls=ls,actual=actual,m16=m16_background(ls),
                   seasonal=seasonal(ls,model),persistence=prev,
                   forecast=forecast(ls,prev,age,model))
        # Availability assumption: each previous observed sol is available by the next.
        last,prev = sol,actual


def scores(rows):
    output = {'n':len(rows)}
    if not rows:
        return output
    for name in METHODS:
        err = [x[name]-x['actual'] for x in rows]
        output[name] = dict(mae=fsum(map(abs,err))/len(err),
                            rmse=sqrt(fsum(e*e for e in err)/len(err)),
                            bias=fsum(err)/len(err),max_abs=max(map(abs,err)))
    return output


def train(sols):
    a,b = PROTOCOL['train_end'],PROTOCOL['validation_end']
    training = [r for r in sols if r[0]<=a]
    validation = [r for r in sols if a<r[0]<=b]
    model = fit(training)
    losses = {}
    for life in PROTOCOL['half_lives']:
        r = list(predict(training[-1],validation,dict(model,half_life=life)))
        losses[life] = scores(r)['forecast']['mae']
    model['half_life'] = min(losses,key=losses.get)
    return model,dict(train_n=len(training),validation_n=len(validation),
                      validation_mae=losses),validation[-1]


def paired_interval(rows, block=30):
    """Post-hoc sensitivity to serial dependence, resampling observed-sol blocks."""
    diffs = [abs(r['persistence']-r['actual'])-abs(r['forecast']-r['actual']) for r in rows]
    n = len(diffs)
    if block>n:
        raise ValueError('block exceeds sample')
    rng = Random(1717)
    cyclic = diffs+diffs[:block]
    draws = []
    for _ in range(2000):
        sample = []
        while len(sample)<n:
            i = rng.randrange(n)
            sample.extend(cyclic[i:i+block])
        draws.append(fsum(sample[:n])/n)
    draws.sort()
    return dict(block=block,draws=len(draws),mae_gain=fsum(diffs)/n,
                p025=draws[49],p975=draws[1949])


def evaluate(sols):
    model,info,prev = train(sols)
    rows = list(predict(prev,[r for r in sols if r[0]>PROTOCOL['validation_end']],model))
    return model,dict(**info,test=scores(rows),
                      consecutive=scores([r for r in rows if r['age']==1]),
                      interrupted=scores([r for r in rows if r['age']>1]),
                      high=scores([r for r in rows if r['actual']>=PROTOCOL['high_tau']]),
                      paired_bootstrap=paired_interval(rows),first=rows[0]['sol'],last=rows[-1]['sol']),rows


if __name__=='__main__':
    sols,metadata = observations('--fetch' in sys.argv)
    model,report,rows = evaluate(sols)
    for name,value in [('source',metadata),('model',model),('results',report),('protocol',PROTOCOL)]:
        (ROOT/f'{name}.json').write_text(json.dumps(value,indent=2,allow_nan=False))
    with (ROOT/'heldout.csv').open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(metadata,model,report)



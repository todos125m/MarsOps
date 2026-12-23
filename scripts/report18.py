"""English paired report. Reads frozen campaign rows without rerunning the simulator."""
from collections import Counter, defaultdict
import csv
import json
from math import fsum, isfinite
from pathlib import Path
from random import Random

ROOT = Path('evidence/integration18')
COHORTS = ('replay', 'fresh', 'holdout')
POLICIES = ('base', 'm17', 'm18')
GAPS = ('unmet','oxygen_gap','water_gap','food_gap','scrubber_loss_hours','flex_gap')
EPS = 1e-8
DRAWS = 2000
SEED = 18017


def status(ref, candidate):
    delta = [candidate[k]-ref[k] for k in GAPS]
    better, worse = min(delta)<-EPS, max(delta)>EPS
    return ('tradeoff' if better else 'worse') if worse else ('better' if better else 'tie')


def tail90(values):
    """Worst 10% by empirical mass with fractional weight at the boundary."""
    x = sorted(values,reverse=True)
    if not x:
        raise ValueError('empty empirical distribution')
    whole,rem = divmod(len(x),10)
    return (10*fsum(x[:whole])+rem*x[whole])/len(x)


def validate(rows):
    if not rows or len(set(r['key'] for r in rows))!=len(rows):
        raise ValueError('missing or duplicate matched missions')
    for r in rows:
        if type(r['days']) is not int or r['days']<=0 or not r['key']:
            raise ValueError('invalid horizon or id')
        if not isinstance(r['changes'],list) or not all(type(h) is int for h in r['changes']):
            raise ValueError('expected changed hours')
        for label in POLICIES:
            data = r[label]
            if any(k in data and data[k]!=r[k] for k in ('key','days')):
                raise ValueError('unmatched mission')
            for k in GAPS:
                if type(data[k]) not in (int,float) or not isfinite(data[k]) or data[k]<-EPS:
                    raise ValueError(f'invalid {label} {k}')


def transition(a,b):
    return dict(before=len(a), after=len(b), removed=sorted(a-b),
                persistent=sorted(a&b), introduced=sorted(b-a))


def deltas(rows,ref,new):
    report = {}
    for k in GAPS:
        d = {r['key']:r[new][k]-r[ref][k] for r in rows}
        down = {i:v for i,v in d.items() if v < -EPS}
        up = {i:v for i,v in d.items() if v > EPS}
        report[k] = dict(delta=fsum(d.values()), better=len(down), worse=len(up),
                         ties=len(rows)-len(up)-len(down), increases=up,decreases=down)
    report['joint'] = dict(Counter(status(r[ref],r[new]) for r in rows))
    return report


def bootstrap(rows):
    # Draw the entire matched mission, keeping each horizon's sample count fixed.
    strata = defaultdict(list)
    for r in rows:
        a,b = r['m17'],r['m18']
        strata[r['days']].append((b['unmet']-a['unmet'],b['flex_gap']-a['flex_gap'],
            int(status(r['base'],b)=='worse')-int(status(r['base'],a)=='worse')))
    rng = Random(SEED)
    samples = {'unmet':[], 'flex_gap':[], 'costly':[]}
    for _ in range(DRAWS):
        draw = []
        for d in sorted(strata):
            draw.extend(rng.choices(strata[d],k=len(strata[d])))
        for k,v in zip(samples,zip(*draw)):
            samples[k].append(fsum(v))
    result = {}
    for k,v in samples.items():
        v.sort()
        result[k] = [v[DRAWS//40-1],v[DRAWS*39//40-1]]
    return result


def summarize(rows, detailed=True):
    validate(rows)
    out = dict(n=len(rows),events=sum(r['onset'] is not None for r in rows),
               changed=sum(bool(r['changes']) for r in rows),
               changed_hours=sum(len(r['changes']) for r in rows))
    costly,critical = {},{}
    for label in POLICIES:
        c = [r[label]['unmet'] for r in rows]
        values = {k:fsum(r[label][k] for r in rows) for k in GAPS}
        costly[label]={r['key'] for r in rows if status(r['base'],r[label])=='worse'}
        critical[label]={r['key'] for r in rows if r[label]['unmet']-r['base']['unmet']>EPS}
        values.update(critical_count=sum(t>EPS for t in c), worst=max(c),cvar90=tail90(c),
                      costly=len(costly[label]),critical_worse_vs_m13=len(critical[label]))
        if all('min_soc' in r[label] for r in rows):
            values['min_soc'] = min(r[label]['min_soc'] for r in rows)
        out[label] = values
    if all('neutral' in r for r in rows):
        out['neutral'] = dict(
            costly=sum(status(r['base'],r['neutral'])=='worse' for r in rows),
            unmet=fsum(r['neutral']['unmet'] for r in rows),
            critical_count=sum(r['neutral']['unmet']>EPS for r in rows),
            flex_gap=fsum(r['neutral']['flex_gap'] for r in rows))
    out['costly'] = transition(costly['m17'],costly['m18'])
    out['critical_vs_m13'] = transition(critical['m17'],critical['m18'])
    changes = out['paired'] = deltas(rows,'m17','m18')
    gap = changes['unmet']
    ids = gap['increases']
    out['critical_cases'] = dict(improved=sorted(gap['decreases']),worse=sorted(ids),
        ties=gap['ties'], worst_excess=max(ids.values(),default=0.),sum_excess=fsum(ids.values()),
        cvar90_excess=tail90(ids.get(r['key'],0.) for r in rows))
    if detailed:
        out['vs_m13'] = {k:deltas(rows,'base',k) for k in ('m17','m18')}
        out['bootstrap'] = bootstrap(rows)
        out['by_days'] = {str(d):summarize([r for r in rows if r['days']==d],False)
                          for d in sorted(set(r['days'] for r in rows))}
    return out


def cases(cohort,rows):
    for r in rows:
        out = dict(cohort=cohort,key=r['key'],days=r['days'],onset=r['onset'],
                   changed_hours=len(r['changes']),status_m18_vs_m17=status(r['m17'],r['m18']))
        for label,title in zip(POLICIES,('m13','m17','m18')):
            out[title+'_vs_m13'] = status(r['base'],r[label])
            out.update({title+'_'+k:r[label][k] for k in GAPS})
        out.update({'delta_'+k:r['m18'][k]-r['m17'][k] for k in GAPS})
        yield out


def summary_csv(results):
    for cohort,group in results.items():
        for days,stats in [('all',group),*group['by_days'].items()]:
            for label,title in zip(POLICIES,('M13','M17','M18')):
                yield dict(cohort=cohort,days=days,n=stats['n'],events=stats['events'],
                           policy=title,**stats[label])


def markdown(results):
    lines = ['# M18 paired simulation results','',
        'M13 is the fixed reference for costly missions. M17 uses RobustMPC and M18 uses PhysicsMPC. '
        'Results cover matched simulations. They do not establish real-world reliability. '
        'Replay and fresh retain earlier M16 scenario IDs. Only holdout uses new scenario IDs. Energy is in kWh.',
        '', '## Mission totals and tail risk','',
        '| Cohort | Policy | Missions | Costly vs M13 | With critical deficit | Critical total | Worst | CVaR90 | Flexible gap |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for group,s in results.items():
        for key,name in zip(POLICIES,('M13','M17','M18')):
            r = s[key]
            lines.append(f"| {group} | {name} | {s['n']} | {r['costly']} | {r['critical_count']} | "
                         f"{r['unmet']:.3f} | {r['worst']:.3f} | {r['cvar90']:.3f} | {r['flex_gap']:.3f} |")
    lines += ['', '## Changes from M17 to M18','',
        'Negative changes mean smaller gaps or fewer costly missions. Brackets give paired 95% bootstrap intervals.',
        '', '| Cohort | Different commands | Critical improved / tied / worse | Critical change | Flexible change | Costly change |',
        '|---|---:|---:|---:|---:|---:|']
    for group,s in results.items():
        q = s['paired']['unmet']
        cells = []
        for metric in ('unmet','flex_gap','costly'):
            v = s['m18'][metric]-s['m17'][metric]
            a,b = s['bootstrap'][metric]
            fmt = '+.0f' if metric=='costly' else '+.3f'
            cells.append(f'{v:{fmt}} [{a:{fmt}}, {b:{fmt}}]')
        lines.append(f"| {group} | {s['changed']} | {q['better']} / {q['ties']} / {q['worse']} | "
                     +' | '.join(cells)+' |')
    lines += ['']
    for group,s in results.items():
        c = s['costly']
        r = s['critical_cases']
        lines.append(f"- **{group}** had {s['events']} repeat failures. Of the previously costly cases, "
                     f"{len(c['removed'])} left that category and {len(c['persistent'])} remained. "
                     f"{len(c['introduced'])} became costly. Across missions with higher critical deficits, "
                     f"the increases totaled {r['sum_excess']:.3f} kWh. The largest increase was {r['worst_excess']:.3f} kWh.")
    lines += ['', '## Six-gap comparison against M13','',
              '| Cohort | Policy | Better | Tied | Worse (costly) | Trade-off | Critical higher than M13 |',
              '|---|---|---:|---:|---:|---:|---:|']
    for group,s in results.items():
        for label in ('m17','m18'):
            r = s['vs_m13'][label]
            counts = [r['joint'].get(k,0) for k in ('better','tie','worse','tradeoff')]
            lines.append(f"| {group} | {label.upper()} | "+' | '.join(map(str,counts))+f" | {r['unmet']['worse']} |")
    if all('neutral' in s for s in results.values()):
        lines += ['', '## Calibration ablation', '',
                  'The neutral run keeps the new charging rules and uses the original load and PV profiles with nominal stored energy. Compare these rows with M18 above to isolate the joint contribution of the planning adjustments.', '',
                  '| Cohort | Neutral costly | Neutral critical total | Neutral with deficit | Neutral flexible gap |',
                  '|---|---:|---:|---:|---:|']
        for group,s in results.items():
            r = s['neutral']
            lines.append(f"| {group} | {r['costly']} | {r['unmet']:.3f} | {r['critical_count']} | {r['flex_gap']:.3f} |")
    lines += ['', '## Interpretation','',
        'A mission is costly when at least one gap increases against M13 and none decreases, using a tolerance of 1e-8. '
        'The six gaps cover critical energy, flexible energy, oxygen, water, food and scrubber loss hours. '
        'A trade-off can leave the costly category even when a particular outcome worsens. '
        'The critical counts in the first table measure actual shortages. The second table compares their magnitude between policies.',
        '', 'CVaR90 averages the highest 10% of mission deficits with fractional weighting at the cutoff. '
        f'Each of {DRAWS:,} bootstrap draws resamples matched missions with replacement within each horizon, '
        f'using seed {SEED}. Intervals describe scenario sampling under the simulator. They exclude model error. '
        'An interval of zero width does not rule out rare failures outside these scenarios.',
        '', '[Horizon totals](summary.csv) · [All mission deltas](cases.csv) · [Affected IDs and detailed results](summary.json)']
    return '\n'.join(lines)+'\n'


def write_csv(path,records):
    records = iter(records)
    first = next(records)
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(first))
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(records)


def build(root=ROOT):
    raw = {k:json.loads((root/f'{k}.json').read_text(encoding='utf-8-sig')) for k in COHORTS}
    results = {k:summarize(rows) for k,rows in raw.items()}
    (root/'summary.json').write_text(json.dumps(results,indent=2,allow_nan=False),encoding='utf8')
    write_csv(root/'summary.csv',summary_csv(results))
    write_csv(root/'cases.csv',(r for k,v in raw.items() for r in cases(k,v)))
    (root/'report.md').write_text(markdown(results),encoding='utf8')
    return results


if __name__=='__main__':
    for name,stats in build().items():
        print(name,stats['n'],stats['m17']['costly'],stats['m18']['costly'],
              stats['paired']['unmet']['worse'])

